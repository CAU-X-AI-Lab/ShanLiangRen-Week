"""Rule-based food taxonomy: species keys, food groups and person exclusions.
"""
from __future__ import annotations

import re

# --------------------------------------------------------------------------------------
# Species canonicalisation
# --------------------------------------------------------------------------------------
# For descriptions whose first comma-segment is a generic head noun we keep two segments
# ("Beans, kidney" vs "Beans, snap"); "Fish, salmon" -> "salmon".
_GENERIC_HEADS = {
    "beans", "peas", "peppers", "cabbage", "lettuce", "squash", "fish", "mollusks",
    "crustaceans", "cheese", "milk", "nuts", "seeds", "rice", "wheat", "flour", "oil",
    "beef", "pork", "chicken", "turkey", "lamb", "veal", "game meat", "mushrooms",
    "onions", "potatoes", "sweet potato", "tomatoes", "corn", "oats", "cereals",
    "spices", "pasta", "noodles", "bread", "lentils", "soybeans", "greens",
}
_DROP_HEADS = {"fish", "mollusks", "crustaceans", "nuts", "seeds", "game meat"}
_STOP = re.compile(r"\b(raw|cooked|boiled|drained|without salt|with salt|frozen|canned|fresh|"
                   r"as ingredient|ns as to.*|fat added|no added fat|mature|immature|baked|"
                   r"broiled|fried|roasted|steamed|dried|chopped|leaf|leaves|sliced)\b")
_WHOLE = re.compile(r"whole[- ]wheat|whole[- ]grain|100% whole")


# Descriptions that share a head but belong to different food groups
_SPLIT = [(re.compile(rx), key) for rx, key in (
    (r"^peppers, bell, red", "peppers:bell red"), (r"^mung beans.*sprouted", "mung bean sprouts"),
    (r"^cream, whipped, cream topping", "whipped topping"), (r"^pork, .*separable fat", "pork fat"),
    (r"^(chicken|turkey)\b.*\bskin (only|from whole)", "poultry skin"),
    (r"^(bacon|frankfurter|sausage|chicken), meatless", "meatless products"),
    (r"^frankfurter, turkey|^sausage, (chicken or )?turkey|^salami, cooked, turkey", "turkey sausage"),
    (r"^restaurant, mexican, refried beans", "refried beans"), (r"^snacks, beef jerky", "beef:jerky"),
    (r"^fast foods, (fried )?chicken", "chicken:breaded"),
    (r"^fast foods, potato|^restaurant, family style, french fries", "potatoes:fast food"))]


_DRIED_FRUIT = re.compile(r"^(apples?|apricots?|bananas?|blueberries|cherries|cranberries|figs|mangos?|peach(es)?|pears?|"
                          r"pineapple|plums?|fruit)\b.*\bdried\b|^raisins|^currants, zante|^dates\b|^prunes")


def species_key(desc: str) -> str:
    """Canonical species of an ingredient description (lower-case)."""
    for rx, name in _SPLIT:
        if rx.search(desc.lower()):
            return name
    d = desc.lower().replace("(", ",").replace(")", ",")
    segs = [s.strip() for s in d.split(",") if s.strip()]
    if not segs:
        return d
    head = segs[0]
    if head in _GENERIC_HEADS and len(segs) > 1:
        sub = _STOP.sub("", segs[1]).strip()
        if sub:
            key = sub if head in _DROP_HEADS else f"{head}:{sub}"
        else:
            key = head
    else:
        key = head
    key = re.sub(r"\s+", " ", key).strip()
    if _DRIED_FRUIT.search(desc.lower()):
        key += ":dried"
    if _WHOLE.search(d) and "whole" not in key:
        key += ":whole-grain"
    return key


# --------------------------------------------------------------------------------------
# Guideline food groups (keyword rules over the *species key* and SR category)
# --------------------------------------------------------------------------------------
DARK_GREEN = [
    "spinach", "kale", "collards", "chard", "broccoli", "lettuce:romaine", "lettuce:green leaf",
    "lettuce:red leaf", "lettuce:leaf", "mustard greens", "turnip greens", "beet greens", "dandelion greens",
    "cabbage:chinese", "watercress", "arugula", "amaranth leaves", "chicory greens", "escarole",
    "endive", "grape leaves", "cress", "lambsquarters", "poke greens", "pokeberry shoots",
    "purslane", "sweet potato leaves", "taro leaves", "pumpkin leaves", "seaweed", "greens",
]
RED_ORANGE = ["carrots", "tomato", "pumpkin", "squash:winter", "peppers:sweet", "peppers:red", "red peppers",
              "peppers:bell", "pimento"]
LEGUMES = ["beans", "chickpeas", "lentils", "peas:split", "cowpeas", "soybean", "tofu", "hummus", "edamame",
           "refried beans", "broadbeans", "pigeon peas", "lima beans", "mung beans", "tempeh"]
WHOLE_GRAIN = ["oats", "cereals:oats", "oat bran", "rice:brown", "brown rice", "bulgur", "quinoa", "barley",
               "buckwheat", "millet", "sorghum", "amaranth grain", "wild rice", "flour:whole wheat", "flour:buckwheat", "cereals:quaker multigrain oatmeal",
               "cereals:whole wheat hot natural cereal", "bread:whole-wheat", "bread:whole wheat", "teff",
               "spelt"]
# potatoes, cassava, taro, plantains and sweet corn: staples in the Chinese guideline, starchy vegetables in
# the US one
_STARCHY = re.compile(r"^(potato|cassava|taro(?! leaves)|yautia|yam\b|corn, sweet|plantain|breadfruit)|"
                      r"^fast foods?, potato|^restaurant, family style, french fries|^waterchestnuts")
_NOT_VEGETABLE = re.compile(r"(?<!packed in tomato )juice|catsup|relish|pickles|onion rings|flour|chips|sticks")
_NOT_WHOLE_FRUIT = re.compile(r"juice(?! pack)|olives|peel|candied|maraschino|plantain|breadfruit|tamarind|jam|jell|"
                        r"cookie|pie|snack|candies|bar\b")
_DAIRY_FOOD = re.compile(r"^(milk|cheese|yogurt|kefir|cottage cheese|buttermilk|cream cheese|cream\b|whey|"
                         r"frozen yogurt)")
_NOT_DAIRY = re.compile(r"imitation|substitute|topping|non-?dairy|milk and cereal bar|almond milk|coconut milk|puffs?\b")
_NO_MEAT = re.compile(r"meatless|vegetarian|animal fat|^fat\b|separable fat|skin only|skin from whole|^pork skins|"
                      r"stuffing|frog legs|turtle|rice-a-roni|pasta mix|coconut|(?<!no )broth|^(gravy|soup|sauce|"
                      r"rolls|bread|egg rolls?)\b|flavor|(cheese|milk), goat|without meat")
NON_FOOD_CATEGORIES = {"Spices and Herbs", "Fats and Oils", "Beverages", "Alcoholic Beverages",
                       "Sweets", "Soups, Sauces, and Gravies", "Baby Foods",
                       "Quality Control Materials"}
_NON_FOOD_KEYS = re.compile(r"^(salt|water|sugars?|leavening|baking|yeast|vinegar|sweetener|"
                            r"gelatin|cornstarch|vanilla|flavor|seasoning|sauce|syrup|honey|"
                            r"oil|butter|margarine|shortening|lard|spices?)\b")


