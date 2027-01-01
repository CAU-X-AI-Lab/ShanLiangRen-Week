"""Guideline templates: numbers derived from two national dietary guidelines.

CN-2022: Dietary Guidelines for Chinese Residents (2022).
US-DGA:  Dietary Guidelines for Americans 2020-2025, healthy US-style pattern.  This edition was
         followed by the 2025-2030 edition in January 2026; it is kept because it gives weekly
         amounts for vegetable subgroups and seafood.

``docs/templates.md`` lists the guideline value, the value used here and the reason for every
difference.  Food weights in the corpus are weights as eaten.
"""
from __future__ import annotations

import numpy as np

from .constraints import Coverage, DailyRange, Frequency, MealStructure, WeeklyRange

GOALS = ["maintain", "weight_loss", "muscle_gain", "cardiometabolic"]
ENERGY_LIMITS = (1400.0, 3200.0)
COOKED = 0.75               # cooked weight per raw weight of meat and fish
DRY_TO_COOKED = 2.5         # cooked weight per dry weight of beans
CUP_G = {"dark_green": 85.0, "red_orange": 125.0, "legumes": 170.0, "fruit": 150.0,
         "vegetable": 125.0}
OZ_G = 28.35
# Healthy US-style pattern, Table A3-2: vegetables subgroups in cups per week, seafood in ounces per
# week, total vegetables and fruit in cups per day, by energy level
DGA = {1600: dict(dark_green=1.5, red_orange=4.0, legumes=1.0, seafood_oz=8, veg=2.0, fruit=1.5),
       1800: dict(dark_green=1.5, red_orange=5.5, legumes=1.5, seafood_oz=8, veg=2.5, fruit=1.5),
       2000: dict(dark_green=1.5, red_orange=5.5, legumes=1.5, seafood_oz=8, veg=2.5, fruit=2.0),
       2200: dict(dark_green=2.0, red_orange=6.0, legumes=2.0, seafood_oz=9, veg=3.0, fruit=2.0),
       2400: dict(dark_green=2.0, red_orange=6.0, legumes=2.0, seafood_oz=10, veg=3.0, fruit=2.0),
       2600: dict(dark_green=2.5, red_orange=7.0, legumes=2.5, seafood_oz=10, veg=3.5, fruit=2.0),
       2800: dict(dark_green=2.5, red_orange=7.0, legumes=2.5, seafood_oz=10, veg=3.5, fruit=2.5),
       3000: dict(dark_green=2.5, red_orange=7.5, legumes=3.0, seafood_oz=10, veg=4.0, fruit=2.5)}


def energy_need(sex: str, age: int, w: float, h: float, pal: float, goal: str) -> float:
    """Mifflin-St Jeor resting energy times the activity level, adjusted for the goal (kcal)."""
    bmr = 10 * w + 6.25 * h - 5 * age + (5 if sex == "M" else -161)
    return bmr * pal * {"weight_loss": 0.85, "muscle_gain": 1.10}.get(goal, 1.0)


def energy_target(*args) -> float:
    return float(np.clip(energy_need(*args), *ENERGY_LIMITS))


def daily_ranges(E: float, goal: str, template: str, age: int = 30) -> list[DailyRange]:
    cn, old = template == "CN-2022", age >= 65
    p_lo, p_hi = (0.15, 0.30) if goal == "muscle_gain" else (0.15 if cn and old else 0.10, 0.20 if cn else 0.25)
    f_lo, f_hi = 0.20, (0.30 if cn or goal == "cardiometabolic" else 0.35)
    c_lo, c_hi = (0.50 if cn and goal != "muscle_gain" else 0.45), 0.65
    fibre = 25.0 if cn else 14 * E / 1000
    sodium = 2000.0 if cn or goal == "cardiometabolic" else 2300.0
    return [DailyRange("energy", 0.9 * E, 1.1 * E, 2.0),
            DailyRange("protein", E * p_lo / 4, E * p_hi / 4),
            DailyRange("fat", E * f_lo / 9, E * f_hi / 9),
            DailyRange("carb", E * c_lo / 4, E * c_hi / 4),
            DailyRange("fiber", fibre, 70),
            DailyRange("sodium", 500, sodium)]


def cn_daily_foods() -> list[DailyRange]:
    """Food groups that the guideline wants on every day.  Only the minimum is from the guideline: the upper limit of one
    day is ours, and that of the guideline holds for the week."""
    return [DailyRange("g:vegetable", 300, 1000, 0.0), DailyRange("g:fruit+dried_fruit", 200, 700, 0.0),
            DailyRange("g:dairy", 300, 1000, 0.0)]


