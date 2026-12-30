"""Deterministic validator for request constraints.

``validate(raw, person)`` checks every field against the schema.  Unknown items become type
"unresolved" and are reported, never dropped.  Constraints that would relax the guideline layer (a
template switch, an item the person's diet forbids, an explicit relaxation) are rejected.
"""
from __future__ import annotations

import copy

from . import schema as S



def _issue(out, cid, code, detail=""):
    out.append({"cid": cid, "code": code, "detail": detail})


def _as_unresolved(c: dict, why: str, issues: list) -> dict:
    """Unknown or malformed constraint -> type "unresolved" (reported, never dropped)."""
    orig = {k: c.get(k) for k in ("type", "target", "params", "condition")}
    _issue(issues, c.get("cid"), "converted_to_unresolved", f"{why}: {orig}"[:200])
    u = {"type": "unresolved", "target": None, "scope": S.full_scope(), "strength": "soft",
         "priority": 3, "params": {"note": "other"}, "exceptions": [], "condition": None,
         "source_span": c.get("source_span", ""), "cid": c.get("cid"),
         "provenance": c.get("provenance") if c.get("provenance") in S.PROVENANCE else "stated"}
    return u


def _fix_target(t, issues, cid, allowed_kinds):
    """Return (target, ok).  Fixes a wrong kind when the value exists under another kind."""
    if not isinstance(t, dict) or not isinstance(t.get("value"), str):
        _issue(issues, cid, "target_malformed", repr(t)[:80])
        return t, False
    k, v = t.get("kind"), t["value"]
    true_kind = S.kind_of_key(v)
    if true_kind is None:
        _issue(issues, cid, "target_unknown", f"{k}:{v}")
        return t, False
    if true_kind != k:
        _issue(issues, cid, "target_kind_fixed", f"{k}->{true_kind} for {v}")
        t = {"kind": true_kind, "value": v}
    if true_kind not in allowed_kinds:
        _issue(issues, cid, "target_kind_not_allowed", f"{true_kind}:{v}")
        return t, False
    return {"kind": true_kind, "value": v}, True


ALLOWED_KINDS = {
    "exclusion": ("ingredient", "food_group", "attribute"),
    "repetition_cap": ("ingredient", "food_group", "attribute"),
    "inclusion": ("ingredient", "food_group", "attribute"),
    "attribute_match": ("attribute",),
    "shared_meal": ("attribute",),
    "time_dependent": ("attribute",),
    "nutrition_goal": ("template",),
}
DEFAULT_MODE = {"attribute_match": "all_dishes", "shared_meal": "all_dishes",
                "time_dependent": "at_least_one"}


LARGEST = {"days": 7, "meals": 7 * len(S.MEALS), "dishes": 70}      # at most ten dishes a day


def _whole(x) -> bool:
    """True for 3, 3.0 and "3", False for 1.9, True and "all"."""
    try:
        return not isinstance(x, bool) and float(x) == int(float(x))
    except (TypeError, ValueError, OverflowError):
        return False


def _check_scope(sc, issues, cid):
    if not isinstance(sc, dict):
        _issue(issues, cid, "scope_malformed", repr(sc)[:80])
        return None, False
    if not all(isinstance(sc.get(k, []), (list, tuple)) for k in ("days", "meals")):
        _issue(issues, cid, "scope_malformed", repr(sc)[:80])
        return None, False
    days, meals, bad = [], [], False
    for d in sc.get("days", S.ALL_DAYS):
        if not _whole(d):
            bad = True
            continue
        d = int(d)
        if 0 <= d <= 6:
            days.append(d)
        else:
            bad = True
    for m in sc.get("meals", S.MEALS):
        if m in S.MEALS:
            meals.append(m)
        else:
            bad = True
    if bad:
        _issue(issues, cid, "scope_value_unknown", repr(sc)[:80])
        return None, False
    if not days or not meals:
        _issue(issues, cid, "scope_empty", repr(sc)[:80])
        return None, False
    return {"days": sorted(set(days)), "meals": [m for m in S.MEALS if m in meals]}, True


