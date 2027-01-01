"""Typed week-level constraints: daily and weekly ranges, coverage, frequency, repetition and
meal structure, collected in an ``Instance``.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DailyRange:
    q: str            # nutrient name (see corpus.NUTRIENTS) or "g:<group>[+<group>]"
    L: float
    U: float
    w: float = 1.0


@dataclass
class WeeklyRange:
    """X <= q <= Y and, if ``part_of`` is set, also q >= part * part_of - credit.  With ``or_meals`` the minimum X may be
    replaced by that many meals with ``meal_g`` grams each."""
    q: str
    X: float
    Y: float
    w: float = 1.0
    part_of: str = ""       # quantity of which q must make up a share
    part: float = 0.0
    credit: float = 0.0     # surplus of earlier days, only for planning day by day
    or_meals: int = 0
    meal_g: float = 30.0


@dataclass
class Coverage:
    group: str        # taxonomy group, or several joined by "+"
    K: int
    w: float = 1.0
    per_day: bool = False    # K is the mean number of distinct foods per day

    @property
    def name(self) -> str:
        return self.group + (" per day" if self.per_day else "")


@dataclass
class Frequency:
    group: str
    a: int
    b: int
    min_g: float = 30.0       # grams of the group that make a meal count
    w: float = 1.0


@dataclass
class Repeat:
    max_per_week: int = 2
    min_gap_days: int = 2     # a dish may re-appear only >= min_gap_days later
    max_family: int = 3       # near-duplicate dishes together ("Rice, white", "Rice, brown")


@dataclass
class MealStructure:
    min_dishes: dict = field(default_factory=lambda: {"breakfast": 2, "lunch": 2, "dinner": 2,
                                                       "snack": 0})
    max_dishes: dict = field(default_factory=lambda: {"breakfast": 3, "lunch": 4, "dinner": 4,
                                                       "snack": 2})
    need_main: tuple = ("lunch", "dinner")      # >=1 dish with role main/legume
    portion_lo: float = 0.5
    portion_hi: float = 1.5
    # allowed share of the day's target energy in each meal
    meal_energy: dict = field(default_factory=lambda: {"breakfast": (0.15, 0.35),
                                                       "lunch": (0.25, 0.45),
                                                       "dinner": (0.25, 0.45),
                                                       "snack": (0.0, 0.20)})


@dataclass
class Instance:
    """The guideline layer of one person and one week."""
    template: str
    goal: str
    energy: float             # target energy in kcal per day
    exclusions: list
    daily: list
    weekly: list
    coverage: list
    frequency: list
    repeat: Repeat = field(default_factory=Repeat)
    structure: MealStructure = field(default_factory=MealStructure)
    horizon: int = 7