_NON_FOOD_ANY = re.compile(r"\boil\b|salt|soup|sauce|gravy|broth|dressing|school lunch|snacks|"
                           r"as ingredient in sandwiches|seasoning|flavou?r")


def _match(key: str, vocab: list[str]) -> bool:
    return any(key == v or key.startswith(v + ":") or key.startswith(v) for v in vocab)


def food_groups(key: str, sr_category: str | None, desc: str) -> set[str]:
    """Guideline groups of one ingredient description.  ``tests/food_groups.json`` lists the expected result
    for every ingredient of the corpus."""
    g: set[str] = set()
    low = desc.lower()
    cat = sr_category or ""
    if (_match(key, DARK_GREEN) or low.startswith("lettuce, leaf")) and "soup" not in low:
        g.add("dark_green")
    if _match(key, RED_ORANGE) and not re.search(r"seed|flowers|leaves|tomato juice, canned|vegetable juice|green, raw|sweet, green", low):
        g.add("red_orange")
    if _match(key, LEGUMES) and not re.search(r"snap|sprouted|flour|soy sauce", low) or \
            low == "restaurant, mexican, refried beans":
        g.add("legumes")
    if (_match(key, WHOLE_GRAIN) or "whole-grain" in key or "whole-wheat" in key) and \
            not re.search(r"flour, barley malt|school lunch|cookie", low):
        g.add("whole_grain")
    if cat == "Finfish and Shellfish Products" or low.startswith(("fish,", "mollusks,", "crustaceans,")):
        g.add("seafood")
    if cat in {"Beef Products", "Pork Products", "Lamb, Veal, and Game Products"} or \
            low.startswith(("beef,", "pork,", "lamb,", "veal,")):
        g.add("red_meat")
    if low.startswith("snacks, beef jerky"):
        g.add("red_meat")
    if cat == "Poultry Products" or low.startswith(("chicken,", "turkey,", "duck,", "fast foods, fried chicken",
                                                    "fast foods, chicken")) and "deli salad" not in low:
        g.add("poultry")
    if _NO_MEAT.search(low):
        g -= {"seafood", "red_meat", "poultry"}
    if re.match(r"eggs?,|eggs?$|egg substitute|egg (whites?|yolks?)\b", low):
        g.add("egg")
    if (cat == "Nut and Seed Products" or low.startswith(("nuts,", "seeds,", "peanut", "sesame butter"))) and "coconut" not in low:
        g.add("nuts_seeds")
    if _STARCHY.search(low) and not _NOT_VEGETABLE.search(low):
        g.add("starchy")
    elif low.startswith("sweet potato") and "leaves" not in low and "chips" not in low:
        g.add("sweet_potato")
    elif (cat == "Vegetables and Vegetable Products" or g & {"dark_green", "red_orange"} or
          re.match(r"onions?,|garlic,|tomato|peppers?,|cabbage,|cucumber|celery|lettuce,|mushrooms?,", low)) and \
            not _NOT_VEGETABLE.search(low) and "legumes" not in g:
        g.add("vegetable")
    if (cat == "Fruits and Fruit Juices" or re.match(r"grapes,|raisins|berries|strawberries|apples?,|bananas?,|"
                                                     r"tangerines|oranges?,|peach|pear|melon", low)) and \
            not _NOT_WHOLE_FRUIT.search(low):
        g.add("dried_fruit" if _DRIED_FRUIT.search(low) else "fruit")
    if _DAIRY_FOOD.search(low) and not _NOT_DAIRY.search(low):
        g.add("dairy")
    if cat not in NON_FOOD_CATEGORIES and not _NON_FOOD_KEYS.match(key) and \
            not _NON_FOOD_ANY.search(key):
        g.add("any_food")          # universe of the "≥25 distinct foods / week" rule (CDG 2022)
    return g


# --------------------------------------------------------------------------------------
# Refinement for FNDDS ingredients that have no SR category ("ham", "milk, nfs", ...)
# --------------------------------------------------------------------------------------
# Phrases that name an animal product but do not contain it; removed before every text test.
_FREE = re.compile(
    r"\bmeatless\b[^|,]*|\b(no|without|excluding) (meat|ham|pork|beef|chicken|poultry|fish|seafood|"
    r"cheese|milk|cream|nuts?|dairy)\b|\bvegetarian\b[^|,]*|\bveggie burgers? or soyburgers?\b|"
    r"\b(coconut|almond|soy|rice|oat|cashew|non-dairy|nondairy) ?milk\b|\bsoymilk\b|"
    r"\bcream of (tartar|wheat|rice)\b|\bcream[- ]style\b|\b(coconut|non-?dairy) cream(er)?\b|"
    r"\b(peanut|almond|cashew|nut|apple|cocoa|shea|sesame|seed) butter\b|\bbutter ?beans?\b|"
    r"\bbutterhead\b|\bbutternut\b|\bcream (puff )?shells?\b|\bcoconut meat\b|\bgrated meat\b|\bmeat substitute\b|"
    r"\bimitation (cheese|bacon)\b|\b(oyster|king oyster) mushrooms?\b|\boyster plant\b|"
    r"\bchicken,? meatless\b|\bbacon bits, meatless\b|\bsalad dressing\b")
_FREE_NUT = re.compile(r"\b(no|without|excluding) (nuts?|peanuts?)\b|\bcoconuts?\b")
_BIRD = (r"chickens?|turkeys?|ducks?|goose|geese|quail|pheasant|dove|ostrich|cornish|poultry|"
         r"gizzards?|giblets?|wings")
_RED = (r"beef|veal|pork|ham|hams|bacon|lamb|mutton|goat|venison|deer|bison|boar|moose|caribou|bear|"
        r"rabbit|squirrel|opossum|raccoon|beaver|steaks?|hamburgers?|cheeseburgers?|burgers?|"
        r"sausages?|salami|pepperoni|bologna|frankfurters?|hot dogs?|corn dogs?|luncheon meat|"
        r"luncheon slices|prosciutto|chorizo|pastrami|spam|bratwurst|kielbasa|knackwurst|mortadella|"
        r"thuringer|braunschweiger|headcheese|scrapple|pate|liver|liverwurst|tripe|chitterlings|"
        r"cracklings|carnitas|barbacoa|gyros?|meatballs?|meat ?loaf|meats?|sloppy joe|ribs|oxtails?|"
        r"pickle and pimiento loaf|sandwich spread|brains|tongue|frog legs|turtle|jerky")
_FIN = (r"fish|salmon|tuna|cod|codfish|tilapia|catfish|trout|sardines?|anchov(?:y|ies)|mackerel|"
        r"herring|pollock|haddock|flounder|flatfish|halibut|bass|perch|carp|swordfish|whiting|porgy|"
        r"pompano|pike|snapper|grouper|mullet|sole|roughy|croaker|eels?|shark|caviar|roe|lox|surimi|"
        r"ceviche|sushi")
_SHELL = (r"shrimps?|prawns?|crabs?|lobsters?|clams?|oysters?|scallops?|mussels?|crayfish|squid|"
          r"calamari|octopus|conch|abalone|snails?|whelk|mollusks?|crustaceans?|shellfish|seafood|"
          r"gumbo|jambalaya|paella|cioppino|bouillabaisse|surimi|sushi")