def cn_template(E: float, age: int = 30) -> tuple[list, list, list]:
    up = max(1.0, E / 2400)               # the pagoda covers 1600 to 2400 kcal
    old = age >= 65
    meat = (280 * COOKED, 350 * COOKED * up) if old else (300 * COOKED, 500 * COOKED * up)
    # all grains with other beans, and whole grains with other beans, in estimated dry weight
    low = min(1.0, E / 1600)
    weekly = [WeeklyRange("g:grain_dry", 7 * 200 * low, 7 * (250 if old else 300) * up),
              WeeklyRange("g:whole_dry", 7 * 50 * low, 7 * 150 * up),
              WeeklyRange("g:seafood", *meat, or_meals=2),
              WeeklyRange("g:red_meat+poultry", *meat),
              WeeklyRange("g:egg", 280 if old else 300, 350 * up),
              WeeklyRange("g:dairy", 7 * 300, 7 * 500 * up),
              WeeklyRange("g:soy", 105 * DRY_TO_COOKED, 175 * DRY_TO_COOKED * up),
              WeeklyRange("g:nuts_seeds", 50, 70 * up),
              WeeklyRange("g:tuber", 7 * 50, 7 * (75 if old else 100) * up),
              WeeklyRange("g:vegetable", 7 * 300, 7 * (450 if old else 500) * up),
              WeeklyRange("g:dark_green+red_orange", 7 * 150, 7 * 500 * up, part_of="g:vegetable", part=0.5),
              WeeklyRange("g:fruit+dried_fruit", 7 * 200, 7 * (300 if old else 350) * up)]
    kinds = (("any_food", 12, 25), ("grain+tuber+other_beans", 3, 5), ("vegetable+fruit+dried_fruit", 4, 10),
             ("red_meat+poultry+egg+seafood", 3, 5), ("soy+nuts_seeds+dairy", 2, 5))
    coverage = [Coverage(g, week, 1.0) for g, _, week in kinds] + \
        [Coverage(g, day, 1.0, per_day=True) for g, day, _ in kinds] + \
        [Coverage(g, 1, 1.0) for g in ("other_beans", "red_meat", "poultry")]
    return weekly, coverage, []


def us_template(E: float, age: int = 30) -> tuple[list, list, list]:
    d = DGA[min(DGA, key=lambda c: abs(c - E))]
    weekly = [WeeklyRange("g:dark_green", d["dark_green"] * CUP_G["dark_green"], 3000),
              WeeklyRange("g:red_orange+sweet_potato", d["red_orange"] * CUP_G["red_orange"], 5000),
              WeeklyRange("g:legumes", d["legumes"] * CUP_G["legumes"], 3000),
              WeeklyRange("g:seafood", d["seafood_oz"] * OZ_G, 900),
              WeeklyRange("g:vegetable+starchy+sweet_potato", 7 * d["veg"] * CUP_G["vegetable"], 7 * 1000),
              WeeklyRange("g:fruit", 7 * d["fruit"] * CUP_G["fruit"], 7 * 700),
              WeeklyRange("satfat", 0, 7 * 0.10 * E / 9)]
    coverage = [Coverage("any_food", 25, 1.0), Coverage("dark_green", 3, 1.0),
                Coverage("red_orange+sweet_potato", 3, 1.0), Coverage("fruit", 4, 1.0),
                Coverage("seafood", 2, 1.0), Coverage("legumes", 2, 1.0),
                Coverage("whole_grain", 2, 1.0)]
    return weekly, coverage, [Frequency("seafood", 2, 7)]


# Rules that a dietary exclusion makes impossible, by food group
DROPPED = {"vegetarian": ("seafood", "red_meat", "poultry"), "pescatarian": ("red_meat", "poultry"),
           "no_seafood": ("seafood",), "lactose_free": ("dairy",), "nut_allergy": ("nuts_seeds",),
           "no_egg": ("egg",)}


def sweets_rule(goal: str) -> Frequency:
    """Meals per week with a sweet dish, for US-DGA.  Our choice: the guideline limits added sugar, which FNDDS does not list."""
    return Frequency("sweets", 0, 0 if goal in ("weight_loss", "cardiometabolic") else 2, 5.0)


def added_sugar_rule(goal: str) -> WeeklyRange:
    """The Chinese guideline: below 50 g a day and better below 25 g.  We use the lower number for two goals."""
    return WeeklyRange("g:added_sugar", 0, 7 * (25 if goal in ("weight_loss", "cardiometabolic") else 50))


def meal_structure(template: str) -> MealStructure:
    """The Chinese guideline gives 25 to 30, 30 to 40 and 30 to 35 % of the energy to the three meals, which leaves up to
    15 % for snacks.  The wider shares for the American template are ours."""
    if template == "CN-2022":
        return MealStructure(meal_energy={"breakfast": (0.25, 0.30), "lunch": (0.30, 0.40), "dinner": (0.30, 0.35),
                                          "snack": (0.0, 0.15)})
    return MealStructure()


def template_rules(template: str, E: float, exclusions: list, goal: str = "maintain", age: int = 30) -> tuple:
    """Daily ranges, weekly ranges, numbers of distinct foods and meals per week for one person."""
    cn = template == "CN-2022"
    daily = daily_ranges(E, goal, template, age) + (cn_daily_foods() if cn else [])
    weekly, coverage, frequency = (cn_template if cn else us_template)(E, age)
    gone = {g for x in exclusions for g in DROPPED.get(x, ())}

    def possible(q: str) -> bool:
        return not q.startswith("g:") or not set(q[2:].split("+")) <= gone
    daily = [x for x in daily if possible(x.q)]
    weekly = [x for x in weekly if possible(x.q)]
    # a number of kinds over several groups cannot be kept if one of them is gone
    coverage = [x for x in coverage if not set(x.group.split("+")) & gone]
    frequency = [x for x in frequency if x.group not in gone]
    if cn:
        weekly.append(added_sugar_rule(goal))
    else:
        frequency = frequency + [sweets_rule(goal)]
    return daily, weekly, coverage, frequency
