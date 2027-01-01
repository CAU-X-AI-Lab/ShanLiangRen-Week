"""Dish corpus built from USDA FNDDS 2021-2023 (public domain) + SR Legacy categories.

Each FNDDS food is treated as a *dish* d with
  * a default serving size g_d (grams, from FNDDS food_portion),
  * a nutrient vector per serving n_d in R^J,
  * an ingredient decomposition (species -> grams per serving) from FNDDS input_food,
  * group grams per serving; dairy in grams of milk equivalent, see for_template (seafood, red meat, dark-green vegetables, ...),
  * two estimates per gram of every ingredient, dry grain and added sugar (see taxonomy.dry_grain and taxonomy.added_sugar),
  * a role and admissible meal slots derived from its WWEIA category.
"""
from __future__ import annotations

import copy
import gzip
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .taxonomy import (DRY_BEANS, EXCLUSIONS, added_sugar, chinese_equivalent, dry_grain, dish_family, dish_head, food_groups, food_identity, fresh_equivalent, is_sweet,
                       MIXED_SHARE, NOT_SERVED, mixed_groups, refine_groups, species_key, staple_groups, text_hit,
                       unnamed_meat)

SLOTS = ["breakfast", "lunch", "dinner", "snack"]
NUTRIENTS = ["energy", "protein", "fat", "carb", "fiber", "sodium", "satfat", "sugar"]
NUTRIENT_NBR = {"energy": 208, "protein": 203, "fat": 204, "carb": 205, "fiber": 291,
                "sodium": 307, "satfat": 606, "sugar": 269}
GROUPS = ["dark_green", "red_orange", "legumes", "whole_grain", "seafood", "red_meat", "poultry",
          "egg", "nuts_seeds", "fruit", "vegetable", "starchy", "sweet_potato", "dairy", "any_food",
          "dried_fruit",                            # in grams of the fresh fruit it was made from
          "sweets",                                 # weight of the whole dish, see is_sweet
          # for CN-2022, grams only in its view: classes of staple_groups, estimated dry weight of all grains with
          # other beans and of whole grains with other beans, estimated added sugar
          "soy", "other_beans", "tuber", "grain", "grain_dry", "whole_dry", "added_sugar"]
# minimal grams of a species in one serving for it to "count" (avoid garnish-level coverage)
COVER_MIN_G = {"any_food": 10.0, "default": 20.0,
               # classes in which the Chinese guideline counts kinds of food
               "grain+tuber+other_beans": 10.0, "vegetable+fruit+dried_fruit": 10.0,
               "red_meat+poultry+egg+seafood": 10.0, "soy+nuts_seeds+dairy": 10.0}


def _role_slots(cat: int) -> tuple[str, tuple[str, ...]] | None:
    """WWEIA category -> (role, admissible slots); None = excluded from the corpus."""
    c = int(cat)
    if 1002 <= c <= 1208 or c in (1902,):                      # milks
        return "dairy", ("breakfast", "snack")
    if c in (1602, 1604, 1820, 1822, 1904):                   # cheese / yogurt
        return "dairy", ("breakfast", "snack", "lunch")
    if c == 1402:
        return None
    if c == 2502 or c in (2604, 2608, 3706):                  # eggs, bacon, sausage, breakfast sandwich
        return "main", ("breakfast", "lunch", "dinner")
    if 2002 <= c <= 2606 or 3002 <= c <= 3808:                 # meats, fish, mixed dishes, sandwiches, soups
        return "main", ("lunch", "dinner")
    if c in (2802, 2806):
        return "legume", ("lunch", "dinner")
    if c == 2804:
        return "snack", ("snack", "breakfast")
    if c in (4002, 4004, 4208):
        return "staple", ("lunch", "dinner")
    if c in (4202, 4204, 4206):
        return "staple", ("breakfast", "lunch", "dinner")
    if c in (4402, 4404, 4602, 4604, 4802, 4804):
        return "staple", ("breakfast",)
    if c in (5002, 5004, 5006, 5008, 5202, 5204, 5402, 5404, 5502, 5504, 5506, 5802, 5804):
        return "snack", ("snack",)
    if 6002 <= c <= 6024:
        return "fruit", ("breakfast", "lunch", "dinner", "snack")
    if 6402 <= c <= 6806 and c != 6489:
        return "vegetable", ("lunch", "dinner")
    return None                                                 # beverages, condiments, baby food, ...