_DAIRY = (r"milk|milks|cheeses?|cheeseburgers?|cheesecakes?|yogh?urts?|cream|creams|creamy|creamed|"
          r"creamer|butter|buttermilk|buttered|whey|casein|kefir|custards?|puddings?|ghee|"
          r"alfredo|queso|quesadillas?|parmesan|mozzarella|cheddar|ricotta|milkshakes?|"
          r"dulce de leche|flan|tres leches|white sauce|cream sauce|hollandaise|tzatziki|"
          r"pizzas?|lasagnas?|ice creams?|frozen novelties|lattes?|cappuccino|macaroni and cheese|"
          r"cheese puffs|half and half|frostings?|au gratin|stroganoff|ranch|caesar|malted|nachos?|"
          r"enchiladas?|croissants?|pancakes?|waffles?|french toast|crepes?|cream puffs?|scalloped")
_NUT = (r"peanuts?|almonds?|walnuts?|cashews?|pecans?|hazelnuts?|filberts?|pistachios?|macadamias?|"
        r"brazilnuts?|pine nuts?|nuts?|praline|marzipan|nougat|pesto|trail mix|baklava|pad thai|"
        r"nutella|satay|mole")
# Foods whose recipe is not listed in the source data; a nut or milk allergy cannot be ruled out.
_OPAQUE = (r"cookies?|cakes?|cupcakes?|candy|candies|chocolates?|snacks?|granola|muesli|bars?|"
           r"brownies?|pastry|pastries|danish|doughnuts?|donuts?|muffins?|pies?|ice creams?|sundaes?|"
           r"frozen novelties|frostings?|toppings?|cereals?|restaurant|fast foods?|sweet rolls?|"
           r"cinnamon buns?|trail|fudge|toffee|clif|schiff|formulated|tarts?|croissants?|cream puffs?|eclairs?|pan dulce|"
           r"frozen yogurts?|cocoa mix|hot chocolate|bread, (?:multi-?grain|protein)")
# Foods without a recipe that often contain milk, whey or butter
_HIDDEN_DAIRY = (r"sherbet|cocoa mix|hot chocolate|margarine(?:-like)?|breaded|nuggets|patty|patties|tenders|sausages?|"
                 r"kielbasa|bratwurst|knackwurst|knockwurst|salami|braunschweiger|corn dogs?|ravioli|tortellini|"
                 r"salisbury steak|pate|croutons|rice-a-roni|pasta mix|rice bowl|granola|krispies|"
                 r"(?:coleslaw|thousand island|italian)(?=[^|]*(?:dressing|commercial))|"
                 r"dressing, (?:coleslaw|thousand island|italian)|snacks?,[^|]* flavou?r(?:ed)?|"
                 r"snacks?,[^|]*-flavou?r(?:ed)?|crackers[^|]*sandwich")
# Gelatin and lard in foods without a recipe
_HIDDEN_PORK = r"tamales?|pupusas?|krispies treats|toaster pastries"
_RICH_BREAD = r"biscuits?|scones?|muffins?|cookies?|cakes?|cupcakes?|pastry|pastries|danish|pies?|" \
              r"doughnuts?|donuts?|brownies?|candy|candies|chocolates?|toffee|fudge|caramel|" \
              r"sweet rolls?|cinnamon buns?|restaurant|fast foods?|granola bars?|formulated|toppings?|" \
              r"mashed potato(?:es)?|potatoes, mashed|bisque|chowder|cornbread|toaster pastries|" \
              r"pan dulce|egg omelet|omelet|garlic (?:bread|rolls?)|rolls?, garlic|naan|paratha|puri|sopaipillas?|" \
              r"potato (?:bread|rolls?)|(?:bread|rolls?), (?:potato|gluten[- ]free|egg|high protein)|" \
              r"italian wedding|borscht|soup, (?:nfs|meatball)|(?:crackers|chips|pretzels|popcorn)[^|]* flavou?red|" \
              r"crackers, sandwich|crackers[^|]*filled|zwieback|meatballs?|meat ?loaf|croquettes?|" \
              r"breakfast bars?|nutrition bars?|energy bars?|cereal bars?|bread stuffing|stuffing|" \
              r"hot dogs?(?! buns?)|frankfurters?|bologna|luncheon (?:meats?|slices?)(?!, )|vienna sausages?|" \
              r"meatless|veggie burgers?|vegetarian,? (?:fillets?|patty|patties|burgers?)"


# Foods that usually contain egg.  Plain bread, dry pasta and crackers are not on the list.
_EGG = (r"eggs?|eggnog|mayonnaise|mayo|aioli|salad dressings?|(?:creamy|ranch|caesar|thousand island|coleslaw) dressing|"
        r"tartar sauce|special sauce|sandwich spread|spread|hollandaise|bearnaise|(?:potato|macaroni|pasta|tuna|chicken|seafood|"
        r"crab|shrimp|lobster|salmon|ham|turkey) salad|coleslaw|cole slaw|cakes?|cupcakes?|cheesecakes?|cookies?|"
        r"brownies?|muffins?|pies?|tarts?|pastry|pastries|danish|doughnuts?|donuts?|croissants?|biscuits?|scones?|"
        r"pancakes?|waffles?|french toast|crepes?|blintz(?:es)?|popovers?|cornbread|corn bread|hush puppies|"
        r"custards?|custard-filled|puddings?|flan|creme brulee|mousse|souffles?|meringues?|macaroons?|ladyfingers?|"
        r"tiramisu|eclairs?|cream puffs?|churros?|fritters?|sopaipillas?|sweet rolls?|cinnamon buns?|pan dulce|"
        r"brioche|challah|ice creams?|sundaes?|frozen (?:custard|novelties)|nougat|marzipan|divinity|zabaglione|"
        r"omelets?|omelettes?|frittatas?|quiches?|huevos|foo yung|breaded|battered|tempura|nuggets|fish sticks?|"
        r"tenders|schnitzel|cutlets?|patty|patties|parmigiana|onion rings|corn dogs?|croquettes?|crab cakes?|"
        r"meatballs?|meat ?loaf|salisbury steak|stuffing|dumplings?|wontons?|matzo balls?|gnocchi|spaetzle|"
        r"ravioli|tortellini|noodles?|lo mein|chow mein|ramen|pad thai|fried rice|carbonara|knishes?|knish|"
        r"kugel|latkes?|imitation|surimi|vegetarian fillets?|meatless|soyburgers?|veggie burgers?|restaurant|"
        r"fast foods?|school lunch|candies|marshmallows?|protein powder|formulated|bars?|desserts?|sherbet|zwieback|"
        r"frostings?|rolls, dinner|(?:bread|rolls?|crackers)[^|]*gluten[- ]free")


def _rx(*parts: str) -> re.Pattern:
    return re.compile(r"\b(?:" + "|".join(parts) + r")\b")


