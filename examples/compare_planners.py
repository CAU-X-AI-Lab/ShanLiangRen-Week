"""Week model against planning day by day, for 100 random adults with an empty request.

usage: python examples/compare_planners.py out.jsonl [first last] [--nhanes]

The adults are drawn once with a fixed seed, before any plan is made; those that the profile check refuses are drawn
again.  Half of them have one dietary exclusion.  Every line holds, for the week model and for the three day-by-day planners
of daily_baseline.py, whether the week meets all rules, which weekly rules it breaks and the time.

--nhanes: 100 real adults instead, from data/nhanes_adults.json (see data/README.md).
"""
import json
import random
import sys
import time
from pathlib import Path

from daily_baseline import plan_days

from weekplate import Profile, WeekPlanner
from weekplate.api import DIETS

NHANES = Path(__file__).parent / "data" / "nhanes_adults.json"
GOALS = ("maintain", "weight_loss", "muscle_gain", "cardiometabolic")


def adults(n: int = 100, seed: int = 2027) -> list[dict]:
    rng, found = random.Random(seed), []
    while len(found) < n:
        height = rng.randint(150, 190)
        p = dict(sex=rng.choice("FM"), age=rng.randint(18, 70), height_cm=height,
                 weight_kg=round(rng.uniform(18.5, 30) * (height / 100) ** 2), activity=rng.choice((1.2, 1.4, 1.6, 1.8)),
                 goal=rng.choice(GOALS), template=("CN-2022", "US-DGA")[len(found) % 2],
                 exclusions=[rng.choice(DIETS)] if rng.random() < 0.5 else [])
        try:
            Profile(**p).validate()
        except ValueError:
            continue
        found.append(p)
    return found


def main():
    args = [a for a in sys.argv[1:] if a != "--nhanes"]
    out, planner = Path(args[0]), WeekPlanner()
    first, last = (int(x) for x in args[1:3]) if len(args) > 2 else (0, 100)
    people = json.loads(NHANES.read_text(encoding="utf-8")) if "--nhanes" in sys.argv else adults()
    for i, p in list(enumerate(people))[first:last]:
        profile = Profile(**p)
        r = planner.plan(profile, "")
        row = dict(number=i, profile=p, week=dict(status=r.status, ok=bool(r.plan and r.report["guideline_ok"]), seconds=round(r.seconds, 1)))
        for name, carry, every in (("days", False, False), ("days_with_shares", True, False), ("days_with_all_targets", True, True)):
            t = time.time()
            x = plan_days(planner, profile, carry, every)
            row[name] = dict(days=x["days"], broken=x.get("broken"),
                             ok=x["days"] == 7 and all(x["flags"].values()), seconds=round(time.time() - t, 1))
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
