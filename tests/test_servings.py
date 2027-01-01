"""What counts as serving a food.  ``served_foods.json`` is the reference list: for every food of the vocabulary, the
ingredient descriptions that supply it (1) or name it in a ready dish without a recipe (1/3)."""
import json
from pathlib import Path

import numpy as np
import pytest

from weekplate import Profile, WeekPlanner
from weekplate.corpus import GROUPS
from weekplate.servings import share

P = WeekPlanner()
C, F = P.corpus, P.facts
WHO = Profile(sex="F", age=34, height_cm=163, weight_kg=62)
FOODS = list(F.r["ingredients"]) + list(F.r["food_groups"])


def served(key):
    out = {}
    for units, hits in zip(F.units, F.unit_hits(key, broad=False)):
        for (t, g, gs), x in zip(units, hits):
            s = share(key, t, gs, bool(x))
            if s and g > 0:
                out[t] = round(s, 2)
    return out


def test_reference_list_of_served_foods():
    want = json.loads((Path(__file__).with_name("served_foods.json")).read_text())
    assert set(want) == set(FOODS)
    for key in FOODS:
        assert served(key) == want[key], key


@pytest.mark.parametrize("key, not_served", [
    ("red_meat", ("rolls", "milk, goat", "cheese, goat", "chicken, broiler", "turkey, whole", "gravy", "soup")),
    ("chicken", ("soup", "gravy", "chicken, meatless", "fat, chicken", "rice-a-roni")),
    ("beef", ("soup", "gravy", "pasta mix")),
    ("egg", ("noodles", "bread", "egg rolls", "eggplant")),
    ("mushroom", ("soup",)), ("orange", ("sweet potatoes",)), ("tomato", ("soup",)),
    ("noodle", ("squash",)), ("milk", ("candies", "crackers", "bread")), ("fish", ("sauce", "soup")),
])
def test_derived_products_do_not_serve_the_food(key, not_served):
    assert not [t for t in served(key) if t.startswith(not_served)]


@pytest.mark.parametrize("key, group", [("chicken", "poultry"), ("turkey", "poultry"), ("beef", "red_meat"),
                                        ("pork", "red_meat"), ("red_meat", "red_meat"), ("fish", "seafood"),
                                        ("shrimp", "seafood"), ("egg", "egg"), ("spinach", "dark_green"),
                                        ("orange", "fruit"), ("tofu", "legumes")])
def test_carriers_hold_the_food_group(key, group):
    """Independent of the keyword rules: every dish that meets an inclusion supplies the guideline group."""
    g = C.group_g[:, GROUPS.index(group)] * 0.5
    low = [C.names[i] for i in np.flatnonzero(F.carries(key) & (g < 15))]
    assert not low


def test_exclusion_covers_every_dish_that_serves_the_food():
    for key in FOODS:
        assert not (F.contains(key) & ~F.violates_exclusion(key)).any(), key


def test_no_red_meat_keeps_chicken():
    out = F.violates_exclusion("red_meat")
    kept = [n for n, x in zip(C.names, out) if not x]
    for name in ("Chicken breast, baked, broiled, or roasted, skin not eaten, from raw", "Chicken curry"):
        assert name in kept
    assert "Soup, chicken noodle" in kept


@pytest.mark.parametrize("word", ["home fries", "tots, frozen, fried", "falafel", "sweet potato fries"])
def test_fried_dishes(word):
    hit = [i for i, n in enumerate(C.names) if word in n.lower()]
    assert all(F.attribute("fried")[i] for i in hit)


def test_adjacent_foods_and_unknown_foods():
    c = P.compile(WHO, "猪肉牛肉都不吃")["constraints"]
    assert [(x["type"], x["target"]["value"]) for x in c] == [("exclusion", "pork"), ("exclusion", "beef")]
    for text in ("多吃蔬菜", "早餐不要面食"):
        (q,) = P.compile(WHO, text)["constraints"]
        assert q["type"] == "unresolved" and q["params"]["note"] == "food not in the vocabulary"