@dataclass
class Corpus:
    ids: np.ndarray                 # FNDDS fdc_id
    names: list[str]
    wweia: np.ndarray
    roles: list[str]
    slot_mask: np.ndarray           # n x 4 bool
    portion_g: np.ndarray           # default serving grams
    nutr: np.ndarray                # n x J per serving
    group_g: np.ndarray             # n x G grams per serving, factors of US-DGA
    ingredients: list[dict]         # species -> grams per serving
    species_groups: dict            # species -> frozenset(groups)
    ing_text: list[str]             # lower-cased descriptions: ingredients, nested dishes, own name
    ing_g: list[list]               # grams per serving of every description in ing_text
    estimates: dict = field(default_factory=dict)          # description -> [dry grain, added sugar], grams per gram
    _inv: dict = field(default_factory=dict, repr=False)

    def __post_init__(self):
        missing = len(GROUPS) - self.group_g.shape[1]
        if missing > 0:                                     # columns that only for_template fills
            self.group_g = np.hstack([self.group_g, np.zeros((len(self.ids), missing))])

    def __len__(self) -> int:
        return len(self.ids)

    def groups_of(self, species: str) -> frozenset:
        """Groups of an ingredient, with the food classes of the Chinese guideline."""
        key = ("groups", species)
        if key not in self._inv:
            groups = frozenset(self.species_groups.get(species, ()))
            self._inv[key] = groups | staple_groups(species, groups)
        return self._inv[key]

    # ---- coverage helpers -------------------------------------------------------------
    def carried(self, i: int, group: str):
        """(food, grams per serving) for every ingredient of dish i that belongs to a group ("a+b": either)."""
        wanted = set(group.split("+"))
        for s, g in self.ingredients[i].items():
            if g > 0 and wanted & self.groups_of(s):
                food = food_identity(s)
                if food is not None:
                    yield food, g

    def foods(self, i: int, rule):
        """Foods of dish i that count for a coverage rule of the week model."""
        return self.carried(i, rule.group)

    def covered_species(self, i: int, group: str, portion: float = 1.0) -> set[str]:
        thr = COVER_MIN_G.get(group, COVER_MIN_G["default"])
        return {f for f, g in self.carried(i, group) if g * portion >= thr}

    # ---- food exchange amounts of the template ------------------------------------------
    def for_template(self, template: str) -> "Corpus":
        """The same dishes with the group weights that a template counts.  ``group_g`` holds those of US-DGA; CN-2022
        has other exchange amounts for soy foods and cheese, separates soy foods, other beans and tubers, and estimates dry
        grain and added sugar."""
        if template != "CN-2022":
            return self
        if "CN-2022" not in self._inv:
            grams = self.group_g.copy()
            change = {}                                   # description -> [(column, difference of the factors)]
            for i, (text, amounts) in enumerate(zip(self.ing_text, self.ing_g)):
                for desc, g in zip(text.split(" | "), amounts):
                    if g <= 0:
                        continue
                    if desc not in change:
                        groups = self.groups_of(species_key(desc))
                        change[desc] = [(GROUPS.index(x), chinese_equivalent(desc, x) - fresh_equivalent(desc, x))
                                        for x in ("dairy", "legumes") if x in groups]
                        change[desc] += [(GROUPS.index(x), 1.0 if x == "tuber" else chinese_equivalent(desc, "legumes"))
                                         for x in ("soy", "other_beans", "tuber") if x in groups]
                        grain, sugar = self.estimates.get(desc, (0.0, 0.0))
                        beans = chinese_equivalent(desc, "legumes") * DRY_BEANS if "other_beans" in groups else 0.0
                        change[desc] += [(GROUPS.index("grain_dry"), grain + beans), (GROUPS.index("added_sugar"), sugar),
                                         (GROUPS.index("whole_dry"), beans + (grain if "whole_grain" in groups else 0.0))]
                        if re.search(r"soy ?milk", desc):           # not a legume dish, but it holds soybeans
                            change[desc] = [(GROUPS.index("soy"), chinese_equivalent(desc, "legumes"))]
                    for column, difference in change[desc]:
                        grams[i, column] += g * difference
            self._inv["CN-2022"] = grams
        view = copy.copy(self)
        view.group_g = self._inv["CN-2022"]
        return view

    # ---- dietary exclusions and near-duplicates -----------------------------------------
    def excluded(self, tag: str) -> np.ndarray:
        """Dishes that contain, or may contain, a food ruled out by a dietary exclusion."""
        key = ("excluded", tag)
        if key not in self._inv:
            texts = [t.split(" | ") for t in self.ing_text]
            self._inv[key] = np.array([text_hit(tag, us) or
                                       (tag == "no_pork" and any(map(unnamed_meat, us)))
                                       for us in texts], dtype=bool)
        return self._inv[key]

    @property
    def families(self) -> list:
        """Family name of every dish whose repetition is limited; None for fruit and dairy."""
        if "families" not in self._inv:
            self._inv["families"] = [dish_family(n) if r not in ("fruit", "dairy") else None
                                     for n, r in zip(self.names, self.roles)]
        return self._inv["families"]

    @property
    def heads(self) -> list:
        if "heads" not in self._inv:
            self._inv["heads"] = [dish_head(n, r) for n, r in zip(self.names, self.roles)]
        return self._inv["heads"]

    def inverted(self, group: str) -> dict[str, np.ndarray]:
        """species -> dish indices that cover it (at default portion) for a group."""
        if group not in self._inv:
            inv: dict[str, list[int]] = {}
            for i in range(len(self)):
                for s in self.covered_species(i, group):
                    inv.setdefault(s, []).append(i)
            self._inv[group] = {s: np.array(v) for s, v in inv.items()}
        return self._inv[group]

    def universe(self, group: str) -> list[str]:
        return sorted(self.inverted(group))

    def subset(self, idx: np.ndarray) -> "Corpus":
        idx = np.asarray(idx)
        return Corpus(self.ids[idx], [self.names[i] for i in idx], self.wweia[idx],
                      [self.roles[i] for i in idx], self.slot_mask[idx], self.portion_g[idx],
                      self.nutr[idx], self.group_g[idx], [self.ingredients[i] for i in idx],
                      self.species_groups, [self.ing_text[i] for i in idx],
                      [self.ing_g[i] for i in idx], self.estimates)

    def save(self, path: str | Path) -> None:
        d = dict(ids=self.ids.tolist(), names=list(self.names), wweia=self.wweia.tolist(),
                 roles=list(self.roles), slot_mask=self.slot_mask.astype(int).tolist(),
                 portion_g=self.portion_g.tolist(), nutr=self.nutr.tolist(),
                 group_g=self.group_g.tolist(), ingredients=self.ingredients,
                 species_groups={k: sorted(v) for k, v in self.species_groups.items()},
                 ing_text=list(self.ing_text),
                 ing_g=[[round(g, 2) for g in gs] for gs in self.ing_g],
                 estimates=self.estimates)
        with gzip.open(path, "wt", encoding="utf-8") as f:
            json.dump(d, f)

    @staticmethod
    def load(path: str | Path) -> "Corpus":
        with gzip.open(path, "rt", encoding="utf-8") as f:
            d = json.load(f)
        return Corpus(np.array(d["ids"]), d["names"], np.array(d["wweia"]), d["roles"],
                      np.array(d["slot_mask"], dtype=bool), np.array(d["portion_g"]),
                      np.array(d["nutr"]), np.array(d["group_g"]), d["ingredients"],
                      {k: frozenset(v) for k, v in d["species_groups"].items()}, d["ing_text"],
                      d["ing_g"], d.get("estimates", {}))


