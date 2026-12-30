"""Rule-based request compiler for Chinese text (offline, deterministic).

The rules cover a limited set of sentence patterns (see README).  A clause becomes a constraint only
if every word in it belongs to a food, a day or meal, one cue such as "at most twice", or a short
list of neutral words.  Every other clause is returned as an ``unresolved`` item, a question.
"""
from __future__ import annotations

import re

from . import schema as S

CN_NUM = {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7}
DAY_CH = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
WEEKDAYS, WEEKEND = [0, 1, 2, 3, 4], [5, 6]

# ------------------------------------------------------------------ lexicon
EXTRA_SYNONYMS = {           # common variants that are not in the vocabulary file
    ("ingredient", "chicken"): ["鸡腿", "鸡翅"],
    ("ingredient", "beef"): ["牛排", "牛腩", "肥牛"],
    ("ingredient", "pork"): ["排骨", "五花肉"],
    ("ingredient", "lamb"): ["羊排"],
    ("ingredient", "shrimp"): ["虾"],
    ("ingredient", "egg"): ["鸡蛋", "蛋"],
    ("ingredient", "noodle"): ["面"],
    ("food_group", "meat"): ["荤的", "肉类"],
    ("food_group", "seafood"): ["海产"],
    ("attribute", "fried"): ["炸的", "油炸", "炸物"],
    ("attribute", "spicy"): ["辣的", "辣"],
    ("attribute", "sweets"): ["甜食", "甜点", "甜的"],
}


def _lexicon():
    v = S.vocab()
    lex = []
    for sec, kind in (("ingredients", "ingredient"), ("food_groups", "food_group"),
                      ("attributes_rule", "attribute")):
        for k, syns in v[sec].items():
            for s in syns:
                lex.append((s, kind, k))
    for (kind, k), syns in EXTRA_SYNONYMS.items():
        for s in syns:
            lex.append((s, kind, k))
    # "面食" also means buns, bread and pancakes, so it is asked back
    lex = sorted({x for x in lex if x[0] != "面食"}, key=lambda x: -len(x[0]))
    return lex


LEX = _lexicon()

# (synonym, following characters) that name another food
NEXT_BLOCK = {"南瓜": ("子", "籽"), "芹菜": ("叶",), "苹果": ("汁",), "橙": ("汁",), "橘": ("汁",),
              "梨": ("汁",), "玉米": ("油", "淀粉"), "蛋": ("糕", "挞"), "鸡": ("精",),
              "花生": ("油",), "牛奶": ("巧克力",), "豆腐": ("乳",),
              "面": ("包", "粉", "食", "前", "点", "积", "对", "筋", "糊", "饼", "临", "条", "上", "里")}
# "肉" alone means all meat only after these characters; "鸭肉", "瘦肉" and so on are not in the
# vocabulary
MEAT_BEFORE = "吃要有的上碰荤沾放排多少点是没无天爱别来安配加，。、；！？ "
FISH_BLOCK = "鱿章墨甲鳄鲍"


def find_mentions(text: str) -> list[tuple[int, int, str, str]]:
    """Longest-match, non-overlapping vocabulary mentions: (start, end, kind, key)."""
    taken = [False] * len(text)
    out = []
    for s, kind, k in LEX:
        for m in re.finditer(re.escape(s), text):
            a, b = m.start(), m.end()
            if any(taken[a:b]):
                continue
            if s == "肉" and a > 0 and text[a - 1] not in MEAT_BEFORE:
                continue
            if s in ("鱼", "鱼肉") and a > 0 and text[a - 1] in FISH_BLOCK:
                continue
            if s == "面" and a > 0 and text[a - 1] in "里外方前后上下对见路桌表全当片":
                continue
            if any(text.startswith(x, b) for x in NEXT_BLOCK.get(s, ())):
                continue
            for t in range(a, b):
                taken[t] = True
            out.append((a, b, kind, k))
    return sorted(out)


# ------------------------------------------------------------------ scope words
def _num(s: str) -> int | None:
    if s.isdigit():
        return int(s)
    return CN_NUM.get(s)


_WEEKDAYS_RX = r"工作日|上班的日子|上班那几天|平时上班|上班日"
_WEEKEND_RX = r"周末|礼拜六礼拜天|周六日|星期六星期天"
_SPAN_RX = r"(?:周|礼拜|星期)([一二三四五六日天])(?:到|至|-|~)(?:周|礼拜|星期)?([一二三四五六日天])"
_ONE_DAY_RX = r"(?:周|礼拜|星期)([一二三四五六日天])(?!\s*(?:[次回顿]|天(?!天)))"          # not "一周三次"


def scope_days(t: str) -> list | None:
    """All days that a text names: the union of ranges, "workdays", "weekend" and single days."""
    days: set = set()
    for rx, group in ((_WEEKDAYS_RX, WEEKDAYS), (_WEEKEND_RX, WEEKEND)):
        if re.search(rx, t):
            days |= set(group)
            t = re.sub(rx, " ", t)
    for m in re.finditer(_SPAN_RX, t):
        a, b = DAY_CH[m.group(1)], DAY_CH[m.group(2)]
        days |= set(range(a, b + 1)) if a <= b else set(range(b + 1)) | set(range(a, 7))
    t = re.sub(_SPAN_RX, " ", t)
    days |= {DAY_CH[m.group(1)] for m in re.finditer(_ONE_DAY_RX, t)}
    return sorted(days) or None


MEAL_RX = [("breakfast", r"早上|早饭|早餐|早晨"), ("lunch", r"中午|午饭|午餐|带饭"),
           ("dinner", r"晚上|晚饭|晚餐|夜里"), ("snack", r"加餐|零食|下午茶")]


def scope_meals(t: str) -> list | None:
    ms = [m for m, rx in MEAL_RX if re.search(rx, t)]
    return ms or None


def mk_scope(days, meals) -> dict:
    return {"days": days or list(S.ALL_DAYS), "meals": meals or list(S.MEALS)}


