# Guideline templates

The numbers below are the ones used in `slrweek/templates.py`. Food weights in the corpus are weights
as eaten; guideline weights of meat, fish and beans are raw or dry weights and are converted.
A dietitian has not reviewed these choices. [rules.md](rules.md) lists every enforced rule with its numbers.

## CN-2022 (Dietary Guidelines for Chinese Residents, 2022)

| Guideline | Template rule | Reason for the difference |
|---|---|---|
| 25 kinds of food per week | at least 25 distinct foods of 10 g or more | same |
| 12 kinds of food per day | not modelled | FNDDS dishes hold fewer ingredients than home recipes |
| Vegetables at least 300 g/day, half dark | 2,100 to 5,600 g/week, 1,050 g of it dark green or red and orange, 3 distinct dark-green foods | weekly total instead of a daily one |
| Fruit 200 to 350 g/day | 1,400 to 2,450 g/week, 4 distinct fresh, frozen or canned fruits | weekly total; dried fruit counts with four times its weight, about the weight of the fresh fruit |
| Dairy equal to 300 g milk/day | 2,100 to 4,900 g/week of milk equivalent | weekly total; upper bound is ours |
| Fish 300 to 500 g/week (raw) | 225 to 375 g cooked, at least 2 meals, 2 distinct foods | 0.75 g cooked per g raw |
| Poultry and livestock meat 300 to 500 g/week (raw) | 225 to 375 g cooked, together | 0.75 g cooked per g raw |
| Eggs 300 to 350 g/week | 300 to 350 g/week | same |
| Soybeans and nuts 25 to 35 g/day | beans and lentils of any kind at least 262.5 g/week cooked (15 g dry per day), nuts 50 to 70 g/week (the weekly amount that the guideline text gives for nuts) | **departs from the guideline**: it asks for soybeans and counts other beans with whole grains, but the American corpus has few soy dishes; 2.5 g cooked per g dry; the split is ours; soy milk is not counted, because it holds little soy per gram |
| Whole grains and pulses 50 to 150 g/day | at least 2 distinct whole grains per week | whole-grain grams of mixed dishes are unreliable in the corpus |
| Cereals 200 to 300 g/day, tubers 50 to 100 g/day | not modelled in grams; carbohydrate range below; potatoes, cassava, taro and sweet corn do not count as vegetables | same reason |
| Salt below 5 g/day | sodium 500 to 2,000 mg/day | 5 g salt is 2,000 mg sodium |
| Oil 25 to 30 g/day | not modelled | FNDDS has no cooking-oil field |
| Added sugar below 50 g/day | **not modelled**; instead at most 2 meals per week with a sweet dish, none for weight loss and cardiometabolic health | FNDDS has no added-sugar field; the limit on sweets is ours |
| Carbohydrate 50 to 65 %, fat 20 to 30 % of energy | the same daily ranges (45 to 65 % for muscle gain) | |

Upper bounds for meat, fish, eggs, nuts and fruit grow with energy above 2,400 kcal, because the food
pagoda covers 1,600 to 2,400 kcal.

## US-DGA (Dietary Guidelines for Americans 2020-2025, healthy US-style pattern)

The 2025-2030 edition replaced this one in January 2026. The older edition is used because it states
weekly amounts for vegetable subgroups and seafood by energy level. Do not present plans made with
this template as following the current US guideline.

| Guideline (Table A3-2, by energy level) | Template rule |
|---|---|
| Dark-green, red and orange vegetables, beans: cups per week | the same amounts in grams (85, 125, 170 g per cup; 85 g is a cup equivalent of raw leaves, so the amount is low for cooked greens, which weigh 130 to 180 g per cup), 3 distinct foods each of dark green and red and orange, 2 distinct beans |
| Vegetables and fruit: cups per day | the same amounts as weekly totals (125 and 150 g per cup), 4 distinct fruits; dried fruit is not counted towards the minimum, which is stricter than the guideline |
| Seafood 8 to 10 oz per week | the same amount, at most 900 g, at least 2 meals, 2 distinct foods |
| Starchy vegetables | potatoes, sweet corn, cassava and taro count towards total vegetables; sweet potato also counts as red and orange |
| Saturated fat below 10 % of energy | the same, as a weekly total |
| Sodium below 2,300 mg/day | the same (2,000 mg for `cardiometabolic`) |
| Added sugar below 10 % of energy | **not modelled**; the same limit on sweets as above |
| Dairy, nuts, whole-grain ounces | not modelled; at least 2 distinct whole grains |

