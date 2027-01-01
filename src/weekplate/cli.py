"""Command line: ``weekplate compile`` and ``weekplate plan``."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .api import Profile, WeekPlanner


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="weekplate", description="Weekly meal planning")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, text in (("compile", "show the constraints read from a request"),
                       ("plan", "compile a request and plan the week")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--profile", required=True, help="JSON file with the Profile fields")
        p.add_argument("--request", default="", help="request text (Chinese)")
        p.add_argument("--compiler", choices=("rules", "llm"), default="rules")
        if name == "plan":
            p.add_argument("--constraints", help="JSON file with typed constraints (docs/constraints.md), instead of a request")
            p.add_argument("--out", help="write the full result as JSON")
            p.add_argument("--time-limit", type=float, default=300.0)
    a = ap.parse_args(argv)
    try:
        profile = Profile(**json.loads(Path(a.profile).read_text(encoding="utf-8")))
        profile.validate()
    except (OSError, TypeError, ValueError) as e:
        print(f"weekplate: cannot use the profile: {e}", file=sys.stderr)
        return 2
    try:
        if a.cmd == "compile":
            rep = WeekPlanner().compile(profile, a.request, a.compiler)
            print(json.dumps({k: rep[k] for k in ("constraints", "rejected", "issues", "contradictions")},
                             ensure_ascii=False, indent=1))
            return 0
        typed = None
        if a.constraints:
            if a.request:
                raise ValueError("give a request or constraints, not both")
            typed = json.loads(Path(a.constraints).read_text(encoding="utf-8"))
            if not isinstance(typed, list) or not all(isinstance(c, dict) for c in typed):
                raise ValueError("the constraints file must hold a list of objects")
        res = WeekPlanner(time_limit=a.time_limit).plan(profile, a.request, a.compiler, constraints=typed)
        print(res.to_text())
        if a.out:
            Path(a.out).write_text(res.to_json(indent=1), encoding="utf-8")
        return 0 if res.plan and res.status != "check_failed" else 1
    except (OSError, RuntimeError, ValueError) as e:             # no client, or an unusable model answer
        print(f"weekplate: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
