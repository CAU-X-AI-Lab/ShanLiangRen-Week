"""Whole weeks written directly by a language model against the planner, for 20 real adults with three requirements each.

usage: python examples/compare_llm.py cases out_dir          write the task of every adult
       python examples/compare_llm.py plan out.jsonl         plan the same weeks with the system
       python examples/compare_llm.py check answers_dir out.jsonl      check plan0.json ... plan19.json

The adults are the first 20 of data/nhanes_adults.json.  The requirements were fixed before any plan was made; every fifth
adult has the same three.  The model gets the rules, the requirements in words, and the candidate dishes of the week model
with their nutrients and with the foods that the requirements name, so it never has to guess what a dish contains.
The sentence on near-duplicates ("family") in the task can be read as a limit on different dishes, while the checker
counts servings.  The weeks of the model are therefore checked without this limit; the planner keeps it.
"""
import json
import sys
from pathlib import Path

from write_plan_prompts import COLUMNS, rules

from weekplate import Profile, WeekPlanner
from weekplate.api import describe
from weekplate.corpus import GROUPS, NUTRIENTS, SLOTS
from weekplate.pools import pref_pools

ADULTS = json.loads((Path(__file__).parent / "data" / "nhanes_adults.json").read_text(encoding="utf-8"))[:20]


def no(food):
    return {"type": "exclusion", "target": food, "strength": "hard"}


def least(food, days, meals=SLOTS):
    return {"type": "inclusion", "target": food, "scope": {"meals": list(meals)}, "params": {"unit": "days", "min": days},
            "strength": "hard"}


def most(food, days):
    return {"type": "repetition_cap", "target": food, "params": {"unit": "days", "max": days}, "strength": "hard"}


def item(name):
    return {"kind": "ingredient", "value": name}


def group(name):
    return {"kind": "food_group", "value": name}


REQUIREMENTS = [[no(item("beef")), least(group("seafood"), 2, ["dinner"]), most(item("chicken"), 2)],
          [no(item("pork")), least(item("mushroom"), 2), most(item("egg"), 3)],
          [no(item("shrimp")), least(group("legumes"), 3), most(item("rice"), 2)],
          [no(item("tofu")), least(group("fruit"), 5, ["breakfast"]), most(item("noodle"), 2)],
          [no(item("potato")), least(group("nuts"), 3), most(item("oatmeal"), 2)]]


def cases(planner):
    for i, p in enumerate(ADULTS):
        yield i, Profile(**p), REQUIREMENTS[i % 5]


def write_cases(planner, out: Path):
    c = planner.corpus
    for i, profile, requirements in cases(planner):
        inst = profile.instance()
        rep = planner._validated(requirements, profile)
        rows, constraints, questions = planner._rows(rep["constraints"], inst)
        assert len(constraints) == 3 and not questions and not rep["rejected"], (i, rep)
        pools, _ = pref_pools(inst, c, rows, planner.candidates(inst))
        meals = {}
        for (_, s), ids in pools.items():
            for x in ids:
                meals.setdefault(int(x), set()).add(s)
        foods = {w["target"]["value"]: planner.facts.contains(w["target"]["value"]) if w["type"] == "exclusion" else
                 planner.facts.carries(w["target"]["value"]) for w in requirements}
        lines = ["fdc_id | dish | role | kind | family | meals | grams per serving | " + " | ".join(COLUMNS) +
                 " | food-group grams | foods named in the wishes"]
        for x in sorted(meals, key=lambda x: c.roles[x]):
            groups = ", ".join(f"{g} {c.group_g[x, j]:.0f}" for j, g in enumerate(GROUPS)
                               if g != "any_food" and c.group_g[x, j] >= 1)
            lines.append(" | ".join(
                [str(int(c.ids[x])), c.names[x], c.roles[x], str(c.heads[x]), str(c.families[x] or "-"),
                 "/".join(s for s in SLOTS if s in meals[x]), f"{c.portion_g[x]:.0f}"] +
                [f"{c.nutr[x, NUTRIENTS.index(q)]:.0f}" for q in COLUMNS] + [groups] +
                [", ".join(f for f, has in foods.items() if has[x]) or "-"]))
        text = [f"Case {i}: {ADULTS[i]}"] + rules(inst) + ["Wishes of the person (all must be met):"]
        text += ["- " + describe(w) for w in constraints] + ["", "DISHES"] + lines
        (out / f"case{i}.txt").write_text("\n".join(text), encoding="utf-8")


def verdict(planner, i, profile, requirements, plan) -> dict:
    rep = planner.check_plan(profile, plan, planner._validated(requirements, profile)["constraints"])
    met = [x["met"] for x in rep["request_items"]]
    return dict(adult=i, guideline_ok=rep["guideline_ok"], requirements_met=sum(met), requirements=len(requirements),
                all_ok=rep["guideline_ok"] and all(met) and len(met) == len(requirements), flags=rep["flags"])


def main():
    planner, what = WeekPlanner(), sys.argv[1]
    if what == "cases":
        write_cases(planner, Path(sys.argv[2]))
        return
    if what == "check":
        planner.corpus._inv["families"] = [None] * len(planner.corpus)
    with open(sys.argv[-1], "w", encoding="utf-8") as f:
        for i, profile, requirements in cases(planner):
            if what == "plan":
                r = planner.plan(profile, constraints=requirements)
                plan = r.plan and [{s: [dict(fdc_id=x["fdc_id"], portion=x["portion"]) for x in day[s]] for s in SLOTS} for day in r.plan]
                extra = dict(status=r.status, seconds=round(r.seconds, 1))
            else:
                plan, extra = json.loads((Path(sys.argv[2]) / f"plan{i}.json").read_text(encoding="utf-8")), {}
            row = verdict(planner, i, profile, requirements, plan) if plan else dict(adult=i, all_ok=False)
            f.write(json.dumps({**row, **extra, "plan": plan}) + "\n")
            f.flush()


if __name__ == "__main__":
    main()
