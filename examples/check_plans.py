"""Score weekly plans from another source, here plans written by a language model, with the checker.

usage: python examples/check_plans.py [plans.jsonl]

Every line holds {"profile": index into smoke_grid.PROFILES, "plan": seven days}.  The default file has one plan
per profile, written by Claude Sonnet 5.6 without calculation tools from the files of write_plan_prompts.py and
results/llm_plans_instruction.txt.
"""
import json
import sys
from pathlib import Path

from smoke_grid import PROFILES

from weekplate import Profile, WeekPlanner


def main():
    default = Path(__file__).parent / "results" / "llm_plans.jsonl"
    planner = WeekPlanner()
    for line in open(sys.argv[1] if len(sys.argv) > 1 else default, encoding="utf-8"):
        row = json.loads(line)
        rep = planner.check_plan(Profile(**PROFILES[row["profile"]]), row["plan"])
        outside, allowed = {}, lambda v, lo, hi: lo - 0.01 * (hi - lo) <= v <= hi + 0.01 * (hi - lo)
        for part in ("daily", "meal_energy"):
            for name, x in rep[part].items():
                lo, hi = x["range"]
                outside[name] = sum(not allowed(v, lo, hi) for v in x["values"])
        weekly = [q for q, x in rep["weekly"].items()
                  if not allowed(x["value"], *x["range"])]
        weekly += [f"distinct {g}" for g, x in rep["coverage"].items() if x["value"] < x["minimum"]]
        weekly += [f"meals with {g}" for g, x in rep["frequency"].items()
                   if not x["range"][0] <= x["value"] <= x["range"][1]]
        print(json.dumps(dict(profile=row["profile"], guideline_ok=rep["guideline_ok"], weekly_rules_broken=weekly,
                              weekly_rules=sum(len(rep[k]) for k in ("weekly", "coverage", "frequency")),
                              days_outside={k: v for k, v in outside.items() if v}, flags=rep["flags"])))


if __name__ == "__main__":
    main()