# Words that name a fruit or a product made of fruit.  Lemon and lime juice count as seasoning.
_FRUIT = _rx(r"fruits?|fruity|\w*berr(?:y|ies)|apples?|applesauce|bananas?|oranges?|tangerines?|clementines?|"
             r"mandarins?|pears?|peach(?:es)?|nectarines?|apricots?|plums?|prunes?|cherr(?:y|ies)|grapes?|grapefruit|raisins?|"
             r"currants?|dates|figs?|kiwi\w*|mango(?:es)?|papayas?|guavas?|pineapples?|(?:water)?melons?|cantaloupe|honeydew|"
             r"pomegranates?|persimmons?|lychees?|rhubarb|lemons?|limes?|coconuts?|ambrosia|waldorf|"
             r"jams?|jell(?:y|ies)|preserves|marmalade|sherbet|cobbler|juice|smoothies?|strudel|danish")
_NOT_FRUIT = re.compile(r"flavou?rs? other than fruit|(?:tomatoes, )grape|grape (?:leaves|tomato\w*)|\boil,.*coconut\w*|coconut (?:oil|milk)|"
                        r"\boil,? [^|]*\bcoconut\b|\b(?:lemon|lime)s? (?:juice|peel)|(?:lemon|lime)(?: |-)(?:pepper|butter)|(?:tomato|vegetable|"
                        r"clam|carrot|natural) (?:\w+ )*juices?|packed in tomato juice|jelly beans?|orange roughy|"
                        r"orange flesh|peppers?, (?:sweet, )?(?:orange|banana)|(?:orange|banana) (?:peppers?|squash)|"
                        r"(?:winter|bitter) melon|waxgourd[^|]*|pokeberry|prickly pears?|balsam-pear|without fruit|no fruit|juice pack|meat and juice\w*")

# Text rules for dish attributes, tested on names and ingredients when the attribute is excluded.
MAY_HAVE = {
    "spicy": _rx(r"chil(?:i|e|is|es|ies)|jalapen\w*|jalapeño\w*|cayenne|chipotle|habanero|salsa|kimchi|curry|curried|"
                 r"hot sauce|tabasco|hot pepper|hot (?:chili|pickled)|wasabi|sriracha|picante|vindaloo|creole|cajun|jambalaya|"
                 r"buffalo|enchiladas?|tacos?|tostadas?|burritos?|fajitas?|jerk|tamales?|tamale|harissa|pepper flakes|"
                 r"sambar|biryani|masala|kung pao|szechuan|sichuan|general tso\w*|mole|rancheros|"
                 r"chiliburger|ranchero|pad thai|bibimbap|nachos?|quesadillas?|(?<!, )(?<!\w )(?:chorizo|pepperoni)"),
    "fried": re.compile(r"\b(?:deep|french)[- ]fried\b|\bfried (?:chicken|pies?)\b|breaded and fried|fish sticks|"
                        r"(?<!chocolate )(?<!chocolate, )\bchips\b(?!.*\b(?:baked|chocolate)\b)|doughnuts?|tofu, fried|\bbeignets?\b|\btaco shells?\b"),
}

# Text rules for dietary exclusions and for the request keys of the same food groups.  They are
# tested on every ingredient description and on the dish name, and they are deliberately broad: a
# dish that may contain the food is treated as containing it.
TEXT_RULES = {
    "red_meat": _rx(_RED), "poultry": _rx(_BIRD), "seafood": _rx(_FIN, _SHELL),
    "meat": _rx(_RED, _BIRD, "animal fat", "drippings", "lard"), "dairy": _rx(_DAIRY),
    "nuts": _rx(_NUT), "shellfish": _rx(_SHELL),
}
_ANIMAL_FAT = r"lard|animal fat|drippings|gelatin|gravy|broth|bouillon|marshmallows?"
_ANY_MEAT_WORD = r"meats?|sausages?|frankfurters?|hot dogs?|corn dogs?|bologna|salami|pepperoni|" \
                 r"luncheon meat|luncheon slices|pate|headcheese|scrapple|mortadella|chorizo|" \
                 r"bratwurst|kielbasa|knackwurst|thuringer|braunschweiger|prosciutto|" \
                 r"pickle and pimiento loaf|sandwich spread|meatballs?|meat ?loaf|carnitas|" \
                 r"cracklings|chitterlings|spam|liverwurst"
_BROTH_SOUP = r"soup, (?:hot and sour|egg drop|ramen noodles?)"       # no recipe, usually meat broth
EXCLUSIONS = {
    # refried beans are traditionally made with lard
    "vegetarian": _rx(_RED, _BIRD, _FIN, _SHELL, _ANIMAL_FAT, _BROTH_SOUP, _HIDDEN_PORK, "refried beans", "worcestershire", "mulligatawan?y",
                      "split pea"),
    "pescatarian": _rx(_RED, _BIRD, _ANIMAL_FAT, _BROTH_SOUP, _HIDDEN_PORK, "refried beans"),
    "no_pork": _rx(r"pork|hams?|bacon|boar|pepperoni|salami|prosciutto|chorizo|carnitas|cracklings|"
                   r"chitterlings|spam|lard|animal fat|drippings|gelatin|marshmallows?|refried beans", _BROTH_SOUP, _HIDDEN_PORK),
    "no_seafood": _rx(_FIN, _SHELL, "worcestershire", "caesar", "restaurant, chinese"),
    "shellfish_allergy": _rx(_SHELL, "fish sauce", "fish sticks?", "restaurant, chinese"),
    "nut_allergy": _rx(_NUT, _OPAQUE),
    "lactose_free": _rx(_DAIRY, _RICH_BREAD, _HIDDEN_DAIRY),
    "no_egg": _rx(_EGG),
}


def plain(desc: str, nuts: bool = False) -> str:
    """Lower-case description without phrases such as "meatless" or "almond milk".  For rules about
    nuts (``nuts``) "almond milk" and "peanut butter" must stay in the text."""
    low = re.sub(r"\bwith or without\b", "with", desc.lower())          # may contain the food
    return (_FREE_NUT if nuts else _FREE).sub(" ", low)


_CUT = re.compile(r"\bmeat only\b|\bstew(ing)? meat\b|\b(light|dark|white|breast|canned) meat\b|"
                  r"\bmeat (and|or|with) (skin|bones?|fat)\b|\bskin and meat\b")
_SPECIES = _rx(r"beef|pork|ham|bacon|veal|lamb|mutton|goat|chicken|turkey|duck|goose|venison|deer|bison|fish|"
               r"tuna|salmon")
_UNNAMED_MEAT = _rx(_ANY_MEAT_WORD)


# "chicken, meat only" and buns name no red meat
CUTS = re.compile(_CUT.pattern + r"|\bmeat (?:only|from)\b|\bpoultry meat\b|\brolls?, hamburger[^|]*|"
                  r"\b(?:hamburger|hot ?dog) (?:buns?|rolls?)\b|\b(?:cheese|milk),? goat\b|\bgoat(?:'s)? (?:milk|cheese)\b|"
                  r"\b(?:chicken|turkey|poultry),? (?:livers?|meats?)\b")


def unnamed_meat(desc: str) -> bool:
    """A description that mentions meat or sausage without saying of which animal."""
    low = _CUT.sub(" ", plain(desc))
    if re.search(r"\bmeat\b[^|]*\b(fish|poultry|seafood)\b", low):        # "with meat, poultry or fish"
        return True
    return bool(_UNNAMED_MEAT.search(low)) and not _SPECIES.search(low)


