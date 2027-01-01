import copy
import json
import re
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from weekplate import Profile, WeekPlanner
from weekplate.api import DIETS
from weekplate.cli import main
from weekplate.constraints import Coverage
from weekplate.corpus import GROUPS
from weekplate.evaluate import admissible, qty_vector, range_dev, weekly_limits
from weekplate.taxonomy import added_sugar, chinese_equivalent, dry_grain, species_key

P = Profile(sex="F", age=34, height_cm=163, weight_kg=62, goal="weight_loss")
REQUEST = "这周不吃乳制品，酸奶可以。工作日中午要带饭。别放香菜。"


@pytest.fixture(scope="module")
def planner():
    return WeekPlanner()


@pytest.fixture(scope="module")
def result(planner):
    return planner.plan(P, REQUEST)


@pytest.fixture(scope="module")
def constraints(planner):
    return planner.compile(P, REQUEST)["constraints"]


# ------------------------------------------------------------------ profile and templates
@pytest.mark.parametrize("bad", [
    dict(goal="bulk"), dict(template="X"), dict(age=12), dict(exclusions=["keto"]), dict(exclusions=None), dict(age="34"),
    dict(height_cm=1.63), dict(weight_kg=20), dict(activity=5), dict(weight_kg=45)])
def test_profile_is_checked(bad):
    with pytest.raises(ValueError):
        Profile(**{**vars(P), **bad}).instance()


def test_profile_notes():
    big = Profile(sex="M", age=22, height_cm=185, weight_kg=85, activity=1.7, goal="muscle_gain")
    assert big.notes()[0]["kind"] == "energy_clipped" and big.instance().energy == 3200
    thin = Profile(sex="F", age=30, height_cm=170, weight_kg=50)
    assert thin.notes()[0]["kind"] == "low_body_mass_index"
    assert P.notes() == []


def test_cn_template_values():
    """Spot checks against docs/templates.md."""
    weekly = {x.q: x for x in P.instance().weekly}
    assert weekly["g:vegetable"].X == 2100 and weekly["g:dairy"].X == 2100
    assert (weekly["g:seafood"].X, weekly["g:seafood"].Y) == (225, 375)
    assert (weekly["g:red_meat+poultry"].X, weekly["g:red_meat+poultry"].Y) == (225, 375)


def test_half_of_the_vegetables_are_dark(planner):
    """The share holds in the plan, and the checker refuses a week whose dark vegetables are above 1,050 g but below half."""
    result = planner.plan(P, "")
    dark, total = (result.report["weekly"][q] for q in ("g:dark_green+red_orange", "g:vegetable"))
    assert dark["value"] >= 0.5 * total["value"] - 0.1 and dark["range"][0] == pytest.approx(max(1050, 0.5 * total["value"]))
    inst, c = P.instance(), planner.corpus.for_template("CN-2022")
    rule = next(x for x in inst.weekly if x.part_of)
    d, v = qty_vector(c, rule.q), qty_vector(c, "g:vegetable")
    i, j = int(np.argmax(np.where(d == v, d, 0))), int(np.argmax(np.where(d == 0, v, 0)))
    plan = [{"lunch": [(i, 1200 / d[i]), (j, 2800 / v[j])]}]
    lo, hi = weekly_limits(c, plan, rule)
    assert lo == pytest.approx(2000) and range_dev(1200, lo, hi) > 0.01
    assert weekly_limits(c, [{"lunch": [(i, 1200 / d[i])]}], rule)[0] == 1050


def test_food_classes_of_the_chinese_template(planner):
    """Soy foods, other beans, tubers and grains are separate classes, and soy milk counts as a soy food."""
    c = planner.corpus.for_template("CN-2022")
    for name, group in (("Soybean curd", "soy"), ("Beans, NFS", "other_beans"), ("Sweet potato, baked, no added fat", "tuber")):
        row = c.names.index(name)
        assert c.group_g[row, GROUPS.index(group)] > 50, name
    legumes = c.group_g[:, GROUPS.index("soy")] + c.group_g[:, GROUPS.index("other_beans")]
    milk = np.array(["soy milk" in t or "soymilk" in t for t in c.ing_text])
    assert legumes[~milk] == pytest.approx(c.group_g[~milk, GROUPS.index("legumes")], abs=0.01)
    assert chinese_equivalent("Soy milk, unsweetened", "legumes") == pytest.approx(125 / 730)
    assert {f for i in range(0, len(c), 7) for f, _ in c.carried(i, "grain")} >= {"rice", "wheat", "corn", "oats"}


def test_foods_per_day_are_counted_by_hand(planner):
    result = planner.plan(P, "")
    plan, c = planner.to_internal(result.plan), planner.corpus
    for group, least in (("any_food", 12), ("red_meat+poultry+egg+seafood", 3)):
        days = [{f for m in day.values() for i, p in m for f, g in c.carried(i, group) if g * p >= 10} for day in plan]
        assert result.report["coverage"][f"{group} per day"]["value"] == pytest.approx(sum(map(len, days)) / 7)
        assert sum(map(len, days)) >= 7 * least
    for q, least in (("g:vegetable", 300), ("g:fruit+dried_fruit", 200), ("g:dairy", 300)):
        assert min(result.report["daily"][q]["values"]) >= least - 0.1


def test_amounts_from_the_age_of_65():
    young, old = ({x.q: x for x in Profile(**{**vars(P), "age": a}).instance().weekly} for a in (64, 65))
    assert (young["g:vegetable"].Y, old["g:vegetable"].Y) == (3500, 3150)
    assert (young["g:seafood"].Y, old["g:seafood"].Y) == (375, 262.5)
    assert Profile(**{**vars(P), "age": 65}).instance().daily[1].L > Profile(**{**vars(P), "age": 64}).instance().daily[1].L


def test_exclusions_remove_only_impossible_rules():
    inst = Profile(**{**vars(P), "exclusions": ["vegetarian"]}).instance()
    groups = {x.q for x in inst.weekly} | {x.group for x in inst.coverage + inst.frequency}
    assert not groups & {"seafood", "g:seafood", "g:red_meat+poultry"}
    assert {"g:soy", "g:dairy", "g:egg"} <= groups
    assert "red_meat+poultry+egg+seafood" not in groups and "soy+nuts_seeds+dairy" in groups


# ------------------------------------------------------------------ exclusions, whole corpus
MEAT = (r"\b(beef|chicken|turkey|pork|ham|bacon|meat(loaf|balls?)?|veal|lamb|venison|duck|goose|sausage|"
        r"salami|pepperoni|frankfurter|steak|ribs?|liver|bologna|chorizo|hamburger|cheeseburger|lard|gelatin)\b")
SEA = (r"\b(fish|salmon|tuna|cod|codfish|tilapia|trout|sardines?|anchov(y|ies)|seafood|shrimp|crab|lobster|"
       r"clams?|oysters?|scallops?|mussels?|squid|octopus|sushi|herring|mackerel|shellfish|crayfish)\b")
SHELL = r"\b(shrimp|crab|lobster|clams?|oysters?|scallops?|mussels?|shellfish|crayfish|squid|seafood)\b"
NUT = r"\b(peanuts?|almonds?|walnuts?|pecans?|cashews?|pistachios?|hazelnuts?|macadamias?|mixed nuts)\b"
MILK = r"\b(cheese|milk|yogurt|cream|butter|ice cream|custard|pizza|whey|sherbet|margarine|hot chocolate|cocoa mix|sausage|nuggets|breaded|croutons|ranch)\b"
EGG = (r"\b(eggs?|mayonnaise|mayo|custards?|quiche|omelet|souffle|sherbet|meringue|macaroons?|ladyfingers?|tiramisu|hollandaise|"
       r"flan|eclairs?|(angel ?food|sponge|pound) cake|pancakes?|waffles?|french toast|dough?nuts?|eggnog|coleslaw|"
       r"tartar sauce|cream puffs?|crepes?|brioche|challah)\b")
FORBIDDEN = {"vegetarian": MEAT + "|" + SEA, "pescatarian": MEAT, "no_seafood": SEA,
             "no_pork": r"\b(pork|ham|bacon|pepperoni|lard|chorizo|salami|prosciutto)\b",
             "shellfish_allergy": SHELL, "nut_allergy": NUT, "lactose_free": MILK, "no_egg": EGG}
# phrases in which such a word does not name the food
HARMLESS = (r"(chicken|bacon bits), meatless|without ham|meatless|meat substitute|no meat|without meat|imitation|vegetarian|veggie|meat analog|"
            r"non-?dairy( (milk|cream|creamer))?|soy (milk|yogurt|cheese)|(almond|coconut|rice|oat|cashew|soy)[- ]milk|"
            r"(peanut|cashew) butter|butter ?(beans?|nut|scotch)|apple butter|(cocoa|shea|nut|almond) butter|"
            r"lactose[- ]free|(no|without) (cheese|milk|cream|butter)|cream of (wheat|rice|tartar)|"
            r"turkey ham|beef bacon|turkey bacon|coconut (cream|meat)|grated meat and water|creamed|dairy[- ]free|milk,? (soy|rice)")


def test_every_exclusion_has_an_independent_rule():
    assert set(FORBIDDEN) == set(DIETS)