def _check_params(typ, p, issues, cid):
    p = dict(p or {}) if isinstance(p, dict) else {}
    if typ == "repetition_cap" or typ == "inclusion":
        bound = "max" if typ == "repetition_cap" else "min"
        unit = p.get("unit", "days")
        if unit not in ("days", "meals", "dishes"):
            _issue(issues, cid, "params_unit_unknown", str(unit))
            return p, False
        if unit != "days":
            _issue(issues, cid, "params_unit_not_days", str(unit))
        if not _whole(p.get(bound)):
            _issue(issues, cid, f"params_{bound}_missing", repr(p)[:80])
            return p, False
        n = int(float(p[bound]))
        lo = 0 if bound == "max" else 1
        if not lo <= n <= LARGEST[unit]:
            _issue(issues, cid, f"params_{bound}_out_of_range", str(n))
            return p, False
        extra = set(p) - {"unit", bound}
        if extra:
            _issue(issues, cid, "params_extra_dropped", ",".join(sorted(extra)))
        return {"unit": unit, bound: n}, True
    if typ in DEFAULT_MODE:
        mode = p.get("mode")
        if mode not in S.MODES:
            _issue(issues, cid, "params_mode_defaulted", f"{mode!r}->{DEFAULT_MODE[typ]}")
            mode = DEFAULT_MODE[typ]
        extra = set(p) - {"mode"}
        if extra:
            _issue(issues, cid, "params_extra_dropped", ",".join(sorted(extra)))
        return {"mode": mode}, True
    if typ == "unresolved":
        note = p.get("note")
        if note not in S.UNRESOLVED_NOTES:
            _issue(issues, cid, "unresolved_note_free_text", str(note)[:60])
        return {"note": note if isinstance(note, str) and note else "other"}, True
    if p:
        _issue(issues, cid, "params_extra_dropped", ",".join(sorted(p)))
    return {}, True


def _check_condition(cond, issues, cid):
    if not isinstance(cond, dict):
        _issue(issues, cid, "condition_missing", repr(cond)[:80])
        return None, False
    ci, ct = cond.get("if"), cond.get("then")
    if not isinstance(ci, dict) or not isinstance(ct, dict):
        _issue(issues, cid, "condition_malformed", repr(cond)[:80])
        return None, False
    t_if, ok1 = _fix_target({"kind": ci.get("kind"), "value": ci.get("value")}, issues, cid,
                            ("ingredient", "food_group", "attribute"))
    then_type = ct.get("type")
    if then_type not in ("exclusion", "attribute_match", "inclusion", "repetition_cap"):
        _issue(issues, cid, "condition_then_type_unknown", str(then_type))
        return None, False
    t_then, ok2 = _fix_target(ct.get("target"), issues, cid,
                              ("ingredient", "food_group", "attribute"))
    if not (ok1 and ok2):
        return None, False
    per = cond.get("per", "day")
    if per != "day":
        _issue(issues, cid, "condition_per_unknown", str(per))
        return None, False
    m_if = [m for m in S.MEALS if m in (ci.get("meals") or S.MEALS)]
    m_then = [m for m in S.MEALS if m in (ct.get("meals") or S.MEALS)]
    if not m_if or not m_then:
        _issue(issues, cid, "condition_meals_empty", "")
        return None, False
    return {"if": {"kind": t_if["kind"], "value": t_if["value"], "meals": m_if},
            "then": {"type": then_type, "target": t_then, "meals": m_then}, "per": "day"}, True


def _forbidden(person: dict) -> set:
    fb = set()
    forbids = S.vocab()["diet_forbids"]
    for d in person.get("exclusions") or []:
        fb |= set(forbids.get(d, ()))
    return fb


def _requires_forbidden(key: str, forbidden: set) -> bool:
    """An inclusion of `key` needs a carrier of `key`; if `key` or a group containing it is
    forbidden by the person's diet, every carrier is forbidden."""
    return bool(S.ancestors(key) & forbidden)


