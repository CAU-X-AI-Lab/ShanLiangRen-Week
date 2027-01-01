# Compilers

Both compilers read Chinese requests and write the [typed constraints](constraints.md). Their output goes through the same validator,
which rejects anything that would relax the guideline. `plan(..., constraints=[...])` skips them.

## Rule-based compiler (`rules`, default)

It runs offline and knows 44 ingredients, 9 food groups and these sentence forms:

| Form | Example | Meaning |
|---|---|---|
| exclusion | `不吃牛肉` | no beef |
| with an exception | `这周不吃乳制品，酸奶可以`, `除了鸡肉别的肉都不要` | no dairy this week, yogurt is fine; no meat except chicken |
| number of days | `鸡蛋最多3天`, `一周吃两次鱼` | eggs on at most 3 days; fish twice a week |
| less or more | `米饭别太频繁`, `豆腐多一点` | rice not too often; more tofu |
| days and meals | `周一到周三`, `工作日中午`, `周二和周四吃鱼` | Monday to Wednesday; workday lunches; fish on Tuesday and Thursday |
| only or except on some days | `牛肉只在周末吃`, `工作日不吃鸡蛋，周末可以` | beef only at weekends; no eggs on workdays, fine at weekends |
| condition | `如果中午吃了X，晚上就别上Y` | if X at lunch, no Y at dinner |
| occasion | `带饭`, `请客`, `清淡`, `快手` | lunch box, guests, light, quick; also meals shared with children or old people |

A clause is accepted only if every word in it is known. All other clauses come back as questions, among them:

* pairs of days and meals (`周一中午和周二晚上`) and requirements whose days are unclear (`周五晚上请客，不要牛肉`)
* sentences about the past, a habit or another week (`最近每天吃牛肉`, `这周不吃牛肉，下周不吃鱼`); `下周` alone names the planned week
* dish names such as `牛肉面`, because excluding a dish is not the same as excluding its ingredients
* foods outside the vocabulary, such as bread
* clauses with a listed term for an allergy, an illness or a pregnancy, which the software cannot check; the list cannot cover every wording

A bare count such as `牛肉一周一次` is read as a minimum. Amounts (`一个鸡蛋`) are not modelled and cause a warning. The choice between hard
and soft is described in [constraints.md](constraints.md#how-the-rule-based-compiler-chooses-the-strength).

Known words do not guarantee that their combination is read correctly, so check the `READ AS` lines of the output.

## Language model compiler (`llm`, experimental)

```bash
pip install ".[llm]"
export ANTHROPIC_API_KEY=...
weekplate compile --profile examples/profile.json --request "这周不吃牛肉。" --compiler llm
```

The request text and a summary of the profile (template, goal, exclusions, age, sex) are sent to the provider. To use another model,
pass `client=` with an object that has a `call(system, user)` method, see [api.md](api.md). The bundled client was tested with a
stub only.

## Accuracy

`python examples/score_compiler.py` compares the readings with the labels of synthetic requests.

| Requests | Compiler | Read exactly | Asked | Misread without a question |
|---|---|---|---|---|
| 100 test requests, blind | rule-based | 27 | 72 | 1 |
| the same, current version | rule-based | 29 | 70 | 1 |
| 150 development requests | rule-based | 57 | 93 | 0 |
| 100 test requests, blind | language model | 83 | 1 | 16 |
| the same, current version | language model | 88 | 2 | 10 |

The current versions were changed after the blind test, so their results on the test requests are not blind. Details are in
[examples/results](../examples/results/README.md).