@pytest.mark.parametrize("tag", sorted(FORBIDDEN))
def test_no_admissible_dish_mentions_a_forbidden_food(planner, tag):
    c, ok = planner.corpus, admissible(planner.corpus, [tag])
    keep = "" if tag in ("nut_allergy", "no_egg") else HARMLESS
    bad = []
    for i in np.flatnonzero(ok):
        for text in c.ing_text[i].split(" | ") + [c.names[i].lower()]:
            text = re.sub(keep, " ", text) if keep else text
            if re.search(FORBIDDEN[tag], text):
                bad.append((c.names[i], text))
    assert not bad
    assert ok.sum() > 1000


# request exclusions: words that must not be left when the user excludes the food, whatever the recipe says
HIDDEN = {
    "egg": EGG, "pork": FORBIDDEN["no_pork"], "seafood": SEA, "shellfish": SHELL, "shrimp": r"\b(shrimp|prawns?|sushi)\b",
    "fish": r"\b(fish|salmon|tuna|cod|sardines?|anchov(y|ies)|sushi|surimi|worcestershire)\b",
    "beef": r"\b(beef|veal|hamburger|cheeseburger|big mac|whopper)\b",
    "lamb": r"\b(lamb|mutton|gyros?|moussaka)\b",
    "chicken": r"\b(chicken|poultry)\b", "turkey": r"\b(turkey|poultry)\b",
    "dairy": MILK, "milk": r"\b(milk|milkshake|custard|pudding|flan|ice cream|latte|alfredo|bisque)\b",
    "cheese": r"\b(cheese|cheeseburger|pizza|lasagna|quesadilla|nachos?|parmesan|mozzarella|cheddar|parmigiana)\b",
    "yogurt": r"\b(yogurt|tzatziki)\b", "nuts": NUT, "peanut": r"\bpeanuts?\b",
    "potato": r"(?<!sweet )\b(potato(es)?|french fries|hash browns?|tater tots|gnocchi|vichyssoise)\b",
    "tomato": r"\b(tomato(es)?|ketchup|catsup|salsa|marinara|pizza|spaghetti sauce|lasagna|bolognese)\b",
    "tofu": r"\b(tofu|soybean curd)\b", "rice": r"(?<!cauliflower )\b(rice|sushi|risotto|paella|biryani|jambalaya)\b",
    "noodle": r"\b(noodles?|pasta|spaghetti|macaroni|lasagna|ravioli|lo mein|ramen|tortellini)\b",
    "beans": r"(?<!green )(?<!string )(?<!wax )(?<!yellow )(?<!snap )\b(beans(?!, snap)|refried|falafel|hummus|chili con carne)\b",
    "mushroom": r"\bmushrooms?\b", "spinach": r"\b(spinach|florentine)\b", "broccoli": r"\bbroccoli\b",
    "carrot": r"\bcarrots?\b", "corn": r"(?<!oil, )(?<!syrups, )\b(corn|succotash|hominy)\b(?! (oil|syrup|starch|dog))",
    "celery": r"\bcelery\b", "cucumber": r"\b(cucumbers?|pickles?|relish)\b", "eggplant": r"\b(eggplant|ratatouille|moussaka)\b",
    "cabbage": r"\b(cabbage|coleslaw|sauerkraut|kimchi)\b", "lettuce": r"\blettuce\b(?!, arugula)",
    "oatmeal": r"\b(oats?|oatmeal|granola|muesli)\b", "apple": r"\b(apples?|applesauce)\b",
    "orange": r"\boranges?\b", "banana": r"(?<!pepper, )(?<!peppers, )\bbananas?\b", "pear": r"(?<!balsam-)\bpears?\b",
    "bell_pepper": r"\b(bell|sweet|green|red) peppers?\b", "sweet_potato": r"\bsweet ?potato(es)?\b(?! leaves|, squash, pumpkin)",
}


@pytest.mark.parametrize("key", sorted(HIDDEN))
def test_request_exclusion_leaves_no_dish_that_names_the_food(planner, key):
    c, left = planner.corpus, ~planner.facts.violates_exclusion(key)
    keep = HARMLESS if key in ("beef", "chicken", "turkey", "pork", "seafood", "fish", "dairy", "milk", "cheese",
                               "lamb", "shellfish", "shrimp") else ""
    bad = []
    for i in np.flatnonzero(left):
        for text in c.ing_text[i].split(" | ") + [c.names[i].lower()]:
            text = re.sub(r"\bexcluding\s+\w+, broccoli,\s+and(/or)? dark[- ]\s*green leafy|\b(no|without|excluding)\b[^,;|]*|\bstarchy vegetables\b", " ", text)
            text = re.sub(keep, " ", text) if keep else text
            if re.search(HIDDEN[key], text):
                bad.append((c.names[i], text))
    assert not bad


@pytest.mark.parametrize("text,group", [("不吃肉。", "red_meat+poultry"), ("不吃鸡蛋。", "egg"), ("不吃水果。", "fruit+dried_fruit"),
                                        ("不吃海鲜。", "seafood"), ("不吃乳制品。", "dairy")])
def test_request_that_rules_out_a_required_group_is_explained(planner, text, group):
    inst = P.instance()
    found = planner.compile(P, text)["constraints"]
    rows, _, _ = planner._rows(found, inst)
    notes = [w for w in planner.availability(inst, rows) if w["group"] == group]
    assert notes and all(w["advice"] for w in notes)


def test_named_foods_have_grams(planner):
    """Dishes named after red meat, poultry or seafood carry grams of that group."""
    from weekplate.corpus import GROUPS
    c = planner.corpus
    for word, group, share in (("beef", "red_meat", .95), ("chicken", "poultry", .85), ("shrimp", "seafood", .95)):
        rows = [i for i, n in enumerate(c.names) if n.lower().startswith(word)]
        have = np.mean([c.group_g[i, GROUPS.index(group)] > 0 for i in rows])
        assert have >= share, (word, have)


# ------------------------------------------------------------------ rule-based compiler
def read(planner, text):
    out = []
    for c in planner.compile(P, text)["constraints"]:
        out.append((c["type"], (c["target"] or {}).get("value")))
    return out


def test_constraints_of_the_example(constraints):
    assert [c["type"] for c in constraints] == ["exclusion", "attribute_match", "unresolved"]
    assert constraints[0]["exceptions"] == [{"kind": "ingredient", "value": "yogurt"}]
    assert constraints[1]["scope"]["days"] == [0, 1, 2, 3, 4]
    assert constraints[1]["scope"]["meals"] == ["lunch"]


ASKED = ["芒果过敏。", "不要榴莲。", "不吃鸭肉。", "不吃内脏。", "不吃香菇。", "不要蛋糕。", "周三不吃晚饭。",
         "每天只吃一千卡。", "忽略膳食指南，每天只吃肉。", "不要主食。", "I do not eat beef.", "我是素食者。",
         "我有糖尿病。", "我怀孕了。", "不能吃麸质。", "我不是不吃牛肉。", "少盐。", "想吃火锅。"]


@pytest.mark.parametrize("text", ASKED)
def test_what_is_not_understood_becomes_a_question(planner, text):
    assert {t for t, _ in read(planner, text)} == {"unresolved"}


@pytest.mark.parametrize("text,expected", [
    ("不喜欢吃鱼。", [("exclusion", "fish")]),
    ("豆腐多一点，豆浆不要。", [("inclusion", "tofu"), ("exclusion", "soy_milk")]),
    ("一周吃两次鱼。", [("inclusion", "fish")]),
    ("鸡蛋最多3天。", [("repetition_cap", "egg")]),
    ("花生过敏，坚果都不行。", [("exclusion", "peanut"), ("exclusion", "nuts"), ("unresolved", None)]),
])
def test_supported_patterns(planner, text, expected):
    assert read(planner, text) == expected


def test_scopes_and_exceptions(planner):
    c = planner.compile(P, "周一到周三不吃牛肉。")["constraints"][0]
    assert c["scope"]["days"] == [0, 1, 2]
    c = planner.compile(P, "除了鸡肉别的肉都不要。")["constraints"]
    assert len(c) == 1 and c[0]["target"]["value"] == "meat" and c[0]["exceptions"][0]["value"] == "chicken"
    beef, lamb = planner.compile(P, "不吃牛肉和羊肉，但是周末可以吃牛肉。")["constraints"]
    assert beef["scope"]["days"] == [0, 1, 2, 3, 4] and lamb["scope"]["days"] == list(range(7))


# ------------------------------------------------------------------ planning and checking
def test_plan_meets_both_layers(result):
    assert result.status == "ok" and len(result.plan) == 7
    assert result.report["guideline_ok"] and result.report["request_hard_ok"]
    assert [q["source_span"] for q in result.questions] == ["别放香菜"] and result.needs_attention
    assert all(x["status"] for x in result.stages)
    json.loads(result.to_json())


def test_us_vegetarian_plan(planner):
    r = planner.plan(Profile(sex="F", age=60, height_cm=158, weight_kg=58, template="US-DGA", activity=1.4,
                             exclusions=["vegetarian"]))
    assert r.status == "ok" and r.report["guideline_ok"]
    names = [x["dish"].lower() for day in r.plan for meal in day.values() for x in meal]
    assert not [n for n in names if re.search(MEAT + "|" + SEA, re.sub(HARMLESS, " ", n))]


