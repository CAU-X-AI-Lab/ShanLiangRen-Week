"""Write the task that a language model gets when it plans a week without the solver (see check_plans.py).

usage: python examples/write_plan_prompts.py out_dir

One file per profile of smoke_grid.PROFILES: all rules that the checker tests, and the candidate dishes of the week
model.  results/llm_plans_instruction.txt holds the instruction that came with these files.
"""
import sys
from pathlib import Path

from smoke_grid import PROFILES

from weekplate import Profile, WeekPlanner
from weekplate.corpus import GROUPS, NUTRIENTS, SLOTS
from weekplate.pools import pref_pools
from weekplate.rows import compile_request

COLUMNS = ("energy", "protein", "fat", "carb", "fiber", "sodium", "satfat")


def rules(inst) -> list:
    s, r = inst.structure, inst.repeat
    out = [f"Energy target {inst.energy:.0f} kcal per day.", "Per day:"]
    out += [f"- {x.q} {x.L:.0f} to {x.U:.0f}" for x in inst.daily]
    out += ["Energy of each meal as a share of the daily target:"]
    out += [f"- {m} {a} to {b}" for m, (a, b) in s.meal_energy.items()]
    out += ["Per week (grams of the food groups in total; dairy in milk equivalent; satfat = saturated fat in grams):"]
    out += [f"- {x.q.removeprefix('g:')} {x.X:.0f} to {x.Y:.0f}" for x in inst.weekly]
    out += ["Different foods per week:"] + [f"- {x.group}: at least {x.K}" for x in inst.coverage]
    out += [f"Meals with {x.group} per week: {x.a} to {x.b}" for x in inst.frequency]
    out += [f"Dishes per meal: {', '.join(f'{m} {s.min_dishes[m]} to {s.max_dishes[m]}' for m in SLOTS)}.",
            f"Lunch and dinner need a dish of the role main or legume. Servings {s.portion_lo} to {s.portion_hi}.",
            "A dish may only be served at the meals listed for it.",
            f"A dish at most {r.max_per_week} times a week, never twice on one day or on two days in a row.",
            f"At most {r.max_family} dishes with the same entry in 'family' per week.",
            "Never two dishes with the same entry in 'kind' in one meal."]
    return out


def main():
    out, planner = Path(sys.argv[1]), WeekPlanner()
    for i, p in enumerate(PROFILES):
        inst = Profile(**p).instance()
        c = planner.corpus.for_template(inst.template)
        pools, _ = pref_pools(inst, c, compile_request("none", [], inst, planner.facts), planner.candidates(inst))
        meals = {}
        for (_, s), ids in pools.items():
            for x in ids:
                meals.setdefault(int(x), set()).add(s)
        lines = ["fdc_id | dish | role | kind | family | meals | grams per serving | " + " | ".join(COLUMNS) +
                 " | food-group grams"]
        for x in sorted(meals, key=lambda x: c.roles[x]):
            groups = ", ".join(f"{g} {c.group_g[x, j]:.0f}" for j, g in enumerate(GROUPS)
                               if g != "any_food" and c.group_g[x, j] >= 1)
            lines.append(" | ".join(
                [str(int(c.ids[x])), c.names[x], c.roles[x], str(c.heads[x]), str(c.families[x] or "-"),
                 "/".join(s for s in SLOTS if s in meals[x]), f"{c.portion_g[x]:.0f}"] +
                [f"{c.nutr[x, NUTRIENTS.index(q)]:.0f}" for q in COLUMNS] + [groups]))
        (out / f"case{i}.txt").write_text("\n".join([f"Case {i}: {p}"] + rules(inst) + ["", "DISHES"] + lines),
                                          encoding="utf-8")


if __name__ == "__main__":
    main()