# ------------------------------------------------------------------ cues
P1 = r"最重要|比较在意|尽量一定"
P3 = r"不强求|无所谓|做不到也行|能做到最好"
SOFT = r"最好|尽量|希望|如果能"
EXCL = (r"不想碰|不吃|不要|不能有|不能吃|别安排|别给我排|别排|别上|别放|别来|过敏|拜拜|不喝|戒了|免了|不碰|头疼|"
        r"不想吃|不考虑|去掉|别给我|先停|停一周|就算了|不用安排|别出现|不行|不可以|忌|"
        r"不喜欢|不爱吃|不爱喝|讨厌|受不了|"
        r"别再吃|别吃|别喝|别做|别煮|不做|不上|不放|不安排|不想喝|不沾|绝不")
DISLIKE = r"不喜欢|不爱吃|不爱喝|讨厌"
CAP_HARD = r"(?:最多|顶多|不超过|不能超过)[^，。0-9一二两三四五六七]{0,4}([0-9一二两三四五六七])\s*(?:天|次|回|顿)|([0-9一二两三四五六七])\s*(?:天|次)以内"
CAP3 = r"别天天|不想天天|别每天都|天天来|每天都有.*腻|吃腻|别每天"
CAP2 = r"(?<!至)少吃|别太频繁|稍微控制|控制一下|(?<!至)少安排|少来|不要太多|别太多"
INCL7 = r"每天(?:早上|中午|晚上|早饭|午饭|晚饭)都(?:要|得)|每天都要|每天都得|每天必须|天天都要|每天要有|每天都有|天天(?:都)?(?:得|要)有"
INCL_N = r"(?:至少|起码|最少)[^，。0-9一二两三四五六七]{0,4}([0-9一二两三四五六七])\s*(?:天|次|回|顿)|([0-9一二两三四五六七])\s*(?:天|次)以上"
INCL3 = r"多吃|多安排|多补|多来|多点|多一点|多一些|想多|多加点"
NUM = r"([0-9一二两三四五六七])\s*(?:次|天|回|顿)"
INCL_WEEK = r"(?:一周|每周|一个?星期|每个?星期|这周)[^，。只]{0,3}" + NUM + r"|(?:吃|喝)" + NUM
DAILY = r"每天|天天"
WANT = r"(?<!不)(?<!不太)想(?:吃|喝|来)"


def priority_of(sentence: str):
    if re.search(P1, sentence):
        return "soft", 1
    if re.search(P3, sentence):
        return "soft", 3
    return None, None


def _apply_pri(c: dict, sentence: str) -> dict:
    st, p = priority_of(sentence)
    if st:
        c["strength"], c["priority"] = st, p
    elif c["strength"] == "soft" and c.get("priority") is None:
        c["priority"] = 2
    return c


# ------------------------------------------------------------------ attribute / misc patterns
GOALS = [("cardiometabolic", r"三高|血糖|血压|血脂|尿酸|心血管"),
         ("maintain", r"保持体重|维持体重|维持现在|保持现在|体重保持|维持住|维持就好|保持就好|保持现在的体重"),
         ("muscle_gain", r"增肌|长肌肉|长点肌肉|练肌肉|练力量|健身|增重"),
         ("weight_loss", r"减脂|减肥|减减肥|瘦一点|瘦下来|减重|掉秤|减点肥|减体重|控制体重|体重降|降体重")]
UNRES = [("cost not modelled", r"贵|预算|便宜|省钱|花钱|性价比"),
         ("herb not in vocabulary", r"香菜|葱|姜|蒜|花椒|八角|味精|芹菜叶|紫苏|薄荷"),
         ("appliance not modelled", r"空气炸锅|微波炉|烤箱|电饭煲|高压锅|破壁机|电磁炉"),
         ("availability not modelled", r"买不到|超市|菜市场|外卖|网上买|快递|当季"),
         ("cuisine not in vocabulary", r"川菜|粤菜|湘菜|鲁菜|东北菜|西餐|日料|韩餐|泰餐|淮扬|口味"),
         ("vague taste", r"家常味|妈妈做的|小时候|老家的味|有锅气|下饭")]
PORTABLE = r"带饭|饭盒|带到公司|带走|带去单位|带去公司|能带的"
CHILD = r"孩子|小朋友|小孩|儿子|女儿|娃"
ELDER = r"老人|爸妈|父母|爷爷|奶奶|姥姥|姥爷|外公|外婆|老爸|老妈"
TEETH = r"牙口|嚼不动|咀嚼|软烂|好嚼|牙不好|牙齿"
TOGETHER = r"一起吃|也在|一块吃|一起|陪"
GENEROUS = r"丰盛|吃好一点|加两个菜|加个菜|菜多|请客|朋友来|同学来|来客人|客人来|客人要来|亲戚来|招待客人|聚餐|硬菜|犒劳"
LIGHT = r"清淡|少油少盐|清爽"
QUICK = r"快手|省事|费事|十几分钟|简单点|别太麻烦|麻烦的菜|做起来快"
INFER = [("quick_prep", WEEKDAYS, ["breakfast"], r"赶地铁|赶公交|早上.*(?:没时间|来不及)|没时间做早饭|早上起不来"),
         ("quick_prep", WEEKDAYS, ["dinner"], r"下班.*(?:晚|八点|九点|十点)|加班|到家.*(?:八点|九点|很晚)"),
         ("soft_texture", None, None, r"牙疼|拔了?牙|牙不好|戴牙套|做了牙"),
         ("portable", WEEKDAYS, ["lunch"], r"没有?食堂|中午在公司吃|中午在单位吃")]
COND_IF = r"的话|若|如果|要是|哪天|只要|假如"
CORR = r"^(?:哦对了|啊等下|差点忘了|对了|噢对|哦还有|补充一下|等等|哦|啊)"


def _c(typ, target, scope, strength, priority, params, span, **kw):
    d = {"type": typ, "target": target, "scope": scope, "strength": strength,
         "priority": priority, "params": params, "source_span": span,
         "exceptions": [], "condition": None, "provenance": "stated"}
    d.update(kw)
    return d


