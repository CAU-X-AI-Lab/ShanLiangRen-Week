"""Seven days planned one after the other, compared with the weekly rules.

usage: python examples/daily_baseline.py out.jsonl [--carry | --all-targets] [profile indices, default all]

Every day meets the daily ranges, the meal rules and the repetition limits of the week (dishes used on the
previous day or twice before are left out, and near-duplicates stay within their weekly maximum), but no day
knows the weekly amounts, the numbers of distinct foods or the meals per week.

--carry: every day also gets an equal share of what is left of each weekly amount, and the meals with sweets
are counted.  If no such day exists, the lower shares are dropped, then all shares.
--all-targets: every day must also add its share of the distinct foods and fish meals that are still missing.
These targets are kept without the lower shares first, then dropped in favour of the shares, then as above.

Like the week model, every attempt is repeated with twice as many candidate dishes before anything is dropped.
The candidates come from the same pools, which are built with the weekly targets in view.

plan_days also accepts hard weekly requirements (see compare_requirements.py).  Exclusions hold every day.  A food with an upper
limit on its days is left out once the limit is reached.  A food with a minimum number of days is asked for from the
first day on until the number is reached; if no such day exists, only when the remaining days are all needed, then not.

The checker then counts how many weekly rules the seven days break together.
"""
import copy
import json
import math
import sys
from dataclasses import replace
from itertools import product
from pathlib import Path

from smoke_grid import PROFILES

from weekplate import Profile, WeekPlanner
from weekplate.corpus import SLOTS
from weekplate.evaluate import covered, day_value, distinct, meal_count
from weekplate.pools import pref_pools
from weekplate.rows import compile_request
from weekplate.solve import solve_request


def family_limit(region: dict, uses: dict, families: list, most: int) -> dict:
    """Keep, for the whole day, as many near-duplicate dishes as the week still allows."""
    left, kept = {}, {}
    for x, days in uses.items():
        left[families[x]] = left.get(families[x], most) - len(days)
    for s, pool in region.items():
        kept[s] = []
        for x in pool:
            f = families[int(x)]
            if f is None or f not in left:
                kept[s].append(x)
                continue
            seen = left.setdefault(("dishes", f), set())
            if int(x) in seen or len(seen) < left[f]:
                seen.add(int(x))
                kept[s].append(x)
    return kept


def new_foods_only(corpus, served: dict):
    """The same corpus, except that foods already served no longer count towards the distinct foods of the week."""
    view = copy.copy(corpus)
    view.foods = lambda i, rule: [(f, g) for f, g in corpus.carried(i, rule.group)
                                  if rule.per_day or f not in served.get(rule.group, ())]
    return view


def requirements_today(constraints: list, facts, plan: list, inst) -> list[list]:
    """The requirements of one day, given the days before it: first strict, then as late as possible, then without minima."""
    strict, late, none = [], [], []
    for c in constraints:
        if c["type"] == "exclusion":
            for x in (strict, late, none):
                x.append(c)
            continue
        item = compile_request("one", [c], inst, facts).items[0]
        done = sum(any(item.mask[i] for s in item.meals for i, _ in day[s]) for day in plan)
        today = lambda **params: {**c, "params": {"unit": "days", **params}}
        if c["type"] == "repetition_cap":
            if done >= item.bound:
                for x in (strict, late, none):
                    x.append(today(max=0))
        elif done < item.bound:
            strict.append(today(min=1))
            if item.bound - done >= 7 - len(plan):
                late.append(today(min=1))
    return [strict, late, none]


