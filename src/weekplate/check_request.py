"""Request checker: recompute every request constraint on a finished plan, without a solver.
"""
from __future__ import annotations

from .rows import Compiled, Item


def _served(plan, t, meals):
    for s in meals:
        for i, _ in plan[t].get(s, []):
            yield s, int(i)


def item_count(plan: list, it: Item) -> float:
    """Number of scoped units that hit (cap/excl), carry (incl) or violate (attr/cond)."""
    H = len(plan)
    days = [t for t in it.days if t < H]
    if it.kind in ("cap", "excl", "incl"):
        m = it.mask
        if it.unit == "days":
            return float(sum(any(m[i] for _, i in _served(plan, t, it.meals)) for t in days))
        if it.unit == "meals":
            return float(sum(any(m[i] for i, _ in plan[t].get(s, []))
                             for t in days for s in it.meals))
        return float(sum(m[i] for t in days for _, i in _served(plan, t, it.meals)))
    if it.kind == "attr_all":
        return float(sum(any(not it.mask[i] for i, _ in plan[t].get(s, []))
                         for t in days for s in it.meals))
    if it.kind == "attr_one":
        return float(sum(not any(it.mask[i] for i, _ in plan[t].get(s, []))
                         for t in days for s in it.meals))
    if it.kind == "cond":
        return float(sum(any(it.mask[i] for _, i in _served(plan, t, it.meals)) and
                         any(it.mask2[i] for _, i in _served(plan, t, it.meals2))
                         for t in days))
    raise ValueError(it.kind)


def item_violation(plan: list, it: Item) -> float:
    n = item_count(plan, it)
    if it.kind == "cap":
        return max(0.0, n - it.bound)
    if it.kind == "incl":
        return max(0.0, it.bound - n)
    return n


def check_request(plan: list, comp: Compiled) -> dict:
    """Outcome of every request constraint: (days, meals, dishes) deletions and countable items."""
    items = []
    for days, meals, mask, cid in comp.delete:
        n = sum(1 for t in range(len(plan)) if t in days for s in meals
                for i, _ in plan[t].get(s, []) if mask[int(i)])
        items.append(dict(cid=cid, strength="hard", violation=float(n), met=n == 0))
    for it in comp.items:
        v = item_violation(plan, it)
        items.append(dict(cid=it.cid, strength=it.strength, priority=it.priority, violation=v,
                          largest=None if it.strength == "hard" else it.sbar, met=v <= 1e-9))
        if it.grams is not None:
            items[-1]["grams_per_day"] = [round(sum(float(it.grams[i]) * p for s in it.meals for i, p in day.get(s, [])), 1)
                                          if t in it.days else None for t, day in enumerate(plan)]
    return dict(hard_ok=all(x["met"] for x in items if x["strength"] == "hard"), items=items)