def _tgt(kind, key):
    return {"kind": kind, "value": key}


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？!?；;\n])", text)
    return ["，".join(x for cl in re.split(r"[，,]", p.strip()) for x in _run_on(cl)) for p in parts
            if p.strip()]


def _strip(s: str) -> str:
    return s.strip().strip("。！？!?；;，, ")


def clause_groups(span: str) -> list[str]:
    """Split a sentence at commas; a clause that names a food item or a scope word starts a new
    group, other clauses (reasons, priority cues, "孩子也在") join the current group."""
    cls = [x for x in re.split(r"[，,]", span) if x.strip()]
    groups: list[list[str]] = []
    for cl in cls:
        starts = bool(find_mentions(cl)) or scope_days(cl) is not None or \
            scope_meals(cl) is not None or any(re.search(rx, cl) for _, rx in GOALS)
        if not groups or starts:
            groups.append([cl])
        else:
            groups[-1].append(cl)
    return ["，".join(g) for g in groups]


# ------------------------------------------------------------------ is every word understood?
SCOPE_WORDS = (r"工作日|上班的日子|上班那几天|平时上班|上班日|周末|礼拜六和?礼拜天|周六日|周六周日|星期六星期天|"
               r"(?:周|礼拜|星期)[一二三四五六日天](?!\s*(?:[次回顿]|天(?!天)))(?:(?:到|至|-|~)(?:周|礼拜|星期)?[一二三四五六日天])?|"
               r"早上|早饭|早餐|早晨|中午|午饭|午餐|晚上|晚饭|晚餐|夜里|加餐|零食|下午茶")
NEUTRAL = (r"这一?周|本周|下周|这个?星期|一周|每周|每个?星期|一个?星期|一定|必须|麻烦|帮我|给我|我们家?|安排|推荐|"
           r"固定|的日子|有个|家里|最近|里面|还有|以及|或者?|但是|但|不过|另外|所以|比较|稍微|一下|一些|一点|一个|一杯|一份|"
           r"[我你您就也还都再了吧啊的呢哦哈请给帮把将这那本顿碗要吃喝放上做加有里和与跟及点些菜、，,。！!；; ]")
# negated amounts, rewritten before the cues are read
AMOUNTS = [(r"(?:不要|不能|不可以|别|不)(?:少于|低于)", "至少"),
           (r"(?:不要|不能|不可以|别|不)(?:超过|多于)", "最多"),
           (r"(?:不要|别|不想|不用)(?:每天|天天)都?", "别每天")]


def _amounts(text: str) -> str:
    for rx, word in AMOUNTS:
        text = re.sub(rx, word, text)
    return text


def _cues(text: str) -> tuple[set, str]:
    """Kinds of cues in a clause, and what is left of it without cues, foods and neutral words."""
    spans = [(a, b) for a, b, *_ in find_mentions(text)]
    rest = "".join("|" if any(a <= i < b for a, b in spans) else ch for i, ch in enumerate(text))
    kinds = set()
    for kind, rx in (("cap", CAP3), ("incl", INCL7), ("incl", INCL_N), ("cap", CAP_HARD), ("cap", CAP2),
                     ("incl", INCL_WEEK), ("incl", INCL3), ("excl", EXCL), ("incl", WANT), ("incl", DAILY)):
        if re.search(rx, rest):
            kinds.add(kind)
            rest = re.sub(rx, "", rest)
    for rx in (P1, P3, SOFT, SCOPE_WORDS, NEUTRAL):
        rest = re.sub(rx, "", rest)
    return kinds, rest.replace("|", "")


_N = "[0-9一二两三四五六七八九十]"
_DAY = r"(?:周|礼拜|星期)[一二三四五六日天]"
_OPEN = r"(?:就|倒是?|还是?|则|是)?(?:可以|没问题|没关系|都行|随意)(?:吃|喝)?(?:一?点)?(?:的|了|吧)?"
_DAY_NAMES = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
_MEAL_NAMES = {"breakfast": "早饭", "lunch": "午饭", "dinner": "晚饭", "snack": "加餐"}


def _others(clause: str) -> str | None:
    """Names of the days, or of the meals, that ``clause`` leaves out.  None if it names both or neither."""
    days, meals = scope_days(clause), scope_meals(clause)
    if bool(days) == bool(meals):
        return None
    return "和".join(_DAY_NAMES[d] for d in range(7) if d not in days) if days else \
        "和".join(name for m, name in _MEAL_NAMES.items() if m not in meals)


def _plain_exclusion(clause: str) -> bool:
    return bool(find_mentions(clause)) and _one_list(clause) and _cues(clause) == ({"excl"}, "")