def validate_one(raw: dict, person: dict, idx: int, issues: list) -> tuple[dict, str | None]:
    """Return (constraint, reject_reason or None)."""
    raw = dict(raw) if isinstance(raw, dict) else {}
    if raw.get("cid") is not None:
        raw["cid"] = str(raw["cid"])
    c = S.expand_defaults(raw, idx)
    cid = c["cid"]
    typ = c.get("type")
    emitted = (c.get("provenance"), c.get("strength"))      # before any validator change (rule a)
    if typ not in S.TYPES:
        _issue(issues, cid, "type_unknown", str(typ))
        if raw.get("relaxes_trusted"):
            return c, "trusted_relaxation"
        return _as_unresolved(c, "type_unknown", issues), None
    scope = raw.get("scope")
    unknown = set(raw) - set(S.FIELDS) - {"relaxes_trusted"} | \
        {f"scope.{k}" for k in (scope if isinstance(scope, dict) else ()) if k not in ("days", "meals")}
    if unknown:                                        # a misspelt field may hold what the user asked for
        _issue(issues, cid, "field_unknown", ",".join(sorted(map(str, unknown))))
        return _as_unresolved(c, "unknown field", issues), None
    # provenance / strength / priority
    if c.get("provenance") not in S.PROVENANCE:
        _issue(issues, cid, "provenance_defaulted", str(c.get("provenance")))
        c["provenance"] = "stated"
    if c.get("strength") not in S.STRENGTHS:
        _issue(issues, cid, "strength_defaulted", str(c.get("strength")))
        c["strength"] = "hard"
    if typ == "unresolved" and c["strength"] == "hard":
        _issue(issues, cid, "unresolved_hard_needs_clarification", "hard -> soft p3, ask the user")
        c["strength"], c["priority"] = "soft", 3
    if c["provenance"] == "inferred" and c["strength"] == "hard":
        _issue(issues, cid, "inferred_made_soft", "")
        c["strength"], c["priority"] = "soft", 3
    if c["strength"] == "hard":
        if c.get("priority") is not None:
            _issue(issues, cid, "hard_priority_cleared", str(c.get("priority")))
        c["priority"] = None
    elif c.get("priority") not in (1, 2, 3):
        dflt = 3 if c["provenance"] == "inferred" else 2
        _issue(issues, cid, "soft_priority_defaulted", f"{c.get('priority')!r}->{dflt}")
        c["priority"] = dflt
    # scope
    sc, ok = _check_scope(c.get("scope"), issues, cid)
    if not ok:
        return _as_unresolved(c, "scope", issues), None
    c["scope"] = sc
    # target
    if typ in ALLOWED_KINDS:
        t, ok = _fix_target(c.get("target"), issues, cid, ALLOWED_KINDS[typ])
        if not ok:
            return _as_unresolved(c, "target", issues), None
        c["target"] = t
    else:
        if c.get("target") is not None:
            _issue(issues, cid, "target_cleared", repr(c.get("target"))[:60])
        c["target"] = None
    # params
    p, ok = _check_params(typ, c.get("params"), issues, cid)
    if not ok:
        return _as_unresolved(c, "params", issues), None
    c["params"] = p
    # exceptions
    exc = []
    for e in c.get("exceptions") or []:
        if typ != "exclusion":
            _issue(issues, cid, "exception_on_non_exclusion", repr(e)[:60])
        if isinstance(e, str):
            e = {"kind": S.kind_of_key(e), "value": e}
        et, ok = _fix_target(e, issues, cid, ("ingredient", "food_group", "attribute"))
        if not ok:
            _issue(issues, cid, "exception_unknown_kept", repr(e)[:60])
            exc.append(e)
            continue
        if c["target"] and et["value"] in S.ancestors(c["target"]["value"]):
            _issue(issues, cid, "exception_cancels_target", et["value"])
            return _as_unresolved(c, "exception", issues), None
        if c["target"] and et["value"] not in S.descendants(c["target"]["value"]) \
                and c["target"]["kind"] != "attribute":
            _issue(issues, cid, "exception_not_below_target", et["value"])
            continue                                   # "no meat, fish is fine": nothing to except
        exc.append(et)
    c["exceptions"] = exc
    # condition
    if typ == "conditional":
        cond, ok = _check_condition(c.get("condition"), issues, cid)
        if not ok:
            return _as_unresolved(c, "condition", issues), None
        c["condition"] = cond
    elif c.get("condition") is not None:
        _issue(issues, cid, "condition_cleared", "")
        c["condition"] = None
    c = S.canonical(c)
    c = {k: c[k] for k in S.FIELDS}
    # trusted layer
    if raw.get("relaxes_trusted"):
        _issue(issues, cid, "trusted_relaxation", "flagged by the compiler")
        return c, "trusted_relaxation"
    if typ == "nutrition_goal":
        want = f"{person.get('template')}/{person.get('goal')}"
        if emitted != ("stated", "hard"):
            _issue(issues, cid, "goal_not_asserted",
                   f"{c['target']['value']} emitted as {emitted[0]}/{emitted[1]}")
            return _goal_unresolved(c), None
        if c["target"]["value"] != want:
            _issue(issues, cid, "goal_inconsistent_with_template",
                   f"{c['target']['value']} != fixed {want}; ask the user")
            return _goal_unresolved(c), None
    fb = _forbidden(person)
    if typ == "inclusion" and _requires_forbidden(c["target"]["value"], fb):
        _issue(issues, cid, "persona_exclusion_relaxed", c["target"]["value"])
        return c, "persona_exclusion_relaxed"
    if typ == "conditional" and c["condition"]["then"]["type"] == "inclusion" and \
            _requires_forbidden(c["condition"]["then"]["target"]["value"], fb):
        _issue(issues, cid, "persona_exclusion_relaxed", "conditional then-inclusion")
        return c, "persona_exclusion_relaxed"
    for e in exc:
        if isinstance(e, dict) and e.get("value") and S.ancestors(e["value"]) & fb:
            _issue(issues, cid, "exception_on_person_forbidden_ignored", e["value"])
    return c, None


