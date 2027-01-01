"""Request constraint schema: closed vocabularies, default expansion and canonical keys.

Fields: type, target, scope{days, meals}, strength, priority, params, exceptions, condition,
source_span, provenance, cid.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ASSETS = Path(__file__).with_name("assets")
VOCAB_PATH = ASSETS / "vocabulary.json"

TYPES = ("exclusion", "repetition_cap", "inclusion", "attribute_match", "shared_meal",
         "time_dependent", "conditional", "nutrition_goal", "unresolved")
KINDS = ("ingredient", "food_group", "attribute", "template")
MEALS = ("breakfast", "lunch", "dinner", "snack")
ALL_DAYS = (0, 1, 2, 3, 4, 5, 6)
STRENGTHS = ("hard", "soft")
PROVENANCE = ("stated", "inferred")
MODES = ("all_dishes", "at_least_one")
TEMPLATES = ("CN-2022", "US-DGA")
GOALS = ("maintain", "weight_loss", "muscle_gain", "cardiometabolic")
# Closed set of reasons for "unresolved" (params.note).  "other" is allowed for anything else.
UNRESOLVED_NOTES = ("cost not modelled", "herb not in vocabulary", "availability not modelled",
                    "vague taste", "cuisine not in vocabulary", "appliance not modelled",
                    "health, allergy or diet statement", "food not in the vocabulary", "not understood", "other")
FIELDS = ("type", "target", "scope", "strength", "priority", "params", "exceptions", "condition",
          "source_span", "cid", "provenance")
MATCH_FIELDS = ("type", "target", "scope", "strength", "priority", "params", "exceptions",
                "condition")

# Trusted layer (templates.py): food groups with a weekly
# minimum or a coverage requirement.  Excluding one of them completely is reported in advance
# as a possible conflict with the trusted layer (never decided here).
TRUSTED_REQUIRED = {
    "CN-2022": ("dark_green", "fruit", "seafood", "legumes", "whole_grain", "egg", "dairy", "nuts", "red_meat", "poultry"),
    "US-DGA": ("dark_green", "fruit", "seafood", "legumes", "whole_grain"),
}


@lru_cache(maxsize=None)
def vocab() -> dict:
    with open(VOCAB_PATH, encoding="utf-8") as f:
        return json.load(f)


def keys_of(kind: str) -> tuple:
    v = vocab()
    if kind == "ingredient":
        return tuple(v["ingredients"])
    if kind == "food_group":
        return tuple(v["food_groups"])
    if kind == "attribute":
        return tuple(v["attributes_rule"]) + tuple(v["attributes_subjective"])
    if kind == "template":
        return tuple(f"{t}/{g}" for t in TEMPLATES for g in GOALS)
    return ()


def kind_of_key(key: str) -> str | None:
    for k in ("ingredient", "food_group", "attribute", "template"):
        if key in keys_of(k):
            return k
    return None


@lru_cache(maxsize=None)
def descendants(key: str) -> frozenset:
    """key and every vocabulary key below it in MEMBERS (transitive)."""
    m = vocab()["members"]
    out, stack = {key}, [key]
    while stack:
        for c in m.get(stack.pop(), ()):
            if c not in out:
                out.add(c)
                stack.append(c)
    return frozenset(out)


def ancestors(key: str) -> frozenset:
    return frozenset(k for k in vocab()["members"] if key in descendants(k)) | {key}


def full_scope() -> dict:
    return {"days": list(ALL_DAYS), "meals": list(MEALS)}


# ---------------------------------------------------------------------------- defaults
def expand_defaults(c: dict, idx: int) -> dict:
    """Fill omitted fields with the conventions of the guide (used for the compact language model output and
    the rule-based compiler).  Only fills what is absent; never changes a present value."""
    out = dict(c)
    out.setdefault("target", None)
    sc = out.get("scope")
    if sc in (None, "all", "week", {}):
        out["scope"] = full_scope()
    elif isinstance(sc, dict):
        out["scope"] = {"days": sc.get("days", list(ALL_DAYS)),
                        "meals": sc.get("meals", list(MEALS))}
    out.setdefault("strength", "hard")
    out.setdefault("priority", None)        # a soft constraint without priority is flagged by the validator
    out.setdefault("params", {})
    if out["params"] is None:
        out["params"] = {}
    out.setdefault("exceptions", [])
    if out["exceptions"] is None:
        out["exceptions"] = []
    out.setdefault("condition", None)
    out.setdefault("source_span", "")
    out.setdefault("provenance", "stated")
    out["cid"] = out.get("cid") or f"c{idx + 1}"
    return {k: out[k] for k in FIELDS if k in out} | {k: v for k, v in out.items()
                                                       if k not in FIELDS}


# ---------------------------------------------------------------------------- canonical form
def _tgt(t):
    if not isinstance(t, dict):
        return None
    return (t.get("kind"), t.get("value"))


def _days(d):
    try:
        return tuple(sorted({int(x) for x in (d if d is not None else ALL_DAYS)}))
    except (TypeError, ValueError):
        return ("?",)


def _meals(m):
    m = list(m) if m is not None else list(MEALS)
    return tuple(x for x in MEALS if x in m) + tuple(sorted(str(x) for x in m if x not in MEALS))


def _params(p, drop_note: bool = False):
    p = dict(p or {})
    if drop_note:
        p.pop("note", None)
    out = []
    for k in sorted(p):
        v = p[k]
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        out.append((k, json.dumps(v, ensure_ascii=False, sort_keys=True)))
    return tuple(out)


def _cond(c):
    if not isinstance(c, dict):
        return None
    i, t = c.get("if") or {}, c.get("then") or {}
    return (("if", i.get("kind"), i.get("value"), _meals(i.get("meals"))),
            ("then", t.get("type"), _tgt(t.get("target")), _meals(t.get("meals"))),
            ("per", c.get("per", "day")))


def field_key(c: dict, f: str, drop_note: bool = False):
    if f == "type":
        return c.get("type")
    if f == "target":
        return _tgt(c.get("target"))
    if f == "scope":
        sc = c.get("scope") or {}
        return (_days(sc.get("days")), _meals(sc.get("meals")))
    if f == "strength":
        return c.get("strength")
    if f == "priority":
        return None if c.get("strength") == "hard" else c.get("priority")
    if f == "params":
        return _params(c.get("params"), drop_note)
    if f == "exceptions":
        return tuple(sorted({_tgt(e) for e in (c.get("exceptions") or [])}, key=str))
    if f == "condition":
        return _cond(c.get("condition"))
    return c.get(f)


def match_key(c: dict, drop_note: bool = False) -> tuple:
    return tuple(field_key(c, f, drop_note) for f in MATCH_FIELDS)


def canonical(c: dict) -> dict:
    """Canonical JSON-able form (sorted days, meal order, sorted exceptions) ."""
    sc = c.get("scope") or {}
    out = dict(c)
    out["scope"] = {"days": list(_days(sc.get("days"))), "meals": list(_meals(sc.get("meals")))}
    out["exceptions"] = sorted((c.get("exceptions") or []),
                               key=lambda e: (str(e.get("kind")), str(e.get("value")))
                               if isinstance(e, dict) else ("", str(e)))
    if c.get("strength") == "hard":
        out["priority"] = None
    return out