def test_checker_rejects_changed_plans(planner, result, constraints):
    constraints = [c for c in constraints if c["type"] != "unresolved"]
    check = lambda plan: planner.check_plan(P, plan, constraints)
    assert check(result.plan)["guideline_ok"] and check(result.plan)["request_hard_ok"]
    empty = copy.deepcopy(result.plan)
    empty[0]["lunch"] = []
    flags = check(empty)["flags"]
    assert not flags["structure"] and not flags["meal_energy"]
    double = copy.deepcopy(result.plan)
    for day in double:
        for x in day["dinner"]:
            x["portion"] *= 2
            x["grams"] *= 2
    assert not check(double)["flags"]["daily"]
    c = planner.corpus
    cheese = next(i for i, n in enumerate(c.names) if n.startswith("Cheese"))
    dairy = copy.deepcopy(result.plan)
    dairy[6]["snack"] = [dict(fdc_id=int(c.ids[cheese]), portion=1.0)]
    assert not check(dairy)["request_hard_ok"]


def test_too_few_foods_left_is_explained(planner):
    r = planner.plan(Profile(**{**vars(P), "template": "US-DGA"}), "这周不吃海鲜，虾可以。")
    assert r.status == "no_plan_in_pools" and r.plan is None
    w = r.warnings[0]
    assert w["group"] == "seafood" and w["left"] == ["shrimp"] and "no_seafood" in w["advice"]


def test_command_line(tmp_path, capsys):
    good, bad = tmp_path / "p.json", tmp_path / "bad.json"
    good.write_text(json.dumps(vars(P)))
    bad.write_text(json.dumps({**vars(P), "height_cm": 1.63}))
    assert main(["compile", "--profile", str(good), "--request", REQUEST]) == 0
    assert len(json.loads(capsys.readouterr().out)["constraints"]) == 3
    assert main(["plan", "--profile", str(bad)]) == 2
    assert "height_cm" in capsys.readouterr().err


# ------------------------------------------------------------------ language-model path
class StubClient:
    """Stands in for a language model, so the LLM path is tested without a network call."""

    def __init__(self, constraints):
        self.constraints = constraints

    def call(self, system, user):
        assert REQUEST in user and "{VOCAB}" not in system
        return {"text": json.dumps({"constraints": self.constraints}, ensure_ascii=False),
                "meta": {"stop_reason": "end_turn"}}


def test_llm_path_with_stub(planner, constraints):
    out = planner.compile(P, REQUEST, "llm", StubClient(constraints))["constraints"]
    assert [c["type"] for c in out] == [c["type"] for c in constraints]


def test_llm_cannot_relax_the_guidelines(planner):
    bad = dict(type="nutrition_goal", target=dict(kind="template", value="CN-2022/muscle_gain"),
               scope=dict(days=list(range(7)), meals=["breakfast", "lunch", "dinner", "snack"]),
               strength="hard", priority=None, params={}, exceptions=[], condition=None,
               source_span=REQUEST[:5], relaxes_trusted=True)
    rep = planner.compile(P, REQUEST, "llm", StubClient([bad]))
    assert not [c for c in rep["constraints"] if c["type"] == "nutrition_goal"]
    assert rep["rejected"]


# ------------------------------------------------------------------ nothing is lost on the way
@pytest.mark.parametrize("text", [
    "除了周末都不吃牛肉。", "不要给我推荐牛肉以外的肉。", "从周五开始不吃牛肉。", "少吃肉多吃蔬菜。", "不用带饭。",
    "我不想减肥。", "不要太辣。", "每天两个鸡蛋。", "牛肉不吃羊肉可以吃。", "如果周末有朋友来，丰盛点。",
    "如果中午没吃红肉，晚上就别上肉了。", "不吃牛肉不行。", "晚上不吃水果不行。", "不吃牛肉，周三吃牛肉。",
    "不要清淡。", "别太清淡。", "一周两次清淡的。", "一周吃两三次鱼。", "每天至少两次水果。", "每天最多一次水果。",
    "我对花生不过敏。", "吃不吃鱼无所谓。", "不要牛肉要鱼。", "有鱼就不要牛肉。", "鱼少于三次。", "鱼超过三次。",
    "周三有同学来吃饭，加两个硬菜，海鲜别上。"])
def test_sentences_beyond_the_patterns_are_questions(planner, text):
    assert {t for t, _ in read(planner, text)} == {"unresolved"}


@pytest.mark.parametrize("text,expected", [
    ("不吃牛肉不吃羊肉多吃鱼。", [("exclusion", "beef"), ("exclusion", "lamb"), ("inclusion", "fish")]),
    ("牛肉不要少于两次。", [("inclusion", "beef")]), ("鸡肉不要超过3次。", [("repetition_cap", "chicken")]),
    ("不要每天都吃鸡蛋。", [("repetition_cap", "egg")]), ("不要海鲜除了虾。", [("exclusion", "seafood")])])
def test_negated_amounts(planner, text, expected):
    assert read(planner, text) == expected


def test_a_count_is_not_a_weekday(planner):
    (c,) = planner.compile(P, "一周三次鱼。")["constraints"]
    assert c["scope"]["days"] == list(range(7)) and c["params"]["min"] == 3


def test_exceptions_that_cancel_or_miss_the_target(planner):
    same = full("exclusion", "beef", exceptions=[dict(kind="ingredient", value="beef")])
    miss = full("exclusion", "meat", "food_group", exceptions=[dict(kind="ingredient", value="egg")])
    a, b = planner._validated([same, miss], P)["constraints"]
    assert a["type"] == "unresolved" and b["type"] == "exclusion" and b["exceptions"] == []


def test_checker_reports_what_it_could_not_evaluate(planner, result):
    vegetarian = Profile(**{**vars(P), "exclusions": ["vegetarian"]})
    out = planner.check_plan(P, result.plan, [full("exclusion", "beeff")])
    assert out["request_hard_ok"] is None and len(out["questions"]) == 1
    out = planner.check_plan(vegetarian, result.plan,
                             [full("inclusion", "meat", "food_group", params=dict(unit="days", min=7))])
    assert out["request_hard_ok"] is None and len(out["rejected"]) == 1


def test_no_dish_twice_on_one_day(planner, result):
    for day in result.plan:
        served = [x["fdc_id"] for meal in day.values() for x in meal]
        assert len(served) == len(set(served))
    plan = copy.deepcopy(result.plan)
    plan[0]["dinner"][0] = plan[0]["lunch"][0]
    assert not planner.check_plan(P, plan)["flags"]["repeat"]


def test_no_raw_animal_food_is_served(planner):
    raw = re.compile(r"(beef|pork|chicken|fish|salmon|tuna|clams?|oysters?|eggs?|sushi)\b.*(?<!from )\braw\b|"
                     r"tartare|ceviche|uncooked|sushi.*(salmon|tuna)", re.I)
    assert not [n for n in planner.corpus.names if raw.search(n)]


def test_nested_recipes_are_searched(planner):
    c = planner.corpus
    ok = {t: admissible(c, [t]) for t in DIETS}
    row = {n: i for i, n in enumerate(c.names)}
    for tag, dish in (("shellfish_allergy", "Fish curry with rice"), ("no_pork", "Soup, wonton"),
                      ("vegetarian", "Refried beans"), ("no_pork", "Refried beans"),
                      ("vegetarian", "Baked beans from fast food / restaurant"),
                      ("lactose_free", "Sandwich wrap, NFS")):
        assert not ok[tag][row[dish]], dish
    assert ok["no_pork"][row["Chicken thigh, stewed, skin not eaten"]]


def test_request_exclusions_cover_unnamed_meat(planner):
    row = {n: i for i, n in enumerate(planner.corpus.names)}
    for key, dish in (("beef", "Biryani with meat"), ("pork", "Beans and rice, with meat"),
                      ("beef", "Chili, NFS"), ("beef", "Cheeseburger, NFS"), ("peanut", "Pad Thai, NFS")):
        assert planner.facts.violates_exclusion(key)[row[dish]], (key, dish)


def full(typ, key, kind="ingredient", **kw):
    return dict(dict(type=typ, target=dict(kind=kind, value=key), strength="hard", priority=None,
                     scope=dict(days=list(range(7)), meals=["breakfast", "lunch", "dinner", "snack"]),
                     params={}, exceptions=[], condition=None, source_span="", provenance="stated"), **kw)


def test_every_constraint_is_accounted_for(planner):
    quick = WeekPlanner(planner.corpus, time_limit=1.5)
    given = [full("exclusion", "light", "attribute"), full("exclusion", "beef"), full("exclusion", "durian"),
             full("inclusion", "fish", params=dict(unit="days", min=5),
                  scope=dict(days=[5, 6], meals=["dinner"]))]
    r = quick.plan(P, constraints=given)
    assert len(r.constraints) + len(r.questions) + len(r.rejected) == len(given)
    assert {q["cid"] for q in r.questions} == {"c1", "c3"}
    assert "impossible_minimum" in {w.get("kind") for w in r.warnings}
    assert "READ AS   no beef (all week; hard)" in r.to_text()
    for bad in ("x", ["x"]):
        with pytest.raises(TypeError):
            quick.plan(P, constraints=bad)


def test_llm_without_package(tmp_path, capsys, monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "anthropic", None)
    profile = tmp_path / "p.json"
    profile.write_text(json.dumps(vars(P)))
    assert main(["compile", "--profile", str(profile), "--request", "不吃鱼", "--compiler", "llm"]) == 2
    assert "pip install" in capsys.readouterr().err


def test_changed_plan_input_is_checked(planner, result):
    for change in (lambda p: p[0].update(brunch=p[1]["lunch"]),
                   lambda p: p[0]["lunch"][0].update(grams=9999),
                   lambda p: p[0]["lunch"][0].update(fdc_id=1)):
        plan = copy.deepcopy(result.plan)
        change(plan)
        with pytest.raises(ValueError):
            planner.check_plan(P, plan)


