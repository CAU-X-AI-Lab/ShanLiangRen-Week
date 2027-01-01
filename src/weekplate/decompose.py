"""Weekly-to-daily decomposition: coverage and frequency quotas become (food, day, meal) anchors,
weekly budgets become daily intervals through a small linear program.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linprog

from .constraints import Instance
from .corpus import GROUPS, SLOTS, Corpus
from .evaluate import covered, day_value, meal_count, qty_vector

ANCHOR_CAP = {"breakfast": 1, "lunch": 2, "dinner": 2, "snack": 1}
DENSE_GROUPS = ("any_food",)          # handled by novelty reward, not by anchors


@dataclass
class Decomposition:
    days: list                         # remaining day indices
    targets: dict                      # d -> {q: (lo, hi)}
    anchors: dict                      # d -> [(species, group, slot)]
    quota_ok: bool
    interval_ok: bool
    slack: dict = field(default_factory=dict)       # q -> sigma (0 if feasible)
    f_value: float = 0.0
    f_max: float = 0.0


def _compatible(corpus: Corpus, inst: Instance) -> np.ndarray:
    """Nutritionally compatible dishes: one serving uses at most half of the daily energy and
    sodium caps (feasibility-aware availability; avoids anchoring on hard-to-fit carriers)."""
    from .corpus import NUTRIENTS
    ok = np.ones(len(corpus), dtype=bool)
    for c in inst.daily:
        if c.q in ("energy", "sodium") and np.isfinite(c.U):
            ok &= corpus.nutr[:, NUTRIENTS.index(c.q)] <= 0.5 * c.U
    return ok


def _availability(corpus: Corpus, adm: np.ndarray, group: str,
                  extra: np.ndarray | None = None) -> dict:
    """(species, slot) -> number of admissible carrier dishes (optionally AND-ed with a mask)."""
    out = {}
    for sp, car in corpus.inverted(group).items():
        car = car[adm[car]]
        if extra is not None and len(car):
            car = car[extra[car]]
        for k, slot in enumerate(SLOTS):
            n = int(corpus.slot_mask[car, k].sum()) if len(car) else 0
            if n > 0:
                out[(sp, slot)] = n
    return out


def freq_capable(corpus: Corpus, inst: Instance) -> dict:
    """group -> mask of dishes that alone reach the frequency threshold of that group at the
    maximal portion (only for frequency groups with a positive lower bound)."""
    out = {}
    for f in inst.frequency:
        if f.a > 0:
            gi = GROUPS.index(f.group)
            out[f.group] = corpus.group_g[:, gi] * inst.structure.portion_hi >= f.min_g
    return out


def assign_anchors(inst: Instance, corpus: Corpus, adm: np.ndarray, days: list,
                   prefix: list, buffer: int = 1, eta: float = 0.05):
    """Greedy assignment of required foods to (day, meal) places with limited places per meal.
    Availability and day load only break ties."""
    resid, weights, groups, need_c = {}, {}, [], {}
    adm_c = adm & _compatible(corpus, inst)
    fcap = freq_capable(corpus, inst)
    for c in inst.coverage:
        if c.group in DENSE_GROUPS or c.per_day:
            continue
        cov_pre = covered(corpus, prefix, c.group) if prefix else set()
        need = max(0, c.K - len(cov_pre))
        # residual universe = admissible, compatible species not yet covered
        extra = fcap.get(c.group)
        avail_sp = {sp for (sp, _) in _availability(corpus, adm_c, c.group, extra)} - cov_pre
        resid[c.group] = min(len(avail_sp), need + (buffer if need > 0 else 0))
        need_c[c.group] = need
        weights[c.group] = c.w
        groups.append(c.group)
    freq_resid = {}
    for f in inst.frequency:
        have = meal_count(corpus, prefix, f.group, f.min_g) if prefix else 0
        if f.a - have > 0:
            freq_resid[f.group] = f.a - have
    covered_prefix = {g: (covered(corpus, prefix, g) if prefix else set()) for g in groups}
    avail = {g: _availability(corpus, adm_c, g, fcap.get(g)) for g in groups}
    reachable = all(resid[g] >= need_c[g] for g in groups)
    amax = max([v for g in groups for v in avail[g].values()] + [1])
    cap = {(d, s): ANCHOR_CAP[s] for d in days for s in SLOTS}
    A: list = []
    cov_A = {g: set() for g in groups}
    meals_A = {g: set() for g in freq_resid}
    f_max = sum(weights[g] * resid[g] for g in groups) + sum(freq_resid.values())

    favail = {t: _availability(corpus, adm_c, t, fcap.get(t)) for t in freq_resid
              if t in fcap}

    def gain(sp, g, d, slot):
        v = 0.0
        for g2 in groups:                                  # a species may serve several groups
            if g2 != g and sp not in corpus.inverted(g2):
                continue
            if sp in covered_prefix[g2] or sp in cov_A[g2]:
                continue
            if len(cov_A[g2]) < resid[g2]:
                v += weights[g2]
        for t in freq_resid:
            # only placements with a carrier that can reach the frequency threshold count
            if (g == t or sp in corpus.inverted(t)) and (d, slot) not in meals_A[t] \
                    and len(meals_A[t]) < freq_resid[t] and (sp, slot) in favail.get(t, {}):
                v += 1.0
        return v

    f_val = 0.0
    while True:
        best, best_v = None, 0.0
        for g in groups:
            for (sp, slot), a in avail[g].items():
                if sp in covered_prefix[g] or sp in cov_A[g]:
                    continue
                for d in days:
                    if cap[(d, slot)] <= 0:
                        continue
                    v = gain(sp, g, d, slot)
                    if v <= 0:
                        continue
                    # modular tie-breakers: abundant species, spread over days
                    load = sum(1 for x in A if x[2] == d)
                    v_tot = v + eta * math.log1p(a) / math.log1p(amax) - 1e-3 * load
                    if v_tot > best_v:
                        best, best_v = (sp, g, d, slot), v_tot
        if best is None:
            break
        sp, g, d, slot = best
        f_val += gain(sp, g, d, slot)
        A.append(best)
        cap[(d, slot)] -= 1
        for g2 in groups:
            if g2 == g or sp in corpus.inverted(g2):
                cov_A[g2].add(sp)
        for t in freq_resid:
            if (g == t or sp in corpus.inverted(t)) and (sp, slot) in favail.get(t, {}):
                meals_A[t].add((d, slot))
    cert = reachable and abs(f_val - f_max) < 1e-9
    return A, cert, f_val, f_max


def split_intervals(inst: Instance, corpus: Corpus, days: list, prefix: list, anchors: list,
                    lam: float = 0.2) -> tuple[dict, bool, dict]:
    """Interval LP per weekly additive quantity, conditioned on anchors."""
    targets = {d: {c.q: (c.L, c.U) for c in inst.daily} for d in days}
    n = len(days)
    ok, slack = True, {}
    for w in inst.weekly:
        vec = qty_vector(corpus, w.q)
        used = sum(day_value(corpus, day, w.q, vec) for day in prefix) if prefix else 0.0
        X, Y = w.X - used, w.Y - used
        drange = next(((c.L, c.U) for c in inst.daily if c.q == w.q), None)
        if drange is not None:
            lo = np.full(n, drange[0]); hi = np.full(n, drange[1])
        else:  # group grams: capacity from corpus statistics (2 servings at max portion)
            q99 = float(np.quantile(vec[vec > 0], 0.95)) if (vec > 0).any() else 0.0
            lo = np.zeros(n); hi = np.full(n, 2.0 * 2.0 * q99)
        g = w.q[2:] if w.q.startswith("g:") else None
        carrier = np.array([any(a[2] == d and (a[1] == g or (g and a[0] in corpus.inverted(g)))
                                for a in anchors) for d in days]) if g else np.ones(n, bool)
        cost = np.where(carrier, 0.0, 1.0)
        # Robust (max-min) interval split.  Variables: l[n], u[n], tau, sigma_lo, sigma_hi.
        #   max  tau + 1e-3 * sum_d (u_d - l_d)/hi_d - lam * sum_d c_d l_d / X'  - M * sigma
        #   s.t. u_d - l_d >= tau * hi_d  (every day keeps a proportional share of slack)
        #        carrier days carry the lower-bound mass: l_d >= tau_c * X' / #carriers (soft via cost)
        nv = 2 * n + 4                    # ... + rho (max relative lower-bound load)
        zero_w = (hi - lo) <= 1e-9                     # zero-width days are fixed at lo
        hi_s = np.maximum(hi - lo, 1e-6)
        Xs = max(abs(X), abs(Y) if np.isfinite(Y) else 0.0, 1.0)
        cobj = np.zeros(nv)
        cobj[:n] = lam * cost / Xs + 1e-3 / hi_s
        cobj[n:2 * n] = -1e-3 / hi_s
        cobj[2 * n] = -1.0
        cobj[2 * n + 1] = cobj[2 * n + 2] = 1e3 / Xs
        cobj[2 * n + 3] = 1.0
        A_ub, b_ub = [], []
        # keep negative residual budgets
        row = np.zeros(nv); row[:n] = -1; row[2 * n + 1] = -1; A_ub.append(row); b_ub.append(-X)
        row = np.zeros(nv); row[n:2 * n] = 1; row[2 * n + 2] = -1; A_ub.append(row); b_ub.append(Y)
        for k in range(n):                                  # u_k - l_k >= tau * width_k
            if zero_w[k]:
                continue
            row = np.zeros(nv); row[k] = 1; row[n + k] = -1; row[2 * n] = hi_s[k]
            A_ub.append(row); b_ub.append(0)
        for k in range(n):                                  # l_k <= rho * hi_k  (balanced load)
            if zero_w[k]:
                continue
            row = np.zeros(nv); row[k] = 1; row[2 * n + 3] = -hi_s[k]
            A_ub.append(row); b_ub.append(0)
        if carrier.any() and not carrier.all():             # carrier days take the mass
            for k in np.where(~carrier)[0]:
                cobj[k] += 1.0 / Xs
        bounds = [(lo[k], hi[k]) for k in range(n)] * 2 + [(0, 1), (0, None), (0, None), (0, None)]
        res = linprog(cobj, A_ub=np.array(A_ub), b_ub=np.array(b_ub), bounds=bounds,
                      method="highs")
        if res.status != 0:
            ok = False; slack[w.q] = float("inf")
            continue
        l, u = res.x[:n], res.x[n:2 * n]
        sig = float(res.x[2 * n + 1] + res.x[2 * n + 2])
        slack[w.q] = sig
        if sig > 1e-6:
            ok = False
        for k, d in enumerate(days):
            if w.q in targets[d]:
                L0, U0 = targets[d][w.q]
                targets[d][w.q] = (max(L0, l[k]), min(U0, u[k]))
            else:
                targets[d][w.q] = (l[k], u[k])
    return targets, ok, slack


def decompose(inst: Instance, corpus: Corpus, adm: np.ndarray, buffer: int = 1) -> Decomposition:
    days = list(range(inst.horizon))
    A, qcert, fval, fmax = assign_anchors(inst, corpus, adm, days, [], buffer=buffer)
    targets, icert, slack = split_intervals(inst, corpus, days, [], A)
    anchors = {d: [(sp, g, sl) for sp, g, dd, sl in A if dd == d] for d in days}
    return Decomposition(days, targets, anchors, qcert, icert, slack, fval, fmax)
