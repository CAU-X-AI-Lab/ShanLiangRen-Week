# Usage

## Command line

```bash
weekplate compile --profile examples/profile.json --request "这周不吃牛肉。工作日中午要带饭。"
weekplate plan    --profile examples/profile.json --request "这周不吃牛肉。工作日中午要带饭。" --out plan.json
weekplate plan    --profile examples/profile.json --constraints examples/constraints.json
```

`compile` shows the constraints read from a request without planning. `--compiler llm` selects the language model compiler and
`--time-limit` sets the limit in seconds.

## Profile

| Profile field | Values |
|---|---|
| `sex`, `age`, `height_cm`, `weight_kg` | `F`/`M`; adults 18 to 70; body mass index 16 to 50 |
| `activity` | physical activity level, 1.2 to 2.4, default 1.6 |
| `goal` | `maintain`, `weight_loss`, `muscle_gain`, `cardiometabolic` |
| `template` | `CN-2022`, `US-DGA` |
| `exclusions` | `vegetarian`, `pescatarian`, `no_pork`, `no_seafood`, `no_egg`, `shellfish_allergy`, `nut_allergy`, `lactose_free` |

The energy target is limited to 1,400 to 3,200 kcal per day. People whose estimated need is more than 20 % outside, below
1,120 or above 3,840 kcal, are refused, for example small inactive older adults who want to lose weight or tall athletes who want
to gain muscle.

## Status of a result

| `status` | Meaning |
|---|---|
| `ok` | the plan meets every rule and every hard constraint, and soft ones within their tolerance |
| `best_effort` | a soft constraint missed its tolerance in the best plan found |
| `no_plan_in_pools` | no plan among the candidate dishes, which does not prove that none exists |
| `timeout` | the time limit was reached before a plan was found |
| `check_failed` | the checker rejected the plan, do not use it |

Read `result.needs_attention` as well. A plan with status `ok` can still come with open questions, for example about an allergy that the
software cannot model.

## When there is no plan

If a request rules out a food group that the guideline asks for ("no eggs" in the Chinese template), there is no plan. A warning
names the group and, where one exists, the dietary exclusion that drops its rules (`no_egg`); set it and plan again. If other rules
collide, a warning names the single constraints or exclusions without which a plan exists. Whether several exclusions
together leave a plan depends on goal and energy target. For vegetarian, lactose-free, no egg and nut allergy (Chinese template, man, 30 years, 180 cm, 80 kg, activity 1.8, 3,200 kcal)
a plan exists with the goal `maintain`, but none was found with `muscle_gain`, which asks for more protein.

Two exclusions can be enough: for vegetarian and lactose-free with `muscle_gain` (man, 25 years, 180 cm, 75 kg, activity 1.6) no plan was found
with the Chinese template, and with the American one the search ran into its limit of 300 s. The status is then `timeout`, which leaves
open whether a plan exists.

## Time limits

A search for any plan that takes longer than 30 s is replaced by one in blocks: the dishes of three, two and two days are chosen one
block after the other, with all rules of the week in every step. `stages` then lists more than one entry `feasibility`.

`WeekPlanner(time_limit=300, stage_time=100, refine_time=10)` sets the solver limits in seconds. In our runs with four processes a
plan took 10 to 116 s, the longest with several soft requirements and the Chinese template. Hard combinations can use the whole limit, and
soft requirements that contradict each other up to `stage_time` for each priority. A stage can stop at its limit, so plans can differ between
machines, while the checks hold for every returned plan with status `ok`. With `refine_time=0` the plan depends on the machine only
if another stage reaches its limit.

## Sugar

No rule limits total sugars, because the food database does not separate added sugar. CN-2022 limits an estimate of added sugar to 350 g per week, and
US-DGA allows at most two meals per week with a sweet dish. For `weight_loss` and `cardiometabolic` the limits are 175 g and no such meal. The last solver stage lowers sugars above a tenth of the energy, and a
warning appears above 20 %. `report["information"]` holds the total sugars per day.

## Checking other plans

`planner.check_plan(profile, plan, constraints)` checks any plan made of corpus dishes. Constraints that it cannot evaluate are
listed under `questions` and `rejected`, and `request_hard_ok` is then `None` instead of `True`. `examples/check_plans.py` is an
example that scores eight plans written by a language model.