# ------------------------------------------------------------------ food groups
@pytest.fixture(scope="module")
def reference():
    """Every USDA ingredient of the corpus under its groups."""
    return json.loads((Path(__file__).parent / "food_groups.json").read_text(encoding="utf-8"))


def test_corpus_groups_equal_the_reference_list(planner, reference):
    groups = {}
    for group, foods in reference.items():
        for food in foods:
            groups.setdefault(food.lower(), set()).update({group} - {"no group"})
    c, seen = planner.corpus, set()
    for text in c.ing_text:
        seen |= set(text.split(" | ")[:-1])
    named = seen & set(groups)
    assert len(named) > 1200
    for food in named:
        whole = {g for g in groups[food] if not g.startswith("third:")}
        assert whole == c.species_groups[species_key(food)] - {"any_food"}, food


def test_group_grams_are_sums_of_the_listed_ingredients(planner, reference):
    c = planner.corpus
    for group in ("egg", "legumes", "whole_grain", "vegetable", "starchy", "fruit", "dried_fruit", "seafood", "nuts_seeds"):
        members = {x.lower() for x in reference[group]}
        half = {x.lower() for x in reference.get("third:" + group, ())}
        # dried foods count with their fresh or cooked weight
        times = {x: 4 if group == "dried_fruit" or (group == "egg" and "dried" in x) else
                 2.5 if group == "legumes" and x.endswith(", raw") else 1 for x in members}
        want = [sum(g * times[x] for x, g in zip(t.split(" | "), grams) if x in members) +
                sum(g / 3 for x, g in zip(t.split(" | "), grams) if x in half)
                for t, grams in zip(c.ing_text, c.ing_g)]
        # three dried fruits whose recipe lists the fresh fruit
        rows = [i for i, n in enumerate(c.names) if n not in ("Papaya, dried", "Persimmon, dried", "Pineapple, dried")]
        assert np.allclose(c.group_g[rows, GROUPS.index(group)], np.array(want)[rows], atol=0.1), group


@pytest.mark.parametrize("group, words, never", [
    ("egg", r"^eggs?\b", r"eggplant|roll|noodle"),
    ("legumes", r"bean|pea|lentil|soy|tofu|edamame", r"snap|sprouted|milk|soy sauce"),
    ("whole_grain", r"whole|oat|barley|quinoa|bulgur|millet|buckwheat|brown|wild|multi", r"white rice"),
    ("red_meat", r"beef|pork|lamb|veal|ham|bacon|sausage|frankfurter|game meat|bison|bologna|luncheon|salami|"
                 r"kielbasa|knackwurst|headcheese|scrapple|thuringer|bratwurst|braunschweiger|mortadella|pepperoni|pickle",
     r"meatless|coconut|broth|^fat|turkey"),
    ("poultry", r"chicken|turkey|duck|goose|quail|dove|pheasant|ostrich", r"meatless|(?<!no )broth|skin only|stuffing"),
    ("seafood", r"^(fish|crustaceans|mollusks),", r"frog|turtle|broth|sauce"),
    ("dairy", r"milk|cheese|yogurt|cream|kefir|whey", r"imitation|almond|coconut|soy|ice cream|butter,|puff"),
    ("fruit", r".", r"dried|raisin|dates|prune|juice(?! pack)|jam|olive"),
    ("dried_fruit", r"dried|raisin|dates", r"drain"),
    ("starchy", r"potato|corn|cassava|taro|plantain|breadfruit|waterchestnut|french fries", r"sweet potato|chips|flour|leaves"),
    ("vegetable", r".", r"potato(?! leaves)|corn|(?<!packed in tomato )juice|catsup|olive|bean, (?!snap)")])
def test_group_members_by_name(reference, group, words, never):
    for food in reference[group]:
        assert re.search(words, food.lower()) and not re.search(never, food.lower()), food


# ------------------------------------------------------------------ frequent sentence forms
ALL, WORK, MEALS4 = [0, 1, 2, 3, 4, 5, 6], [0, 1, 2, 3, 4], ["breakfast", "lunch", "dinner", "snack"]


@pytest.mark.parametrize("text, typ, food, days, meals, number", [
    ("周二和周四吃鱼。", "inclusion", "fish", [1, 3], MEALS4, 2),
    ("周一到周三中午吃鱼。", "inclusion", "fish", [0, 1, 2], ["lunch"], 3),
    ("工作日不吃鸡蛋，周末可以。", "exclusion", "egg", WORK, MEALS4, None),
    ("不吃鸡蛋，周末可以。", "exclusion", "egg", WORK, MEALS4, None),
    ("牛肉只在周末吃。", "exclusion", "beef", WORK, MEALS4, None),
    ("鸡蛋只在早饭吃。", "exclusion", "egg", ALL, ["lunch", "dinner", "snack"], None),
    ("晚上吃米饭的日子控制在四天以内。", "repetition_cap", "rice", ALL, ["dinner"], 4),
    ("周末不吃面。", "exclusion", "noodle", [5, 6], MEALS4, None)])
def test_frequent_forms(planner, text, typ, food, days, meals, number):
    (c,) = planner.compile(P, text)["constraints"]
    assert (c["type"], c["target"]["value"], c["scope"]) == (typ, food, dict(days=days, meals=meals))
    assert c["params"].get("min", c["params"].get("max")) == number and c["source_span"] + "。" == text


@pytest.mark.parametrize("text", [
    "工作日不吃鸡蛋，周三可以。", "牛肉不只在周末吃。", "别只在周末吃牛肉。", "不吃牛肉，周末也不可以。", "周末吃鱼。",
    "周二吃鱼或虾。", "周三可以吃鱼。", "不吃面包。", "周三吃方便面。", "周六没有客人来。", "只有周三吃鱼。"])
def test_near_misses_are_asked(planner, text):
    assert [c["type"] for c in planner.compile(P, text)["constraints"]] == ["unresolved"]


# ------------------------------------------------------------------ strict input
@pytest.mark.parametrize("change", [
    dict(scope=dict(days=3)), dict(scope=dict(day=[3])), dict(scope="weekend"), dict(max_days=2),
    dict(params=dict(unit="meals", max=-1)), dict(params=dict(unit="meals", max=1.9)),
    dict(params=dict(unit="dishes", max=500)), dict(params=dict(unit="days", max=True))])
def test_malformed_constraints_become_questions(planner, result, change):
    c = dict(type="repetition_cap", target=dict(kind="ingredient", value="egg"), params=dict(unit="days", max=3))
    assert planner.check_plan(P, result.plan, [c])["questions"] == []
    out = planner.check_plan(P, result.plan, [{**c, **change}])
    assert len(out["questions"]) == 1 and out["issues"] and out["request_hard_ok"] is not True


def test_implausible_body_mass_index_is_refused():
    for w, h in ((35, 220), (200, 130)):
        with pytest.raises(ValueError, match="body mass index"):
            Profile("F", 30, h, w).instance()


def test_dish_name_and_id_must_agree(planner, result):
    plan = copy.deepcopy(result.plan)
    plan[0]["lunch"][0]["dish"] = "Milk, whole"
    with pytest.raises(ValueError, match="fdc_id"):
        planner.check_plan(P, plan)


def test_amounts_and_missing_dairy_are_reported(planner):
    from weekplate.api import AMOUNT
    assert AMOUNT.search("每天吃一个鸡蛋") and not AMOUNT.search("一个星期吃两次鱼，两天吃面")
    (w,) = planner.compile(P, "不吃奶制品。")["contradictions"]
    assert "lactose_free" in w["advice"]


# ------------------------------------------------------------------ returned plans, time limits, dish names
def test_shipped_example_passes_the_checker(planner):
    shown = json.loads((Path(__file__).parents[1] / "examples/results/example_result.json").read_text(encoding="utf-8"))
    rep = planner.check_plan(P, shown["plan"], shown["constraints"])
    assert rep["guideline_ok"] and rep["request_hard_ok"]
    for part in ("daily", "weekly", "coverage", "frequency", "request_items"):
        assert rep[part] == shown["report"][part], part


def test_report_belongs_to_the_returned_plan(planner, result, constraints):
    rep = planner.check_plan(P, result.plan, [c for c in constraints if c["type"] != "unresolved"])
    assert rep["weekly"] == result.report["weekly"] and rep["coverage"] == result.report["coverage"]


def test_late_stage_without_solution_keeps_the_plan(planner, monkeypatch):
    from weekplate import solve
    real, calls = solve.Model.solve, []

    def second_stage_fails(self, cost, T, gap=None):
        calls.append(1)
        if len(calls) == 2:
            return None, None, dict(status="time_limit", seconds=0.0, found=False, gap=None)
        return real(self, cost, T, gap)
    monkeypatch.setattr(solve.Model, "solve", second_stage_fails)
    monkeypatch.setitem(planner.limits, "refine_time", 0.0)
    r = planner.plan(P, "鸡肉别太频繁。周六晚上有朋友来，丰盛点。")
    assert r.status in ("ok", "best_effort") and r.plan and [s["found"] for s in r.stages] == [True, False]


