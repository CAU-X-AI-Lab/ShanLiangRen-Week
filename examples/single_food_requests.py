"""Requests that rule out one food, planned for both templates.

usage: python examples/single_food_requests.py out.jsonl [request indices, default all]

Each line holds the reading, the status, and the warnings with their advice.  When the request leaves too little of a
food group that the guideline asks for, the profile change that the warning proposes is tried as well.
"""
import json
import sys
from dataclasses import asdict
from pathlib import Path

from smoke_grid import PROFILES

from weekplate import Profile, WeekPlanner

REQUESTS = ["这周不吃肉。", "不吃鸡蛋。", "不吃水果。", "不吃海鲜。", "不吃乳制品。", "不吃坚果。", "不吃牛肉。", "不吃猪肉。",
            "不吃土豆。", "不吃西红柿。", "不吃豆腐。", "不吃面条。", "不吃米饭。", "不喝牛奶。"]


def main():
    out, chosen, planner = Path(sys.argv[1]), [int(x) for x in sys.argv[2:]], WeekPlanner()
    for i in chosen or range(len(REQUESTS)):
        for template in ("CN-2022", "US-DGA"):
            profile = Profile(**{**PROFILES[0], "template": template})
            res = planner.plan(profile, REQUESTS[i])
            row = dict(request=REQUESTS[i], template=template, status=res.status,
                       read=[(c["type"], (c["target"] or {}).get("value")) for c in res.constraints],
                       warnings=res.warnings, seconds=round(res.seconds, 1))
            change = next((w["profile_change"] for w in res.warnings if "profile_change" in w), None)
            if res.plan is None and change:
                again = planner.plan(Profile(**{**asdict(profile), **change}), REQUESTS[i])
                row.update(profile_change=change, status_after_change=again.status)
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
