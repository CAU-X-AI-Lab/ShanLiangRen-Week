"""Dish predicates for the request vocabulary (keyword rules over FNDDS descriptions).

``violates_exclusion(key)``  the dish may contain the food (exclusions; broad rules);
``contains(key)``  the dish really holds the food, in any amount (caps, conditions);
``carries(key)``   it holds at least ``carry_min_g`` grams also in the smallest portion (inclusions).
Subjective attributes (portable, light, ...) are read from ``assets/dish_attributes.jsonl``.
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from .corpus import GROUPS, Corpus
from .servings import share
from .taxonomy import CUTS, MAY_CONTAIN, MAY_HAVE, TEXT_RULES, plain, species_key

RULES_PATH = Path(__file__).with_name("assets") / "dish_rules.json"
SUBJECTIVE = ("portable", "child_friendly", "generous", "quick_prep", "light", "soft_texture")
ATTR_TABLE = Path(__file__).with_name("assets") / "dish_attributes.jsonl"


def load_subjective(corpus: Corpus, path: str | Path = ATTR_TABLE, strict: bool = True,
                    low_as_zero: bool = False) -> dict:
    """{attribute: bool mask over the corpus} from the dish attribute table (labelled by a
    language model, not checked by a person).  Rows are matched by dish_idx and checked against dish_id and name; duplicate
    or out-of-range rows always raise.  ``strict`` (default, used by every run) also refuses a
    table with any unknown value (not 0/1), malformed confidence (not low/high) or missing row.
    Without ``strict`` an unknown label counts as not having the attribute (fallback rule).
    ``_low`` holds the low-confidence masks; ``low_as_zero`` turns every low-confidence 1 into 0
    (sensitivity analysis only).  ``_meta``: file sha256, row count, unknown / malformed counts,
    low-confidence carriers per attribute."""
    n = len(corpus)
    masks = {a: np.zeros(n, dtype=bool) for a in SUBJECTIVE}
    low = {a: np.zeros(n, dtype=bool) for a in SUBJECTIVE}
    seen = np.zeros(n, dtype=bool)
    unknown = {a: 0 for a in SUBJECTIVE}
    bad_conf = {a: 0 for a in SUBJECTIVE}
    raw = Path(path).read_bytes()
    for line in raw.decode().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        i = int(r["dish_idx"])
        if not 0 <= i < n or seen[i]:
            raise ValueError(f"attribute table row {i}: out of range or duplicate")
        if int(corpus.ids[i]) != int(r["dish_id"]) or corpus.names[i] != r["name"]:
            raise ValueError(f"attribute table row {i} does not match the corpus")
        seen[i] = True
        sub = r.get("subjective") or {}
        for a in SUBJECTIVE:
            item = sub.get(a) or {}
            v, conf = item.get("value"), item.get("confidence")
            if conf not in ("low", "high"):
                bad_conf[a] += 1
            low[a][i] = conf == "low"
            if v == 1:
                masks[a][i] = True
            elif v != 0:
                unknown[a] += 1
    for a in SUBJECTIVE:
        unknown[a] += int((~seen).sum())
    meta = dict(path=str(path), sha256=hashlib.sha256(raw).hexdigest()[:16],
                n_rows=int(seen.sum()), unknown=unknown, bad_confidence=bad_conf,
                low_conf_carriers={a: int((masks[a] & low[a]).sum()) for a in SUBJECTIVE},
                carriers={a: int(masks[a].sum()) for a in SUBJECTIVE},
                low_as_zero=low_as_zero)
    if strict and (meta["n_rows"] != n or any(unknown.values()) or any(bad_conf.values())):
        raise ValueError(f"attribute table refused (strict): rows {meta['n_rows']}/{n}, "
                         f"unknown {unknown}, malformed confidence {bad_conf}")
    if low_as_zero:
        for a in SUBJECTIVE:
            masks[a] = masks[a] & ~low[a]
    masks["_low"] = low
    masks["_meta"] = meta
    return masks


def load_rules(path: str | Path = RULES_PATH) -> dict:
    with open(path) as f:
        return json.load(f)


class DishFacts:
    """Per-corpus unit table and cached predicates."""

    def __init__(self, corpus: Corpus, rules: dict | None = None,
                 subjective: dict | None = None):
        self.c = corpus
        self.r = rules or load_rules()
        self.subj = subjective                       # None: subjective attributes unresolved
        self.carry_min = float(self.r["carry_min_g"])
        self.units: list[list[tuple[str, float, frozenset]]] = []
        for i in range(len(corpus)):
            grams: dict = {}
            for s, g in zip(corpus.ing_text[i].split(" | "), corpus.ing_g[i]):
                grams[s] = grams.get(s, 0.0) + g
            self.units.append([(s, g, frozenset(corpus.species_groups.get(species_key(s), ())))
                               for s, g in grams.items()])
        self._unit_hit: dict = {}
        self._attr: dict = {}

    # ------------------------------------------------------------------ vocabulary
    def kind_of(self, key: str) -> str:
        if key in self.r["ingredients"]:
            return "ingredient"
        if key in self.r["food_groups"]:
            return "food_group"
        if key in self.r["attributes_rule"]:
            return "attribute"
        if key in SUBJECTIVE:
            return "subjective"
        return "unknown"

    def resolvable(self, key: str) -> bool:
        k = self.kind_of(key)
        return k in ("ingredient", "food_group", "attribute") or \
            (k == "subjective" and self.subj is not None)

    def is_attr(self, key: str) -> bool:
        """Dish-level attribute (rule or table), not a unit-level ingredient/group key."""
        return self.kind_of(key) in ("attribute", "subjective")

    # ------------------------------------------------------------------ unit level
    def _unit_rule(self, key: str, broad: bool = True):
        """Return f(text, groups) -> bool for one unit.  ``broad``: also units that may contain the food."""
        if key in self.r["ingredients"]:
            spec = self.r["ingredients"][key]
            rx = re.compile(spec["regex"])
            nx = re.compile(spec["not"]) if spec.get("not") else None

            def f(t, gs, rx=rx, nx=nx):
                return bool(rx.search(t)) and not (nx and nx.search(t))
            return f
        spec = self.r["food_groups"][key]
        cg = set(spec.get("corpus_groups", ()))
        rx = re.compile(spec["regex"]) if spec.get("regex") else None
        nx = re.compile(spec["not"]) if spec.get("not") else None
        members = [self._unit_rule(m, broad) for m in spec.get("members", ())]
        text_rule = TEXT_RULES.get(key) if broad else None

        def g(t, gs, cg=cg, rx=rx, nx=nx, members=members):
            if text_rule is not None:
                low = plain(t, key == "nuts")
                if text_rule.search(CUTS.sub(" ", low) if key == "red_meat" else low):
                    return True
            if nx and nx.search(t):
                return any(m(t, gs) for m in members)
            return bool(cg & gs) or bool(rx and rx.search(t)) or any(m(t, gs) for m in members)
        return g

    def unit_hits(self, key: str, broad: bool = True) -> list[np.ndarray]:
        """Per dish: boolean array over its units."""
        if (key, broad) not in self._unit_hit:
            f = self._unit_rule(key, broad)
            self._unit_hit[key, broad] = [np.array([f(t, gs) for t, _, gs in us], dtype=bool)
                                   for us in self.units]
        return self._unit_hit[key, broad]

    # ------------------------------------------------------------------ attributes
    def attribute(self, key: str) -> np.ndarray:
        if self.kind_of(key) == "subjective":
            if self.subj is None:
                raise KeyError(f"subjective attribute {key} needs the dish attribute table")
            return self.subj[key]
        if key not in self._attr:
            spec = self.r["attributes_rule"][key]
            if "corpus_group" in spec:
                self._attr[key] = self.c.group_g[:, GROUPS.index(spec["corpus_group"])] > 0
                return self._attr[key]
            rx = re.compile(spec["name_regex"]) if spec.get("name_regex") else None
            nx = re.compile(spec["name_not"]) if spec.get("name_not") else None
            ww = set(spec.get("wweia", ()))
            out = np.zeros(len(self.c), dtype=bool)
            for i, nm in enumerate(self.c.names):
                t = nm.lower()
                hit = (int(self.c.wweia[i]) in ww) or bool(rx and rx.search(t))
                if nx and nx.search(t):
                    hit = int(self.c.wweia[i]) in ww
                out[i] = hit
            self._attr[key] = out
        return self._attr[key]

    # ------------------------------------------------------------------ dish level
    @lru_cache(maxsize=None)
    def contains(self, key: str) -> np.ndarray:
        if self.is_attr(key):
            return self.attribute(key)
        if key in ("porridge", "dumpling"):
            return np.array([bool(h.any()) for h in self.unit_hits(key)], dtype=bool)
        return self.grams(key) > 0

    def _below(self, key: str) -> set:
        """``key`` and, for a food group, its members in the rule file."""
        members = self.r["food_groups"].get(key, {}).get("members", ())
        return {key}.union(*[self._below(m) for m in members])

    @lru_cache(maxsize=None)
    def grams(self, key: str) -> np.ndarray:
        """Grams of the food served in one serving of every dish (``servings.share``)."""
        return np.array([sum(g * share(key, t, gs, bool(x)) for (t, g, gs), x in zip(us, h))
                         for h, us in zip(self.unit_hits(key, broad=False), self.units)])

    @lru_cache(maxsize=None)
    def carries(self, key: str, portion: float = 0.5) -> np.ndarray:
        """Dishes that serve a food in earnest, also in the smallest ``portion``: at least ``carry_min_g`` grams.  A dish
        of unspecified type ("Fish, NFS") counts for a food only if its name mentions the food."""
        if self.is_attr(key):
            return self.attribute(key)
        if key in ("porridge", "dumpling"):                  # kinds of dish, found by name
            return self.contains(key)
        low = float(self.r["carry_min_small"].get(key, self.carry_min))
        out = self.grams(key) * portion >= low - 1e-9
        rule = self._unit_rule(key, broad=False)
        vague = re.compile(r"\bnfs\b|\bns as to (type|kind)\b|\bns as to type of\b", re.I)
        for i in np.flatnonzero(out):
            name = self.c.names[i].lower()
            out[i] = not vague.search(name) or rule(name, frozenset())
        ce = self.r.get("carries_exclude")          # desserts do not carry fruit or vegetables
        if ce and key in ce["keys"]:
            out &= ~np.isin(self.c.wweia.astype(int), [int(w) for w in ce["wweia"]])
        return out

    def violates_exclusion(self, key: str, exceptions: tuple = ()) -> np.ndarray:
        """Dishes excluded by an exclusion of `key` narrowed by `exceptions` (vocab keys).

        Dishes that may contain the food are excluded too, for example unspecified meat for beef."""
        if self.is_attr(key):
            v = self.attribute(key).copy()
            if key in MAY_HAVE:               # also dishes with such an ingredient, unless the name denies it
                deny = self.r["attributes_rule"][key].get("name_not")
                for i, us in enumerate(self.units):
                    if not v[i] and not (deny and re.search(deny, self.c.names[i].lower())):
                        v[i] = any(MAY_HAVE[key].search(t) for t, *_ in us)
            for e in exceptions:              # an attribute exception exempts dishes with it
                if self.is_attr(e) and self.resolvable(e):
                    v &= ~self.attribute(e)
            return v
        may = [MAY_CONTAIN[k] for k in self._below(key) if k in MAY_CONTAIN]
        hits = [h | np.array([any(f(t) for f in may) for t, *_ in us], dtype=bool)
                for h, us in zip(self.unit_hits(key), self.units)] if may else self.unit_hits(key)
        exc = [self.unit_hits(e, broad=False) for e in exceptions if self.kind_of(e) in ("ingredient",
                                                                            "food_group")]
        out = np.zeros(len(self.c), dtype=bool)
        for i, h in enumerate(hits):
            if not h.any():
                continue
            ex = np.zeros_like(h)
            for E in exc:
                ex |= E[i]
            out[i] = bool((h & ~ex).any())
        return out
