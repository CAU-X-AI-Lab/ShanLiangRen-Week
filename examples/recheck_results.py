"""Recheck the archived plans of smoke_grid.py without solving anything.

usage: python examples/recheck_results.py [grid|exclusions|high_energy, default all]

Reads the plans in results/, compiles the requests again and runs the checker.
"""
import json
import sys
from pathlib import Path

from smoke_grid import cases

from weekplate import Profile, WeekPlanner


def main():
    planner, results = WeekPlanner(), Path(__file__).parent / "results"
    for which in sys.argv[1:] or ("grid", "exclusions", "high_energy"):
        runs = {(i, name): (Profile(**p), text) for i, name, p, text in cases(which)}
        good = total = 0
        for line in (results / f"{which}.jsonl").open(encoding="utf-8"):
            row = json.loads(line)
            profile, text = runs[(row["profile"], row["case"])]
            plan = [{m: [dict(fdc_id=f, portion=p) for f, p in xs] for m, xs in day.items()} for day in row["plan"]]
            found = [c for c in planner.compile(profile, text)["constraints"] if c["type"] != "unresolved"]
            rep = planner.check_plan(profile, plan, found)
            good += rep["guideline_ok"] and all(x["met"] for x in rep["request_items"])
            total += 1
        print(f"{which}: {good} of {total} plans meet all template limits and all requests")


if __name__ == "__main__":
    main()