def plan_days(planner: WeekPlanner, profile: Profile, carry: bool, all_targets: bool = False,
              constraints: list = ()) -> dict:
    """Seven single days in a row, and the weekly rules that they break together."""
    inst = profile.instance()
    rows = compile_request("requirements", list(constraints), inst, planner.facts)
    base = planner.corpus.for_template(inst.template)
    pools = [pref_pools(inst, base, rows, k)[0] for k in (planner.candidates(inst), 2 * planner.candidates(inst))]
    one = replace(inst, weekly=[], coverage=[], frequency=[], horizon=1)
    plan, uses = [], {}
    for d in range(7):
        banned = {x for x, days in uses.items() if len(days) >= 2 or d - 1 in days}
        regions = [family_limit({(0, s): [x for x in pool[(d, s)] if int(x) not in banned] for s in SLOTS},
                                uses, base.families, inst.repeat.max_family) for pool in pools]
        days, corpus = [one], base
        if carry or all_targets:
            share = []
            one = replace(one, frequency=[replace(f, b=max(0, f.b - meal_count(base, plan, "sweets", f.min_g)))
                                          for f in inst.frequency if f.group == "sweets"])
            for w in inst.weekly:
                used = sum(day_value(base, x, w.q) for x in plan)
                more = used - w.part * sum(day_value(base, x, w.part_of) for x in plan) if w.part_of else 0.0
                done = w.or_meals and meal_count(base, plan, w.q[2:], w.meal_g) >= w.or_meals     # meals replace the amount
                share.append(replace(w, or_meals=0, X=0.0 if done else max(0.0, w.X - used) / (7 - d), Y=max(0.0, w.Y - used) / (7 - d),
                                     credit=more if more > 0 else more / (7 - d)))
            days = [replace(one, weekly=share), replace(one, weekly=[replace(w, X=0.0, part_of="") for w in share]), one]
        if all_targets:
            served = {c.group: covered(base, plan, c.group) for c in inst.coverage if not c.per_day}
            corpus = new_foods_only(base, served)
            kinds = [replace(c, K=math.ceil(max(0, c.K - len(served[c.group])) / (7 - d))) for c in inst.coverage if not c.per_day]
            means = [replace(c, per_day=False, K=math.ceil(max(0, 7 * c.K - len(plan) * distinct(base, plan, c)) / (7 - d) - 1e-9))
                     for c in inst.coverage if c.per_day]
            meals = [replace(f, a=math.ceil(max(0, f.a - n) / (7 - d)), b=max(0, f.b - n))
                     for f in inst.frequency for n in [meal_count(base, plan, f.group, f.min_g)]]
            days = [replace(x, coverage=kinds + means, frequency=meals) for x in days[:2]] + days
        asked = [compile_request("day", cs, one, planner.facts)
                 for cs in (requirements_today(constraints, planner.facts, plan, inst) if constraints else [[]])]
        for day, today, region in product(days, asked, regions):
            res = solve_request(day, corpus, region, today, time_limit=60, refine_time=2)
            if res["plan"] is not None:
                break
        if res["plan"] is None:
            break
        plan += res["plan"]
        for s in SLOTS:
            for x, _ in plan[-1][s]:
                uses.setdefault(x, []).append(d)
    row = dict(days=len(plan))
    if len(plan) == 7:
        rep = planner.check(plan, inst, rows)
        broken = [q for q, v in rep["weekly"].items()
                  if not v["range"][0] - 0.1 <= v["value"] <= v["range"][1] + 0.1]      # 0.1 g for rounding
        broken += [f"distinct {g}" for g, v in rep["coverage"].items() if v["value"] < v["minimum"]]
        broken += [f"meals with {g}" for g, v in rep["frequency"].items()
                   if not v["range"][0] <= v["value"] <= v["range"][1]]
        row.update(flags=rep["flags"], broken=broken,
                   rules=sum(len(rep[k]) for k in ("weekly", "coverage", "frequency")))
        if constraints:
            row["requirements_met"] = sum(x["met"] for x in rep["request_items"])
    return row


def main():
    options = [x for x in sys.argv[2:] if x.startswith("--")]
    out, chosen, planner = Path(sys.argv[1]), [int(x) for x in sys.argv[2:] if x not in options], WeekPlanner()
    carry, all_targets = "--carry" in options, "--all-targets" in options
    for i in chosen or range(len(PROFILES)):
        row = dict(profile=i, carry=carry, **plan_days(planner, Profile(**PROFILES[i]), carry, all_targets))
        if all_targets:
            row["all_targets"] = True
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