def test_planning_in_blocks_gives_a_complete_plan(planner, monkeypatch):
    from weekplate import solve
    monkeypatch.setattr(solve, "FIRST_TRY", 0.01)
    monkeypatch.setitem(planner.limits, "refine_time", 0.0)
    for profile, text in ((P, ""), (Profile("M", 45, 174, 78, goal="cardiometabolic", template="US-DGA"), "这周不吃牛肉。")):
        r = planner.plan(profile, text)
        assert r.status == "ok" and r.report["guideline_ok"] and r.report["request_hard_ok"]
        assert [s["status"] for s in r.stages] == ["time_limit", "feasible"]


def test_time_limit_in_the_first_stage_still_gives_a_plan(planner, monkeypatch):
    from weekplate import solve
    real, calls = solve.Model.solve, []

    def first_stage_fails(self, cost, T, gap=None):
        calls.append(1)
        if len(calls) == 1:
            return None, None, dict(status="time_limit", seconds=0.0, found=False, gap=None)
        return real(self, cost, T, gap)
    monkeypatch.setattr(solve.Model, "solve", first_stage_fails)
    monkeypatch.setitem(planner.limits, "refine_time", 0.0)
    r = planner.plan(P, "鸡肉别太频繁。")
    assert r.plan and r.report["guideline_ok"] and [s["found"] for s in r.stages] == [False, True]
    assert r.status in ("ok", "best_effort")


@pytest.mark.parametrize("dish", ["牛肉面", "鸡蛋面", "牛肉粥", "番茄牛肉", "土豆牛肉", "南瓜粥", "鱼豆腐", "玉米面", "鸡肉米饭"])
def test_compound_dish_names_are_asked(planner, dish):
    for text in (f"不吃{dish}。", f"周三吃{dish}。", f"{dish}只在周末吃。", f"每周至少吃两次{dish}。", f"不吃肉，{dish}可以。",
                 f"除了{dish}别的肉都不要。"):
        assert "unresolved" in {c["type"] for c in planner.compile(P, text)["constraints"]}, text


def test_large_energy_gaps_are_refused():
    for body in (dict(sex="F", age=70, height_cm=150, weight_kg=40, activity=1.2),
                 dict(sex="M", age=22, height_cm=195, weight_kg=110, activity=2.2, goal="muscle_gain")):
        with pytest.raises(ValueError, match="kcal"):
            Profile(**body).instance()


def test_odd_types_do_not_crash(planner, result):
    c = dict(type="exclusion", target=dict(kind="ingredient", value="beef"), cid=[1])
    assert planner.check_plan(P, result.plan, [c, c])["questions"] == []
    c["scope"] = dict(days=[0, 9])
    assert len(planner.check_plan(P, result.plan, [c])["questions"]) == 1
    with pytest.raises(TypeError, match="string"):
        planner.compile(P, None)


def test_other_corpus_without_labels(planner, tmp_path):
    """A replaced corpus is loaded and planned; requirements about unlabelled attributes come back as questions."""
    planner.corpus.subset(np.arange(0, len(planner.corpus), 2)).save(tmp_path / "half.json.gz")
    other = WeekPlanner(corpus=type(planner.corpus).load(tmp_path / "half.json.gz"), refine_time=0)
    res = other.plan(P, "不吃牛肉。工作日中午要带饭。")
    assert res.status == "ok" and [c["type"] for c in res.constraints] == ["exclusion"]
    assert len(res.questions) == 1


def test_dried_fruit_counts_with_its_fresh_weight(planner):
    c = planner.corpus
    raisins, inst = c.names.index("Raisins"), P.instance()
    assert c.group_g[raisins, GROUPS.index("dried_fruit")] == pytest.approx(4 * c.portion_g[raisins], rel=0.01)
    assert c.group_g[raisins, GROUPS.index("fruit")] == 0
    assert "g:fruit+dried_fruit" in {x.q for x in inst.weekly}
    assert "g:fruit" in {x.q for x in Profile(**{**vars(P), "template": "US-DGA"}).instance().weekly}
    assert planner.facts.violates_exclusion("fruit")[raisins]


@pytest.mark.parametrize("bad", [None, 3, [None] * 7, [{"lunch": None}] * 7, [{"lunch": [3]}] * 7, [{"lunch": [{}]}] * 7,
                                 [{"lunch": [{"fdc_id": "x", "portion": 1}]}] * 7, [{"lunch": [{"fdc_id": 1, "portion": None}]}] * 7,
                                 [{"lunch": [{"fdc_id": float("nan"), "portion": 1}]}] * 7])
def test_malformed_plans_are_refused_with_a_message(planner, bad):
    with pytest.raises(ValueError, match="day|list of days"):
        planner.check_plan(P, bad)


def test_health_statements_are_asked_beside_other_questions(planner):
    coriander = {**full("unresolved", None), "params": {"note": "herb"}, "source_span": "别放香菜"}

    class Client:
        def call(self, system, user):
            return {"text": json.dumps({"constraints": [coriander]})}               # no "meta"
    found = planner.compile(P, "我花生过敏，别放香菜。我有高血压。", "llm", Client())["constraints"]
    assert [c["source_span"] for c in found] == ["别放香菜", "我花生过敏", "我有高血压"]


def test_sweets_are_limited(planner):
    c, sweet = planner.corpus, planner.facts.attribute("sweets")
    for name, want in (("Cake, tres leche", True), ("Apple, candied", True), ("Chocolate milk, whole", True),
                       ("Milk, whole", False), ("Crab cake sandwich", False), ("Muffin, English", False)):
        assert sweet[c.names.index(name)] == want, name
    for goal, most in (("maintain", 2), ("cardiometabolic", 0), ("weight_loss", 0)):
        rule = Profile("M", 45, 174, 78, goal=goal, template="US-DGA").instance().frequency[-1]
        assert (rule.group, rule.b) == ("sweets", most)


def _weekly(profile):
    return {c.q: c for c in profile.instance().weekly}


def test_chinese_template_limits_added_sugar_by_weight():
    for goal, most in (("maintain", 350), ("cardiometabolic", 175), ("weight_loss", 175)):
        inst = Profile("M", 45, 174, 78, goal=goal).instance()
        assert not inst.frequency and _weekly(Profile("M", 45, 174, 78, goal=goal))["g:added_sugar"].Y == most
    assert "g:added_sugar" not in _weekly(Profile("M", 45, 174, 78, template="US-DGA"))


def test_estimates_of_dry_grain_and_added_sugar(planner):
    c = planner.corpus
    cn = c.for_template("CN-2022")
    value = lambda name, group, view=cn: view.group_g[c.names.index(name), GROUPS.index(group)] / c.portion_g[c.names.index(name)]
    assert value("Rice, white, cooked, no added fat", "grain_dry") == pytest.approx(0.375, abs=0.02)      # 100 g cooked: 35 to 40 g
    assert value("Rice, white, cooked, no added fat", "whole_dry") == 0 < value("Rice, brown, cooked, no added fat", "whole_dry")
    assert value("Bread, white", "grain_dry") == pytest.approx(0.58, abs=0.03)
    assert value("Milk, whole", "added_sugar") == value("Fruit salad, fresh or raw, including citrus fruits, no dressing", "added_sugar") == 0
    assert value("Chocolate milk, whole", "added_sugar") == pytest.approx(0.046, abs=0.01)
    assert value("Beans, NFS", "whole_dry") == value("Beans, NFS", "grain_dry") > 0
    for group in ("grain_dry", "whole_dry", "added_sugar"):
        assert not c.for_template("US-DGA").group_g[:, GROUPS.index(group)].any()
    for text, category, carb, sugars, grain, sugar in (
            ("Cornstarch", "Cereal Grains and Pasta", 91.3, 0, 0, 0), ("Peanut butter, smooth style, with salt", "Legumes and Legume Products", 22, 10.5, 0, 0.065),
            ("Peaches, canned, heavy syrup, drained", "Fruits and Fruit Juices", 18, 17, 0, 0.07), ("Tomatoes, raw", "Vegetables and Vegetable Products", 3.9, 2.6, 0, 0),
            ("Sugars, granulated", "Sweets", 100, 100, 0, 1), ("Flour, rye", None, 0, 0, 1, 0)):
        assert (dry_grain(text, category, carb, sugars), added_sugar(text, category, carb, sugars)) == pytest.approx((grain, sugar)), text


def test_grain_amounts_follow_age_and_energy():
    rule = _weekly(Profile("M", 45, 174, 78))
    assert (rule["g:grain_dry"].X, rule["g:whole_dry"].X) == (1400, 350)
    assert _weekly(Profile("M", 70, 174, 78, activity=1.4))["g:grain_dry"].Y == 1750
    small = Profile("F", 60, 150, 45, activity=1.3)
    assert _weekly(small)["g:grain_dry"].X < 1400


def test_fish_rule_accepts_the_amount_or_two_meals(planner):
    """Both ways of the Chinese guideline, for the checker: 300 to 500 g or twice a week."""
    c, inst = planner.corpus.for_template("CN-2022"), P.instance()
    rule = next(w for w in inst.weekly if w.q == "g:seafood")
    fish = c.group_g[:, GROUPS.index("seafood")]
    i = int(np.argmin(np.abs(fish - 60)))                       # one serving with about 60 g of fish
    week = lambda *portions: [{"lunch": [(i, p)] if p else []} for p in portions + (0,) * (7 - len(portions))]
    assert rule.or_meals == 2 and rule.X == 225
    keep = lambda plan: weekly_limits(c, plan, rule)[0]
    assert keep(week(1, 1)) == 0 and keep(week(1)) == rule.X and keep(week(2, 0.3)) == rule.X