# Descriptions that may hide a food of the request vocabulary; used for exclusions only
_BURGER = _rx(r"hamburgers?|cheeseburgers?|burgers?|whoppers?|big mac|quarter pounder|steaks?|sloppy joes?|"
              r"pastrami|jerky|barbacoa|chili|meat ?loaf|meatballs?|tacos?|stroganoff")
_BURGER_NOT = re.compile(r"chili (powder|peppers?|sauce)|peppers?, .*chili|meatless|without (meat|beef)|veggie|"
                         r"vegetarian|soyburger|(fish|chicken|turkey|pork|ham|tuna) (steaks?|burgers?|tacos?)")
MAY_CONTAIN = {
    **{k: unnamed_meat for k in ("chicken", "turkey")},
    "beef": lambda t: unnamed_meat(t) or (bool(_BURGER.search(t)) and not _BURGER_NOT.search(t)
                                          and not _rx("chicken|turkey|pork|fish|tuna|salmon").search(t)),
    **{k: _rx(r"seafood|sushi|gumbo|jambalaya|paella|cioppino|bouillabaisse|surimi|shellfish").search
       for k in ("shrimp",)},
    "shellfish": lambda t: bool(EXCLUSIONS["shellfish_allergy"].search(plain(t))),
    "fish": lambda t: bool(EXCLUSIONS["no_seafood"].search(plain(t)) and not _rx(
        "shrimps?|prawns?|crabs?|lobsters?|clams?|oysters?|scallops?|mussels?|crayfish|squid|octopus|snails?|conch|"
        "abalone").search(t)) or bool(_rx("surimi|sushi|imitation crab\\w*|fish sauce|worcestershire|caesar").search(t)),
    "salmon": _rx("sushi|lox|fish, (?:nfs|ns as to type)").search,
    "pork": lambda t: unnamed_meat(t) or bool(EXCLUSIONS["no_pork"].search(plain(t))),
    "lamb": lambda t: unnamed_meat(t) or bool(_rx("gyros?|moussaka|shepherd's pie|haggis").search(t)),
    "egg": EXCLUSIONS["no_egg"].search,
    "dairy": lambda t: bool(EXCLUSIONS["lactose_free"].search(plain(t))),
    "milk": lambda t: bool(_rx(
        r"milkshakes?|custards?|puddings?|flan|ice creams?|frozen yogurts?|lattes?|cappuccino|mocha|hot chocolate|cocoa|"
        r"creamed|cream of|white sauce|cream sauce|alfredo|bisque|chowder|scalloped|au gratin|mashed|pancakes?|"
        r"waffles?|french toast|crepes?|tres leches|dulce de leche|cheese sauce|smoothies?").search(plain(t))),
    "cheese": lambda t: bool(_rx(
        r"cheese\w*|pizzas?|calzones?|stromboli|lasagnas?|quesadillas?|queso|nachos?|enchiladas?|alfredo|parmesan|"
        r"parmigiana|mozzarella|cheddar|ricotta|feta|caesar|pesto|au gratin|ravioli|tortellini|manicotti|cannelloni|"
        r"stuffed shells|moussaka|tiramisu|cannoli|blintz(?:es)?|danish|philly|big mac").search(plain(t))),
    "yogurt": _rx("tzatziki|raita|gyros?|lassi|smoothies?").search,
    "rice": _rx("rice|sushi|risotto|paella|jambalaya|biryani|pilaf|congee|gumbo|dolmas?|stuffed (?:grape|cabbage|pepper)\\w*|"
                "burritos?|arroz|horchata|rice-a-roni|upma|dosas?|idli").search,
    "noodle": _rx("ravioli|tortellini|manicotti|cannelloni|ziti|rigatoni|stroganoff|pad thai|pho|chop suey|couscous|"
                  "minestrone|goulash|tetrazzini|casserole|alfredo|spaghettios").search,
    "potato": _rx("french fries|fries|hash browns?|tater tots?|home fries|latkes?|knish(?:es)?|gnocchi|samosas?|poutine|"
                  "vichyssoise|shepherd's pie|hash|pierogi(?:es)?|chowder|stews?|tots").search,
    "tofu": _rx("miso|soup, hot and sour|pad thai|bean curd|soybean curd|mapo").search,
    "beans": _rx("chili|falafel|refried|minestrone|succotash|burritos?|tofu|miso|natto|tempeh|"
                 "vegetables, mixed|cowpeas|black-?eyed peas|split peas|peas, split|soybeans, mature|soybean curd|"
                 "soy ?nuts?|veggie burgers?").search,
    "legumes": lambda t: bool(_rx(r"soy|soy(?:bean|burger|nut)s?|cowpeas|black-?eyed peas|peas, split|veggie burgers?")
                              .search(re.sub(r"soy[- ]based sauce|soy sauce|soybean oil|shoyu", " ", t))
                              and not re.search(r"\boil\b|^shortening|^margarine|^salad dressing|soy sauce made from", t)),
    "fruit": lambda t: bool(_FRUIT.search(_NOT_FRUIT.sub(" ", t))),
    "dark_green": _rx("watercress|arugula|bok choy|pak choi|mesclun|spring mix|florentine|spanakopita|saag|palak").search,
    "whole_grain": _rx(r"rye|pumpernickel|popcorn|sunchips|multi-?grain|whole[- ](?:grain|wheat)|barley|buckwheat|oats?|"
                       r"oatmeal|granola|muesli|quinoa|bulgur|graham").search,
    "porridge": _rx(r"(?<!cookies, )oatmeal(?=, (?:instant|regular|quick|made|nfs|multigrain|reduced sugar))|"
                    r"cream of (?:wheat|rice|rye)|grits|mush|farina|cooked cereal|cereal, cooked|hot cereal").search,
    "dumpling": lambda t: bool(_rx(r"dumplings?|pierogi(?:es)?|ravioli|tortellini|kreplach|wontons?|dim sum").search(t)
                               and "crackers" not in t),
    "tomato": _rx("ketchup|catsup|marinara|salsa|pizzas?|spaghetti sauce|bolognese|lasagnas?|minestrone|ratatouille|"
                  "gazpacho|bloody mary|chili|sloppy joes?|barbecue|bbq|enchiladas?|ravioli|pico de gallo|"
                  "ranchero|rancheros|creole|parmigiana|spanish rice|goulash|cacciatore|cioppino").search,
    "mushroom": _rx("stroganoff|chop suey|marsala|soup, hot and sour|chinese").search,
    "spinach": _rx("florentine|saag|palak|spanakopita|dark[- ]green leafy").search,
    "broccoli": _rx("chinese|stir[- ]fry|dark[- ]green vegetables?").search,
    "cabbage": _rx("egg rolls?|spring rolls?|borscht|chow mein|lo mein|chop suey|chinese|potstickers?|pot stickers?|"
                   "slaw").search,
    "carrot": _rx("vegetables, mixed|mixed vegetables|chinese|coleslaw|egg rolls?|pot roast|stews?").search,
    "corn": _rx(r"(?<!oil, )(?<!syrups, )corn(?! (?:oil|syrup|starch|dogs?))|corn ?bread|corn ?meal|popcorn|polenta|"
                r"grits|hominy|masa|tortilla chips|tacos?|enchiladas?|nachos?|vegetables, mixed|mixed vegetables|succotash|tamales?|posole|pozole").search,
    "green_beans": _rx("vegetables, mixed|mixed vegetables").search,
    "celery": _rx("chinese|chow mein|chop suey|stuffing|mirepoix|(?:chicken|tuna|turkey|waldorf) salad").search,
    "cucumber": _rx("pickles?|relish|tzatziki|gazpacho").search,
    "lettuce": _rx("tossed salad|garden salad|caesar salad|taco salad|cobb salad|chef salad|big mac|whopper").search,
    "bell_pepper": _rx("fajitas?|ratatouille|gazpacho|creole|jambalaya|gumbo|chinese|sofrito|philly").search,
    "chili_pepper": _rx("chil(?:e|i)s? rellenos?|chil(?:e|i)s|tomato chili sauce|salsa|hot sauce|buffalo|kung pao|curry|szechuan|sichuan|sriracha|jerk|picante|pico de gallo|"
                        "enchiladas?|kimchi|tabasco").search,
    "apple": _rx("applesauce|apple\\w*|waldorf|fruit, nfs|cobbler, nfs").search,
    "orange": _rx("oranges?(?! roughy)|ambrosia|citrus|marmalade").search,
    "pear": _rx("fruit cocktail").search,
    "eggplant": _rx("ratatouille|moussaka|baba ghanoush|caponata|parmigiana").search,
    "oatmeal": _rx("muesli|cereal bars?|breakfast bars?|granola\\w*|oat\\w*").search,
    "soy_milk": _rx("non-?dairy milk|soy ?milk|soy beverages?|smoothies?|lattes?").search,
    "peanut": lambda t: bool(_rx(_NUT, _OPAQUE).search(plain(t, True))
                             and not _rx("almonds?|walnuts?|cashews?|pecans?|hazelnuts?|pistachios?|pine nuts?")
                             .search(t)),
}