def rewrite(sent: str) -> tuple[str, dict]:
    """Bring frequent sentence forms into the form that the cue rules read.

    "周二和周四吃鱼" is at least two of these two days; "牛肉只在周末吃" is no beef on the other days; in
    "工作日不吃鸡蛋，周末可以" the second clause adds nothing.  Only whole clauses in which every word is known are
    rewritten.  Returns the new sentence and {new clause: the user's words}."""
    end = sent[len(sent.rstrip("。！？!?；;\n ")):]
    clauses = [x for x in re.split(r"[，,]", sent[:len(sent) - len(end)]) if x.strip()]
    out, words = [], {}

    def put(new: str, old: str):
        out.append(new)
        words[new] = old

    for cl in clauses:
        foods = find_mentions(cl)
        days = scope_days(cl)
        scope = re.sub(_OPEN + "$", "", cl)
        if not foods and scope != cl and out and _plain_exclusion(out[-1]) and not _cues(scope)[1] and \
                not _cues(scope)[0]:                   # "..., 周末可以"
            before, others = out[-1], _others(scope)
            d0, m0 = scope_days(before), scope_meals(before)
            d1, m1 = days, scope_meals(scope)
            if (d0 and d1 and not m1 and not set(d0) & set(d1)) or \
                    (m0 and m1 and not d1 and not set(m0) & set(m1)):
                words[before] = words.get(before, before) + "，" + cl
                continue
            if not d0 and not m0 and others:
                out.pop()
                put(others + before, words.pop(before, before) + "，" + cl)
                continue
        only = re.sub(r"(?:只|仅)(?:能|可以|想|要)?在?|才", "", cl)
        if foods and only != cl and _one_list(only) and _cues(only) == (set(), "") and _others(only) and \
                re.search(r"只在|仅在|只能在|只想在|才", cl) and re.search("吃|喝|安排|上", cl):
            put(_others(only) + "不吃" + "和".join(cl[a:b] for a, b, *_ in foods), cl)
            continue
        limit = re.sub(r"(?:控制|限制)在(" + _N + r")\s*(天|次|顿)(?:以内|之内|以下)?", r"最多\1\2", cl)
        if foods and limit != cl:
            put(limit, cl)
            continue
        if foods and days and re.search(_DAY, cl) and re.search("吃|喝|安排|来|上", cl) and _one_list(cl) and \
                _cues(cl) == (set(), "") and "或" not in cl and not any(
                    other is not cl and not scope_days(other) and re.search(EXCL, other) and
                    {k for *_, k in find_mentions(other)} & {k for *_, k in foods} for other in clauses):
            put(f"{cl}至少{len(days)}天", cl)
            continue
        out.append(cl)
    return "，".join(out) + end, words


def _run_on(clause: str) -> list[str]:
    """Split "不吃牛肉多吃鱼" before every further verb phrase."""
    out = [""]
    for part in re.split(r"(?=(?:不吃|不喝|不要|别吃|别放|别上|多吃|少吃|多喝|少喝|多来|少来|多安排|少安排))", clause):
        if find_mentions(out[-1]) and _cues(out[-1])[0]:
            out.append(part)
        else:
            out[-1] += part
    return out


def _one_list(clause: str) -> bool:
    """True if the foods of a clause form one list ("牛肉、羊肉和猪肉") and no day or meal follows a list
    that already has its cue ("中午不吃鱼晚上")."""
    foods = find_mentions(clause)
    if not foods:
        return True
    if any(b == a for (_, b, *_), (a, *_) in zip(foods, foods[1:])) and not (        # "牛肉面" is one dish
            re.search(r"都(?:不|别|忌|没)", clause) and                                 # "猪肉牛肉都不吃" names two foods
            not {"noodle", "rice", "porridge", "dumpling"} & {k for *_, k in foods} or
            {k for *_, k in foods} <= {"beef", "pork", "lamb", "chicken", "turkey", "fish", "shrimp", "shellfish"}):
        return False
    between = clause[foods[0][0]:foods[-1][1]]
    for a, b, *_ in reversed(foods):
        between = between[:a - foods[0][0]] + between[b - foods[0][0]:]
    after = clause[foods[-1][1]:]
    return not re.sub(r"[、和与跟及或都还有以 ]", "", between) and \
        not (re.search(SCOPE_WORDS, after) and not _cues(after)[0] and _cues(clause)[0])


def _attribute_rest(clause: str) -> str:
    """What is left of a clause about attributes or goals without the words that the rules know."""
    unknown = any(re.search(rx, clause) for _, rx in UNRES)      # "别放香菜" has its own question
    for rx in [x[-1] for x in INFER + GOALS + UNRES] + \
            [PORTABLE, TEETH, TOGETHER, CHILD, ELDER, GENEROUS, LIGHT, QUICK, P1, P3, SOFT]:
        clause = re.sub(rx, "", clause)
    foods = find_mentions(clause)
    kinds, rest = _cues(clause)
    if not foods and not unknown and re.search("|".join((EXCL, CAP_HARD, CAP2, CAP3, INCL_N, INCL_WEEK)), clause):
        return clause                                  # "不要清淡", "一周两次清淡": negated or counted
    return re.sub(r"[想家会得来有是跟口味]", "", rest)


# Words about the past, a habit or another week.  "下周" may name the planned week, unless the text also speaks of this week.
_NOT_THIS_WEEK = (r"最近(?!(?:比较|特别|就|很|都|也)?(?:想|不想|别|不要|不能|不吃|不喝|打算|在?减|在?增肌|在?健身|在?控制))|"
                  r"(?<!不)(?<!别)(?:吃|喝|买|做)(?:了|过)(?!吧|腻)|平时(?!上班)|平常|以往|一直|经常吃|通常|习惯")


def _other_time(sent: str, text: str) -> bool:
    """True if the sentence tells what the user ate or eats, or speaks of a week that is not planned."""
    plain = re.sub(f"(?:{COND_IF})[^，,]*", "", sent)
    return bool(re.search(_NOT_THIS_WEEK, plain)) or \
        "下周" in sent and bool(re.search(r"这一?周|本周|这个?星期|这个?礼拜", text))


def _plain_condition(a: str, b: str, light: bool) -> bool:
    """True if "if a, b" says only that a food is eaten in ``a`` and, in ``b``, that one is not eaten or that the meal is light."""
    def left(text, words):
        spans = [(x, y) for x, y, *_ in find_mentions(text)]
        text = "".join("" if any(x <= i < y for x, y in spans) else ch for i, ch in enumerate(text))
        return re.sub(words, "", text)
    meal, day = "|".join(rx for _, rx in MEAL_RX), "|那天|当天|当日|哪天|某天|有一天"
    if left(a, f"{COND_IF}{day}|{meal}|吃|喝|有|上|了|的|是|我|这"):
        return False
    if light:
        return not left(b, f"{LIGHT}{day}|{meal}|就|吃|要|得|安排|做|来|一?[点些]|的|了|那")
    no = "别|不要|不能|不吃|不上"
    return len(re.findall(no, b)) == 1 and not left(b, f"{no}{day}|{meal}|就|再|吃|喝|上|安排|做|了|的|那|都|也")