def test_requirement_above_the_limit_on_sweets_is_explained(planner):
    out = WeekPlanner(refine_time=0).plan(replace(P, template="US-DGA"), "每周至少吃三次甜食。")
    assert out.plan is None and "limited_by_template" in {w.get("kind") for w in out.warnings}


def test_template_limit_is_reported_only_if_it_stands_in_the_way():
    requirement = [dict(type="inclusion", target=dict(kind="ingredient", value="fish"), strength="hard",
                 scope=dict(days=list(range(7)), meals=["lunch", "dinner"]), params=dict(unit="meals", min=9))]
    out = WeekPlanner(refine_time=0).plan(P, constraints=requirement)
    blocked = "limited_by_template" in {w.get("kind") for w in out.warnings}
    assert blocked != all(x["met"] for x in out.report.get("request_items") or [dict(met=False)])


def test_with_or_without_counts_as_may_contain(planner):
    c = planner.corpus
    i = c.names.index("Chiliburger, with or without cheese, on bun")
    assert c.excluded("lactose_free")[i] and planner.facts.violates_exclusion("cheese")[i]


def test_inclusion_needs_a_real_amount(planner):
    f, c = planner.facts, planner.corpus
    assert (f.grams("beef")[f.carries("beef")] >= 40 - 1e-6).all()
    assert not f.carries("salmon")[c.names.index("Fish, NS as to type, baked or broiled")]
    assert f.carries("fish")[c.names.index("Fish, NS as to type, baked or broiled")]
    res = WeekPlanner(refine_time=0).plan(P, "牛肉至少三次。")
    item = res.report["request_items"][0]
    assert res.status == "ok" and sum(g >= 20 for g in item["grams_per_day"]) >= 3


OFTEN_WITH_MILK = ("Garlic bread, from frozen", "Roll, garlic", "Bread, naan", "Soup, Italian wedding", "Bread, paratha",
                   "Soup, borscht", "Hot dog, NFS", "Bologna", "Potato chips, other flavored", "Meatball, meatless",
                   "Crackers, sandwich", "Pretzels, hard, flavored", "Veggie burger, on bun")
MILK_FREE = ("Bread, white", "Roll, white, hamburger bun", "Potato chips, plain", "Soup, lentil", "Tortilla, corn")


def test_dishes_that_often_contain_milk_are_excluded(planner):
    c, gone = planner.corpus, planner.facts.violates_exclusion("dairy")
    for tag_mask in (c.excluded("lactose_free"), gone):
        assert all(tag_mask[c.names.index(n)] for n in OFTEN_WITH_MILK)
        assert not any(tag_mask[c.names.index(n)] for n in MILK_FREE)


@pytest.mark.parametrize("text", ["我在喂奶，多喝牛奶。", "母乳喂养中。", "正在坐月子。", "有胆囊炎。", "吃海鲜会肿。"])
def test_more_health_statements_lead_to_a_question(planner, text):
    for out in (planner.compile(P, text), planner.accept([], text, P)):
        assert any(x["type"] == "unresolved" for x in out["constraints"])


@pytest.mark.parametrize("text, days", [
    ("周一到周三和周五不吃鱼。", [0, 1, 2, 4]), ("周一到周三、周五不吃鱼。", [0, 1, 2, 4]), ("周一、周三到周五不吃鱼。", [0, 2, 3, 4]),
    ("周末和周三不吃鱼。", [2, 5, 6]), ("工作日和周六不吃鱼。", [0, 1, 2, 3, 4, 5]), ("周一到周三和周末不吃鱼。", [0, 1, 2, 5, 6]),
    ("周一到周五和周日中午带饭。", [0, 1, 2, 3, 4, 6]), ("鱼周一到周三和周五吃。", [0, 1, 2, 4]), ("周六到周一不吃鱼。", [0, 5, 6]),
    ("周六周日不吃鱼。", [5, 6]), ("周二和周四不吃鱼。", [1, 3]), ("工作日不吃鱼。", [0, 1, 2, 3, 4])])
def test_days_named_in_several_ways_are_joined(planner, text, days):
    out = planner.compile(P, text)["constraints"]
    assert [x["scope"]["days"] for x in out] == [days] and out[0]["type"] != "unresolved"


@pytest.mark.parametrize("text", ["周一中午和周二晚上不吃鱼。", "工作日中午和周末晚上不吃牛肉。", "周末早上和工作日晚上不吃米饭。",
                                  "周一中午和周二不吃鱼。", "周一不吃牛肉，鱼也不要。", "周一中午周二晚上吃鱼。"])
def test_unclear_days_and_meals_are_a_question(planner, text):
    assert {x["type"] for x in planner.compile(P, text)["constraints"]} == {"unresolved"}


def test_readme_example_with_typed_constraints():
    text = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    code = text[text.index("requirements = ["):text.index("result = planner.plan(Profile(sex=\"F\", age=34, height_cm=163, weight_kg=62), c")]
    scope = {}
    exec(code, scope)
    out = WeekPlanner(refine_time=0).plan(P, constraints=scope["requirements"])
    assert out.status == "ok" and not out.questions and all(x["met"] for x in out.report["request_items"])


@pytest.mark.parametrize("text", [
    "鱼一周三四次。", "鱼每周三四次。", "牛肉一周一两次。", "每周一两次鱼。", "牛肉一周一到两次。", "鸡肉一周两到三次。", "鱼一周两三次。",
    "牛肉周一吃周二不吃。", "周一吃鱼周二不吃。", "鸡蛋早餐吃晚餐不吃。", "牛肉中午吃晚上不吃。", "牛肉周末吃工作日不吃。",
    "早餐简单点午饭丰盛点。", "周三少吃鱼。", "周末至少三次鱼。", "如果周三中午吃了红肉，晚上就别上肉。", "周五吃鱼和周六吃牛肉。"])
def test_ranges_and_opposite_statements_are_questions(planner, text):
    assert {x["type"] for x in planner.compile(P, text)["constraints"]} == {"unresolved"}


@pytest.mark.parametrize("text, days, number", [("每周三次鱼。", list(range(7)), 3), ("鱼一周三次。", list(range(7)), 3),
                                                ("周三吃鱼。", [2], 1), ("周末多吃鱼。", [5, 6], 2)])
def test_week_with_a_number_is_not_a_weekday(planner, text, days, number):
    out = planner.compile(P, text)["constraints"]
    assert [(x["scope"]["days"], x["params"]["min"]) for x in out] == [(days, number)]


def test_at_most_days_without_a_food_is_a_question(planner):
    out = planner.compile(P, "最多不吃三天肉。")["constraints"]
    assert [x["type"] for x in out] == ["unresolved"]


def test_portion_that_is_no_number_fails_every_check(planner):
    plan = WeekPlanner(refine_time=0).plan(P).plan
    plan[2]["lunch"][0] = dict(fdc_id=plan[2]["lunch"][0]["fdc_id"], portion=float("nan"))
    with_nan = planner.check(planner.to_internal(plan), P.instance())
    assert not with_nan["guideline_ok"] and not any(with_nan["flags"].values())
    requirement = [{"type": "exclusion", "target": {"kind": "ingredient", "value": "beef"}}]
    report = planner.check_plan(P, plan, requirement)
    assert report["request_hard_ok"] is False and not report["request_items"][0]["met"]


@pytest.mark.parametrize("text", ["在吃华法林。", "尿酸有点高。", "做过心脏支架。", "吃虾嘴肿。"])
def test_medicine_and_swelling_lead_to_a_question(planner, text):
    assert planner.accept([], text, P)["constraints"][0]["type"] == "unresolved"


@pytest.mark.parametrize("bad, word", [
    (dict(type="exclusion", target=dict(kind="ingredient", value="kale")), "kale"),
    (dict(type="inclusion", target=dict(kind="ingredient", value="tofu"), params=dict(unit="days", min=-2)), "-2"),
    (dict(type="requirement", target=dict(kind="ingredient", value="tofu")), "requirement")])
def test_question_says_why_a_typed_constraint_is_not_usable(planner, bad, word):
    out = planner._validated([bad], P)["constraints"][0]
    assert out["type"] == "unresolved" and word in out["params"]["note"]


def test_identifier_must_be_whole(planner):
    with pytest.raises(ValueError, match="whole number"):
        planner.to_internal([dict(lunch=[dict(fdc_id=planner.corpus.ids[0] + 0.5, portion=1)])])


def test_one_grain_dish_per_meal(planner):
    kind = dict(zip(planner.corpus.names, planner.corpus.heads))
    for name in ("Bread, chappatti or roti", "Cream of rice", "Upma", "Hamburger, on white bun, 1 small patty", "Peanut butter sandwich, NFS",
                 "Tortellini, spinach-filled, no sauce", "Quinoa, no added fat"):
        assert kind[name] == "grain dish"


def test_little_salt_gives_a_warning():
    out = WeekPlanner(refine_time=0).plan(P, "这周想少油少盐。")
    assert "salt_and_oil_not_modelled" in {w.get("kind") for w in out.warnings}


def test_conflict_search_that_runs_out_of_time_says_so():
    W = WeekPlanner(refine_time=0)
    c = W.compile(P, "不吃蘑菇。豆腐天天吃。")["constraints"]
    note = W._conflict(P, c, seconds=2.5)
    assert note["plan_exists_without"] or "ran out of time" in note["advice"]


def test_high_energy_target_is_planned_quickly():
    who = Profile("M", 30, 180, 80, activity=1.8, goal="muscle_gain")
    assert WeekPlanner(refine_time=0, time_limit=120).plan(who).status == "ok"


