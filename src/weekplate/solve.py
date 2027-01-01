"""Week model with request rows, solved in priority order.

Stages: the violation of priority 1, then 2, then 3 is minimised and fixed (each up to
``stage_time`` seconds).  A local search of up to ``refine_time`` seconds then lowers the distance of the
daily quantities and meal energies from the middle of their ranges plus a charge for total
sugars above a tenth of the energy and a small one per repeated dish.  It re-optimises two days at a time while the dishes of the other five stay fixed, so its
result has no optimality guarantee.  ``stages`` reports status and gap.

Every soft requirement has a tolerance (0, 0.25 or 0.5 of its largest possible violation for priority 1, 2,
3).  They play no part in the optimisation: the finished plan is "ok" if it meets them all and "best_effort" otherwise.  A stage that ends without a solution keeps the plan of the stage before it; the first one is replaced by a
search for any plan that meets the guideline and the hard requirements (see ``_any_plan``).
"""
from __future__ import annotations

import time

import numpy as np

from .check_request import check_request
from .constraints import Instance
from .corpus import NUTRIENTS, SLOTS, Corpus
from .rows import Compiled, Item
from .week_model import build_week, clean_region, midpoint_cost, precheck

TOLERANCE = (0.0, 0.25, 0.5)
REPEAT_COST = 0.05
FIRST_TRY = 30.0                       # seconds of the first search for any plan
BLOCKS = ((0, 1, 2), (3, 4), (5, 6))   # days whose dishes are chosen together if that search finds none
SUGAR_FREE, SUGAR_COST = 0.10, 5.0     # share of energy without a charge, charge per unit of the share above it
_STATUS = {0: "optimal", 1: "time_limit", 2: "infeasible", 3: "unbounded", 4: "error"}


def apply_deletions(region: dict, comp: Compiled, n: int) -> dict:
    out = {}
    for (d, s), ids in region.items():
        ok = comp.allowed(d, s, n)
        out[(d, s)] = [i for i in ids if ok[int(i)]]
    return out


