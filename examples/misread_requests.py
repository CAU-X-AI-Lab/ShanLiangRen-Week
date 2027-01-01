"""Does a wrong reading of a request ever weaken the guideline?  Plans weeks from the readings that were wrong.

usage: python examples/misread_requests.py out.jsonl

Takes every reading of requests_test.jsonl that score_compiler.py counts as silently wrong, for the rules and for both
archived sets of language model answers, and plans a week from it with both templates.  Every line holds the status
and whether the checker confirms all guideline rules.
"""
import json
import sys
from pathlib import Path

from score_compiler import judge, norm

from weekplate import Profile, WeekPlanner


def main():
    here, planner, done = Path(__file__).parent, WeekPlanner(), set()
    lines = lambda name: [json.loads(x) for x in open(here / name, encoding="utf-8")]
    requests = lines("requests_test.jsonl")
    sources = {"rules": None, **{k: {r["id"]: r["constraints"] for r in lines(f"results/{k}.jsonl")}
                                 for k in ("llm_answers_test_first", "llm_answers_test")}}
    with open(sys.argv[1], "w", encoding="utf-8") as out:
        for source, answers in sources.items():
            for r in requests:
                goal = next((norm(c)[0][1] for c in r["gold"] if c["type"] == "nutrition_goal"), "maintain")
                for template in ("CN-2022", "US-DGA"):
                    profile = Profile(sex="F", age=34, height_cm=163, weight_kg=62, goal=goal, template=template)
                    got = (planner.compile(profile, r["text"]) if answers is None else
                           planner.accept(answers.get(r["id"], []), r["text"], profile))["constraints"]
                    key = (r["id"], template, json.dumps([norm(c) for c in got if c["type"] != "unresolved"]))
                    if judge(got, r["gold"], r["ask"]) != "silent" or key in done:
                        continue
                    done.add(key)
                    p = planner.plan(profile, constraints=got)
                    out.write(json.dumps(dict(id=r["id"], source=source, template=template, status=p.status,
                                              guideline_ok=p.report.get("guideline_ok"))) + "\n")
                    out.flush()


if __name__ == "__main__":
    main()