def text_hit(tag: str, units: list[str]) -> bool:
    """True if a description in ``units`` mentions, or may hide, a food of the dietary exclusion ``tag``."""
    text = (lambda u: u.lower()) if tag == "no_egg" else (lambda u: plain(u, tag == "nut_allergy"))
    return any(EXCLUSIONS[tag].search(text(u)) for u in units)


_MIXED = re.compile(r"\bwith\b|\band\b(?! beef| pork)|sandwich|burrito|pizza|sauce|soup|stew|curry|"
                    r"salad|entree|dinner|bowl|omelet|chili\b|lasagna|burger|dumpling|ravioli|taco|"
                    r"enchilada|quesadilla|pad thai|foo yung|turnover|cookie|cake|pie\b|cracker|"
                    r"seasoning|broth|gravy|bread|cream puff|cereal|puffs|nachos|corn dog|wrap\b|"
                    r"restaurant|fast food|snacks?\b|candies|frozen novelties|ice cream|frozen yogurt")


def refine_groups(desc: str, groups) -> set[str]:
    """Add food groups that the SR category could not supply, for single foods only.  Mixed foods
    are handled by ``mixed_groups``."""
    g = set(groups)
    low = plain(re.sub(r" as ingredient in \w+", "", desc.lower()))
    if _NO_MEAT.search(desc.lower()) or g - {"any_food", "red_meat"}:
        return g
    if re.match(r"(reduced sodium: )?(bologna|frankfurter|luncheon meat|pickle and pimiento|ham, sliced|chicken tenders|"
                r"sausage|salami)", low):
        return g | {"poultry" if "chicken tenders" in low else "red_meat"} if not _rx("turkey").search(low) else \
            g | {"poultry"}
    if _MIXED.search(low):
        return g
    if "red_meat" not in g:
        if _rx(_BIRD).search(low):
            g.add("poultry")
        elif TEXT_RULES["seafood"].search(low):
            g.add("seafood")
        elif TEXT_RULES["red_meat"].search(low):
            g.add("red_meat")
    elif _rx(_BIRD).search(low) and "beef" not in low and "pork" not in low:
        g = (g - {"red_meat"}) | {"poultry"}
    return g


MIXED_SHARE = 1 / 3        # assumed share of the named meat or fish in a mixed ingredient


def mixed_groups(desc: str, groups) -> set[str]:
    """Meat and fish named in a mixed ingredient without a recipe ("spaghetti sauce with meat")."""
    low = plain(desc)
    if set(groups) & {"red_meat", "poultry", "seafood"} or not _MIXED.search(low):
        return set()
    if _NO_MEAT.search(desc.lower()) or re.search(r"seasoning|snack|cookie|cracker", low):
        return set()
    hit = [g for g, rx in (("poultry", _rx(_BIRD)), ("seafood", TEXT_RULES["seafood"]),
                           ("red_meat", TEXT_RULES["red_meat"])) if rx.search(low)]
    return set(hit[:1])


# Desserts, candy, sweet pastry, chocolate and other flavoured milk, fruit in syrup.  Categories of the US survey.
_SWEET_CATEGORY = {1202, 1204, 1206, 1208, 5502, 5504, 5506, 5702, 5704, 5802, 5804, 5806}
_SWEET = _rx(r"cakes?|cookies?|cand(?:y|ies|ied)|chocolate|cocoa|pies?|brownies?|puddings?|ice cream|dough?nuts?|pastry|"
             r"pastries|sweet rolls?|danish|frosted|frosting|cupcakes?|cheesecake|custard|fudge|muffins?|gelatin dessert|"
             r"sherbet|sorbet|popsicle|toffee|caramel|marshmallows?|syrup|jam|jelly|brulee|souffle|ambrosia|mousse|flan|"
             r"tres leche|halvah?|barfi|baklava|basbousa|cobbler|crisp|milkshake|strawberry milk|sweetened|spanish coffee|nutella|frozen dessert|(?:granola|breakfast|nutrition|cereal|snack) bar|"
                 r"sugar coated|honey roasted")
_NOT_SWEET = _rx(r"(?:rice|corn|crab|fish|potato|chinese|bean|scallion|salmon|clam|lobster|codfish) cakes?|english|"
                 r"cornbread|(?:pot|shepherd's|meat|spinach|pizza|cheese souffle|tamale) pies?|(?:cheese|spinach|meat|"
                 r"vegetable|broccoli|squash, winter,|squash, summer,|turkey|chicken|seafood) souffle|timbale|no added sugar|pastry, (?:filled with|meat|cheese)|unsweetened|crisp bread|crispbread|"
                 r"potato pudding|(?:pancakes?|waffles?|french toast), no syrup|without (?:frosting|syrup)|crackers?")


def is_sweet(name: str, category: int) -> bool:
    """True for dishes that the limit on sweets counts."""
    low = name.lower()
    if _NOT_SWEET.search(low):
        return category in _SWEET_CATEGORY and category > 2000
    return bool(_SWEET.search(low)) or category in _SWEET_CATEGORY and (category > 2000 or "flavored" in low)


def fresh_equivalent(desc: str, group: str) -> float:
    """Grams that count towards a group per gram of an ingredient.  Dried foods count with the weight they had
    fresh or have after cooking: fruit and egg lose about three quarters of their weight in drying."""
    low = desc.lower()
    if group == "dairy":
        return milk_equivalent(desc)
    if group == "dried_fruit" or (group == "egg" and "dried" in low):
        return 4.0
    if group == "legumes" and low.endswith(", raw"):
        return 2.5
    return 1.0


