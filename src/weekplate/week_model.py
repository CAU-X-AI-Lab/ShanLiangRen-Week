"""Week model: mixed-integer programme over the candidate dishes of every (day, meal).

Every feasible point is a plan that ``evaluate`` accepts, up to floating point.  Shared semantics:
  * a dish covers a food iff one of its ingredients supplies at least COVER_MIN_G grams of it;
  * a meal counts for a frequency rule iff its dishes together supply min_g grams of the group;
  * a dish appears at most max_per_week times, never twice on one day or on days closer than min_gap_days; dishes of one
    family at most max_family times, and one meal never holds two dishes of one kind (``taxonomy.dish_head``).
"""
from __future__ import annotations

import numpy as np
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp

from .constraints import Instance
from .corpus import COVER_MIN_G, GROUPS, SLOTS, Corpus
from .evaluate import EPS, admissible, qty_vector


class Builder:
    """Sparse MILP builder (columns with bounds and integrality, rows with ranges)."""

    def __init__(self):
        self.lb, self.ub, self.integ, self.c = [], [], [], []
        self.R, self.C, self.V, self.rlo, self.rhi = [], [], [], [], []

    def var(self, lb=0.0, ub=np.inf, integer=False, cost=0.0) -> int:
        self.lb.append(lb); self.ub.append(ub); self.integ.append(1 if integer else 0)
        self.c.append(cost)
        return len(self.lb) - 1

    def row(self, cols, vals, lo=-np.inf, hi=np.inf):
        r = len(self.rlo)
        self.R.extend([r] * len(cols)); self.C.extend(cols); self.V.extend(vals)
        self.rlo.append(lo); self.rhi.append(hi)

    def solve(self, time_limit: float, mip_rel_gap: float | None = None):
        n, m = len(self.lb), len(self.rlo)
        opts = {"time_limit": float(time_limit), "disp": False}
        if mip_rel_gap is not None:
            opts["mip_rel_gap"] = float(mip_rel_gap)
        cons = []
        if m:
            A = sparse.csr_matrix((self.V, (self.R, self.C)), shape=(m, n))
            cons = [LinearConstraint(A, np.array(self.rlo), np.array(self.rhi))]
        return milp(np.array(self.c, dtype=float), constraints=cons,
                    integrality=np.array(self.integ), bounds=Bounds(np.array(self.lb),
                                                                     np.array(self.ub)),
                    options=opts)


def clean_region(region: dict, inst: Instance, corpus: Corpus) -> dict:
    """Keep admissible, slot-compatible, de-duplicated dish ids for every (day, slot)."""
    adm = admissible(corpus, inst.exclusions)
    out = {}
    for d in range(inst.horizon):
        for s in SLOTS:
            si = SLOTS.index(s)
            ids = sorted({int(i) for i in region.get((d, s), ())
                          if 0 <= int(i) < len(corpus) and adm[int(i)]
                          and corpus.slot_mask[int(i), si]})
            out[(d, s)] = ids
    return out


def precheck(region: dict, inst: Instance, corpus: Corpus) -> list:
    """Structural impossibilities visible without solving."""
    S, out = inst.structure, []
    for (d, s), ids in region.items():
        if len(ids) < S.min_dishes[s]:
            out.append(dict(family="structure", day=d, slot=s, what="too_few_candidates",
                            need=S.min_dishes[s], have=len(ids)))
        if s in S.need_main and S.min_dishes[s] >= 1 and \
                not any(corpus.roles[i] in ("main", "legume") for i in ids):
            out.append(dict(family="structure", day=d, slot=s, what="no_main_candidate"))
    return out