class Model:
    """Week model with the guideline rows plus the request rows."""

    def __init__(self, inst: Instance, corpus: Corpus, region: dict):
        self.inst = inst
        region = clean_region(region, inst, corpus)
        self.pre = precheck(region, inst, corpus)
        if self.pre:
            return
        self.B, self.keys = build_week(inst, corpus, region)
        self.nK = len(self.keys)
        self.refine_cost = midpoint_cost(self.B, inst, corpus, self.keys)
        self.soft: list = []                                 # (item, violation column)
        self.by_meal, by_dish = {}, {}
        for j, (d, s, i) in enumerate(self.keys):
            self.by_meal.setdefault((d, s), []).append(j)
            by_dish.setdefault(i, []).append(j)
        for js in by_dish.values():                          # repeats of one dish beyond the first
            if len(js) > 1:
                r = self.B.var(0, np.inf)
                self.B.row([r] + js, [-1] + [1] * len(js), -np.inf, 1)
                self.refine_cost[r] = REPEAT_COST
        full = inst.energy / 4                               # grams of sugar that would supply all energy
        grams = corpus.nutr[:, NUTRIENTS.index("sugar")]
        for d in range(inst.horizon):                        # total sugars above a share of the energy
            js = [j for j, (day, _, _) in enumerate(self.keys) if day == d]
            r = self.B.var(0, np.inf)
            self.B.row([r] + [self.nK + j for j in js], [-1] + [float(grams[self.keys[j][2]]) / full for j in js],
                       -np.inf, SUGAR_FREE)
            self.refine_cost[r] = SUGAR_COST

    # --------------------------------------------------------------- request rows
    def _js(self, t, meals, mask):
        return [j for s in meals for j in self.by_meal.get((t, s), [])
                if mask[self.keys[j][2]]]

    def _ind_up(self, js):                     # z >= y_j for all j  (z in [0,1])
        if not js:
            return None
        z = self.B.var(0, 1)
        for j in js:
            self.B.row([z, j], [1, -1], 0, np.inf)
        return z

    def _ind_lo(self, js):                     # u <= sum_j y_j  (u in [0,1])
        if not js:
            return None
        u = self.B.var(0, 1)
        self.B.row([u] + js, [1] + [-1] * len(js), -np.inf, 0)
        return u

    def _count(self, it: Item, mask, upper: bool) -> list:
        """Columns whose sum bounds the scoped unit count (above if upper, below otherwise)."""
        cols = []
        days = [t for t in it.days if t < self.inst.horizon]
        if it.unit == "dishes":
            for t in days:
                cols += self._js(t, it.meals, mask)
            return cols
        groups = ([self._js(t, it.meals, mask) for t in days] if it.unit == "days" else
                  [self._js(t, (s,), mask) for t in days for s in it.meals])
        f = self._ind_up if upper else self._ind_lo
        return [c for c in (f(js) for js in groups) if c is not None]

    def add_request(self, comp: Compiled) -> dict:
        B, info = self.B, dict(hard_rows=0, soft_items=0, trivially_infeasible=[])
        for it in comp.items:
            hard = it.strength == "hard"
            s = None if hard else B.var(0, np.inf)
            if it.kind in ("cap", "excl"):
                cols = self._count(it, it.mask, upper=True)
                bound = it.bound if it.kind == "cap" else 0.0
                if hard:
                    if cols:
                        B.row(cols, [1] * len(cols), -np.inf, bound)
                elif cols:
                    B.row(cols + [s], [1] * len(cols) + [-1], -np.inf, bound)
            elif it.kind == "incl":
                cols = self._count(it, it.mask, upper=False)
                if hard:
                    B.row(cols, [1] * len(cols), it.bound, np.inf)
                    if len(cols) < it.bound:
                        info["trivially_infeasible"].append(it.cid)
                else:
                    B.row(cols + [s], [1] * len(cols) + [1], it.bound, np.inf)
            elif it.kind in ("attr_all", "attr_one"):
                ws = []
                for t in [t for t in it.days if t < self.inst.horizon]:
                    for m in it.meals:
                        if it.kind == "attr_all":
                            w = self._ind_up(self._js(t, (m,), ~it.mask))
                            if w is not None:
                                ws.append(w)
                        else:
                            good = self._js(t, (m,), it.mask)
                            if hard:
                                B.row(good, [1] * len(good), 1, np.inf)
                                continue
                            w = B.var(0, 1)
                            B.row([w] + good, [1] * (len(good) + 1), 1, np.inf)
                            ws.append(w)
                if ws:
                    if hard:
                        B.row(ws, [1] * len(ws), -np.inf, 0)
                    else:
                        B.row(ws + [s], [1] * len(ws) + [-1], -np.inf, 0)
            elif it.kind == "cond":
                vs = []
                for t in [t for t in it.days if t < self.inst.horizon]:
                    a = self._ind_up(self._js(t, it.meals, it.mask))
                    b = self._ind_up(self._js(t, it.meals2, it.mask2))
                    if a is None or b is None:
                        continue
                    if hard:
                        B.row([a, b], [1, 1], -np.inf, 1)
                    else:
                        v = B.var(0, 1)
                        B.row([a, b, v], [1, 1, -1], -np.inf, 1)
                        vs.append(v)
                if vs and not hard:
                    B.row(vs + [s], [1] * len(vs) + [-1], -np.inf, 0)
            else:
                raise ValueError(it.kind)
            if hard:
                info["hard_rows"] += 1
            else:
                self.soft.append((it, s))
                info["soft_items"] += 1
        return info

    def L_cost(self, p: int) -> dict:
        return {s: 1.0 / it.sbar for it, s in self.soft if it.priority == p}

    # --------------------------------------------------------------- solving
    def solve(self, cost: dict, T: float, gap: float | None = None):
        c = np.zeros(len(self.B.lb))
        for k, v in cost.items():
            c[k] = v
        self.B.c = list(c)
        t = time.time()
        res = self.B.solve(T, gap)
        st = _STATUS.get(int(res.status), "error")
        g = getattr(res, "mip_gap", None)
        rec = dict(status=st, seconds=round(time.time() - t, 2), found=res.x is not None,
                   gap=None if g is None or res.x is None or not np.isfinite(g) else round(float(g), 4))
        return res.x, (None if res.x is None else float(c @ res.x)), rec

    def _day_of_columns(self) -> dict:
        """Day of every column that belongs to one day."""
        day = {j + k: d for j, (d, _, _) in enumerate(self.keys) for k in (0, self.nK)}
        rows: dict = {}
        for r, c in zip(self.B.R, self.B.C):
            rows.setdefault(r, []).append(c)
        for cols in rows.values():
            days = {day[c] for c in cols if c < 2 * self.nK}
            if len(days) == 1:
                for c in cols:
                    day.setdefault(c, next(iter(days)))
        return day

    def solve_in_blocks(self, cost: dict, T: float):
        """Relax and fix.  All rules of the week hold in every step, but only the days up to the current block have whole
        dishes, and the dishes of earlier blocks are fixed.  If a step has no solution, the block before is chosen again.
        The last step has whole dishes on all days, so its solution is a plan.  If the first block has none, no plan exists."""
        end, B, day = time.time() + T, self.B, self._day_of_columns()
        integ, lb, ub = list(B.integ), list(B.lb), list(B.ub)
        x, step, fixed, status, begun = None, 0, 0, "time_limit", time.time()
        while end - time.time() > 0.1:
            whole = {d for b in BLOCKS[:step + 1] for d in b}
            keep = {d for b in BLOCKS[:fixed] for d in b}
            for c, i in enumerate(integ):
                B.integ[c] = i if day.get(c, -1) == -1 or day[c] in whole else 0
            for j, (d, _, _) in enumerate(self.keys):
                B.lb[j], B.ub[j] = (round(x[j]),) * 2 if d in keep else (lb[j], ub[j])
            new, _, rec = self.solve(cost, end - time.time())
            status = rec["status"]
            if new is not None:
                x, step = new, step + 1
                fixed = step
                if step == len(BLOCKS):
                    break
            elif status != "infeasible" or fixed == 0:
                break
            else:
                fixed -= 1
        found = step == len(BLOCKS)
        B.integ[:], B.lb[:], B.ub[:] = integ, lb, ub
        return (x if found else None), None, dict(status="feasible" if found else status, seconds=round(time.time() - begun, 2),
                                                  found=found, gap=None)

    def refine(self, x, seconds: float):
        """Local search on the refinement cost, starting from the plan vector ``x``."""
        end, H, lb, ub = time.time() + seconds, self.inst.horizon, list(self.B.lb), list(self.B.ub)
        pairs = [(d, (d + k) % H) for k in (1, 2, 3) for d in range(H)]
        first = value = None
        steps = failed = 0
        while failed < len(pairs) and end - time.time() > 0.1:
            free = () if first is None else pairs[(steps - 1) % len(pairs)]
            for j, (d, _, _) in enumerate(self.keys):      # fix the dishes of the other days
                fixed = d not in free
                self.B.lb[j] = round(x[j]) if fixed else lb[j]
                self.B.ub[j] = round(x[j]) if fixed else ub[j]
            left = end - time.time()
            new, val, _ = self.solve(self.refine_cost, left if first is None else min(left, 3.0), 0.02)
            steps += 1
            if new is not None and (value is None or val < value - 1e-6):
                x, value, failed = new, val, 0
                first = val if first is None else first
            elif first is None:
                break
            else:
                failed += 1
        self.B.lb, self.B.ub = lb, ub
        done = first is not None and failed >= len(pairs)
        return x, dict(stage="refinement", status="local_optimum" if done else "time_limit", found=True,
                       seconds=round(seconds - (end - time.time()), 2), steps=steps,
                       first=first, value=value)

    def plan(self, x) -> list:
        S = self.inst.structure
        plan = [{s: [] for s in SLOTS} for _ in range(self.inst.horizon)]
        for j, (d, s, i) in enumerate(self.keys):
            if x[j] > 0.5:
                plan[d][s].append((i, float(np.clip(x[self.nK + j], S.portion_lo, S.portion_hi))))
        return plan