def _default_portion(fp) -> dict[int, float]:
    fp = fp[(fp.gram_weight > 0) & (~fp.portion_description.str.contains("not specified", case=False,
                                                                           na=False))]
    fp = fp.sort_values(["fdc_id", "seq_num"])
    first = fp.groupby("fdc_id").gram_weight.first()
    return first.clip(30, 400).to_dict()


def _expander(inp, dish_of: dict):
    """Function dish id -> [(description, SR code or None, share of the dish's weight)].

    About a quarter of the FNDDS ingredients are themselves FNDDS dishes.  They are replaced by
    their own ingredients, at every depth; their names stay in the list with code None, share 0."""
    rows: dict = {}
    for x in inp.itertuples():
        code = int(x.sr_code) if x.sr_code == x.sr_code else -1
        rows.setdefault(x.fdc_id, []).append((str(x.sr_description), code, float(x.gram_weight)))

    def parts(fid, seen=()):
        total = sum(g for *_, g in rows.get(fid, ()))
        out = []
        for desc, code, g in rows.get(fid, ()) if total > 0 else ():
            child = dish_of.get(code)
            below = parts(child, seen + (fid,)) if child in rows and child not in seen + (fid,) else []
            if below:
                out.append((desc, None, 0.0))
                out += [(d, c, s * g / total) for d, c, s in below]
            else:
                out.append((desc, code, g / total))
        return out
    return parts


