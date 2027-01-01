"""Turn validated request constraints into deletions and countable items for the week model.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .constraints import Instance
from .corpus import SLOTS

from .dishfacts import DishFacts

UNITS = ("days", "meals", "dishes")


@dataclass
class Item:
    cid: str
    kind: str                 # cap | incl | excl | attr_all | attr_one | cond
    strength: str             # hard | soft
    priority: int | None
    days: tuple
    meals: tuple
    unit: str = "days"
    bound: float = 0.0        # cap: max, incl: min
    mask: np.ndarray | None = None        # dishes that hit (cap/excl/cond-if) or carry (incl)
    mask2: np.ndarray | None = None       # cond: dishes that hit the consequent
    meals2: tuple = ()                    # cond: consequent meals
    sbar: float = 1.0                     # stated maximum violation (soft)
    note: str = ""
    grams: np.ndarray | None = None       # cap/incl: grams of the food per serving, for the report

    def n_units(self, inst: Instance) -> int:
        if self.unit == "days":
            return len(self.days)
        if self.unit == "meals":
            return len(self.days) * len(self.meals)
        return sum(inst.structure.max_dishes[m] for m in self.meals) * len(self.days)


@dataclass
class Compiled:
    req_id: str
    delete: list = field(default_factory=list)
    items: list = field(default_factory=list)
    unresolved: list = field(default_factory=list)
    unsupported: list = field(default_factory=list)
    goal_checks: list = field(default_factory=list)
    vacuous: list = field(default_factory=list)
    clarify: list = field(default_factory=list)

    def allowed(self, d: int, s: str, n: int) -> np.ndarray:
        ok = np.ones(n, dtype=bool)
        for days, meals, mask, _ in self.delete:
            if d in days and s in meals:
                ok &= ~mask
        return ok


def _scope(c: dict, H: int) -> tuple[tuple, tuple]:
    sc = c.get("scope") or {}
    days = tuple(sorted(set(int(d) for d in sc.get("days", range(7)) if 0 <= int(d) < H)))
    meals = tuple(m for m in SLOTS if m in set(sc.get("meals", SLOTS)))
    return days, meals


def _prio(c: dict) -> int | None:
    if c.get("strength") != "soft":
        return None
    p = c.get("priority")
    return 2 if p is None else int(p)          # missing priority -> 2


def compile_request(req_id: str, constraints: list, inst: Instance, facts: DishFacts) -> Compiled:
    out = Compiled(req_id)
    for c in constraints:
        typ, cid = c.get("type"), c.get("cid", "?")
        strength = c.get("strength", "hard")
        tgt = c.get("target") or {}
        key = tgt.get("value")
        days, meals = _scope(c, inst.horizon)
        params = c.get("params") or {}
        prio = _prio(c)

        def unres(reason):
            out.unresolved.append(dict(cid=cid, type=typ, strength=strength, priority=prio,
                                       target=key, reason=reason))

        def unsup(reason):
            out.unsupported.append(dict(cid=cid, type=typ, strength=strength, priority=prio,
                                        target=key, reason=reason))

        if typ == "unresolved":
            out.clarify.append(dict(cid=cid, type=typ, strength=strength, priority=prio,
                                    note=params.get("note", "")))
            continue
        if typ == "nutrition_goal":
            want = f"{inst.template}/{inst.goal}"
            out.goal_checks.append(dict(cid=cid, value=key, instance=want,
                                        consistent=key == want))
            continue
        exc = tuple(e.get("value") for e in (c.get("exceptions") or []))
        if exc and typ != "exclusion":
            unsup("exceptions on a non-exclusion constraint")
            continue
        if typ == "conditional":
            cond = c.get("condition") or {}
            cif, cthen = cond.get("if") or {}, cond.get("then") or {}
            kif = cif.get("value")
            tthen = cthen.get("target") or {}
            kthen = tthen.get("value")
            if cond.get("per", "day") != "day":
                unsup(f"conditional per={cond.get('per')}")
                continue
            if not facts.resolvable(kif) or not facts.resolvable(kthen):
                bad = [k for k in (kif, kthen) if not facts.resolvable(k)]
                unres(f"conditional on subjective/unknown attribute {bad}")
                continue
            m_if = tuple(m for m in SLOTS if m in set(cif.get("meals", SLOTS)))
            m_then = tuple(m for m in SLOTS if m in set(cthen.get("meals", SLOTS)))
            if cthen.get("type") == "exclusion" and facts.kind_of(kthen) == "subjective":
                out.clarify.append(dict(cid=cid, type=typ, strength=strength, priority=prio,
                                        note="subjective attribute excluded in a conditional"))
                continue
            if cthen.get("type") == "exclusion":
                mask2 = facts.violates_exclusion(kthen)
            elif cthen.get("type") == "attribute_match":
                mask2 = ~facts.attribute(kthen)      # a then-meal dish lacking the attribute
            else:
                unsup(f"conditional then-type {cthen.get('type')}")
                continue
            out.items.append(Item(cid, "cond", strength, prio, days, m_if, unit="days",
                                  mask=facts.contains(kif), mask2=mask2, meals2=m_then,
                                  sbar=float(len(days)),
                                  note=f"if {kif}@{m_if} then not {kthen}@{m_then}"))
            continue
        if not key or not facts.resolvable(key):
            unres(f"target {key!r} has no dish table (kind {facts.kind_of(key) if key else None})")
            continue
        if typ == "exclusion" and (facts.kind_of(key) == "subjective" or
                                   any(facts.kind_of(e) == "subjective" for e in exc)):
            # exclusion semantics of a subjective attribute are not defined: ask the user
            out.clarify.append(dict(cid=cid, type=typ, strength=strength, priority=prio,
                                    note="subjective attribute in an exclusion or exception"))
            continue
        if typ == "exclusion":
            mask = facts.violates_exclusion(key, exc)
            if strength == "hard":
                out.delete.append((set(days), set(meals), mask, cid))
            else:
                unit = params.get("unit", "days")
                if unit not in UNITS:
                    unsup(f"unit {unit}")
                    continue
                it = Item(cid, "excl", "soft", prio, days, meals, unit=unit, bound=0, mask=mask)
                it.sbar = float(it.n_units(inst))
                out.items.append(it)
            continue
        if typ in ("repetition_cap", "inclusion"):
            unit = params.get("unit", "days")
            if unit not in UNITS:
                unsup(f"unit {unit}")
                continue
            if typ == "repetition_cap":
                it = Item(cid, "cap", strength, prio, days, meals, unit=unit,
                          bound=float(params["max"]), mask=facts.contains(key))
                it.sbar = float(it.n_units(inst) - it.bound)
                if it.sbar <= 0:
                    out.vacuous.append(dict(cid=cid, reason="cap >= number of scoped units"))
                    continue
            else:
                it = Item(cid, "incl", strength, prio, days, meals, unit=unit,
                          bound=float(params["min"]), mask=facts.carries(key, inst.structure.portion_lo))
                it.sbar = float(it.bound)
                if it.sbar <= 0:
                    out.vacuous.append(dict(cid=cid, reason="min <= 0"))
                    continue
            it.grams = None if facts.is_attr(key) else facts.grams(key)
            out.items.append(it)
            continue
        if typ in ("attribute_match", "shared_meal", "time_dependent"):
            mode = params.get("mode", "all_dishes")
            has = facts.attribute(key)
            if mode == "all_dishes" and strength == "hard":
                out.delete.append((set(days), set(meals), ~has, cid))
                continue
            kind = {"all_dishes": "attr_all", "at_least_one": "attr_one"}.get(mode)
            if kind is None:
                unsup(f"attribute mode {mode}")
                continue
            it = Item(cid, kind, strength, prio, days, meals, unit="meals", mask=has)
            it.sbar = float(len(days) * len(meals))
            out.items.append(it)
            continue
        unsup(f"type {typ}")
    return out