def _scope_unclear(sent: str) -> bool:
    """True for days or meals with other words between them, for days and meals in pairs ("周一中午和周二晚上"), which one scope cannot hold, and for "周一不吃牛肉，鱼也不要" or
    "周五晚上请客，牛肉多一点", where the days of the first clause may or may not hold for the second."""
    seen = False
    for cl in re.split(r"[，,。！？!?；;\n]", sent):
        found = [(m.start(), "d") for rx in (_WEEKDAYS_RX, _WEEKEND_RX, _ONE_DAY_RX) for m in re.finditer(rx, cl)]
        found += [(m.start(), "m") for _, rx in MEAL_RX for m in re.finditer(rx, cl)]
        ends = sorted((m.start(), m.end()) for rx in (_WEEKDAYS_RX, _WEEKEND_RX, _ONE_DAY_RX, *(rx for _, rx in MEAL_RX))
                      for m in re.finditer(rx, cl) if m.group() != "带饭")
        if any(re.sub(r"[、和与跟及到至~的都以还有或每 -]", "", cl[a[1]:b[0]]) for a, b in zip(ends, ends[1:])):
            return True                                # "周一吃鱼周二不吃", "早餐简单点午饭丰盛点"
        order = re.sub(r"(.)\1+", r"\1", "".join(k for _, k in sorted(found)))
        if len(order) > 2:
            return True
        if seen and not found and find_mentions(cl):
            return True
        seen = seen or bool(found)
    return False


def compile_sentences(text: str, person: dict) -> list:
    """(sentence, constraints) for every sentence."""
    excl_by_key: dict = {}
    result = []
    for sent in split_sentences(text):
        out: list = []
        result.append((sent, out))
        span = _strip(sent)
        exc = _all_except(span)
        if exc is not None:
            out.append(exc)
            excl_by_key[exc["target"]["value"]] = exc
            continue
        if re.search(NOT_PLAIN, sent) or _scope_unclear(sent) or _other_time(sent, text):    # left to the user as a whole
            continue
        days, meals = scope_days(sent), scope_meals(sent)
        # ---- correction of an earlier exclusion
        if (re.search(CORR, span) or re.search(r"例外", span)) and \
                re.search(r"可以|没关系|没问题|还行|例外", span) and not re.search(EXCL, span):
            ms = find_mentions(span)
            d = scope_days(span)
            hit = False
            if _cues(re.sub(CORR + "|" + EXC_CUE, "", span))[1]:
                ms = []
            for _, _, kind, key in ms:
                prev = excl_by_key.get(key)
                if prev is not None and d:
                    prev["scope"]["days"] = [x for x in prev["scope"]["days"] if x not in d]
                    prev["source_span"] = prev["source_span"] + "……" + span
                    hit = True
            if hit:
                out.append(None)                       # understood, no constraint of its own
                continue
        # ---- nutrition goal
        for g, rx in GOALS:
            if re.search(rx, sent) and not _attribute_rest(
                    "，".join(x for x in re.split(r"[，,]", span) if re.search(rx, x))):
                out.append(_c("nutrition_goal", _tgt("template", f"{person['template']}/{g}"),
                              mk_scope(None, None), "hard", None, {}, span))
                break
        # ---- conditional
        if re.search(COND_IF, sent) and re.search(r"就|那天|当天", sent):
            m = re.split(r"，|,", span, maxsplit=1)
            if len(m) == 2:
                a, b = m
                ma, mb = find_mentions(a), find_mentions(b)
                ia, ib = scope_meals(a), scope_meals(b)
                if ma and ia and ib:
                    then = None
                    if re.search(LIGHT, b):
                        then = {"type": "attribute_match", "target": _tgt("attribute", "light"),
                                "meals": ib}
                    elif mb and re.search(r"别|不要|不能|不吃|不上", b):
                        then = {"type": "exclusion", "target": _tgt(mb[0][2], mb[0][3]),
                                "meals": ib}
                    if not _plain_condition(a, b, bool(re.search(LIGHT, b))):
                        then = None
                    known = COND_IF + "|" + LIGHT + "|别|不要|不能|不吃|不上|那天|当天|当日"
                    if then and scope_days(span) is None and len(ma) == 1 and len(mb) <= 1 and not _cues(re.sub(known, "", span))[1]:
                        c = _c("conditional", None, mk_scope(None, None), "soft", 2, {}, span,
                               condition={"if": {"kind": ma[0][2], "value": ma[0][3], "meals": ia},
                                          "then": then, "per": "day"})
                        out.append(_apply_pri(c, sent))
                        continue
        if re.search(COND_IF, sent):                   # any other condition is a question
            continue
        # ---- attribute-level detectors, per clause group
        for grp in clause_groups(span):
            found = len(out)
            days, meals = scope_days(grp), scope_meals(grp)
            g_span = grp
            # ---- inferred needs
            for attr, d0, m0, rx in INFER:
                if re.search(rx, grp) and not (attr == "light" and re.search(LIGHT, grp)):
                    out.append(_c("attribute_match", _tgt("attribute", attr),
                                  mk_scope(days or d0, meals or m0), "soft", 3,
                                  {"mode": "all_dishes"}, g_span, provenance="inferred"))
            # ---- shared meals / attributes
            if re.search(CHILD, grp) and re.search(TOGETHER, grp):
                out.append(_apply_pri(_c("shared_meal", _tgt("attribute", "child_friendly"),
                                         mk_scope(days, meals), "soft", 2, {"mode": "all_dishes"},
                                         g_span), grp))
            elif re.search(ELDER, grp) and (re.search(TEETH, grp) or re.search(TOGETHER, grp)):
                out.append(_apply_pri(_c("shared_meal", _tgt("attribute", "soft_texture"),
                                         mk_scope(days, meals), "soft", 2, {"mode": "all_dishes"},
                                         g_span), grp))
            elif re.search(TEETH, grp):
                out.append(_apply_pri(_c("attribute_match", _tgt("attribute", "soft_texture"),
                                         mk_scope(days, meals), "soft", 2, {"mode": "all_dishes"},
                                         g_span), grp))
            if re.search(PORTABLE, grp):
                hard = re.search(r"(?<![不别])要|得|必须", grp) and not re.search(SOFT, grp)
                c = _c("attribute_match", _tgt("attribute", "portable"),
                       mk_scope(days or WEEKDAYS, meals or ["lunch"]), "hard" if hard else "soft",
                       None if hard else 2, {"mode": "all_dishes"}, g_span)
                out.append(_apply_pri(c, grp))
            if re.search(GENEROUS, grp):
                out.append(_apply_pri(_c("time_dependent", _tgt("attribute", "generous"),
                                         mk_scope(days, meals), "soft", 3, {"mode": "at_least_one"},
                                         g_span), grp))
            if re.search(LIGHT, grp) and not re.search(COND_IF, grp):
                specific = days is not None and days not in (WEEKDAYS, list(S.ALL_DAYS)) \
                    and meals is None
                typ, mode = ("time_dependent", "at_least_one") if specific else \
                    ("attribute_match", "all_dishes")
                out.append(_apply_pri(_c(typ, _tgt("attribute", "light"), mk_scope(days, meals),
                                         "soft", 2, {"mode": mode}, g_span), grp))
            if re.search(QUICK, grp) and not any(re.search(rx, grp) for *_, rx in INFER):
                out.append(_apply_pri(_c("attribute_match", _tgt("attribute", "quick_prep"),
                                         mk_scope(days, meals), "soft", 2, {"mode": "all_dishes"},
                                         g_span), grp))
            # ---- out of vocabulary
            for note, rx in UNRES:
                if re.search(rx, grp):
                    out.append(_c("unresolved", None, mk_scope(None, None), "soft", 3,
                                  {"note": note}, g_span))
                    break
            negated = any(re.search(r"[不别没无](?:要|想|用|需要|必|爱|喜欢)?(?:吃|做|太|那么)*(?:" + rx + ")", grp)
                          for rx in (LIGHT, GENEROUS, QUICK, PORTABLE, TEETH))
            if len(out) > found and (negated or _attribute_rest(grp)):  # negated or an unknown word
                out[found:] = [_question("not understood", grp)]
        # ---- food items, clause by clause
        out.extend(_food_items(sent, span, days, meals, excl_by_key))
    return result