def milk_equivalent(desc: str) -> float:
    """Grams of milk per gram of a dairy food, from the cup equivalents of the US guidelines
    (1 cup of milk, 245 g = 1.5 oz natural cheese = 2 oz processed cheese = 2 cups cottage cheese)."""
    low = desc.lower()
    if "cottage" in low:
        return 0.5
    if "sauce" in low:
        return 1.0
    if "ricotta" in low:
        return 2.0
    if "cream cheese" in low or re.search(r"\bcream\b|butter\b", low):
        return 0.0
    if re.search(r"process|american|spread", low) and "chees" in low:
        return 4.3
    if "chees" in low or "queso" in low:
        return 5.8
    if re.search(r"milk.*\bdry\b|dry.*milk", low):
        return 8.0
    return 1.0


def chinese_equivalent(desc: str, group: str) -> float:
    """Like ``fresh_equivalent``, with the protein-based exchange amounts of the Chinese guideline for soy foods and
    cheese: 50 g dry soybeans = 145 g firm, 280 g soft or 110 g dried tofu = 730 g soy milk, and 100 g milk = 10 g cheese.  Legumes are
    counted in cooked grams, 125 g for 50 g dry.  Fresh cheeses (cottage, ricotta, cream cheese) and cheese sauce
    keep the factors of ``milk_equivalent``, because the exchange amount fits ripened cheese only."""
    low = desc.lower()
    if group == "dairy" and "chees" in low and milk_equivalent(desc) >= 4:
        return 10.0
    if group == "legumes" and re.search(r"soy ?milk", low):
        return 125 / 730
    if group == "legumes" and re.search(r"soy|tofu", low):
        if "fried" in low:                                   # counted like dried tofu
            return 125 / 110
        if "tofu" in low or "curd" in low:
            return 125 / (280 if "soft" in low else 145)
        if "roasted" in low:                                 # as dry as the raw beans
            return 2.5
    return fresh_equivalent(desc, group)


# --------------------------------------------------------------------------------------
# Estimates from carbohydrate and total sugars, for amounts that the source data do not list
# --------------------------------------------------------------------------------------
DRY_BEANS = 0.4                         # dry weight per cooked weight of other beans
STARCH_OF_DRY_GRAIN = 75.0              # g carbohydrate without sugars in 100 g dry rice, flour or oats, about 66 to 80
_GRAIN_CATEGORIES = {"Cereal Grains and Pasta", "Baked Products", "Breakfast Cereals"}
_GRAIN_SNACK = re.compile(r"^snacks,.*(corn|popcorn|pretzel|rice cake|cracker|granola|tortilla)|^tortilla")
_NOT_GRAIN = re.compile(r"^(cornstarch|leavening|tapioca|baking chocolate)|cellophane|mung bean|potato (chips|sticks)|wheat gluten|shrimp cracker")
_SUGARED = re.compile(r"(?<!un)sweetened|syrup|candied|maraschino|sugar(?!-free| free| snap)|pickles?,.*sweet|relish, sweet|catsup|chocolate|vanilla|"
                      r"strawberry(?!,)|flavou?r|fruit|ice cream|eggnog|honey\b|baked, canned|barbecue|sweet sauce|sherbet|dessert|frozen yogurt|"
                      r"whipped|dulce de leche|peanut (butter|spread)|glazed|coated")
_NOT_SUGARED = re.compile(r"unsweetened|no sugar added|without (added )?sugar|(juice|water) pack")
# sugars of the plain food in g per 100 g, by category
_OWN_SUGAR = {"Dairy and Egg Products": 5.0, "Fruits and Fruit Juices": 10.0, "Vegetables and Vegetable Products": 5.0,
              "Legumes and Legume Products": 4.0, "Nut and Seed Products": 5.0}
_NO_ADDED_SUGAR = {"Cereal Grains and Pasta", "Spices and Herbs", "Poultry Products", "Finfish and Shellfish Products", "Beef Products",
                   "Pork Products", "Lamb, Veal, and Game Products"}


def dry_grain(desc: str, category: str | None, carb: float, sugars: float) -> float:
    """Estimated dry grain in one gram of an ingredient: carbohydrate without sugars, divided by that of dry grain.  Ready meals
    without a recipe count as zero, so the amount of a plan is rather too low."""
    low = desc.lower()
    if category is None:                                    # a few flours are not in SR Legacy
        return 1.0 if low.startswith("flour") else 0.0
    if not (category in _GRAIN_CATEGORIES or _GRAIN_SNACK.search(low)) or _NOT_GRAIN.search(low):
        return 0.0
    return max(0.0, carb - sugars) / STARCH_OF_DRY_GRAIN


def added_sugar(desc: str, category: str | None, carb: float, sugars: float) -> float:
    """Estimated added sugar in one gram of an ingredient.  Sweetened dairy, fruit, vegetables, legumes and nuts keep the
    sugars of the plain food, plain ones have none.  In all other products every sugar counts as added, which is rather too high."""
    low = desc.lower()
    if category is None or category in _NO_ADDED_SUGAR:
        return 0.0
    if category in _OWN_SUGAR:
        text = low.replace("fruit", "") if category.startswith("Fruit") else low
        plain_food = not _SUGARED.search(text) or _NOT_SUGARED.search(low)
        return 0.0 if plain_food else max(0.0, sugars - _OWN_SUGAR[category]) / 100
    return sugars / 100


_GRAIN = re.compile(r"^(rice|brown rice|wheat|corn|oats|rye|barley|buckwheat|millet|quinoa|cereals)\b")
_TUBER = {"potato", "sweet potato", "cassava", "taro"}


def staple_groups(species: str, groups) -> set[str]:
    """Food classes of the Chinese guideline that the American groups do not separate: grains, tubers, soy foods and
    other beans."""
    food = food_identity(species)
    if food is None:
        return set()
    if "legumes" in groups:
        return {"soy" if food == "soy" else "other_beans"}
    if food in _TUBER and groups & {"starchy", "sweet_potato"}:
        return {"tuber"}
    return {"grain"} if _GRAIN.search(food) and groups & {"any_food", "starchy", "whole_grain"} else set()


# --------------------------------------------------------------------------------------
# Identity of foods for the "distinct foods" rules
# --------------------------------------------------------------------------------------
# Different descriptions of the same food count once.  Generic and mixed entries never count.
_GENERIC = re.compile(
    r"as ingredient|table fat|\bfats?\b|drippings|cookie|cake|\bpies?\b|pie crust|snack|\bbars?\b|"
    r"restaurant|fast food|relish|mirepoix|vitamin|^iron|folic|calcium|^fiber|cracker|doughnut|muffin|"
    r"pastr|danish|ice cream|cream puff|custard|candied|maraschino|syrup|topping|sandwich|burger|"
    r"burrito|pizza|taco|nachos|fajita|enchilada|quesadilla|lasagna|ravioli|tortellini|entree|dinner|"
    r"with |egg roll|dumpling|potsticker|wonton|ramen bowl|rice bowl|curry|casserole|chili|stew|salad|"
    r"meat loaf|meatballs|omelet|foo yung|stir fry|hot chocolate|pancake|waffle|french toast|crepe|"
    r"croissant|scone|biscuit|sweet rolls|cinnamon buns|breading|other vegetables|^vegetables|^white$|"
    r"^fruit$|^berries$|fruit cocktail|mixed|luncheon|spread|catsup|pickle|juice|chips|puffs|tots|"
    r"dip$|protein isolate|soy flour|cones|phyllo|pretzel|popcorn|cereal$|hot dog|corn dog|sausage|"
    r"frankfurter|bologna|salami|pepperoni|mortadella|headcheese|scrapple|loaf|thuringer|knackwurst|"
    r"bratwurst|braunschweiger|kielbasa|pate$|chorizo|peel|dulce de leche|egg substitute|"
    r"gordita|dosa|pakora|empanada|\btart\b|turnover|vegetarian fillets|sloppy|^cereals:quaker|"
    r"stuffing|croutons|dessert|sundae|cobbler|parsley|coriander|chives|ginger|garlic$|pepper$")
