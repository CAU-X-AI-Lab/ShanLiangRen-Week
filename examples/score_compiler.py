"""Score a request compiler on labelled Chinese requests.

usage: python examples/score_compiler.py [requests.jsonl [answers.jsonl]]

requests_test.jsonl (default) was written after the rules were finished; requests.jsonl was used to
develop them.
Without answers the rule-based compiler is scored.  answers.jsonl holds {"id": .., "constraints": [..]} per line, for
example the answers of a language model; they pass through the validator like any compiler output.

exact:   the constraints equal the labels, and a question is returned if and only if one is expected
asked:   something is missing, but a question is returned and no constraint is wrong
silent:  a constraint is wrong, or something is missing without a question

The strength of a constraint (hard or soft) is not part of the verdict; the number of exact readings whose strength
differs from the label is printed separately.  The three attribute types count as one.
"""
import json
import sys
from collections import Counter
from pathlib import Path

from weekplate import Profile, WeekPlanner

ATTRIBUTE = ("attribute_match", "shared_meal", "time_dependent")
SHOW = "--show" in sys.argv


def norm(c: dict):
    typ, p, sc = c["type"], c.get("params") or {}, c.get("scope") or {}
    days = tuple(sorted(sc.get("days", range(7))))
    if typ == "conditional":
        i, t = c["condition"]["if"], c["condition"]["then"]
        return (typ, i["value"], tuple(sorted(i["meals"])), t["type"], t["target"]["value"],
                tuple(sorted(t["meals"])), days), None
    value = c["target"]["value"]
    if typ == "nutrition_goal":
        return (typ, value.replace(":", "/").split("/")[-1]), None
    key = (("attribute",) if typ in ATTRIBUTE else (typ,)) + (
        value, days, tuple(sorted(sc.get("meals", ()))),
        tuple(sorted(e["value"] for e in c.get("exceptions") or ())))
    return key, p.get("max", p.get("min")) if typ in ("repetition_cap", "inclusion") else None


def strengths(constraints: list) -> list:
    return sorted((str(norm(c)[0]), c["strength"]) for c in constraints if c["type"] != "unresolved")


def judge(got: list, gold: list, ask: bool):
    asked = any(c["type"] == "unresolved" for c in got)
    left, wrong = [norm(c) for c in gold], 0
    for key, number in (norm(c) for c in got if c["type"] != "unresolved"):
        hit = next((g for g in left if g[0] == key and (g[1] is None or g[1] == number)), None)
        if hit is None:
            wrong += 1
        else:
            left.remove(hit)
    if not wrong and not left and asked == ask:
        return "exact"
    if wrong or not asked:
        return "silent"
    return "asked"


def main():
    here, W = Path(__file__).parent, WeekPlanner()
    files = [a for a in sys.argv[1:] if not a.startswith("--")]
    requests = Path(files[0]) if files else here / "requests_test.jsonl"
    answers = {r["id"]: r["constraints"] for r in map(json.loads, open(files[1], encoding="utf-8"))} \
        if len(files) > 1 else None
    count, other_strength = Counter(), 0
    for line in open(requests, encoding="utf-8"):
        r = json.loads(line)
        goal = next((norm(c)[0][1] for c in r["gold"] if c["type"] == "nutrition_goal"), "maintain")
        profile = Profile(sex="F", age=34, height_cm=163, weight_kg=62, goal=goal)
        if answers is None:
            got = W.compile(profile, r["text"])["constraints"]
        else:
            got = W.accept(answers.get(r["id"], []), r["text"], profile)["constraints"]
        verdict = judge(got, r["gold"], r["ask"])
        count[verdict] += 1
        other_strength += verdict == "exact" and strengths(got) != strengths(r["gold"])
        if SHOW and verdict != "exact":
            print(verdict, r["id"], r["text"], "| ask", r["ask"], "| gold", [norm(c) for c in r["gold"]],
                  "| got", [norm(c) if c["type"] != "unresolved" else "?" for c in got])
    print(requests.name, sum(count.values()), {k: count[k] for k in ("exact", "asked", "silent")},
          f"exact but other strength: {other_strength}")


if __name__ == "__main__":
    main()
