"""Writes docs/rules.md: every enforced rule of both templates, read from the code.

usage: python examples/write_rule_table.py
"""
from pathlib import Path

from slrweek.constraints import MealStructure, Repeat
from slrweek.templates import daily_ranges, template_rules

LEVELS = (1600, 2000, 2400, 3200)


def number(x: float) -> str:
    return f"{x:,.1f}".rstrip("0").rstrip(".")


def table() -> str:
    out = ["# All enforced rules", "", "Written by `examples/write_rule_table.py` from the code. The reasons are in "
           "[templates.md](templates.md).", "Amounts are grams unless stated; group names are explained there. "
           "`satfat` is saturated fat."]
    for template in ("CN-2022", "US-DGA"):
        rows = {}
        for energy in LEVELS:
            weekly, coverage, frequency = template_rules(template, energy, [])
            for r in daily_ranges(energy, "maintain", template):
                unit = {"energy": " kcal", "sodium": " mg"}.get(r.q, "")
                rows.setdefault(f"{r.q}{unit}, per day", []).append(f"{number(r.L)} to {number(r.U)}")
            for r in weekly:
                rows.setdefault(f"{r.q.removeprefix('g:')}, per week", []).append(f"{number(r.X)} to {number(r.Y)}")
            for r in coverage:
                rows.setdefault(f"distinct {r.group}, per week", []).append(f"at least {r.K}")
            for r in frequency:
                rows.setdefault(f"meals with {r.group} ({number(r.min_g)} g or more), per week", []).append(
                    f"{r.a} to {r.b}")
        out += ["", f"## {template}, goal `maintain`", "", "| Rule | " + " | ".join(f"{e:,} kcal" for e in LEVELS) + " |",
                "|---" * (len(LEVELS) + 1) + "|"]
        out += [f"| {k} | " + " | ".join(v) + " |" for k, v in rows.items()]
    m, r = MealStructure(), Repeat()
    out += ["", "Other goals: `weight_loss` and `cardiometabolic` allow no sweet dish; `muscle_gain` asks for 15 to 30 % of energy "
            "from protein and", "allows carbohydrate from 45 %; `cardiometabolic` lowers the US limits to 30 % fat and 2,000 mg sodium.",
            "", "## Meals, both templates", "", "| Meal | Dishes | Share of the energy target |", "|---|---|---|"]
    out += [f"| {s} | {m.min_dishes[s]} to {m.max_dishes[s]} | {a:.0%} to {b:.0%} |" for s, (a, b) in m.meal_energy.items()]
    out += ["", f"* {' and '.join(m.need_main).capitalize()} hold at least one main dish or dish of legumes.",
            f"* Portions are {m.portion_lo} to {m.portion_hi} servings.",
            f"* A dish appears at most {r.max_per_week} times a week and not on adjacent days; near-duplicates together at most "
            f"{r.max_family} times.", "* One meal holds no two dishes of the same kind, at most one dish based on grain and at most one "
            "bean dish.", "* Dishes are served only in the meals that suit their survey category.", ""]
    return "\n".join(out)


if __name__ == "__main__":
    (Path(__file__).parents[1] / "docs" / "rules.md").write_text(table(), encoding="utf-8")
