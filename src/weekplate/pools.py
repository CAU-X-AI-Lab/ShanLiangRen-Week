"""Preference-aware candidate pools.

For every (day, meal) a pool of at most k dishes is built from the weekly decomposition.  Dishes
removed by a hard request exclusion are masked, carriers of requested items are reserved, and soft
exclusions, caps and attributes enter the ranking score.
"""
from __future__ import annotations

import numpy as np

from .constraints import Instance
from .corpus import SLOTS, Corpus
from .decompose import DENSE_GROUPS, _compatible, decompose, freq_capable
from .evaluate import qty_vector, servable
from .retrieval import DayContext, GuardRetriever

from .rows import Compiled

M_REQ = 4
LAMBDA = {1: 0.6, 2: 0.4, 3: 0.2}


def _requirements(comp: Compiled, d: int, s: str) -> list:
    """(cid, carrier mask, is_hard) of anchored requirements active at (d, s)."""
    out = []
    for it in comp.items:
        if d not in it.days or s not in it.meals:
            continue
        if it.kind == "incl":
            out.append((it.cid, it.mask, it.strength == "hard", list(it.days)))
        elif it.kind == "attr_one" and it.strength == "hard":
            out.append((it.cid, it.mask, True, list(it.days)))
    return out


def _bonus(comp: Compiled, d: int, s: str, n: int) -> np.ndarray:
    b = np.zeros(n)
    for it in comp.items:
        if it.strength != "soft" or d not in it.days or s not in it.meals:
            continue
        lam = LAMBDA.get(it.priority, LAMBDA[2])
        if it.kind in ("excl", "cap"):
            b[it.mask] -= lam
        elif it.kind in ("attr_all", "attr_one"):
            b[it.mask] += lam
    return b


def pref_pools(inst: Instance, corpus: Corpus, comp: Compiled, k: int = 40,
               buffer: int = 1) -> tuple[dict, dict]:
    """Returns ({(d, slot): ids}, stats) with |ids| <= k for every (d, slot)."""
    adm = servable(corpus, inst)
    n = len(corpus)
    # dishes deleted by hard request rows in every (day, slot) leave the decomposition too
    # (scoped deletions only act below)
    allowed_any = np.zeros(n, dtype=bool)
    for d in range(inst.horizon):
        for s in SLOTS:
            allowed_any |= comp.allowed(d, s, n)
    dec = decompose(inst, corpus, adm & allowed_any, buffer=buffer)
    retr = GuardRetriever(corpus)
    compat = _compatible(corpus, inst)
    amask = freq_capable(corpus, inst)
    pools, stats = {}, dict(overflow=0, overflow_slots=0, reserved_req=0, reserved_cov=0,
                            req_without_carrier=[])
    for d in dec.days:
        for s in SLOTS:
            adm_ds = adm & comp.allowed(d, s, n)
            ctx = DayContext(d, dec.targets[d], adm_ds, set(), dec.anchors[d], {},
                             novelty_groups=DENSE_GROUPS, compatible=compat, anchor_masks=amask,
                             pref_bonus=_bonus(comp, d, s, n))
            mask = retr._mask(ctx, s)
            score = retr.score(ctx, s)
            reqs = _requirements(comp, d, s)
            # ---- request anchors
            req_res: list = []
            for cid, cmask, is_hard, days in reqs:
                car = np.where(mask & cmask)[0]
                if len(car) and compat is not None:
                    cc = car[compat[car]]
                    car = cc if len(cc) else car
                if not len(car):
                    stats["req_without_carrier"].append(dict(day=d, slot=s, cid=cid))
                    continue
                multi = np.array([sum(bool(m2[i]) for _, m2, _, _ in reqs) for i in car])
                order = car[np.lexsort((-score[car], -multi))]
                j = days.index(d) if d in days else 0
                head, rest = list(order[:2]), list(order[2:])
                if rest:
                    r = (2 * j) % len(rest)
                    rest = rest[r:] + rest[:r]
                for i in head + rest[:M_REQ - 2]:
                    req_res.append((int(i), is_hard))
            # ---- coverage anchor guard
            cov_res, cov_tags = [], {}
            for sp, g, sl in ctx.anchors:
                if sl != s:
                    continue
                car = corpus.inverted(g).get(sp, np.array([], dtype=int))
                car = car[mask[car]] if len(car) else car
                am = ctx.anchor_masks.get(g)
                if am is not None and len(car):
                    car = car[am[car]]
                if ctx.compatible is not None and len(car):
                    comp_ = car[ctx.compatible[car]]
                    car = comp_ if len(comp_) else car
                top = car[np.argsort(-score[car])[: retr.m]] if len(car) else []
                for i in top:
                    cov_tags.setdefault(int(i), 0)
                    cov_tags[int(i)] += 1
                cov_res += [int(i) for i in top]
            # ---- one good source per day and meal of every food with a weekly minimum
            for c in inst.weekly:
                if c.q.startswith("g:") and c.X > 0:
                    grams = qty_vector(corpus, c.q)
                    can = np.where(mask & compat, grams, 0.0)
                    least = 0.5 * c.X / inst.horizon
                    if inst.template == "CN-2022":               # no dish holds half of the grains of a day
                        least = min(least, 0.6 * float(can.max()))
                    car = np.where((can >= least) & (can > 0))[0]
                    if len(car):
                        cov_res.append(int(car[np.argsort(-score[car])[d % len(car)]]))
            # ---- one source of every food class that must appear in the week
            for c in inst.coverage:
                if c.K == 1:
                    car = np.unique(np.concatenate([*corpus.inverted(c.group).values(), np.array([], dtype=int)])).astype(int)
                    car = car[mask[car] & compat[car]]
                    if len(car):
                        cov_res.append(int(car[np.argsort(-score[car])[d % len(car)]]))
            # ---- reserved set and the pre-written cut
            reserved, src = [], {}
            for i, hard in req_res:
                if i not in src:
                    reserved.append(i)
                    src[i] = 0
            for i in cov_res:
                if i not in src:
                    reserved.append(i)
                    src[i] = 1
            if len(reserved) > k:
                nsat = {i: sum(bool(m2[i]) for _, m2, _, _ in reqs) + cov_tags.get(i, 0)
                        for i in reserved}
                pos = {i: p for p, i in enumerate(reserved)}
                reserved.sort(key=lambda i: (-nsat[i], src[i], pos[i]))
                stats["overflow"] += len(reserved) - k
                stats["overflow_slots"] += 1
                reserved = reserved[:k]
            stats["reserved_req"] += sum(1 for i in reserved if src[i] == 0)
            stats["reserved_cov"] += sum(1 for i in reserved if src[i] == 1)
            rest = retr._stratified_topk(score, mask, s, max(0, k - len(set(reserved))))
            ids = list(dict.fromkeys(reserved + [int(i) for i in rest]))[:k]
            pools[(d, s)] = ids
    return pools, stats