_SAME = [(re.compile(rx), name) for rx, name in (
    (r"non-dairy milk|(coconut|almond|soy|oat|rice) milk", "plant drink"),
    (r"tomato", "tomato"), (r"sweet potato", "sweet potato"), (r"potato", "potato"),
    (r"^beef|roast beef|^steak|barbecue beef", "beef"), (r"^veal", "veal"), (r"^pork|^ham\b|bacon|: ham|barbecue pork", "pork"),
    (r"^lamb", "lamb"), (r"^chicken|chicken breast|barbecue chicken", "chicken"),
    (r"^fish", "fish"), (r"^turkey|turkey breast", "turkey"),
    (r"^eggs?$|^egg white|^eggs?:", "egg"), (r"yogurt|kefir", "yogurt"),
    (r"cheese|queso", "cheese"), (r"^milk|buttermilk", "milk"), (r"^cream$", "cream"),
    (r"brown rice|rice:brown|wild rice", "brown rice"), (r"^rice|^flour:rice", "rice"),
    (r"oats|oat bran|oatmeal", "oats"), (r"\brye\b", "rye"), (r"barley", "barley"),
    (r"buckwheat", "buckwheat"), (r"corn(meal| flour| grits)?$|^corn|grits|hominy|^flour:corn", "corn"),
    (r"^bread|^rolls|bagel|tortilla|^flour|^pasta|macaroni|vermicelli|noodles|bulgur|wheat|couscous|"
     r"focaccia|breadsticks|garlic bread|pan dulce", "wheat"),
    (r"onion|scallion", "onion"), (r"pepper", "pepper"), (r"mushroom", "mushroom"),
    (r"lettuce", "lettuce"), (r"refried|pinto", "pinto beans"), (r"black turtle|black bean|beans:black",
     "black beans"), (r"kidney", "kidney beans"), (r"lima", "lima beans"), (r"lentil", "lentils"),
    (r"white beans|beans:white|navy|great northern|baked beans", "white beans"), (r"sprouts$", "bean sprouts"),
    (r"mung", "mung beans"),
    (r"beans:snap|green beans", "green beans"), (r"green peas|peas:green", "green peas"),
    (r"soybean|edamame|tofu|^soy", "soy"), (r"peanut", "peanut"), (r"almond", "almond"),
    (r"cashew", "cashew"), (r"walnut", "walnut"), (r"squash|zucchini", "squash"),
    (r"^cabbage", "cabbage"), (r"^apple", "apple"), (r"^clams?$", "clam"), (r"^oysters?$", "oyster"),
    (r"peach", "peach"), (r"^pears?$", "pear"), (r"^mangos?$", "mango"), (r"^oranges?$", "orange"),
    (r"coconut", "coconut"), (r"spinach", "spinach"), (r"raisins|grapes", "grape"),
    (r"^carrots?", "carrot"))]


def food_identity(species: str) -> str | None:
    """Name under which a species counts as one food, or None if it is generic or mixed."""
    species = species.removesuffix(":dried")
    if _GENERIC.search(species) and not re.search(r"refried|^black beans|^pinto beans", species):
        return None
    for rx, name in _SAME:
        if rx.search(species):
            return name
    return species.split(":")[0] if species.startswith(("squash", "peas")) else species


_FAMILY_DROP = re.compile(r"\b(fresh|frozen|canned|cooked|raw|dried|classic|reduced sodium|low sodium|"
                          r"from restaurant|from fast food|homemade|ns as to.*)\b")


# FNDDS entries that are ingredients or sauces rather than something to serve
NOT_SERVED = re.compile(r"^(milk, (evaporated|condensed)|coconut, packaged|coconut cream|sausage gravy|"
                        r"seafood sauce|cheese, .*dry (grated|curd)|sun-dried tomatoes|water chestnut|"
                        r"(plantain|winter squash|summer squash.*|eggplant|rutabaga|turnip|asparagus|beets|corn|"
                        r"green beans|green peas|cactus|collards|mustard greens|broccoli raab|"
                        r"brussels sprouts|onions|lemon|lime|cranberries|cookie, batter or dough), raw$|"
                        # raw or uncooked animal foods and dry products
                        r"(beef|fish|clams|oysters|egg)\b.*, raw$|.*\buncooked$|steak tartare|ceviche|"
                        r"sushi, NFS|sushi,? (roll,? |topped with )(salmon|tuna)|textured vegetable protein, dry|"
                        # parts of a dish that the survey records separately
                        r"potato (only )?from puerto rican|topping from|egg, yolk only|almond paste|"
                        r"(sesame|flax|chia) seeds$|lomi salmon|rhubarb|caviar|beef taco filling|cranberry sauce)", re.I)
_GRAIN_DISH = re.compile(r"\b(pastas?|noodles?|macaroni|spaghetti|ravioli|tortellini|lasagna|rice|biryani|"
                         r"risotto|paella|barley|quinoa|couscous|bulgur|lo mein|chow mein|pad thai)\b")
_BEAN_DISH = re.compile(r"\b(beans?|lentils?|chickpeas?|blackeyed peas|split peas|hummus)\b(?<!green beans)")


_STARCH_DISH = re.compile(r"\b(sandwich|sub|burgers?|\w*burger|wraps?|burritos?|tacos?|pizza|calzone|fufu|casabe|cassava|"
                          r"tamales?|quesadillas?|enchiladas?|gordita|empanadas?|dumplings?|pot ?stickers?|egg rolls?|"
                          r"spring rolls?|sushi|congee|stuffing|bao buns?|chinese pancake|cornbread|on (?:\w+ ){0,2}bun|on (?:white|wheat)( bread| bun)?)\b")
_NO_STARCH = re.compile(r"\bno bun\b|\bburger patty\b")


def dish_head(name: str, role: str = "") -> str:
    """Kind of a dish; a meal holds one dish per kind.  Pasta, rice and other grains, bread, cereals, sandwiches
    and every dish of the role staple are one kind, bean dishes another; every other dish takes the first word of its name."""
    t = name.lower()
    return "grain dish" if role == "staple" or _GRAIN_DISH.search(t) or \
        _STARCH_DISH.search(t) and not _NO_STARCH.search(t) else "bean dish" if _BEAN_DISH.search(t) else \
        re.split(r"[^a-z]+", t)[0]


def dish_family(name: str) -> str:
    """Near-duplicate dishes of the source data share the first part of their name."""
    f = _FAMILY_DROP.sub(" ", name.lower().split(",")[0])
    return re.sub(r"\s+", " ", f).strip()