def _any_plan(m: Model, deadline: float, log: list):
    """Any plan within the rules.  The time of this search varies a lot between similar models, so after ``FIRST_TRY``
    seconds the days are planned in blocks, and the whole search only continues if that fails."""
    for search, seconds in ((m.solve, FIRST_TRY), (m.solve_in_blocks, np.inf), (m.solve, np.inf)):
        left = deadline - time.time()
        if left <= 1.0:
            log.append(dict(stage="feasibility", status="no_time_left", found=False))
            return None
        x, _, rec = search({}, min(seconds, left))
        log.append(dict(stage="feasibility", **rec))
        if x is not None or rec["status"] == "infeasible":
            return x
    return None


def _run(m: Model, stage_time: float, refine_time: float, deadline: float, log: list):
    """Run the stages on the current model; returns the last plan vector or None."""
    best = None
    todo = [(f"requirements of priority {p}", m.L_cost(p)) for p in (1, 2, 3) if m.L_cost(p)]
    if not todo:
        best = _any_plan(m, deadline, log)
    for name, cost in todo:
        left = deadline - time.time()
        if left <= 1.0:
            log.append(dict(stage=name, status="no_time_left", found=False))
            break
        x, val, rec = m.solve(cost, min(stage_time, left))
        log.append(dict(stage=name, **rec))
        if x is None:                                  # keep the plan of the stage before, or look for any plan
            if best is None and rec["status"] == "time_limit":
                best = _any_plan(m, deadline, log)
            break
        best = x
        m.B.row(list(cost), list(cost.values()), -np.inf, val + 1e-6)
    left = min(refine_time, deadline - time.time())
    if best is not None and left > 1.0:
        best, rec = m.refine(best, left)
        log.append(rec)
    return best


def within_tolerance(plan: list, comp: Compiled) -> bool:
    """True if every requirement misses at most its tolerated share of the largest possible violation."""
    return all(x["violation"] <= TOLERANCE[x["priority"] - 1] * x["largest"] + 1e-9
               for x in check_request(plan, comp)["items"] if x["strength"] == "soft")


def solve_request(inst: Instance, corpus: Corpus, region: dict, comp: Compiled, time_limit: float = 300.0,
                  stage_time: float = 100.0, refine_time: float = 10.0) -> dict:
    """Returns dict(status, plan, stages); status is ok, best_effort, no_plan_in_pools or timeout."""
    deadline, log = time.time() + time_limit, []
    m = Model(inst, corpus, apply_deletions(region, comp, len(corpus)))
    if m.pre:
        return dict(status="no_plan_in_pools", plan=None, stages=log, structure=m.pre[:5])
    m.add_request(comp)
    x = _run(m, stage_time, refine_time, deadline, log)
    if x is None:
        late = any(r["status"] in ("time_limit", "no_time_left") for r in log)
        return dict(status="timeout" if late else "no_plan_in_pools", plan=None, stages=log)
    plan = m.plan(x)
    return dict(status="ok" if within_tolerance(plan, comp) else "best_effort", plan=plan, stages=log)