def build_week(inst: Instance, corpus: Corpus, region: dict, freq_eps: float = 0.1,
               cov_margin: float = 0.005):
    """Rows of the guideline layer.  Returns (builder, keys): column j < len(keys) says whether dish
    ``keys[j] = (day, meal, dish)`` is served and column len(keys) + j holds its portion."""
    H, S, R = inst.horizon, inst.structure, inst.repeat
    keys = [(d, s, i) for d in range(H) for s in SLOTS for i in region[(d, s)]]
    B = Builder()
    y = [B.var(0, 1, True) for _ in keys]
    p = [B.var(0, S.portion_hi) for _ in keys]
    by_meal: dict = {}
    for j, (d, s, i) in enumerate(keys):
        by_meal.setdefault((d, s), []).append(j)
        B.row([p[j], y[j]], [1, -S.portion_lo], 0, np.inf)          # p >= lo*y
        B.row([p[j], y[j]], [1, -S.portion_hi], -np.inf, 0)         # p <= hi*y
    # ---------------------------------------------------------------- structure (hard)
    for d in range(H):
        for s in SLOTS:
            js = by_meal.get((d, s), [])
            B.row([y[j] for j in js], [1] * len(js), S.min_dishes[s], S.max_dishes[s])
            if s in S.need_main:
                jm = [j for j in js if corpus.roles[keys[j][2]] in ("main", "legume")]
                if S.min_dishes[s] >= 1:
                    B.row([y[j] for j in jm], [1] * len(jm), 1, np.inf)
                else:                                   # non-empty meal needs a main
                    for j in js:
                        B.row([y[k] for k in jm] + [y[j]], [1] * len(jm) + [-1], 0, np.inf)
    # ---------------------------------------------------------------- repetition (hard)
    cap = R.max_per_week
    by_dish: dict = {}
    for j, (d, s, i) in enumerate(keys):
        by_dish.setdefault(i, {}).setdefault(d, []).append(j)
    for i, days in by_dish.items():
        allj = [j for js in days.values() for j in js]
        if len(allj) > cap:
            B.row([y[j] for j in allj], [1] * len(allj), -np.inf, cap)
        for js in days.values():                                    # once a day
            if len(js) > 1 and R.min_gap_days > 0:
                B.row([y[j] for j in js], [1] * len(js), -np.inf, 1)
        if len(days) > 1 and R.min_gap_days > 1:
            v = {}
            for d, js in days.items():
                v[d] = B.var(0, 1)
                for j in js:
                    B.row([v[d], y[j]], [1, -1], 0, np.inf)          # v_d >= y
            for d0 in range(H):
                win = [v[d] for d in range(d0, min(H, d0 + R.min_gap_days)) if d in v]
                if len(win) > 1:
                    B.row(win, [1] * len(win), -np.inf, 1)
    by_family: dict = {}
    for j, (d, s, i) in enumerate(keys):
        if corpus.families[i]:
            by_family.setdefault(corpus.families[i], {}).setdefault((d, s), []).append(j)
    for meals in by_family.values():
        allj = [j for js in meals.values() for j in js]
        if len(allj) > R.max_family:
            B.row([y[j] for j in allj], [1] * len(allj), -np.inf, R.max_family)
    by_head: dict = {}
    for j, (d, s, i) in enumerate(keys):
        by_head.setdefault((d, s, corpus.heads[i]), []).append(j)
    for js in by_head.values():
        if len(js) > 1:
            B.row([y[j] for j in js], [1] * len(js), -np.inf, 1)
    # ---------------------------------------------------------------- energy of each meal
    kcal = qty_vector(corpus, "energy")
    for (d, s), js in by_meal.items():
        lo, hi = S.meal_energy[s]
        B.row([p[j] for j in js], [float(kcal[keys[j][2]]) for j in js],
              lo * inst.energy, hi * inst.energy)
    # ---------------------------------------------------------------- daily ranges
    for d in range(H):
        js = [j for s in SLOTS for j in by_meal.get((d, s), [])]
        for c in inst.daily:
            vec = qty_vector(corpus, c.q)
            B.row([p[j] for j in js], [float(vec[keys[j][2]]) for j in js], c.L, c.U)
    # ---------------------------------------------------------------- weekly budgets
    for c in inst.weekly:
        vec = qty_vector(corpus, c.q)
        cols, grams = [p[j] for j in range(len(keys))], [float(vec[keys[j][2]]) for j in range(len(keys))]
        if c.or_meals:                                                           # the amount, or enough meals
            free, meals = B.var(0, 1, True), []
            B.row(cols + [free], grams + [c.X], c.X, np.inf)
            for js in by_meal.values():
                gg = [grams[j] for j in js]
                if S.portion_hi * sum(gg) >= c.meal_g + freq_eps:
                    meals.append(B.var(0, 1, True))
                    B.row([p[j] for j in js] + [meals[-1]], gg + [-c.meal_g - freq_eps], 0, np.inf)
            B.row(meals + [free], [1] * len(meals) + [-c.or_meals], 0, np.inf)
        B.row(cols, grams, 0.0 if c.or_meals else c.X, c.Y)
        if c.part_of:                                                            # at least a share of another amount
            vec = vec - c.part * qty_vector(corpus, c.part_of)
            B.row([p[j] for j in range(len(keys))],
                  [float(vec[keys[j][2]]) for j in range(len(keys))], -c.credit, np.inf)
    # ---------------------------------------------------------------- coverage
    served: dict = {}                                       # (dish, food, grams) -> column, shared by the rules
    for c in inst.coverage:
        thr = COVER_MIN_G.get(c.group, COVER_MIN_G["default"])
        need = thr * (1 + cov_margin)
        carriers: dict = {}
        for j, (d, s, i) in enumerate(keys):
            for sp, g in corpus.foods(i, c):
                if g * S.portion_hi >= need:
                    if g * S.portion_lo >= need:                                 # every portion holds enough
                        carriers.setdefault((sp, d if c.per_day else None), []).append(y[j])
                        continue
                    wcol = served.get((j, sp, need / g))
                    if wcol is None:
                        wcol = served[(j, sp, need / g)] = B.var(0, 1, True)
                        B.row([wcol, y[j]], [1, -1], -np.inf, 0)                 # w <= y
                        B.row([p[j], wcol], [1, -need / g], 0, np.inf)           # p >= need/g*w
                    carriers.setdefault((sp, d if c.per_day else None), []).append(wcol)
        zs = []
        for sp, ws in carriers.items():
            z = B.var(0, 1)
            B.row([z] + ws, [1] + [-1] * len(ws), -np.inf, 0)                    # z <= sum w
            zs.append(z)
        B.row(zs, [1] * len(zs), c.K * (H if c.per_day else 1), np.inf)
    # ---------------------------------------------------------------- frequency
    for f in inst.frequency:
        gi = GROUPS.index(f.group)
        tau = f.min_g
        us = []
        for (d, s), js in by_meal.items():
            gg = [float(corpus.group_g[keys[j][2], gi]) for j in js]
            mmax = S.portion_hi * sum(gg)
            if mmax < tau or not js:
                continue                              # this meal can never count
            u = B.var(0, 1, True)
            cols = [p[j] for j in js]
            # a counted meal must clear tau by a margin and an uncounted one must stay below it
            bot = tau + freq_eps
            if mmax < bot:
                B.row([u], [1], 0, 0)                                        # cannot count
            else:
                B.row(cols + [u], gg + [-bot], 0, np.inf)                    # G >= bot*u
            top = tau - freq_eps
            M = max(0.0, mmax - top)
            B.row(cols + [u], gg + [-M], -np.inf, top)                       # G <= top + M*u
            us.append(u)
        B.row(us, [1] * len(us), f.a, f.b)
    return B, keys


def midpoint_cost(B: Builder, inst: Instance, corpus: Corpus, keys: list) -> dict:
    """Add |amount - middle of the range| for daily quantities and meal energies.

    Every distance is measured in range widths.  Returns {column: cost}."""
    n, cost, E = len(keys), {}, inst.energy

    def distance(js, q, lo, hi, w):
        vec, mid, t = qty_vector(corpus, q), 0.5 * (lo + hi), B.var(0, np.inf)
        cost[t] = w / (max(EPS, hi - lo) * inst.horizon)
        cols, vals = [n + j for j in js], [float(vec[keys[j][2]]) for j in js]
        B.row(cols + [t], vals + [-1], -np.inf, mid)
        B.row(cols + [t], vals + [1], mid, np.inf)

    for d in range(inst.horizon):
        for c in inst.daily:
            if c.w > 0:
                distance([j for j, k in enumerate(keys) if k[0] == d], c.q, c.L, c.U, c.w)
        for s, (lo, hi) in inst.structure.meal_energy.items():
            distance([j for j, k in enumerate(keys) if k[:2] == (d, s)], "energy", lo * E, hi * E, 1.0)
    return cost
