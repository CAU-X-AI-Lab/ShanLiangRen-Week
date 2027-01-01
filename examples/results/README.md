# Archived results

Output of the scripts in `examples`, as used in the paper. It was computed with four processes on Intel Xeon processors (2.3 GHz, runs with CN-2022 2.6 GHz). Times and dishes can
differ on other machines.

## Planning

| File | Written by | Content |
|---|---|---|
| `grid.jsonl` | `smoke_grid.py grid` | 48 runs, 8 profiles with 6 requests each |
| `exclusions.jsonl` | `smoke_grid.py exclusions` | 18 runs, each dietary exclusion with both templates |
| `exclusions_repeats.jsonl` | the same | three more runs of these cases; the number of distinct foods differed by up to six |
| `high_energy.jsonl` | `smoke_grid.py high_energy` | 12 runs with 3,133 to 3,200 kcal, 15 to 94 s each |
| `daily_baseline.jsonl`, `daily_baseline_carry.jsonl` | `daily_baseline.py`, with `--carry` | planning day by day |
| `compare_planners.jsonl` | `compare_planners.py` | whole-week and day-by-day planning for 100 random adults, without the plans themselves |
| `compare_planners_nhanes.jsonl` | `compare_planners.py --nhanes` | the same for 100 survey adults ([data](../data/README.md)) |
| `compare_requirements.jsonl` | `compare_requirements.py` | these adults with three weekly requirements each |
| `single_food_requests.jsonl` | `single_food_requests.py` | 14 requests that rule out one food, both templates |
| `misread_requests.jsonl` | `misread_requests.py` | plans made from readings that were wrong without a question |
| `example_result.json` | `plan_week.py` | plan and report of the example in the paper |

In the first four files, `plan` holds every day as `{meal: [[FNDDS food identifier, portion], ...]}`. `python examples/recheck_results.py` compiles
the requests again and checks these plans without solving.

In `compare_requirements.jsonl`, `ok` needs every guideline rule and all three requirements. Whole-week planning succeeds for 100 adults, the day-by-day
variant with all weekly rules for 88, the baseline with weekly amounts for 27 and the one with daily rules only for 0.

## Reading of requests

Claude Sonnet 5.6 wrote the synthetic requests in `examples/requests.jsonl` and `examples/requests_test.jsonl` and their labels. The numbers below are for the 100 test requests.

| File | Content | Exact | Asked | Silent |
|---|---|---|---|---|
| `blind_test_rules.jsonl` | verdicts of the rule-based compiler in the blind test | 27 | 72 | 1 |
| `llm_answers_test_first.jsonl` | answers of Claude Opus 5.6 in the blind test | 83 | 1 | 16 |
| `llm_answers_test.jsonl` | its answers to the released prompt | 88 | 2 | 10 |

The model received the prompt of the package outside the client code. Score its answers with
`python examples/score_compiler.py examples/requests_test.jsonl examples/results/llm_answers_test.jsonl`.

* Sentence forms and validator rules were added after the blind test. The rule-based compiler now gives 29, 70 and 1, and the first
  answers of the model give 85, 2 and 13. These later numbers are not blind.
* Only the total of the blind test was kept for the language model, not the verdict of each request.
* The released prompt has one more generated line than the one used here, for the exclusion `no_egg`, which no test profile uses.
* The verdict ignores the strength of a requirement. It differs from the label in 3 of 29 exact readings of the rules, in 13 of 57 on the
  development requests, in 8 of 85 first answers and in 10 of 88 released ones.
* `score_compiler.py` sets the goal in the profile to the labelled goal, so goals never contradict the profile.

## Plans written by a language model

Claude Sonnet 5.6 wrote these plans in one attempt each, without calculation tools. The files ending in `_instruction.txt` hold the instructions as sent.

| File | Content |
|---|---|
| `compare_llm_model.jsonl`, `compare_llm_system.jsonl` | plans of the model and of this system for 20 survey adults with three requirements each (`compare_llm.py`) |
| `llm_plans.jsonl`, `llm_plans_checked.jsonl` | one plan for each of 8 profiles and its scores (`write_plan_prompts.py`, `check_plans.py`) |

* The task said "at most 3 dishes with the same entry in 'family' per week", which can be read as different dishes, while the checker counts
  servings. The 20 plans are therefore checked without this limit: 11 meet every guideline rule and 8 also all requirements. With the limit it is 6 and 4.
* One of the 8 plans meets every rule, with the limit on near-duplicates. A second one (profile 7, nut allergy) met the rules in force when its
  dish list was written, but the present nut exclusion rejects two of its dishes.
* The task gives grams per food group but not the kind of fish or bean in a dish, which had to be inferred from the name.
* One plan per profile is an example of use, not an evaluation of the model.
