"""Plan checker: recomputes every guideline quantity from a finished plan, without the solver.

A plan is a list of days; a day is {meal: [(dish index, portion), ...]}.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .constraints import Instance
from .corpus import GROUPS, NUTRIENTS, SLOTS, Corpus

EPS = 1e-6
TOL = 0.01      # tolerance: 1% of the width of a range


def qty_vector(corpus: Corpus, q: str) -> np.ndarray:
    """Amount of quantity q in one serving of every dish; "g:a+b" adds food groups."""
    if q.startswith("g:"):
        return sum(corpus.group_g[:, GROUPS.index(g)] for g in q[2:].split("+"))
    return corpus.nutr[:, NUTRIENTS.index(q)]


def admissible(corpus: Corpus, exclusions: list[str]) -> np.ndarray:
    ok = np.ones(len(corpus), dtype=bool)
    for tag in exclusions:
        ok &= ~corpus.excluded(tag)
    return ok


def servable(corpus: Corpus, inst) -> np.ndarray:
    """Dishes that the dietary exclusions and the groups with a maximum of zero leave."""
    ok = admissible(corpus, inst.exclusions)
    for f in inst.frequency:
        if f.b == 0:
            ok &= corpus.group_g[:, GROUPS.index(f.group)] <= 0
    return ok


def range_dev(v: float, L: float, U: float) -> float:
    return max(0.0, L - v, v - U) / max(EPS, U - L)


def day_value(corpus: Corpus, day: dict, q: str, vec: np.ndarray | None = None) -> float:
    vec = qty_vector(corpus, q) if vec is None else vec
    return float(sum(vec[i] * p for items in day.values() for i, p in items))


def weekly_limits(corpus: Corpus, plan: list, c) -> tuple[float, float]:
    """Limits of a weekly amount; the lower one can depend on another amount of the plan."""
    lo = c.X
    if c.or_meals and meal_count(corpus, plan, c.q[2:], c.meal_g) >= c.or_meals:
        lo = 0.0
    if c.part_of:
        lo = max(lo, c.part * sum(day_value(corpus, d, c.part_of) for d in plan) - c.credit)
    return lo, c.Y


def meal_energy(corpus: Corpus, items: list) -> float:
    return float(sum(corpus.nutr[i, NUTRIENTS.index("energy")] * p for i, p in items))


def covered(corpus: Corpus, plan: list, group: str) -> set[str]:
    s: set[str] = set()
    for day in plan:
        for items in day.values():
            for i, p in items:
                s |= corpus.covered_species(i, group, p)
    return s


def distinct(corpus: Corpus, plan: list, c) -> float:
    """Distinct foods of a coverage rule: in the whole plan, or the mean over its days."""
    if c.per_day:
        return sum(len(covered(corpus, [day], c.group)) for day in plan) / max(1, len(plan))
    return len(covered(corpus, plan, c.group))


def meal_count(corpus: Corpus, plan: list, group: str, min_g: float) -> int:
    gi = GROUPS.index(group)
    return sum(sum(corpus.group_g[i, gi] * p for i, p in items) >= min_g
               for day in plan for items in day.values())


@dataclass
class EvalResult:
    feasible: bool
    flags: dict = field(default_factory=dict)


def _repetition_ok(plan: list, inst: Instance, corpus: Corpus) -> bool:
    R, uses, family = inst.repeat, {}, {}
    for d, day in enumerate(plan):
        for items in day.values():
            heads = [corpus.heads[i] for i, _ in items]
            if len(heads) != len(set(heads)):            # two dishes of one kind in one meal
                return False
            for f in filter(None, (corpus.families[i] for i, _ in items)):
                family[f] = family.get(f, 0) + 1
            for i, _ in items:
                uses.setdefault(i, []).append(d)
    for days in uses.values():
        ds = sorted(days)                                # the same day twice is a gap of zero days
        if len(days) > R.max_per_week or any(b - a < R.min_gap_days for a, b in zip(ds, ds[1:])):
            return False
    return all(n <= R.max_family for n in family.values())


def _structure_ok(plan: list, inst: Instance, corpus: Corpus) -> bool:
    S = inst.structure
    for day in plan:
        for s in SLOTS:
            items = day.get(s, [])
            if not S.min_dishes[s] <= len(items) <= S.max_dishes[s] or \
                    len({i for i, _ in items}) != len(items):
                return False
            if s in S.need_main and items and \
                    not any(corpus.roles[i] in ("main", "legume") for i, _ in items):
                return False
            for i, p in items:
                if not corpus.slot_mask[i, SLOTS.index(s)] or \
                        not S.portion_lo - EPS <= p <= S.portion_hi + EPS:
                    return False
    return True


def evaluate(plan: list, inst: Instance, corpus: Corpus) -> EvalResult:
    def in_range(v, lo, hi):
        return range_dev(v, lo, hi) <= TOL
    E, adm = inst.energy, admissible(corpus, inst.exclusions)
    share = inst.structure.meal_energy
    flags = dict(
        daily=all(in_range(day_value(corpus, d, c.q), c.L, c.U) for c in inst.daily for d in plan),
        meal_energy=all(in_range(meal_energy(corpus, d.get(s, [])), share[s][0] * E, share[s][1] * E)
                        for d in plan for s in SLOTS),
        weekly=all(in_range(sum(day_value(corpus, d, c.q) for d in plan), *weekly_limits(corpus, plan, c))
                   for c in inst.weekly),
        coverage=all(distinct(corpus, plan, c) >= c.K - EPS for c in inst.coverage),
        frequency=all(f.a <= meal_count(corpus, plan, f.group, f.min_g) <= f.b
                      for f in inst.frequency),
        repeat=_repetition_ok(plan, inst, corpus),
        exclusion=all(adm[i] for d in plan for items in d.values() for i, _ in items),
        structure=len(plan) == inst.horizon and _structure_ok(plan, inst, corpus))
    if not all(np.isfinite(p) for d in plan for items in d.values() for _, p in items):
        flags = dict.fromkeys(flags, False)                # nothing can be computed from such a plan
    return EvalResult(all(flags.values()), flags)
