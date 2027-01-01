# Request constraints

Both compilers write, and `plan(..., constraints=[...])` accepts, a list of objects of this form:

```json
{"type": "exclusion",
 "target": {"kind": "food_group", "value": "dairy"},
 "scope": {"days": [0, 1, 2, 3, 4, 5, 6], "meals": ["breakfast", "lunch", "dinner", "snack"]},
 "strength": "hard", "priority": null, "params": {},
 "exceptions": [{"kind": "ingredient", "value": "yogurt"}],
 "condition": null, "source_span": "这周不吃乳制品，酸奶可以", "provenance": "stated"}
```

| Field | Values |
|---|---|
| `type` | see below |
| `target.kind` | `ingredient`, `food_group`, `attribute`; `template` for `nutrition_goal` |
| `target.value` | a key of `src/weekplate/assets/vocabulary.json` (44 ingredients, 9 food groups, 3 rule attributes, 6 labelled attributes) |
| `scope.days` | 0 (Monday) to 6 (Sunday) |
| `strength`, `priority` | `hard` with `null`, or `soft` with 1 (most important) to 3 |
| `provenance` | `stated` or `inferred` |

| Type | Meaning | `params` |
|---|---|---|
| `exclusion` | no dish that holds the target, apart from `exceptions` | |
| `inclusion` | the target on at least `min` days, with a real amount (see below) | `unit: "days"`, `min` |
| `repetition_cap` | the target on at most `max` days | `unit: "days"`, `max` |
| `attribute_match` | every dish of the meals in scope has the attribute | `mode: "all_dishes"` |
| `shared_meal` | as above, because somebody else eats too | `mode: "all_dishes"` |
| `time_dependent` | at least one dish of each meal in scope has the attribute | `mode: "at_least_one"` |
| `conditional` | if a dish with the first target is served in one meal, the second rule holds in the other meal of that day | in `condition` |
| `nutrition_goal` | must equal the goal of the profile, otherwise it becomes a question | |
| `unresolved` | returned to the user as a question, never planned | `note` |

## How the rule-based compiler chooses the strength

| Words | Strength |
|---|---|
| `不吃`, `不要`, `别放` and similar; numbers such as `最多3天`, `至少两次`, `一周吃三次`; `每天`; `带饭` with `要`, `得` or `必须` | hard |
| `不喜欢`, `讨厌`, `不爱吃` | soft, priority 1 |
| `想吃`, `多吃`, `少吃`, `别太频繁`, `别天天`, `清淡`, meals shared with children or old people, `带饭` without `要` | soft, priority 2 |
| conditions such as `如果中午吃了红肉，晚上就别上肉了`, also with `别` or `不要` | soft, priority 2 |
| guests and generous meals, needs that the text only implies | soft, priority 3 |
| `最好`, `尽量`, `希望` next to an exclusion or lunch box | soft, priority 2 |
| `最重要`, `比较在意` / `不强求`, `做不到也行` | soft, priority 1 / 3, whatever the other words say |

Vague words get numbers that we chose; the guideline does not define them: `少吃` and `别太频繁` at most 2 days, `别天天` and
`吃腻了` at most 3 days, `多吃` and `多安排` at least 3 days (or all days named, if fewer), `想吃` at least 1 day.

A hard requirement can leave no plan, a soft one is missed as little as possible, and never for the sake of a requirement of lower priority. Change `strength` and `priority` in
`result.constraints` and pass the list to `plan(constraints=...)` if the reading does not suit you.

## Which dishes count

| Question | Used by | Rule |
|---|---|---|
| May the dish contain the food? | `exclusion`, second part of `conditional` | broad: names, ingredients, nested recipes, and dishes that may hide the food (`taxonomy.py`). This also holds for "fruit" (jam, fruit yogurt and raisin buns go, lemon juice as a seasoning stays), "porridge" (all cooked cereals), "dumpling" (also ravioli and pierogi), "spicy" and "fried" (dishes with such an ingredient). Soy sauce and soybean oil do not count as soy foods |
| Does the dish serve the food? | `inclusion`, `repetition_cap`, first part of `conditional`, `grams_per_day` in the report | narrow: only ingredients that are the food itself, by food group and name; a ready dish without a listed recipe ("lasagna with meat") counts with a third of its weight; broth, gravy, soup, dough, sweets and flavourings count as nothing (`servings.py`) |

For an `inclusion`, a dish counts only if its smallest portion (half a serving) still holds 20 g of the food (10 g for nuts, peanuts
and cheese, 5 g for chili pepper). Dishes of an unspecified type count only for foods in their name, so "Fish, NFS" is fish but
not salmon. A `repetition_cap` counts every dish that serves the food, however little. `tests/served_foods.json` is the reference
list of ingredients that serve each of the 44 ingredients and 9 groups. There is no key for vegetables in general, bread or wheat.

If no plan is found and no food group is short, the planner tries again without each constraint and each dietary exclusion in turn
(at most 60 s in total). The warning `conflict` lists those without which a plan exists.

A plan has status `ok` only if the violation of every soft constraint is at most 0, 25 or 50 % of the
largest possible one for priority 1, 2 or 3. The report marks a constraint as `met` only if its violation
is zero.
