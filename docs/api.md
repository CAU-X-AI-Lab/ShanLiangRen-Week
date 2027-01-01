# Public functions

```python
from weekplate import Profile, WeekPlanner
planner = WeekPlanner(corpus=None, k=None, time_limit=300, stage_time=100, refine_time=10, labels=None)
```

| Call | Returns |
|---|---|
| `planner.plan(profile, request="", compiler="rules", client=None, constraints=None)` | `PlanResult`; `constraints` replaces the request text |
| `planner.compile(profile, request, compiler="rules", client=None)` | dict with the accepted `constraints`, issues and rejected ones, without planning |
| `planner.check_plan(profile, plan, constraints=None)` | report for any week made of corpus dishes |
| `result.to_text()` | reading of the request, questions, warnings and the seven days as text |
| `result.to_json()` | everything below as JSON |

| `PlanResult` field | Content |
|---|---|
| `status` | `ok`, `best_effort`, `no_plan_in_pools`, `timeout`, `check_failed` |
| `plan` | seven days, `{meal: [{dish, fdc_id, portion, grams}]}`, or `None` |
| `constraints`, `questions`, `rejected` | accepted constraints, parts to clarify, parts that would relax the guideline |
| `warnings` | profile notes, contradictions, shortages with `advice` and `profile_change` |
| `issues` | changes the validator made |
| `report` | recomputed `daily`, `weekly`, `coverage`, `frequency` values with their limits, `request_items` (with `grams_per_day` for counted foods), `flags`, `guideline_ok`, `request_hard_ok`, `information` |
| `stages`, `seconds` | solver stages with status, time and gap |
| `needs_attention` | `True` if the user should answer or confirm something first |

A `client` is any object with `call(system, user)` that returns `{"text": ...}`. The model must answer with a JSON
object that holds a list `constraints` in the format of [constraints.md](constraints.md).

To add a guideline, write a function like `cn_template` in `src/weekplate/templates.py`, which returns weekly ranges, coverage and
frequency rules for an energy target, call it in `template_rules`, check the daily ranges in `daily_ranges`, and add the name to
`TEMPLATES` and `TRUSTED_REQUIRED` in `src/weekplate/schema.py`.