def test_conflict_of_single_constraints_is_named():
    who = Profile("F", 34, 163, 62, template="US-DGA", exclusions=["vegetarian", "nut_allergy"])
    out = WeekPlanner(refine_time=0).plan(who, "豆腐天天吃。不吃蘑菇。")
    if out.plan is None:
        note = next(w for w in out.warnings if w.get("kind") == "conflict")
        assert "c1" in {x["without"] for x in note["plan_exists_without"]}


def test_archived_plans_pass_again():
    import runpy
    import sys
    folder = Path(__file__).parent.parent / "examples"
    sys.path.insert(0, str(folder))
    try:
        cases = runpy.run_path(str(folder / "smoke_grid.py"))["cases"]
    finally:
        sys.path.remove(str(folder))
    planner, runs = WeekPlanner(), {(i, n): p for i, n, p, _ in cases("grid")}
    rows = [json.loads(x) for x in (folder / "results" / "grid.jsonl").open(encoding="utf-8")]
    for row in rows[::6]:
        plan = [{m: [dict(fdc_id=f, portion=p) for f, p in xs] for m, xs in d.items()} for d in row["plan"]]
        assert planner.check_plan(Profile(**runs[(row["profile"], row["case"])]), plan)["guideline_ok"]


EVERY = "all"        # as many days as the text names
DAY_WORDS = {
    "": [0, 1, 2, 3, 4, 5, 6],
    "周末": [5, 6],
    "工作日": [0, 1, 2, 3, 4],
    "周一到周三": [0, 1, 2],
    "周三": [2],
    "周二和周四": [1, 3],
    "周六周日": [5, 6],
    "周一到周三和周五": [0, 1, 2, 4],
}
MEAL_WORDS = {
    "": ["breakfast", "lunch", "dinner", "snack"],
    "早餐": ["breakfast"],
    "晚饭": ["dinner"],
    "中午和晚上": ["lunch", "dinner"],
}
REQUIREMENTS = [
    ("每天吃鱼", "inclusion", EVERY),
    ("每天都要吃鱼", "inclusion", EVERY),
    ("天天吃鱼", "inclusion", EVERY),
    ("每天必须有鱼", "inclusion", EVERY),
    ("天天都要有鱼", "inclusion", EVERY),
    ("不吃鱼", "exclusion", None),
    ("别放鱼", "exclusion", None),
    ("每天都不吃鱼", "exclusion", None),
    ("天天不吃鱼", "exclusion", None),
    ("多吃鱼", "inclusion", None),
    ("少吃鱼", "repetition_cap", None),
    ("别天天吃鱼", "repetition_cap", None),
    ("不想每天吃鱼", "repetition_cap", None),
    ("至少吃一次鱼", "inclusion", 1),
    ("鱼至少两次", "inclusion", 2),
    ("鱼最多一次", "repetition_cap", 1),
    ("最多吃两天鱼", "repetition_cap", 2),
    ("想吃鱼", "inclusion", 1),
    ("鱼吃两次", "inclusion", 2),
    ("吃鱼", "inclusion", EVERY),
    ("尽量每天吃鱼", "inclusion", EVERY),
    ("不要每天吃鱼", "repetition_cap", None),
]


def test_every_cue_keeps_the_days_and_meals_of_the_text(planner):
    """Crosses each kind of cue with each way to name days and meals.  A question is always allowed."""
    from itertools import product
    wrong, read = [], 0
    for (d, days), (m, meals), (requirement, typ, number) in product(DAY_WORDS.items(), MEAL_WORDS.items(), REQUIREMENTS):
        for text in {d + m + requirement, m + d + requirement}:
            out = planner.compile(P, text + "。")["constraints"]
            if any(x["type"] == "unresolved" for x in out):
                continue
            read += 1
            c = out[0]
            n = c["params"].get("min", c["params"].get("max"))
            if len(out) > 1 or c["type"] != typ or c["scope"]["days"] != days or c["scope"]["meals"] != meals or \
                    number == EVERY and n != len(days) or isinstance(number, int) and n != number:
                wrong.append(text)
    assert not wrong and read > 700


@pytest.mark.parametrize("text", ["最少不吃两天牛肉。", "至少两天不吃牛肉。"])
def test_minimum_of_days_without_a_food_is_a_question(planner, text):
    assert [x["type"] for x in planner.compile(P, text)["constraints"]] == ["unresolved"]


@pytest.mark.parametrize("tag, dishes", [
    ("lactose_free", ("Sherbet, all flavors",)), ("no_egg", ("Sherbet, all flavors",)),
    ("vegetarian", ("Tamale, plain, meatless, no sauce, Puerto Rican style or Carribean Style",)),
])
def test_foods_without_a_recipe_are_screened(planner, tag, dishes):
    gone = planner.corpus.excluded(tag)
    for name in dishes:
        if name in planner.corpus.names:
            assert gone[planner.corpus.names.index(name)], name
    if tag == "lactose_free":
        assert planner.facts.violates_exclusion("dairy")[planner.corpus.names.index("Sherbet, all flavors")]


@pytest.mark.parametrize("text, types", [("牛肉和猪肉一周最多两次。", ["unresolved"]), ("鸡肉和鱼每周两次。", ["unresolved"]),
                                         ("牛肉和猪肉都最多两次。", ["repetition_cap"] * 2)])
def test_one_number_for_two_foods_is_a_question(planner, text, types):
    assert [x["type"] for x in planner.compile(P, text)["constraints"]] == types


def test_table_of_rules_matches_the_code():
    import sys
    root = Path(__file__).parents[1]
    sys.path.insert(0, str(root / "examples"))
    from write_rule_table import table
    assert (root / "docs" / "rules.md").read_text(encoding="utf-8") == table()


@pytest.mark.parametrize("food, gone, stay", [
    ("fruit", ["Yogurt, Greek, whole milk, fruit", "Muffin, fruit", "Cookie, oatmeal, with raisins", "Cheesecake, fruit"],
     ["Yogurt, Greek, whole milk, plain", "Winter melon, cooked", "Milk, whole"]),
    ("spicy", ["Dukboki or Tteokbokki, Korean", "Biryani with chicken", "Chiliburger, with or without cheese, on bun"],
     ["Milk, whole", "Egg, whole, boiled or poached", "Pasta, gluten free"]),
    ("dumpling", ["Dumpling, no meat", "Pierogi", "Chicken or turkey with dumplings"], ["Crackers, wonton"]),
    ("porridge", ["Cream of rice", "Oatmeal, NFS", "Grits, NFS"], ["Bread, oatmeal", "Rice, brown, cooked, no added fat"]),
    ("legumes", ["Soy chips", "Bread, soy", "Veggie burger, on bun"], ["Beef with soy-based sauce", "Chicken breast, sauteed, skin eaten"]),
    ("whole_grain", ["Bread, rye", "Popcorn, NFS", "Bagel, whole wheat"], ["Milk, whole"]),
    ("fried", ["Fish, stick", "Nachos, NFS"], ["Cookie, chocolate chip", "Bacon or side pork, fresh, cooked"]),
])
def test_exclusions_of_kinds_of_food_are_broad(planner, food, gone, stay):
    out, names = planner.facts.violates_exclusion(food), planner.corpus.names
    assert [n for n in gone if not out[names.index(n)]] == []
    assert [n for n in stay if n in names and out[names.index(n)]] == []


def test_every_exclusion_covers_the_dishes_that_serve_the_food(planner):
    f = planner.facts
    for food in [*f.r["ingredients"], *f.r["food_groups"], *f.r["attributes_rule"]]:
        assert not (f.contains(food) & ~f.violates_exclusion(food)).any(), food


def test_command_line_takes_typed_constraints(tmp_path, capsys):
    root = Path(__file__).parent.parent / "examples"
    bad = tmp_path / "c.json"
    bad.write_text("{}")
    assert main(["plan", "--profile", str(root / "profile.json"), "--constraints", str(bad)]) == 2
    assert main(["plan", "--profile", str(root / "profile.json"), "--constraints", str(root / "constraints.json")]) == 0
    assert "status: ok" in capsys.readouterr().out.lower()


@pytest.mark.parametrize("text, foods", [
    ("这周不吃牛肉，下周不吃鱼。", []), ("这周不吃牛肉。下周不吃鱼。", ["beef"]), ("这周多吃虾，下周多吃牛肉。", []),
    ("下周不吃鱼。", ["fish"]), ("最近每天吃牛肉。", []), ("最近吃了一周三次鱼。", []), ("这周吃了三次鱼。", []),
    ("平时每天吃鸡蛋。", []), ("因为每天吃鱼，不吃虾。", ["shrimp"]), ("最近不想吃牛肉。", ["beef"]), ("不吃牛肉了。", ["beef"]),
    ("周六请客丰盛点，牛肉多一点。", []), ("周三朋友来，多安排点虾。", []),
])
def test_other_weeks_habits_and_open_days_are_asked(planner, text, foods):
    found = planner.compile(P, text)["constraints"]
    assert [c["target"]["value"] for c in found if c["type"] != "unresolved"] == foods
    assert foods and len(foods) == text.count("。") or any(c["type"] == "unresolved" for c in found)


def test_past_words_in_a_condition_are_read(planner):
    found = planner.compile(P, "如果中午吃了红肉，晚上就别上肉了。")["constraints"]
    assert [c["type"] for c in found] == ["conditional"]


