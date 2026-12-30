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

from .constraints import Coverage, DailyRange, Frequency, WeeklyRange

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


def daily_ranges(E: float, goal: str, template: str) -> list[DailyRange]:
    cn = template == "CN-2022"
    p_lo, p_hi = (0.15, 0.30) if goal == "muscle_gain" else (0.10, 0.25)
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


def cn_template(E: float) -> tuple[list, list, list]:
    up = max(1.0, E / 2400)               # the pagoda covers 1600 to 2400 kcal
    weekly = [WeeklyRange("g:seafood", 300 * COOKED, 500 * COOKED * up),
              WeeklyRange("g:red_meat+poultry", 300 * COOKED, 500 * COOKED * up),
              WeeklyRange("g:egg", 300, 350 * up),
              WeeklyRange("g:dairy", 7 * 300, 7 * 700),
              WeeklyRange("g:legumes", 7 * 15 * DRY_TO_COOKED, 1750),
              WeeklyRange("g:nuts_seeds", 50, 70 * up),
              WeeklyRange("g:vegetable", 7 * 300, 7 * 800),
              WeeklyRange("g:dark_green+red_orange", 7 * 150, 7 * 800),
              WeeklyRange("g:fruit+dried_fruit", 7 * 200, 7 * 350 * up)]
    coverage = [Coverage("any_food", 25, 1.0), Coverage("dark_green", 3, 1.0),
                Coverage("fruit", 4, 1.0), Coverage("seafood", 2, 1.0),
                Coverage("legumes", 2, 1.0), Coverage("whole_grain", 2, 1.0)]
    return weekly, coverage, [Frequency("seafood", 2, 7)]


def us_template(E: float) -> tuple[list, list, list]:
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
    """Meals per week with a sweet dish.  Our choice: the guidelines limit added sugar, which FNDDS does not list."""
    return Frequency("sweets", 0, 0 if goal in ("weight_loss", "cardiometabolic") else 2, 5.0)


def template_rules(template: str, E: float, exclusions: list, goal: str = "maintain") -> tuple[list, list, list]:
    weekly, coverage, frequency = (cn_template if template == "CN-2022" else us_template)(E)
    gone = {g for x in exclusions for g in DROPPED.get(x, ())}

    def possible(q: str) -> bool:
        return not q.startswith("g:") or not set(q[2:].split("+")) <= gone
    weekly = [x for x in weekly if possible(x.q)]
    coverage = [x for x in coverage if x.group not in gone]
    frequency = [x for x in frequency if x.group not in gone]
    return weekly, coverage, frequency + [sweets_rule(goal)]
