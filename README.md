# WeekPlate

[![test](https://github.com/CAU-X-AI-Lab/WeekPlate/actions/workflows/test.yml/badge.svg)](https://github.com/CAU-X-AI-Lab/WeekPlate/actions/workflows/test.yml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE.txt)
![python: 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)

WeekPlate plans breakfast, lunch, dinner and optional snacks for seven days. Every plan has to meet the daily and
weekly rules of a national dietary guideline as well as the requirements that a person states in a request, such as
"no beef this week, and lunch on workdays must fit in a lunch box".

> Research software. It gives no medical advice, and no dietitian has reviewed its plans. Do not use it for people with
> diabetes, in pregnancy or lactation, or to manage a food allergy.

## How it works

```mermaid
flowchart LR
  P[Profile] --> G[Guideline rules]
  Q[Request] --> C[Compiler] --> V[Validator] --> T[Typed constraints]
  V -. unclear parts .-> A[Questions]
  G --> M[Planner, all seven days in one model]
  T --> M --> K[Checker] --> O[Plan and report]
```

* The profile selects a guideline template (`CN-2022` or `US-DGA`) and an energy target. Its rules are fixed, and no request can relax them.
* A compiler turns the request into typed constraints. Anything it does not understand comes back as a question.
* The planner solves one mixed-integer program for the whole week with HiGHS. Hard constraints always hold. Soft ones are
  met in order of priority.
* The checker recomputes every rule and requirement from the finished plan without using the solver.

## Installation

Python 3.10 or later is needed. NumPy and SciPy are the only dependencies, and HiGHS comes with SciPy.

```bash
git clone https://github.com/CAU-X-AI-Lab/WeekPlate.git
cd WeekPlate
pip install .
```

`pip install ".[llm]"` adds the client for the optional language model compiler.

## Quick start

On the command line:

```bash
weekplate plan --profile examples/profile.json --request "这周不吃牛肉。工作日中午要带饭。" --out plan.json
```

The output starts with the reading of the request, followed by the seven days:

```text
status: ok (27.0 s)
READ AS   no beef (all week; hard)
READ AS   every dish portable (Mon/Tue/Wed/Thu/Fri, lunch; hard)
Mon
  breakfast    44 g  Egg omelet or scrambled egg, with potatoes and/or onions, fat added
  breakfast    75 g  Yogurt, almond milk
  breakfast   327 g  Grits, with cheese, no added fat
  lunch       118 g  Pork with chili and tomatoes
  lunch       375 g  Pasta with tomato-based sauce, poultry, and added vegetables, home recipe
  ...
```

Check the `READ AS` lines before you use a plan. The dishes can differ between machines, because the last solver stage
stops by time.

In Python, requirements can be given directly as typed constraints. This needs no Chinese text and is the most dependable way:

```python
from weekplate import Profile, WeekPlanner

planner = WeekPlanner()
requirements = [
    {"type": "exclusion", "target": {"kind": "ingredient", "value": "beef"}},
    {"type": "inclusion", "target": {"kind": "food_group", "value": "seafood"},
     "params": {"unit": "days", "min": 3}, "scope": {"meals": ["dinner"]}},
    {"type": "repetition_cap", "target": {"kind": "ingredient", "value": "chicken"},
     "params": {"unit": "days", "max": 2}, "strength": "soft", "priority": 2}]
result = planner.plan(Profile(sex="F", age=34, height_cm=163, weight_kg=62), constraints=requirements)

print(result.to_text())
result.report      # recomputed amounts, distinct foods, meals per week and requirements
result.questions   # parts of a request that need an answer
```

`planner.check_plan(profile, plan, constraints)` checks a plan from any other source, as long as its dishes are in the corpus.

## Documentation

| Page | Content |
|---|---|
| [Usage](docs/usage.md) | profile fields, status values, time limits, what to do when there is no plan |
| [Constraints](docs/constraints.md) | types and keys, strength, which dishes count as a food |
| [Compilers](docs/compilers.md) | supported Chinese sentences, the language model compiler, accuracy |
| [Python API](docs/api.md) | classes, results, adding a guideline |
| [Templates](docs/templates.md) and [rules](docs/rules.md) | how the two guidelines were turned into numbers, and every enforced rule |
| [Corpus](docs/corpus.md) | origin of the dish data, using your own dishes |
| [Experiments](docs/experiments.md) | commands for the experiments of the paper |

## Repository layout

| Folder | Content |
|---|---|
| `src/weekplate` | the source code, with the dish corpus and word lists in `assets` |
| `examples` | example scripts, the experiments of the paper and their archived results |
| `tests` | automated tests, run with `pytest` |
| `docs` | documentation |
| `scripts` | rebuilds the dish corpus from the public source data |

## Limitations

* Requests are read in Chinese. The rule-based compiler covers short, plain sentences and answers most others with a question.
* The dishes come from American survey data, and many are unfamiliar elsewhere. The planner knows little about which dishes go together.
* Exclusions search dish names, ingredient descriptions and nested recipes. They cannot see traces, brands or unlisted
  ingredients. There is no exclusion for gluten or soy.
* Vitamins and minerals other than sodium are not checked. Added sugar and the dry weight of grains are not in the data: CN-2022 estimates them, and US-DGA limits sweet dishes instead.

## Data

The corpus of 4,255 dishes is derived from FNDDS 2021-2023 and SR Legacy of the U.S. Department of Agriculture
([FoodData Central](https://fdc.nal.usda.gov/), public domain). Six dish attributes, such as portable, were
labelled by a language model (Claude Opus 5.5) and not checked by a person. The body data of 100 adults in `examples/data` come from the public
survey NHANES. The requests in `examples` are synthetic.

## Contributing

Bug reports and pull requests are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

[MIT](LICENSE.txt)