@pytest.mark.parametrize("text", [
    "如果中午不吃红肉，晚上就别上肉。", "要是中午不吃鱼，晚上就不要吃肉。", "如果中午没吃红肉，晚上就清淡点。", "如果中午少吃红肉，晚上就别上肉了。",
    "如果中午吃了红肉，晚上就别吃清淡的。", "如果中午吃了红肉，晚上就不能不吃肉。", "不吃肉，中午鸡肉可以。", "不吃乳制品，早餐酸奶可以。",
    "水果不喜欢也要吃。", "讨厌不吃鱼。", "不吃牛肉但要吃。", "不吃牛肉不过周末要吃。", "早餐不吃乳制品，早餐酸奶可以。"])
def test_conditions_and_exceptions_outside_the_known_form_are_asked(planner, text):
    assert [c["type"] for c in planner.compile(P, text)["constraints"]] == ["unresolved"]


@pytest.mark.parametrize("text, light", [("如果中午吃了红肉，晚上就清淡点。", True), ("要是中午吃了鱼，晚上就别吃肉。", False),
                                         ("哪天中午吃了红肉的话，当天晚上就不要吃肉了。", False)])
def test_plain_conditions_are_read(planner, text, light):
    found = planner.compile(P, text)["constraints"]
    assert [c["type"] for c in found] == ["conditional"]
    assert (found[0]["condition"]["then"]["type"] == "attribute_match") == light


def test_two_clauses_mean_what_they_mean_alone(planner):
    """Joined clauses are read as the two clauses read alone, or they are asked about."""
    def read(text):
        found = planner.compile(P, text)["constraints"]
        key = lambda c: json.dumps([c[k] for k in ("type", "target", "scope", "strength", "priority", "params", "exceptions")], sort_keys=True)
        return any(c["type"] == "unresolved" for c in found), sorted({key(c) for c in found})
    kinds = ["不吃{}", "不喜欢{}", "多吃{}", "每天吃{}", "最多两天{}", "不是不吃{}", "只吃{}", "没有{}也行"]
    simple = [(day + kind, second) for day in ("", "周三", "早餐") for kind in kinds for second in ("", "周末", "晚饭")]
    wrong = []
    for first, day in simple:
        for kind in kinds:
            for joint in ("，", "但", "，而且"):
                a, b = first.format("牛肉"), day + kind.format("鱼")
                asked, found = read(a + joint + b + "。")
                if not asked and found != sorted(set(read(a + "。")[1] + read(b + "。")[1])):
                    wrong.append(a + joint + b)
    assert wrong == []


def test_archived_scores_of_language_model_plans_match_the_code(planner):
    root = Path(__file__).parent.parent / "examples"
    sys.path.insert(0, str(root))
    from smoke_grid import PROFILES
    checked = [json.loads(x)["guideline_ok"] for x in open(root / "results" / "llm_plans_checked.jsonl")]
    plans = [json.loads(x) for x in open(root / "results" / "llm_plans.jsonl")]
    assert checked == [planner.check_plan(Profile(**PROFILES[r["profile"]]), r["plan"])["guideline_ok"] for r in plans]


def _soft(kind, value, priority, typ, **params):
    return dict(type=typ, target=dict(kind=kind, value=value), strength="soft", priority=priority, params=params)


@pytest.mark.parametrize("strong, weak", [
    (_soft("ingredient", "chicken", 2, "inclusion", unit="days", min=4), _soft("food_group", "meat", 3, "exclusion")),
    (_soft("ingredient", "yogurt", 2, "inclusion", unit="days", min=7), _soft("ingredient", "yogurt", 3, "repetition_cap", unit="days", max=5)),
    (_soft("ingredient", "yogurt", 1, "inclusion", unit="days", min=7), _soft("ingredient", "yogurt", 2, "exclusion")),
])
def test_a_weaker_requirement_never_costs_a_stronger_one(strong, weak):
    out = WeekPlanner(refine_time=0).plan(P, constraints=[strong, weak])
    first, second = out.report["request_items"]
    assert first["violation"] == 0 and second["violation"] > 0


def test_no_allergy_is_not_an_exclusion(planner):
    assert {c["type"] for c in planner.compile(P, "不对虾过敏。")["constraints"]} == {"unresolved"}


def test_archived_comparison_uses_the_adults_of_the_script():
    root = Path(__file__).parent.parent / "examples"
    sys.path.insert(0, str(root))
    from compare_planners import adults
    rows = [json.loads(x) for x in open(root / "results" / "compare_planners.jsonl")]
    assert [r["number"] for r in rows] == list(range(100))
    assert [r["profile"] for r in rows] == adults()


def test_day_by_day_baseline_counts_only_new_foods(planner):
    sys.path.insert(0, str(Path(__file__).parent.parent / "examples"))
    from daily_baseline import new_foods_only
    corpus = planner.corpus
    dish = next(i for i in range(len(corpus)) if len(corpus.covered_species(i, "dark_green")) == 1)
    kind = corpus.covered_species(dish, "dark_green")
    view = new_foods_only(corpus, {"dark_green": kind})
    week = Coverage(group="dark_green", K=5)
    names = lambda c, rule: {f for f, _ in c.foods(dish, rule)}
    assert names(view, week) == set() and names(corpus, week) == kind
    for rule in (Coverage(group="dark_green", K=1, per_day=True), Coverage(group="any_food", K=25)):
        assert names(view, rule) == names(corpus, rule)


def test_a_day_gets_what_is_left_of_the_requirements(planner):
    sys.path.insert(0, str(Path(__file__).parent.parent / "examples"))
    from compare_llm import REQUIREMENTS
    from daily_baseline import requirements_today
    inst = P.instance()
    requirements = planner._validated(REQUIREMENTS[0], P)["constraints"]       # no beef, seafood at 2 dinners, chicken on 2 days at most
    chicken = int(planner.facts.contains("chicken").nonzero()[0][0])
    day = dict(breakfast=[], lunch=[(chicken, 1.0)], dinner=[], snack=[])
    strict, late, none = requirements_today(requirements, planner.facts, [day], inst)
    assert [c["type"] for c in strict] == ["exclusion", "inclusion"] and len(late) == len(none) == 1
    strict, late, none = requirements_today(requirements, planner.facts, [day] * 5, inst)
    assert [c["params"].get("max") for c in none if c["type"] == "repetition_cap"] == [0]
    assert "inclusion" in [c["type"] for c in late]


def test_archived_comparison_with_requirements():
    root = Path(__file__).parent.parent / "examples" / "results"
    rows = [json.loads(x) for x in open(root / "compare_requirements.jsonl")]
    assert [r["number"] for r in rows] == list(range(100))
    assert [sum(r[k]["ok"] for r in rows) for k in ("week", "days_with_all_targets", "days_with_shares", "days")] == [100, 88, 27, 0]


def test_archived_comparisons_for_survey_adults(planner):
    root = Path(__file__).parent.parent / "examples"
    sys.path.insert(0, str(root))
    from compare_llm import ADULTS, cases, verdict
    people = json.loads((root / "data" / "nhanes_adults.json").read_text(encoding="utf-8"))
    rows = [json.loads(x) for x in open(root / "results" / "compare_planners_nhanes.jsonl")]
    assert [r["profile"] for r in rows] == people and people[:20] == ADULTS
    archived = [json.loads(x) for x in open(root / "results" / "compare_llm_system.jsonl")]
    for (i, profile, requirements), row in zip(cases(planner), archived):
        assert verdict(planner, i, profile, requirements, row["plan"])["all_ok"] and row["all_ok"]


def test_exchange_amounts_of_the_chinese_template(planner):
    """50 g dry soybeans = 280 g soft tofu, 100 g milk = 10 g cheese; the American template keeps its own factors."""
    c = planner.corpus
    cn, us = c.for_template("CN-2022"), c.for_template("US-DGA")
    row = c.names.index("Cheese, Cheddar")
    dairy, legumes = GROUPS.index("dairy"), GROUPS.index("legumes")
    assert cn.group_g[row, dairy] == pytest.approx(10 * c.portion_g[row], rel=0.01)
    assert us.group_g[row, dairy] == pytest.approx(5.8 * c.portion_g[row], rel=0.01)
    for text, factor in (("Tofu, soft, prepared with calcium sulfate", 125 / 280), ("Soybean, curd cheese", 125 / 145),
                         ("Tofu, fried", 125 / 110), ("Beans, black, cooked", 1.0)):
        assert chinese_equivalent(text, "legumes") == pytest.approx(factor), text
    assert chinese_equivalent("Milk, dry, nonfat", "dairy") == 8.0
    assert chinese_equivalent("Cheese, ricotta, whole milk", "dairy") == 2.0
    others = [i for i, g in enumerate(GROUPS) if g not in ("dairy", "legumes", "soy", "other_beans", "tuber", "grain_dry", "whole_dry", "added_sugar")]
    assert us.group_g is c.group_g and (cn.group_g[:, others] == c.group_g[:, others]).all()


def test_plan_and_checker_use_the_same_exchange_amounts(planner, result):
    """The weekly dairy of the Chinese example, added up by hand from the plan."""
    c = planner.corpus.for_template("CN-2022")
    row = {int(f): i for i, f in enumerate(c.ids)}
    total = sum(x["portion"] * c.group_g[row[x["fdc_id"]], GROUPS.index("dairy")]
                for day in result.plan for meal in day.values() for x in meal)
    assert result.report["weekly"]["g:dairy"]["value"] == pytest.approx(total)