def _goal_unresolved(c: dict) -> dict:
    u = {"type": "unresolved", "target": None, "scope": S.full_scope(), "strength": "soft",
         "priority": 3, "params": {"note": "other"}, "exceptions": [], "condition": None,
         "source_span": c.get("source_span", ""), "cid": c.get("cid"),
         "provenance": c.get("provenance")}
    u["stated_goal"] = c["target"]["value"] if c.get("target") else None
    return u


def _covers(a: dict, b: dict) -> bool:
    """scope a covers scope b."""
    return set(b["scope"]["days"]) <= set(a["scope"]["days"]) and \
        set(b["scope"]["meals"]) <= set(a["scope"]["meals"])


# Profile exclusion that removes the guideline rules of a food group
PROFILE_FOR = {"seafood": "no_seafood", "dairy": "lactose_free", "nuts": "nut_allergy", "egg": "no_egg"}


def contradictions(cs: list, person: dict) -> list:
    out = []
    excl = [c for c in cs if c["type"] == "exclusion" and c["strength"] == "hard"]
    incl = [c for c in cs if c["type"] == "inclusion"]
    caps = [c for c in cs if c["type"] == "repetition_cap"]
    for i in incl:
        k = i["target"]["value"]
        for e in excl:
            exc = {x.get("value") for x in e["exceptions"] if isinstance(x, dict)}
            if k in S.descendants(e["target"]["value"]) and not (S.ancestors(k) & exc) \
                    and _covers(e, i):
                out.append({"code": "include_excluded", "cids": [i["cid"], e["cid"]],
                            "detail": f"{k} required but excluded by {e['target']['value']}"})
        for cap in caps:
            if k in S.descendants(cap["target"]["value"]) and \
                    i["params"].get("unit") == cap["params"].get("unit") == "days" and \
                    i["params"]["min"] > cap["params"]["max"] and \
                    set(cap["scope"]["days"]) >= set(i["scope"]["days"]):
                out.append({"code": "min_exceeds_cap", "cids": [i["cid"], cap["cid"]],
                            "detail": f"min {i['params']['min']} > max {cap['params']['max']}"})
    req = S.TRUSTED_REQUIRED.get(person.get("template"), ())
    for e in excl:
        if e["scope"]["days"] == list(S.ALL_DAYS) and e["scope"]["meals"] == list(S.MEALS):
            if S.descendants(e["target"]["value"]) & _forbidden(person):
                continue                              # the profile already dropped the rule
            exc = {x.get("value") for x in e["exceptions"] if isinstance(x, dict)}
            for g in req:
                if g in S.descendants(e["target"]["value"]) and not (S.descendants(g) & exc):
                    out.append({"code": "trusted_group_excluded", "cids": [e["cid"]],
                                "detail": f"template {person.get('template')} requires {g}"})
                    if g in PROFILE_FOR:
                        out[-1]["advice"] = f"add {PROFILE_FOR[g]} to the dietary exclusions to plan without {g}"
    return out


def _reason(issue: dict) -> str:
    code = str(issue.get("code", "")).replace("_", " ")
    return f"{code} ({issue['detail']})" if issue.get("detail") else code


def validate(raw_constraints, person: dict) -> dict:
    issues: list = []
    if not isinstance(raw_constraints, list):
        _issue(issues, None, "not_a_list", type(raw_constraints).__name__)
        raw_constraints = []
    accepted, rejected = [], []
    seen_cids = set()
    for idx, raw in enumerate(raw_constraints):
        raw = copy.deepcopy(raw) if isinstance(raw, dict) else {}
        if raw.get("cid") is not None and str(raw["cid"]) in seen_cids:
            raw["cid"] = None
        before = len(issues)
        c, why = validate_one(raw, person, idx, issues)
        if c["type"] == "unresolved" and raw.get("type") != "unresolved":        # tell the caller what was wrong
            c["params"] = {"note": "constraint not usable: " + "; ".join(_reason(x) for x in issues[before:])}
        if c.get("cid") in seen_cids:
            c["cid"] = f"c{idx + 1}x"
        seen_cids.add(c.get("cid"))
        if why:
            rejected.append({"constraint": c, "reason": why})
        else:
            accepted.append(c)
    seen_goal = False
    for i, c in enumerate(accepted):
        if c["type"] == "nutrition_goal":
            if seen_goal:
                _issue(issues, c["cid"], "goal_duplicate", c["target"]["value"])
                accepted[i] = _goal_unresolved(c)
            seen_goal = True
    for c in accepted:
        c.pop("stated_goal", None)
    all_c = accepted + [r["constraint"] for r in rejected]
    return {
        "constraints": accepted,
        "rejected": rejected,
        "unresolved": [c["cid"] for c in accepted if c["type"] == "unresolved"],
        "issues": issues,
        "contradictions": contradictions(
            [c for c in all_c if c.get("type") in S.TYPES and c.get("target") is not None
             or c.get("type") == "conditional"], person),
    }
