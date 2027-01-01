# Guideline templates

The numbers below are the ones used in `src/weekplate/templates.py`. Food weights in the corpus are weights
as eaten; guideline weights of meat, fish and beans are raw or dry weights and are converted.
A dietitian has not reviewed these choices. [rules.md](rules.md) lists every enforced rule with its numbers.

## CN-2022 (Dietary Guidelines for Chinese Residents, 2022)

Amounts are for 18 to 64 years. From 65 years, the smaller amounts for older adults apply; they are listed below the table.

| Guideline | Template rule | Reason for the difference |
|---|---|---|
| 12 foods per day and 25 per week | the same: mean of the seven days at least 12, week at least 25, foods of 10 g or more | same |
| Kinds per day and week: grains, tubers and other beans 3 and 5; vegetables and fruit 4 and 10; meat, poultry, egg and seafood 3 and 5; soy foods, nuts and dairy 2 and 5 | the same, foods of 10 g or more | the daily numbers are means over the week, as in the guideline |
| All food classes | other beans, livestock meat and poultry at least once a week; the other classes have amounts of their own | the text of the guideline asks for all classes, not for a number |
| Vegetables at least 300 g/day (300 to 500 g), half dark | at least 300 g on every day, 2,100 to 3,500 g/week, at least half of the weekly amount dark green or red and orange | the share is kept for the week, not for each day |
| Fruit 200 to 350 g/day | at least 200 g on every day, 1,400 to 2,450 g/week | dried fruit counts with four times its weight, about the weight of the fresh fruit |
| Dairy equal to 300 to 500 g milk/day | at least 300 g on every day, 2,100 to 3,500 g/week of milk equivalent, see [exchange amounts](#exchange-amounts) | same |
| Fish 300 to 500 g/week (raw) or twice a week | 225 to 375 g cooked, or at least 2 meals with 30 g or more and at most 375 g | 0.75 g cooked per g raw (see below); 30 g per meal is ours |
| Poultry and livestock meat 300 to 500 g/week (raw) | 225 to 375 g cooked, together | 0.75 g cooked per g raw |
| Eggs 300 to 350 g/week | 300 to 350 g/week | same |
| Fish, poultry, egg and lean meat 120 to 200 g/day | no rule of its own | follows from the three weekly amounts, which add up to 129 to 193 g/day |
| Soybeans 105 to 175 g/week (dry) | 262.5 to 437.5 g/week cooked, soy foods only | 2.5 g cooked per g dry, soy foods by their [exchange amounts](#exchange-amounts) |
| Nuts 50 to 70 g/week | 50 to 70 g/week | same |
| Tubers 50 to 100 g/day | 350 to 700 g/week of potato, sweet potato, cassava and taro | weekly total |
| Cereals 200 to 300 g/day, of these whole grains and other beans 50 to 150 g/day | 1,400 to 2,100 g/week of grains and other beans, 350 to 1,050 g/week of whole grains and other beans, both dry and **estimated**, see [estimates](#dry-grain-and-added-sugar) | weekly totals; below 1,600 kcal the minimum falls with the energy target |
| Salt below 5 g/day | sodium 500 to 2,000 mg/day | 5 g salt is 2,000 mg sodium |
| Oil 25 to 30 g/day | not modelled | FNDDS has no cooking-oil field |
| Added sugar below 50 g/day | at most 350 g/week, **estimated**, see [estimates](#dry-grain-and-added-sugar); 175 g for weight loss and cardiometabolic health | weekly total; the guideline calls less than 25 g/day better, and the use of that number for two goals is ours |
| Trans fat below 2 g/day | not modelled | FNDDS has no such field |
| Little processed, smoked and cured meat | not modelled | the guideline gives no amount |
| No sugary drinks, alcohol below 15 g/day | no beverages except milk in the corpus | |
| Carbohydrate 50 to 65 %, protein 10 to 20 %, fat 20 to 30 % of energy | the same ranges on every day (muscle gain: carbohydrate from 45 %, protein 15 to 30 %) | |
| Breakfast 25 to 30 %, lunch 30 to 40 %, dinner 30 to 35 % of energy | the same; up to 15 % is left for snacks | the share of snacks is ours |

From 65 years: vegetables 2,100 to 3,150 g, fruit 1,400 to 2,100 g, tubers 350 to 525 g, grains 1,400 to 1,750 g, eggs 280 to 350 g, and fish and meat 210 to 262.5 g cooked each
(280 to 350 g raw) per week; protein 15 to 20 % of energy.

Upper bounds for food amounts grow with energy above 2,400 kcal, because the food pagoda covers 1,600 to 2,400 kcal. The upper limits
of a single day (1,000 g vegetables, 700 g fruit, 1,000 g dairy) are ours. A rule that a dietary exclusion makes impossible is dropped, and so is a
number of kinds over several groups if one of them is excluded.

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
| Added sugar below 10 % of energy | **not modelled**; instead at most 2 meals per week with a sweet dish, none for weight loss and cardiometabolic health (ours) |
| Dairy, nuts, whole-grain ounces | not modelled; at least 2 distinct whole grains |

## Exchange amounts

Dairy counts in grams of milk, and beans and soy foods count in cooked grams. The two templates use different factors for one gram of a food:

| Food | CN-2022 | US-DGA |
|---|---|---|
| Milk, yogurt, kefir | 1 | 1 |
| Milk powder | 8 | 8 |
| Ripened cheese | 10 | 5.8 |
| Processed cheese | 10 | 4.3 |
| Ricotta, cottage cheese | 2, 0.5 | 2, 0.5 |
| Cream, cream cheese | 0 | 0 |
| Cooked beans and lentils | 1 | 1 |
| Firm tofu and soybean curd | 0.86 | 1 |
| Soft tofu | 0.45 | 1 |
| Fried tofu | 1.14 | 1 |
| Roasted soybeans | 2.5 | 1 |
| Soy milk | 0.17 | 0 |

The Chinese guideline gives raw weights of meat and fish. The USDA Food Buying Guide for Child Nutrition Programs lists the cooked weight per raw weight of
each product: 0.70 to 0.76 for ground beef, 0.73 for chicken tenders, 0.70 for fish fillets, and 0.41 to 0.70 for boneless roasts and chops after trimming. Bognár
(2002, Bundesforschungsanstalt für Ernährung, BFE-R-02-03) gives 0.77 to 0.80 for fish fillets and about 0.6 to 0.85 for meat and poultry. From these yields we chose
one rounded value for all kinds, 0.75. It is not a value of the USDA for all meat, and it lies at the upper end of the yields for roasts. Eggs are counted without a factor.

The factors of CN-2022 follow the protein-based exchange amounts of the Chinese guideline: 50 g of dry soybeans equal 145 g of firm tofu, 280 g of soft tofu
or 110 g of dried tofu or 730 g of soy milk, and 100 g of milk equal 100 g of yogurt, 12.5 g of milk powder or 10 g of cheese. With 2.5 g cooked per g dry, 50 g of soybeans are 125 g, so
one gram of soft tofu counts as 125 / 280 = 0.45 g. Two choices are ours: fried tofu counts like dried tofu, and fresh cheeses keep the factors of US-DGA, because
the exchange amount fits ripened cheese only. The factors of US-DGA are the cup equivalents of that guideline. Milk equivalents do not depend on fat, and soy milk is not a dairy food in either template.

The code is in `chinese_equivalent`, `fresh_equivalent` and `milk_equivalent` (`src/weekplate/taxonomy.py`).

## Dry grain and added sugar

FNDDS lists neither the dry weight of grains nor added sugar. CN-2022 estimates both for every ingredient from its carbohydrate and
total sugars in SR Legacy (`dry_grain` and `added_sugar` in `src/weekplate/taxonomy.py`):

* **Dry grain** is the carbohydrate without sugars of rice, pasta, flour, bread, breakfast cereals and grain snacks, divided by 0.75, because
  100 g of dry rice, flour or oats hold about 66 to 80 g. One hundred grams of cooked rice give 37 g and of white bread 58 g. Starch, potato
  snacks and bean noodles are left out. Other beans count with 0.4 g dry per g cooked. Ready meals without a recipe count as no grain, so the amount of
  a plan is rather too low.
* **Added sugar** is zero in plain grains, fruit, vegetables, milk, nuts, beans, meat and fish. Sweetened or flavoured dairy, fruit, vegetables, beans and
  nuts keep the sugars of the plain food (5, 10, 5, 4 and 5 g per 100 g), and the rest counts as added. In all other products, such as sweets,
  baked goods and sauces, every sugar counts as added, so the amount is rather too high.
* A whole-grain product counts with all of its grain. Products that mix whole and refined flour are therefore too high.

The estimates have not been compared with measured values. US-DGA does not use them.

## Food groups

Every USDA ingredient has zero or more groups. The rules are in `food_groups` and `refine_groups`
(`src/weekplate/taxonomy.py`), the expected result for all ingredients is in `tests/food_groups.json`, and a test compares
the corpus with it. Decisions that are not obvious: oats, brown rice, bulgur, quinoa, barley and whole
wheat products named as whole grain are whole grains; butter, ice cream, cream topping and imitation cheese are not
dairy; juice, olives and jam are not fruit; dried fruit is a group of its own (`dried_fruit`, in grams of fresh fruit); dried egg counts four times and raw dry beans 2.5 times their weight; catsup, pickles, relish and onion rings are not vegetables; animal
fat, broth and gravy are not meat; meat analogues have no group. Mixed ingredients without a recipe ("third:" in the list)
count with one third of their weight as meat.

## Sweets and sugar

`is_sweet` in `src/weekplate/taxonomy.py` marks desserts, candy, sweet pastry, chocolate and other flavoured milk, bars and fruit in
syrup (group `sweets`, weight of the whole dish). US-DGA limits the meals with such a dish, CN-2022 limits estimated added sugar. Sweetened yogurt and canned fruit are not on the list. No rule limits total sugars, because
most of them come from fruit, milk and yogurt; the report lists them, and a warning `high_total_sugars` appears when they exceed
20 % of the energy target. Plans are not suitable for people with diabetes, whatever the goal of the profile.

## Both templates

* Energy target: Mifflin-St Jeor resting energy times activity, x 0.85 for weight loss and x 1.10 for
  muscle gain, limited to 1,400 to 3,200 kcal (a need more than 20 % outside is refused; the US rows start at 1,600 kcal, so lower targets use the 1,600 kcal row); daily range 90 to 110 %.
* Effect of the goals: `weight_loss` lowers energy and excludes sweets (US) or halves the limit of added sugar (CN); `muscle_gain` raises energy and protein and, for CN,
  widens the carbohydrate range; `cardiometabolic` does the same with sweets and added sugar and, for US, lowers sodium to 2,000 mg and fat to 30 % of
  energy. Under CN-2022 it differs from `maintain` only in added sugar, and that template has no limit on saturated fat.
* Vitamins and minerals other than sodium are not checked, and no rule limits the vegetables of one meal.
* Every dish can be scaled to 1.5 servings, and the role `main` follows the survey categories, so a plan can hold odd amounts,
  such as 300 g of ricotta or a bowl of soy nuts as the main dish.
* The bean rule reads dish names: tofu, soy nuts, soy noodles and other soy products are not counted, so they can stand next to a
  bean dish. Soy nuts and similar snacks count as a main dish made of legumes.
* Coconut is not a nut here: it stays available under `nut_allergy`.
* Protein 10 to 25 % of energy in US-DGA (CN-2022: see above), 15 to 30 % for muscle gain. Fibre at least 25 g/day (CN) or 14 g per
  1,000 kcal (US).
* Meals in US-DGA: breakfast 15 to 35 %, lunch and dinner 25 to 45 % each, snacks up to 20 % of the target energy (ours; CN-2022: see above). In both templates
  2 to 3 breakfast dishes, 2 to 4 for lunch and dinner, up to 2 snacks; portions 0.5 to 1.5 servings.
* Variety: a dish at most once a day and twice a week with a day between, near-duplicate names at most 3 times a
  week, one dish based on grain (pasta, rice, bread, cereal, sandwiches, pizza and similar) and one bean dish at most per meal.
  Potatoes and other tubers are not counted as grain, except bread and dough made from cassava.
* A dietary exclusion removes the rules it makes impossible (for example the seafood rules for
  `no_seafood`); the other rules stay. The planner does not replace the missing nutrients.
* Dishes never served: raw or uncooked meat, fish, shellfish and eggs, sushi with raw fish, and entries that
  are ingredients, sauces or parts of a dish (`NOT_SERVED` in `src/weekplate/taxonomy.py`).