# Double negation, "only" and "except" change the meaning of the words around them
NOT_PLAIN = (r"[不别没无][^，,。！？!?；;]{0,10}(?:不行|不可以|不可|不成)|没有?过敏|不过敏|([吃喝要放有])不\1|不讨厌|不忌|不对[^，,。]{1,8}过敏|(?:讨厌|不喜欢|不爱|不想)不|(?:不喜欢|不爱吃?|讨厌|不想吃?)[^，,。]{0,4}也|" + _N + r"\s*[、或到至~～-]*\s*" + _N + r"\s*(?:次|天|回|顿)|"           # "两三次", "12次"
             r"(?:每天|天天|每日|一天|每顿|每餐)[^，,。]{0,8}" + _N + r"\s*(?:次|顿|回)|"        # counts per day
             r"[隔每][一二两三四五六七]天|一半|(?<![不要能以别])(?:少于|低于|超过|多于)|"
             r"(?:最多|顶多|至少|最少|起码|不少于|不超过)(?:能|可以|要|有)?(?:[0-9一二两三四五六七]天)?(?:不吃|不喝|不碰|没有)|不是不|不要不|不能不|别不|没有?[^，。]{1,5}不行|只吃|只喝|只要[^，。]{1,6}(?:就行|就好|[。！]|$)|"
             r"[^，,。！？!?；;\s](?:但是?|不过|可是|然而)|光吃|只能吃|忽略|不用管|除了?|以外|之外|从|开始|以后|之后|以前|之前")
HEALTH_NOTE = "health, allergy or diet statement"
HEALTH = (r"过敏|不耐|糖尿病|怀孕|孕妇|孕期|备孕|哺乳|母乳|喂奶|坐月子|月子餐|产后|断奶|奶水|下奶|催奶|肾病|肾不好|痛风|麸质|素食|吃素|全素|纯素|清真|"
          r"胃不|胃疼|肠胃|上火|嗓子|拉肚子|恶心|手术|化疗|癌|贫血|甲亢|甲减|胃炎|胃溃疡|吃药|服药|"
          r"高血压|高血脂|高血糖|血糖高|血压高|血脂高|高尿酸|尿酸高|哮喘|疹|乳糜泻|心脏病|冠心病|脑梗|中风|肝炎|脂肪肝|结石|胆囊|胰腺|肿|尿酸|华法林|阿司匹林|二甲双胍|胰岛素|抗凝|支架|搭桥|在吃[^，。]{0,6}药|起疙瘩|发痒|透析|克罗恩|肠炎|厌食症|暴食症")
FILLER = (r"(?:你好|您好|谢谢|多谢|麻烦了|辛苦了|拜托|好吃就行|其他随意|其他的?你定|"
          r"就这些|没别的了|没有别的要求|最重要|比较在意|不强求|无所谓|做不到也行|能做到最好|"
          r"尽量|最好|希望如此)[了吧啊哦呀的]*")


def _all_except(span: str) -> dict | None:
    """"除了鸡肉别的肉都不要" and "不要海鲜除了虾": exclude a group except the named foods."""
    no = "(?:" + EXCL + ")"
    m = re.fullmatch(r"除了?(?P<keep>.+?)(?:以外|之外|外)?[，,]?(?:别的|其他的?|其它的?|所有的?)(?P<all>.+?)[都全]?"
                     + no, span) or \
        re.fullmatch(r"(?P<head>.*?)" + no + r"(?P<all>.+?)[，,]?除了(?P<keep>.+?)(?:以外|之外|外)?", span)
    if not m:
        return None
    keep, group = find_mentions(m["keep"]), find_mentions(" " + m["all"])
    head = m.groupdict().get("head") or ""
    left = [_cues(x) for x in (m["keep"], m["all"], head)]
    if not keep or len(group) != 1 or not _one_list(m["keep"]) or any(kinds or rest for kinds, rest in left):
        return None
    return _c("exclusion", _tgt(*group[0][2:]), mk_scope(scope_days(head), scope_meals(head)), "hard",
              None, {}, span, exceptions=[_tgt(k, v) for *_, k, v in keep])


