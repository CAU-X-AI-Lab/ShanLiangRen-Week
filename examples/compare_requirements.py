"""Week model against planning day by day when the requirements span the week: 100 real adults with three requirements each.

usage: python examples/compare_requirements.py out.jsonl [first last]

The adults are those of data/nhanes_adults.json and the requirements those of compare_llm.py (every fifth adult has the same
three).  All planners get the same candidate dishes and all requirements; daily_baseline.py says how a day handles them.
"""
import json
import sys
import time
from pathlib import Path

from compare_llm import REQUIREMENTS
from compare_planners import NHANES
from daily_baseline import plan_days

from weekplate import Profile, WeekPlanner


def main():
    out, planner = Path(sys.argv[1]), WeekPlanner()
    first, last = (int(x) for x in sys.argv[2:4]) if len(sys.argv) > 3 else (0, 100)
    for i, p in list(enumerate(json.loads(NHANES.read_text(encoding="utf-8"))))[first:last]:
        profile, requirements = Profile(**p), REQUIREMENTS[i % 5]
        r = planner.plan(profile, constraints=requirements)
        met = sum(x["met"] for x in r.report["request_items"]) if r.plan else 0
        ok = bool(r.plan and r.report["guideline_ok"])
        row = dict(number=i, week=dict(status=r.status, guideline_ok=ok, requirements_met=met, ok=ok and met == 3,
                                       seconds=round(r.seconds, 1)))
        checked = planner._validated(requirements, profile)["constraints"]
        for name, carry, every in (("days", False, False), ("days_with_shares", True, False),
                                   ("days_with_all_targets", True, True)):
            t = time.time()
            x = plan_days(planner, profile, carry, every, checked)
            ok = x["days"] == 7 and all(x["flags"].values())
            row[name] = dict(days=x["days"], broken=x.get("broken"), guideline_ok=ok, requirements_met=x.get("requirements_met", 0),
                             ok=ok and x["requirements_met"] == 3, seconds=round(time.time() - t, 1))
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
