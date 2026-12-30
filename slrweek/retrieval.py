"""Per-(day, meal) dish ranking by nutrient fit, with reserved carriers for coverage anchors.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .corpus import NUTRIENTS, SLOTS, Corpus

SLOT_SHARE = {"breakfast": 0.25, "lunch": 0.35, "dinner": 0.30, "snack": 0.10}
SLOT_NDISH = {"breakfast": 2, "lunch": 3, "dinner": 3, "snack": 1}
ROLE_PRIOR = {  # share of the pool reserved for each role (stratified retrieval)
    "breakfast": {"staple": .35, "dairy": .2, "fruit": .2, "main": .2, "snack": .05},
    "lunch": {"main": .45, "vegetable": .25, "staple": .15, "legume": .1, "fruit": .05},
    "dinner": {"main": .45, "vegetable": .25, "staple": .15, "legume": .1, "fruit": .05},
    "snack": {"fruit": .4, "snack": .3, "dairy": .3},
}
_FIT_DIMS = ["energy", "protein", "fat", "carb", "fiber", "sodium"]


@dataclass
class DayContext:
    """Everything the ranking needs to know about one day."""
    day: int
    targets: dict                       # q -> (lo, hi)  (already decomposed)
    admissible: np.ndarray              # bool mask (exclusions)
    banned: set = field(default_factory=set)        # repeat-constraint bans for this day
    anchors: list = field(default_factory=list)     # [(species, group, slot)]
    covered: dict = field(default_factory=dict)     # group -> set(species) covered so far
    novelty_groups: tuple = ("any_food",)
    pref_bonus: np.ndarray | None = None            # optional per-dish preference score
    compatible: np.ndarray | None = None            # nutritionally compatible carriers
    anchor_masks: dict = field(default_factory=dict)  # group -> mask of carriers able to
                                                      # realise an anchor of that group


class FitRetriever:
    def __init__(self, corpus: Corpus):
        self.c = corpus
        self.N = corpus.nutr[:, [NUTRIENTS.index(q) for q in _FIT_DIMS]]
        self._roles = np.array(corpus.roles)

    def fit_scores(self, ctx: DayContext, slot: str) -> np.ndarray:
        tgt = np.array([np.mean(ctx.targets.get(q, (np.nan, np.nan))) for q in _FIT_DIMS])
        e_mid = tgt[0] if np.isfinite(tgt[0]) else 2000.0
        per_dish = SLOT_SHARE[slot] * e_mid / SLOT_NDISH[slot]
        # macro composition similarity (energy shares of P/F/C)
        P, F, C = self.N[:, 1] * 4, self.N[:, 2] * 9, self.N[:, 3] * 4
        tot = P + F + C + 1e-6
        comp = np.stack([P / tot, F / tot, C / tot], 1)
        tp, tf, tc = (tgt[1] * 4, tgt[2] * 9, tgt[3] * 4) if np.all(np.isfinite(tgt[1:4])) \
            else (0.2, 0.3, 0.5)
        tv = np.array([tp, tf, tc]) / (tp + tf + tc)
        cos = comp @ tv / (np.linalg.norm(comp, axis=1) * np.linalg.norm(tv) + 1e-9)
        size = -np.abs(np.log((self.N[:, 0] + 1) / per_dish))
        # sodium per kcal relative to the day's limit
        density = self.N[:, 5] / np.maximum(self.N[:, 0], 1.0) * e_mid
        limit = ctx.targets.get("sodium", (0, 2000.0))[1]
        sodium_pen = -np.clip(density / limit - 1, 0, 3) * 0.8
        fiber = np.clip(self.N[:, 4] / 5, 0, 1) * 0.2
        s = cos + 0.5 * size + sodium_pen + fiber
        if ctx.pref_bonus is not None:
            s = s + ctx.pref_bonus
        return s

    def _mask(self, ctx: DayContext, slot: str) -> np.ndarray:
        m = ctx.admissible & self.c.slot_mask[:, SLOTS.index(slot)]
        if ctx.banned:
            m = m.copy()
            m[list(ctx.banned)] = False
        return m

    def _stratified_topk(self, score: np.ndarray, mask: np.ndarray, slot: str, k: int) -> list[int]:
        out, seen = [], {}
        for role, share in ROLE_PRIOR[slot].items():
            cand = np.where(mask & (self._roles == role))[0]
            kk = max(1, int(round(k * share)))
            out += self._diverse(cand[np.argsort(-score[cand])], kk, seen)
        if len(out) < k:                                   # back-fill
            rest = np.where(mask)[0]
            out += self._diverse(rest[np.argsort(-score[rest])], k - len(out), seen)
        return out

    def _diverse(self, ranked, k: int, seen: dict, per_family: int = 2) -> list[int]:
        """The first k ranked dishes with at most ``per_family`` near-duplicates in the pool."""
        out = []
        for i in ranked:
            f = self.c.families[i] or self.c.names[i]
            if len(out) >= k:
                break
            if seen.get(f, 0) < per_family:
                seen[f] = seen.get(f, 0) + 1
                out.append(int(i))
        return out

    def score(self, ctx: DayContext, slot: str) -> np.ndarray:
        return self.fit_scores(ctx, slot)


class GuardRetriever(FitRetriever):
    """Coverage-preserving retrieval with an anchor guard."""

    def __init__(self, corpus: Corpus, m_guard: int = 4, novelty_lam: float = 0.15):
        super().__init__(corpus)
        self.m, self.nl = m_guard, novelty_lam

    def score(self, ctx: DayContext, slot: str) -> np.ndarray:
        s = self.fit_scores(ctx, slot)
        if self.nl > 0:                      # light novelty for *dense* universes (any_food)
            bonus = np.zeros(len(self.c))
            for g in ctx.novelty_groups:
                cov = ctx.covered.get(g, set())
                for sp, carriers in self.c.inverted(g).items():
                    if sp not in cov:
                        bonus[carriers] += 1.0
            s = s + self.nl * np.minimum(bonus, 4)
        return s
