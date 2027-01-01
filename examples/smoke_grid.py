"""Profiles and requests planned through the public API with the rule-based compiler.

usage: python examples/smoke_grid.py grid|exclusions|high_energy out.jsonl [profile indices, default all]

grid:        8 profiles x 6 requests
exclusions:  2 templates x (no exclusion + 8 exclusions), empty request
high_energy: 2 templates x 3 active men (3,133 to 3,200 kcal) x 2 requests
"""
import json
import sys
from pathlib import Path

from weekplate import Profile, WeekPlanner
from weekplate.api import DIETS
from weekplate.evaluate import admissible

PROFILES = [
    dict(sex="F", age=34, height_cm=163, weight_kg=62, goal="weight_loss", template="CN-2022"),
    dict(sex="M", age=45, height_cm=174, weight_kg=78, goal="cardiometabolic", template="CN-2022"),
    dict(sex="M", age=26, height_cm=178, weight_kg=70, goal="muscle_gain", template="CN-2022"),
    dict(sex="F", age=60, height_cm=158, weight_kg=58, goal="maintain", template="CN-2022", activity=1.4,
         exclusions=["vegetarian"]),
    dict(sex="F", age=34, height_cm=163, weight_kg=62, goal="weight_loss", template="US-DGA"),
    dict(sex="M", age=45, height_cm=174, weight_kg=78, goal="cardiometabolic", template="US-DGA"),
    dict(sex="M", age=26, height_cm=178, weight_kg=70, goal="muscle_gain", template="US-DGA"),
    dict(sex="F", age=60, height_cm=158, weight_kg=58, goal="maintain", template="US-DGA", activity=1.4,
         exclusions=["nut_allergy"]),
]
REQUESTS = {
    "none": "",
    "exclusion": "这周不吃牛肉。周末不要油炸的。",
    "exception": "这周不吃乳制品，酸奶可以。鸡蛋最多3天。",
    "lunchbox": "工作日中午要带饭。豆腐多安排些。",
    "family": "晚饭和孩子一起吃。周六晚上有朋友来，丰盛点。米饭别太频繁。",
    "conditional": "如果中午吃了红肉，晚上就别上肉了。每周至少吃两次菌菇。别放香菜。",
}


HIGH_ENERGY = [dict(sex="M", age=30, height_cm=180, weight_kg=80, activity=a, goal=g)
               for a, g in ((1.6, "muscle_gain"), (1.8, "muscle_gain"), (1.9, "maintain"))]


def cases(which):
    if which == "high_energy":
        return [(i, name, {**p, "template": t}, text)
                for i, (t, p) in enumerate((t, p) for t in ("CN-2022", "US-DGA") for p in HIGH_ENERGY)
                for name, text in (("none", ""), ("no_meat", "午饭和晚饭都不吃肉。"))]
    if which == "grid":
        return [(i, name, p, text) for i, p in enumerate(PROFILES) for name, text in REQUESTS.items()]
    return [(i, x or "none", {**PROFILES[0], "template": t, "exclusions": [x] if x else []}, "")
            for i, t in enumerate(("CN-2022", "US-DGA")) for x in ("",) + DIETS]


def main():
    which, out = sys.argv[1], Path(sys.argv[2])
    chosen = {int(x) for x in sys.argv[3:]}
    planner = WeekPlanner()
    for i, name, profile, text in cases(which):
        if chosen and i not in chosen:
            continue
        r = planner.plan(Profile(**profile), text)
        rep = r.report
        row = dict(profile=i, case=name, template=profile["template"], status=r.status,
                   seconds=round(r.seconds, 2), guideline_ok=rep.get("guideline_ok"),
                   hard_ok=rep.get("request_hard_ok"), requirements=rep.get("request_items"),
                   admissible=int(admissible(planner.corpus, profile.get("exclusions", [])).sum()),
                   foods=(rep.get("coverage") or {}).get("any_food", {}).get("value"),
                   sugars_g=[round(x) for x in (rep.get("information") or {}).get("total_sugars_g", [])],
                   sugars_percent=round(400 * sum((rep.get("information") or {}).get("total_sugars_g", [])) / 7 /
                                        Profile(**profile).instance().energy, 1),
                   questions=len(r.questions), warnings=r.warnings, stages=r.stages,
                   plan=[{m: [[x["fdc_id"], x["portion"]] for x in xs] for m, xs in day.items()} for day in r.plan or []],
                   dishes=[x["fdc_id"] for day in r.plan or [] for m in day.values() for x in m])
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=float) + "\n")


if __name__ == "__main__":
    main()