def _keys(c: dict) -> set:
    """Vocabulary keys that a constraint uses."""
    cond = c.get("condition") or {}
    out = {(c.get("target") or {}).get("value")} | {e["value"] for e in c["exceptions"]}
    out |= {(cond.get("if") or {}).get("value"),
            ((cond.get("then") or {}).get("target") or {}).get("value")}
    return out - {None}


def _question(note: str, span: str) -> dict:
    return _c("unresolved", None, mk_scope(None, None), "soft", 3, {"note": note}, span)


# An unknown clause with such a word may change the clauses around it, so the whole sentence is asked
CHANGES = SCOPE_WORDS + "|例外|无所谓|除|不算|平时|其他|其余|改|反而|而是|不过|但|可以|留|只是|换"


def health_questions(text: str) -> list:
    """A question for every clause that mentions an allergy, an illness or a pregnancy."""
    return [_question(HEALTH_NOTE, cl.strip()) for cl in re.split(r"[，,。！？!?；;\n]", text)
            if re.search(HEALTH, cl)]


def _completes(cl: str) -> bool:
    """A clause such as "最多两次" or "不要" that completes the clause before it."""
    rest = cl
    for rx in (EXCL, CAP_HARD, CAP3, CAP2, INCL7, INCL_N, INCL3, INCL_WEEK, SOFT):
        rest = re.sub(rx, "", rest)
    return rest != cl and not re.sub(r"[就都也再了吧啊的呢请给我它们这个吃喝安排一点些太]", "", rest)


def compile_text(text: str, person: dict) -> list:
    """Constraints of all sentences, plus a question for every clause that was not used."""
    pairs = [rewrite(s) for s in split_sentences(text)]
    words = {new: old for _, w in pairs for new, old in w.items()}
    result = _read("".join(s for s, _ in pairs), person)
    for c in result:                                   # quote the user, not the rewritten clause
        for new, old in words.items():
            c["source_span"] = c["source_span"].replace(new, old)
    for i, c in enumerate(result):                     # "周末至少三次鱼", "周三少吃鱼"
        n, p = len(c["scope"]["days"]), c["params"]
        if c["type"] == "inclusion" and p["min"] > n or c["type"] == "repetition_cap" and p["max"] >= n:
            result[i] = _question("the number does not fit the days that the requirement names", c["source_span"])
    return result


def _read(text: str, person: dict) -> list:
    result = []
    for sent, out in compile_sentences(text, person):
        made = [c for c in out if c is not None]
        used = set().union(*[_keys(c) for c in made])
        asked = "，".join(c["source_span"] for c in made if c["type"] == "unresolved")
        whole = None in out or any(c["type"] == "conditional" for c in made) or \
            _all_except(_strip(sent)) is not None
        questions = []
        for cl in [x.strip() for x in re.split(r"[，,]", _strip(sent)) if x.strip()]:
            if re.search(HEALTH, cl):
                questions.append(_question(HEALTH_NOTE, cl))
                continue
            if whole or cl in asked or re.fullmatch(FILLER, cl):
                continue
            named = {k for *_, k in find_mentions(cl)}
            if named:
                understood = named <= used
            else:
                alone = [c for _, o in compile_sentences(cl, person) for c in o if c is not None]
                understood = bool(alone) or bool(re.fullmatch("(?:" + P1 + "|" + P3 + ")[的吧了]*", cl)) or \
                    (bool(made) and _completes(cl))
            if not understood:
                questions.append(_question("not understood", cl))
        asks = [c for c in made + questions if c["params"].get("note") == "not understood"]
        if len(asks) < len(made + questions) and any(re.search(CHANGES, q["source_span"]) for q in asks):
            made, questions = [], [_question("not understood", _strip(sent))]
        result += made + questions
    return result


EXC_CUE = r"没问题|可以|还行|除外|例外|不算|照吃|没关系"


def _classify(cue: str, kind: str, key: str, scope: dict, span: str):
    if re.search(CAP3, cue):
        return _c("repetition_cap", _tgt(kind, key), scope, "soft", 2,
                  {"unit": "days", "max": 3}, span)
    if re.search(INCL7, cue):
        return _c("inclusion", _tgt(kind, key), scope, "hard", None,
                  {"unit": "days", "min": len(scope["days"])}, span)          # every day of the days named
    m = re.search(INCL_N, cue)
    if m:
        return _c("inclusion", _tgt(kind, key), scope, "hard", None,
                  {"unit": "days", "min": _num(m.group(1) or m.group(2))}, span)
    m = re.search(CAP_HARD, cue)
    if m:
        return _c("repetition_cap", _tgt(kind, key), scope, "hard", None,
                  {"unit": "days", "max": _num(m.group(1) or m.group(2))}, span)
    if re.search(CAP3, cue):
        return _c("repetition_cap", _tgt(kind, key), scope, "soft", 2,
                  {"unit": "days", "max": 3}, span)
    if re.search(CAP2, cue):
        return _c("repetition_cap", _tgt(kind, key), scope, "soft", 2,
                  {"unit": "days", "max": 2}, span)
    m = re.search(INCL_WEEK, cue)
    if m and not re.search(EXCL, cue):
        return _c("inclusion", _tgt(kind, key), scope, "hard", None,
                  {"unit": "days", "min": _num(m.group(1) or m.group(2))}, span)
    if re.search(DAILY, cue) and not re.search(EXCL + "|别|不|少", cue):
        return _c("inclusion", _tgt(kind, key), scope, "hard", None,
                  {"unit": "days", "min": len(scope["days"])}, span)
    if re.search(INCL3, cue):
        return _c("inclusion", _tgt(kind, key), scope, "soft", 2,
                  {"unit": "days", "min": min(3, len(scope["days"]))}, span)
    if re.search(EXCL, cue):
        if re.search(DISLIKE, cue):
            return _c("exclusion", _tgt(kind, key), scope, "soft", 1, {}, span)
        soft = re.search(SOFT, cue)
        return _c("exclusion", _tgt(kind, key), scope, "soft" if soft else "hard",
                  2 if soft else None, {}, span)
    if re.search(WANT, cue):
        return _c("inclusion", _tgt(kind, key), scope, "soft", 2, {"unit": "days", "min": 1}, span)
    return None


