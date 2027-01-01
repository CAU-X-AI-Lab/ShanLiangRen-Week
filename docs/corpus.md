# Using other dishes

`WeekPlanner(corpus=Corpus.load("my_corpus.json.gz"))` plans with another dish list. The file is gzipped JSON with one list entry
per dish in every field except `species_groups`:

| Field | Content per dish |
|---|---|
| `ids`, `names` | integer identifier and English name |
| `wweia` | category number of the US survey; used by some dish attributes, 0 if there is none |
| `roles` | `main`, `legume`, `staple`, `vegetable`, `fruit`, `dairy` or `snack` |
| `slot_mask` | four values, 1 if the dish suits breakfast, lunch, dinner, snack |
| `portion_g` | grams of one serving |
| `nutr` | per serving: energy (kcal), protein, fat, carbohydrate, fibre (g), sodium (mg), saturated fat, sugar (g) |
| `ingredients` | `{food: grams per serving}` |
| `group_g` | grams per serving in each group of `GROUPS` in `src/weekplate/corpus.py`; `sweets` holds the weight of the whole dish or 0. Dairy and legumes use the [factors of US-DGA](templates.md#exchange-amounts), and the planner converts them for CN-2022 with `Corpus.for_template`, which also fills `soy`, `other_beans`, `tuber`, `grain`, `grain_dry`, `whole_dry` and `added_sugar` |
| `estimates` | dry grain and added sugar per gram of an ingredient, see [templates.md](templates.md#dry-grain-and-added-sugar); CN-2022 finds no plan without it |
| `ing_text` | lower-case English descriptions of all ingredients and the name, separated by ` | ` |
| `ing_g` | grams of each description in `ing_text`; 0 for a name |

`species_groups` maps every food in `ingredients` to its groups. Its keys, and those of `ingredients`, must be
`species_key(description)` from `src/weekplate/taxonomy.py`; `food_groups` in `src/weekplate/taxonomy.py` proposes them from an
English description. Review the result: names mislead (eggplant is no egg). Exclusions and requests search `ing_text`, so foreign
dish names must be described in English or the word lists in `taxonomy.py` and `assets/dish_rules.json` extended. The six
subjective attributes (portable, generous and so on) come from a separate table in the format of `assets/dish_attributes.jsonl`,
passed as `WeekPlanner(corpus=..., labels="my_labels.jsonl")`. Without a table, requirements about them come back as questions.