## Food groups

Every USDA ingredient has zero or more groups. The rules are in `food_groups` and `refine_groups`
(`slrweek/taxonomy.py`), the expected result for all ingredients is in `tests/food_groups.json`, and a test compares
the corpus with it. Decisions that are not obvious: oats, brown rice, bulgur, quinoa, barley and whole
wheat products named as whole grain are whole grains; butter, ice cream, cream topping and imitation cheese are not
dairy; juice, olives and jam are not fruit; dried fruit is a group of its own (`dried_fruit`, in grams of fresh fruit); dried egg counts four times and raw dry beans 2.5 times their weight; catsup, pickles, relish and onion rings are not vegetables; animal
fat, broth and gravy are not meat; meat analogues have no group. Mixed ingredients without a recipe ("third:" in the list)
count with one third of their weight as meat.

## Sweets and sugar

`is_sweet` in `slrweek/taxonomy.py` marks desserts, candy, sweet pastry, chocolate and other flavoured milk, bars and fruit in
syrup (group `sweets`, weight of the whole dish). Sweetened yogurt and canned fruit are not on the list. No rule limits total sugars, because
most of them come from fruit, milk and yogurt; the report lists them, and a warning `high_total_sugars` appears when they exceed
20 % of the energy target. Plans are not suitable for people with diabetes, whatever the goal of the profile.

## Both templates

* Energy target: Mifflin-St Jeor resting energy times activity, x 0.85 for weight loss and x 1.10 for
  muscle gain, limited to 1,400 to 3,200 kcal (a need more than 20 % outside is refused; the US rows start at 1,600 kcal, so lower targets use the 1,600 kcal row); daily range 90 to 110 %.
* Effect of the goals: `weight_loss` lowers energy and excludes sweets; `muscle_gain` raises energy and protein and, for CN,
  widens the carbohydrate range; `cardiometabolic` excludes sweets and, for US, lowers sodium to 2,000 mg and fat to 30 % of
  energy. Under CN-2022 it differs from `maintain` only in the sweets, and that template has no limit on saturated fat.
* Vitamins and minerals other than sodium are not checked, and no rule limits the vegetables of one meal.
* Every dish can be scaled to 1.5 servings, and the role `main` follows the survey categories, so a plan can hold odd amounts,
  such as 300 g of ricotta or a bowl of soy nuts as the main dish.
* The bean rule reads dish names: tofu, soy nuts, soy noodles and other soy products are not counted, so they can stand next to a
  bean dish. Soy nuts and similar snacks count as a main dish made of legumes.
* Coconut is not a nut here: it stays available under `nut_allergy`.
* Protein 10 to 25 % of energy, 15 to 30 % for muscle gain. Fibre at least 25 g/day (CN) or 14 g per
  1,000 kcal (US).
* Meals: breakfast 15 to 35 %, lunch and dinner 25 to 45 % each, snacks up to 20 % of the target energy;
  2 to 3 breakfast dishes, 2 to 4 for lunch and dinner, up to 2 snacks; portions 0.5 to 1.5 servings.
* Variety: a dish at most once a day and twice a week with a day between, near-duplicate names at most 3 times a
  week, one dish based on grain (pasta, rice, bread, cereal, sandwiches, pizza and similar) and one bean dish at most per meal.
  Potatoes and other tubers are not counted as grain, except bread and dough made from cassava.
* A dietary exclusion removes the rules it makes impossible (for example the seafood rules for
  `no_seafood`); the other rules stay. The planner does not replace the missing nutrients.
* Dishes never served: raw or uncooked meat, fish, shellfish and eggs, sushi with raw fish, and entries that
  are ingredients, sauces or parts of a dish (`NOT_SERVED` in `slrweek/taxonomy.py`).
