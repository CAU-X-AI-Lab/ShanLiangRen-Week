"""How much of a requested food an ingredient really supplies.

Two questions need two rules.  An exclusion asks whether a dish *may contain* a food, so its rules
(``taxonomy.TEXT_RULES`` and ``MAY_CONTAIN``) are broad.  An inclusion, a cap, the condition of a conditional
and the reported grams ask how much of the food is *served*.  For these, ``share`` returns

* 1 for the food itself, decided by the food groups and the key's own words,
* 1/3 for a ready dish without a listed recipe that names the food ("lasagna with meat"),
* 0 for broth, gravy, soup, dough, sweets, flavourings and products without the food.

``tests/served_foods.json`` lists the expected result for every key.
"""
from __future__ import annotations

import re

from .taxonomy import MIXED_SHARE, mixed_groups, plain

_MEAT, _FISH = {"red_meat", "poultry"}, {"seafood"}
_PRODUCE = {"vegetable", "dark_green", "red_orange"}
GROUP_OF = {
    **{k: {"red_meat"} for k in ("beef", "pork", "lamb", "red_meat")},
    **{k: {"poultry"} for k in ("chicken", "chicken_breast", "turkey")},
    "meat": _MEAT,
    **{k: _FISH for k in ("fish", "salmon", "shrimp", "shellfish", "seafood")},
    "egg": {"egg"}, "nuts": {"nuts_seeds"}, "peanut": {"nuts_seeds"},
    **{k: {"dairy"} for k in ("milk", "cheese", "yogurt", "dairy")},
    "beans": {"legumes"}, "tofu": {"legumes"}, "legumes": {"legumes"},
    **{k: {"fruit", "dried_fruit"} for k in ("apple", "orange", "banana", "pear", "fruit")},
    **{k: _PRODUCE for k in ("spinach", "broccoli", "mushroom", "tomato", "pumpkin", "cabbage", "bell_pepper",
                             "chili_pepper", "eggplant", "cucumber", "celery", "lettuce", "carrot",
                             "green_beans", "vegetable")},
    "potato": {"starchy"}, "corn": {"starchy"}, "sweet_potato": {"sweet_potato"},
    "whole_grain": {"whole_grain"}, "dark_green": {"dark_green"}, "oatmeal": {"whole_grain"},
}
WHOLE_GROUP = {"red_meat", "meat", "seafood", "egg", "nuts", "dairy", "legumes", "fruit", "vegetable", "whole_grain",
               "dark_green"}            # the group alone decides; other keys also need their own words
_NOT_SERVED = re.compile(r"soup|broth|gravy|bouillon|flavou?r|seasoning|\bmix\b(?!ed)|sauce, |dressing|\boil\b|juice|"
                         r"cookie|cracker|candies|cake|flour|starch|chips|cereal|bread|rolls|syrup|snacks|"
                         r"baby ?food|infant")
_READY = re.compile(r"^(fast foods?|restaurant|school lunch|pizza|lasagna|ravioli|tortellini|macaroni|rice bowl|"
                    r"potsticker|corn dogs?|salisbury steak|ham salad|poultry salad|sandwich spread|burrito|"
                    r"egg rolls?|turnover|dumpling|chili|beef stew|spaghetti with|turkey, stuffing)")


def share(key: str, text: str, groups, named: bool) -> float:
    """Share of the ingredient ``text`` that counts as the food ``key``; ``named`` says that the key's own
    words occur in it."""
    low = plain(text, key in ("nuts", "peanut"))
    if (key == "milk" and re.match(r"(cheese|cottage cheese|cream cheese|yogurt|frozen yogurt)", low)) or \
            (key == "cheese" and "chees" not in low) or (key == "pear" and "cocktail" in low) or \
            (key == "noodle" and "squash" in low) or (key == "rice" and re.search(r"noodles|pudding", low)):
        return 0.0
    need = GROUP_OF.get(key)
    if need is None:                                         # rice, noodles, soy milk, kinds of dish
        if not named:
            return 0.0
        if key in ("porridge", "dumpling"):
            return 1.0
        if _READY.search(low):
            return MIXED_SHARE
        if key == "noodle" and re.search(r"^pasta, gluten-free|^soup, ramen", low):
            return 1.0
        return 0.0 if _NOT_SERVED.search(low) and key != "soy_milk" else 1.0
    if key not in WHOLE_GROUP and not named:
        return 0.0
    if need & set(groups):
        return 1.0
    if need & (_MEAT | _FISH):
        return MIXED_SHARE if need & mixed_groups(text, groups) else 0.0
    if key in ("cheese", "dairy", "beans", "legumes", "potato", "cabbage") and _READY.search(low) and \
            (named or (key == "dairy" and "cheese" in low)):
        return MIXED_SHARE
    return 0.0