def _food_items(sent: str, span: str, s_days, s_meals, excl_by_key: dict) -> list:
    if re.search(COND_IF, sent) and re.search(r"就|那天|当天", sent):
        return []
    clauses = [x for x in re.split(r"[，,]", span) if x.strip()]
    ments = [find_mentions(cl) for cl in clauses]
    out, last_excl = [], None
    for i, cl in enumerate(clauses):
        if not ments[i]:
            continue
        group = [cl]
        for j in range(i + 1, len(clauses)):
            if ments[j] or scope_days(clauses[j]) is not None or \
                    scope_meals(clauses[j]) is not None:
                break
            group.append(clauses[j])
        cue = _amounts("，".join(group))
        # exception clause attached to the last exclusion of this sentence
        if last_excl is not None and re.search(EXC_CUE, cue) and not re.search(EXCL, cl):
            if any(_cues(re.sub(EXC_CUE, "", cue))) or not _one_list(cl) or scope_meals(cue):   # "..., 早餐酸奶可以"
                out.append(_question("not understood", "，".join(group)))
                continue
            back = scope_days(cue)
            for _, _, kind, key in ments[i]:
                same = excl_by_key.get(key)
                if back and same is not None:          # "周末可以吃牛肉" lifts the ban on those days
                    same["scope"]["days"] = [x for x in same["scope"]["days"] if x not in back]
                elif not back and key != last_excl["target"]["value"] and \
                        key in S.descendants(last_excl["target"]["value"]):
                    last_excl["exceptions"].append(_tgt(kind, key))
                else:                                  # cannot be expressed as one constraint
                    out.append(_question("not understood", cl))
            continue
        kinds, rest = _cues(re.sub(r"[^，,。]*?(?:除外|例外)", "", cue))
        if kinds == {"incl"} and "或" in cue:             # one of several foods is enough
            rest = "或"
        if not _one_list(re.sub(r"(?:除外|例外).*", "", cl)) if re.search(r"除外|例外", cl) else not _one_list(cl):
            rest = cl
        if (rest or len(kinds) > 1) and not re.search(HEALTH, cue):
            out.append(_question("not understood", "，".join(group)))
            continue
        if len(ments[i]) > 1 and not re.search(r"都|各|分别", cue) and kinds != {"excl"} and \
                any(re.search(rx, cue) for rx in (CAP_HARD, INCL_N, INCL_WEEK)):
            # "牛肉和猪肉一周最多两次": twice each or twice together?
            out.append(_question("the number may count the foods together or one by one", "，".join(group)))
            continue
        d, m = scope_days(cue), scope_meals(cue)
        sc = mk_scope(d, m)
        made = []
        for _, _, kind, key in ments[i]:
            c = _classify(cue, kind, key, {"days": list(sc["days"]), "meals": list(sc["meals"])},
                          span)
            if c is None:                              # a food without a cue, as in "周三吃鱼"
                if not re.search(HEALTH, cue):
                    out.append(_question("not understood", "，".join(group)))
                continue
            if c["strength"] == "hard" and re.search(SOFT, cue):       # "尽量每天吃水果"
                c["strength"], c["priority"] = "soft", 2
            made.append(_apply_pri(c, sent))
            if c["type"] == "exclusion":
                excl_by_key[key] = c
                last_excl = c
        # "X 除外" inside the same clause as the exclusion
        mexc = re.search(r"([^，,。]*?)(?:除外|例外)", cl)
        if mexc and made:
            exk = {k for _, _, _, k in find_mentions(mexc.group(1))}
            keep = [c for c in made if c["target"]["value"] not in exk]
            for c in keep:
                if c["type"] == "exclusion":
                    c["exceptions"] += [_tgt(S.kind_of_key(k), k) for k in sorted(exk)]
            made = keep
        out.extend(made)
    return out


def dedup(cs: list) -> list:
    """Merge constraints with identical match keys (one requirement said in two clauses)."""
    out, seen = [], {}
    for c in cs:
        k = S.match_key(c)
        if k in seen:
            prev = seen[k]
            if c["source_span"] not in prev["source_span"]:
                prev["source_span"] += "，" + c["source_span"]
            continue
        seen[k] = c
        out.append(c)
    return out


# Frequent foods without a vocabulary key.  A clause that names one is still a question, with a clearer reason
UNKNOWN_FOOD = re.compile(r"蔬菜|青菜|面食|面包|馒头|包子|饼|粉丝|瓜|笋|藕|菇|木耳|海带|紫菜|花菜|花椰菜|茄|葡萄|草莓|西瓜|芒果|桃|"
                          r"蓝莓|鸭|鹅|兔|肠|培根|火腿|内脏|肝|咖啡|茶|果汁|饮料|酒|火锅|沙拉|汉堡|披萨|巧克力|蛋糕|饼干")
FOOD_NOTE = "food not in the vocabulary"


def compile_request(request: str, person: dict) -> list:
    out = dedup(compile_text(request, person))
    for c in out:
        if c["params"].get("note") == "not understood" and UNKNOWN_FOOD.search(c["source_span"]) and \
                not find_mentions(c["source_span"]):
            c["params"]["note"] = FOOD_NOTE
    return out
