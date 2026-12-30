# Experiments

The commands below repeat the experiments of the paper. Run them in the repository folder after `pip install .`. The archived output is in
[examples/results](../examples/results/README.md), and the exact plan shown in the paper is `examples/results/example_result.json`.

| Experiment | Command |
|---|---|
| Example plan | `python examples/plan_week.py` |
| Requests that rule out one food | `python examples/single_food_requests.py out.jsonl` |
| Profiles and requests, exclusions, high energy needs | `python examples/smoke_grid.py grid out.jsonl` (also `exclusions`, `high_energy`) |
| Day-by-day planning | `python examples/daily_baseline.py out.jsonl` (also with `--carry` or `--all-targets`) |
| Whole-week and day-by-day planning for 100 random adults | `python examples/compare_planners.py out.jsonl` (about 90 minutes on one core, parts with `first last`) |
| The same for 100 adults of a national survey | `python examples/compare_planners.py out.jsonl --nhanes` |
| The same 100 adults with three weekly requirements each | `python examples/compare_requirements.py out.jsonl` (about 100 minutes on one core, parts with `first last`) |
| Plans written directly by a language model, 20 adults with three requirements | `python examples/compare_llm.py plan out.jsonl`, `python examples/compare_llm.py check answers_dir out.jsonl` |
| Plans from misread requests | `python examples/misread_requests.py out.jsonl` |
| Reading of free text | `python examples/score_compiler.py` |
| Plans written by a language model | `python examples/check_plans.py` |
| Check all archived plans again | `python examples/recheck_results.py` |

Commands with an output file write one JSON object per line. The two comparisons take a first and a last index, so that parts can run side by side.