def build_corpus(fndds_dir: str | Path, sr_dir: str | Path) -> Corpus:
    import pandas as pd                     # only needed to rebuild the corpus
    fndds_dir, sr_dir = Path(fndds_dir), Path(sr_dir)
    food = pd.read_csv(fndds_dir / "food.csv")
    sfood = pd.read_csv(fndds_dir / "survey_fndds_food.csv")
    food = food.merge(sfood[["fdc_id", "wweia_category_number"]], on="fdc_id")
    fn = pd.read_csv(fndds_dir / "food_nutrient.csv", usecols=["fdc_id", "nutrient_id", "amount"])
    fp = pd.read_csv(fndds_dir / "food_portion.csv")
    inp = pd.read_csv(fndds_dir / "input_food.csv")

    # SR Legacy NDB number -> SR category description
    sr_food = pd.read_csv(sr_dir / "food.csv")
    sr_map = pd.read_csv(sr_dir / "sr_legacy_food.csv")
    sr_cat = pd.read_csv(sr_dir / "food_category.csv")
    sr = sr_map.merge(sr_food[["fdc_id", "food_category_id"]], on="fdc_id") \
               .merge(sr_cat.rename(columns={"id": "food_category_id", "description": "cat"}),
                      on="food_category_id")
    ndb2cat = dict(zip(sr.NDB_number.astype(int), sr.cat))
    # carbohydrate by difference (1005) and total sugars (2000) per 100 g
    sn = pd.read_csv(sr_dir / "food_nutrient.csv", usecols=["fdc_id", "nutrient_id", "amount"])
    sn = sn[sn.nutrient_id.isin([1005, 2000])].pivot_table(index="fdc_id", columns="nutrient_id", values="amount", aggfunc="first")
    ndb2carb = {int(n): tuple(sn.loc[f].fillna(0.0)) for n, f in zip(sr.NDB_number, sr.fdc_id) if f in sn.index}
    estimates = {}

    keep, roles, slots = [], [], []
    for r in food.itertuples():
        rs = _role_slots(r.wweia_category_number)
        if rs is None or NOT_SERVED.search(r.description):
            continue
        keep.append(r.fdc_id); roles.append(rs[0]); slots.append(rs[1])
    food = food.set_index("fdc_id").loc[keep].reset_index()

    portion = _default_portion(fp)
    piv = fn[fn.nutrient_id.isin(NUTRIENT_NBR.values())] \
        .pivot_table(index="fdc_id", columns="nutrient_id", values="amount", aggfunc="first")
    piv = piv.reindex(index=food.fdc_id, columns=[NUTRIENT_NBR[k] for k in NUTRIENTS]).fillna(0.0)

    inp["gram_weight"] = inp.gram_weight.fillna(0.0)
    parts = _expander(inp, dict(zip(sfood.food_code, sfood.fdc_id)))

    species_groups: dict[str, set] = {}
    ingredients, ing_text, ing_g = [], [], []
    grp = np.zeros((len(food), len(GROUPS)))
    pg = np.array([portion.get(f, 150.0) for f in food.fdc_id])
    pg[food.description.str.contains(r"^dried, fruit|, dried$", case=False).values & (pg > 40)] = 40.0
    for row_i, fid in enumerate(food.fdc_id):
        g_serv = pg[row_i]
        ing: dict[str, float] = {}
        texts, amounts = [], []
        for desc, code, share in parts(fid):
            grams = share * g_serv
            texts.append(desc.lower())
            amounts.append(grams)
            if code is None:                            # name of a nested dish, no grams of its own
                continue
            both = [round(f(desc, ndb2cat.get(code), *ndb2carb.get(code, (0.0, 0.0))), 4) for f in (dry_grain, added_sugar)]
            if any(both):
                estimates[desc.lower()] = both
            key = species_key(desc)
            gs = refine_groups(desc, food_groups(key, ndb2cat.get(code), desc))
            species_groups.setdefault(key, set()).update(gs)
            ing[key] = ing.get(key, 0.0) + grams
            for gname in mixed_groups(desc, gs):
                grp[row_i, GROUPS.index(gname)] += grams * MIXED_SHARE
            for gname in gs:
                grp[row_i, GROUPS.index(gname)] += grams * (
                    fresh_equivalent(desc, gname))
        if roles[row_i] == "fruit" and str(food.description.iloc[row_i]).lower().endswith(", dried"):
            fresh, dried = GROUPS.index("fruit"), GROUPS.index("dried_fruit")
            grp[row_i, dried] += 4.0 * grp[row_i, fresh]        # recipes that list the fresh fruit
            grp[row_i, fresh] = 0.0
        if is_sweet(food.description.iloc[row_i], int(food.wweia_category_number.iloc[row_i])):
            grp[row_i, GROUPS.index("sweets")] = g_serv
        ingredients.append(ing)
        ing_text.append(" | ".join(texts + [str(food.description.iloc[row_i]).lower()]))
        ing_g.append(amounts + [0.0])

    nutr = piv.values * pg[:, None] / 100.0
    # sanity: drop dishes with implausible energy per serving
    ok = (nutr[:, 0] > 5) & (nutr[:, 0] < 1400)
    slot_mask = np.array([[s in sl for s in SLOTS] for sl in slots])
    corpus = Corpus(
        ids=food.fdc_id.values[ok], names=list(food.description.values[ok]),
        wweia=food.wweia_category_number.values[ok], roles=[r for r, k in zip(roles, ok) if k],
        slot_mask=slot_mask[ok], portion_g=pg[ok], nutr=nutr[ok], group_g=grp[ok],
        ingredients=[x for x, k in zip(ingredients, ok) if k],
        species_groups={k: frozenset(v) for k, v in species_groups.items()},
        ing_text=[x for x, k in zip(ing_text, ok) if k],
        ing_g=[x for x, k in zip(ing_g, ok) if k], estimates=estimates)
    return corpus
