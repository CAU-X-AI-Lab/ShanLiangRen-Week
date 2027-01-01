"""Public interface: ``WeekPlanner().plan(Profile(...), request)``."""
from __future__ import annotations

import copy
import json
import re
import time
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

import numpy as np

from . import templates as T
from .check_request import check_request
from .constraints import Instance
from .corpus import GROUPS, SLOTS, Corpus
from .dishfacts import ATTR_TABLE, DishFacts, load_subjective
from .evaluate import admissible, day_value, distinct, evaluate, meal_count, meal_energy, qty_vector, servable, weekly_limits
from .pools import pref_pools
from .rows import compile_request as build_rows
from .schema import TEMPLATES
from .solve import solve_request
from .taxonomy import EXCLUSIONS
from .validator import validate

ASSETS = Path(__file__).with_name("assets")
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
DIETS = tuple(EXCLUSIONS)
PROFILE_FOR = {"seafood": "no_seafood", "dairy": "lactose_free", "nuts_seeds": "nut_allergy", "egg": "no_egg",
               "red_meat+poultry": "pescatarian"}
SUGAR_WARNING = 0.2     # mean share of total sugars in the energy target above which a warning is given
EXPLAINS = ("too_few_foods_left", "too_little_food_left", "limited_by_template", "impossible_minimum")
LARGEST_GAP = 0.2       # largest relative distance of the energy need from the supported range
# "一个鸡蛋", "两杯牛奶", "200克": an amount of food in a Chinese request
AMOUNT = re.compile(r"[0-9一二两三四五六七八九十半]+\s*(?:个(?!星期|礼拜|月|人|菜)|杯|碗|份|克|斤|两(?!天|次|顿)|盒|片|块|毫升)[^，,。；;！!？?\s]{0,4}")


def describe(c: dict) -> str:
    """One constraint in plain English."""
    v = lambda x: str((x or {}).get("value", "")).replace("_", " ")
    sc, p, food = c.get("scope") or {}, c.get("params") or {}, v(c.get("target"))
    typ, unit = c["type"], (c.get("params") or {}).get("unit", "days")
    if typ == "exclusion":
        text = f"no {food}" + "".join(f", except {v(e)}" for e in c.get("exceptions") or [])
    elif typ == "repetition_cap":
        text = f"{food} on at most {p.get('max')} {unit}"
    elif typ == "inclusion":
        text = f"{food} on at least {p.get('min')} {unit}"
    elif typ == "nutrition_goal":
        return f"goal {food}, as in the profile"
    elif typ == "conditional":
        i, t = c["condition"]["if"], c["condition"]["then"]
        text = (f"on days with {v(i)} at {'/'.join(i['meals'])}: "
                f"{'no ' if t['type'] == 'exclusion' else 'only '}{v(t['target'])} at {'/'.join(t['meals'])}")
        return f"{text} ({c['strength']})"
    else:
        every = "every dish" if p.get("mode", "all_dishes") == "all_dishes" else "at least one dish per meal"
        text = f"{every} {food}"
    days, meals = sc.get("days", []), sc.get("meals", [])
    when = "all week" if len(days) == 7 else "/".join(DAYS[d] for d in days) or "never"
    when += "" if len(meals) == len(SLOTS) else ", " + "/".join(meals)
    prio = f", priority {c['priority']}" if c.get("priority") else ""
    return f"{text} ({when}; {c['strength']}{prio})"


@dataclass
class Profile:
    """Person data that fix the guideline layer."""
    sex: str                          # "F" | "M"
    age: int
    height_cm: float
    weight_kg: float
    activity: float = 1.6             # physical activity level, 1.2 to 2.4
    goal: str = "maintain"            # maintain | weight_loss | muscle_gain | cardiometabolic
    template: str = "CN-2022"         # CN-2022 | US-DGA
    exclusions: list = field(default_factory=list)      # subset of DIETS

    @property
    def bmi(self) -> float:
        return self.weight_kg / (self.height_cm / 100) ** 2

    def validate(self) -> None:
        if self.sex not in ("F", "M") or self.goal not in T.GOALS:
            raise ValueError("sex must be F or M and goal one of " + ", ".join(T.GOALS))
        if self.template not in TEMPLATES:
            raise ValueError("template must be one of " + ", ".join(TEMPLATES))
        if not isinstance(self.exclusions, (list, tuple)) or set(self.exclusions) - set(DIETS):
            raise ValueError("exclusions must be a subset of " + ", ".join(DIETS))
        for name, lo, hi in (("age", 18, 70), ("height_cm", 130, 220), ("weight_kg", 35, 200),
                             ("activity", 1.2, 2.4)):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not lo <= value <= hi:
                raise ValueError(f"{name} must be a number between {lo} and {hi}")
        if not 16 <= self.bmi <= 50:
            raise ValueError(f"body mass index {self.bmi:.1f} is outside 16 to 50; check height and weight, or see "
                             "a health professional instead of using this tool")
        if self.goal == "weight_loss" and self.bmi < 18.5:
            raise ValueError("weight_loss is not offered for a body mass index below 18.5")

        need, (lo, hi) = self.energy_need(), T.ENERGY_LIMITS
        if not (1 - LARGEST_GAP) * lo <= need <= (1 + LARGEST_GAP) * hi:
            raise ValueError(f"the estimated need of {need:.0f} kcal is too far from the supported {lo:.0f} to {hi:.0f}")

    def energy_need(self) -> float:
        return T.energy_need(self.sex, self.age, self.weight_kg, self.height_cm, self.activity, self.goal)

    def instance(self) -> Instance:
        self.validate()
        E = T.energy_target(self.sex, self.age, self.weight_kg, self.height_cm, self.activity,
                            self.goal)
        daily, weekly, coverage, frequency = T.template_rules(self.template, E, self.exclusions, self.goal, self.age)
        return Instance(template=self.template, goal=self.goal, energy=E,
                        exclusions=list(self.exclusions),
                        daily=daily, weekly=weekly, coverage=coverage, frequency=frequency,
                        structure=T.meal_structure(self.template))

    def notes(self) -> list:
        """Points about the profile that a user should see before using a plan."""
        need = self.energy_need()
        lo, hi = T.ENERGY_LIMITS
        out = []
        if not lo <= need <= hi:
            out.append(dict(kind="energy_clipped", estimated=round(need),
                            used=round(float(np.clip(need, lo, hi)))))
            if self.goal == "weight_loss" and lo >= need / 0.85:
                out[-1]["detail"] = "the raised target leaves no energy deficit, so do not expect weight loss"
        if self.bmi < 18.5:
            out.append(dict(kind="low_body_mass_index", bmi=round(self.bmi, 1)))
        strict = [x for x in self.exclusions if "allergy" in x or x in ("lactose_free", "no_egg")]
        if strict:
            out.append(dict(kind="allergy_not_verified", exclusions=strict,
                            detail="dishes are screened by their descriptions only"))
        return out


HINTS = {"not understood": "not understood; try one food and one requirement per clause, for example 牛肉最多两天 or 周三不吃鱼",
         "food not in the vocabulary": "food not in the vocabulary; use a food listed in assets/vocabulary.json"}


@dataclass
class PlanResult:
    status: str                       # ok | best_effort | no_plan_in_pools | timeout | check_failed
    plan: list | None                 # 7 days, {meal: [{dish, fdc_id, portion, grams}, ...]}
    constraints: list                 # accepted request constraints
    questions: list                   # parts of the request that need clarification
    rejected: list                    # constraints that would relax the guideline layer
    warnings: list                    # profile notes, contradictions, shortages
    issues: list                      # changes the validator made to the constraints
    report: dict                      # recomputed guideline and request checks
    stages: list                      # solver stages with status, time and gap
    seconds: float

    @property
    def needs_attention(self) -> bool:
        """True if the user should answer or confirm something before using the plan."""
        return bool(self.questions or self.rejected or self.warnings or self.status != "ok")

    def to_json(self, **kw) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, default=float, **kw)

    def notices(self) -> list[str]:
        """Constraints, questions, rejections and warnings as text lines."""
        return (["READ AS   " + describe(c) for c in self.constraints] +
                [f"QUESTION  {q.get('source_span') or q['cid']}  ({HINTS.get(n := (q.get('params') or {}).get('note', ''), n)})"
                 for q in self.questions] +
                [f"REJECTED  {r['constraint'].get('source_span', '')}  ({r['reason']})"
                 for r in self.rejected] +
                ["WARNING   " + json.dumps(w, ensure_ascii=False, default=float)
                 for w in self.warnings])

    def to_text(self) -> str:
        out = [f"status: {self.status} ({self.seconds:.1f} s)"] + self.notices()
        for d, day in enumerate(self.plan or []):
            out.append(DAYS[d])
            for s in SLOTS:
                out += [f"  {s:9s} {x['grams']:5.0f} g  {x['dish']}" for x in day[s]]
        return "\n".join(out)


class WeekPlanner:
    """Plans weeks from one corpus.

    k: candidate dishes per meal, doubled once if no plan exists; time_limit, stage_time, refine_time: solver limits in seconds."""

    def __init__(self, corpus: Corpus | None = None, k: int | None = None, time_limit: float = 300.0,
                 stage_time: float = 100.0, refine_time: float = 10.0, labels: str | Path | None = None):
        """``corpus`` replaces the shipped dishes; ``labels`` is its table of subjective attributes.  Without
        that table, requirements about subjective attributes come back as questions.  ``k`` is the number of candidate
        dishes per day and meal, by default 60 for CN-2022, which has more rules, and 40 for US-DGA."""
        labels = labels or (None if corpus is not None else ATTR_TABLE)
        self.corpus = corpus if corpus is not None else Corpus.load(ASSETS / "corpus.json.gz")
        self.facts = DishFacts(self.corpus, subjective=load_subjective(self.corpus, labels) if labels else None)
        self.k = k
        self.limits = dict(time_limit=time_limit, stage_time=stage_time, refine_time=refine_time)

    def candidates(self, inst: Instance) -> int:
        return self.k or (60 if inst.template == "CN-2022" else 40)

    @staticmethod
    def _person(profile: Profile) -> dict:
        return dict(template=profile.template, goal=profile.goal,
                    exclusions=list(profile.exclusions), age=profile.age, sex=profile.sex)

    def compile(self, profile: Profile, request: str, compiler: str = "rules", client=None) -> dict:
        """Request text to validated constraints.  ``compiler`` is "rules" (offline) or "llm"."""
        if not isinstance(request, str):
            raise TypeError("request must be a string")
        profile.validate()
        person = self._person(profile)
        if compiler == "rules":
            from .compile_rules import compile_request
            return validate(compile_request(request, person), person)
        if compiler == "llm":
            from .compile_llm import compile_request
            if client is None:
                from .llm import AnthropicClient
                client = AnthropicClient()
            return self.accept(compile_request(client, request, person), request, profile)
        raise ValueError("compiler must be 'rules' or 'llm'")

    def accept(self, raw: list, request: str, profile: Profile) -> dict:
        """Validate the constraints that a language model wrote for ``request``.  Clauses with a listed
        term for an allergy, an illness or a pregnancy lead to a question, also if the model did not ask one."""
        from .compile_rules import health_questions
        asked = [str(c.get("source_span") or "").strip("，,。！？!?；; \n") for c in raw
                 if isinstance(c, dict) and c.get("type") == "unresolved"]
        missing = [q for q in health_questions(request)
                   if not any(a and (a in q["source_span"] or q["source_span"] in a) for a in asked)]
        return validate(raw + missing, self._person(profile))

    def plan(self, profile: Profile, request: str = "", compiler: str = "rules", client=None,
             constraints: list | None = None) -> PlanResult:
        """Plan one week.  Pass ``constraints`` to skip the compiler (they are still validated)."""
        t0 = time.time()
        inst = profile.instance()
        corpus = self.corpus.for_template(inst.template)
        rep = self.compile(profile, request, compiler, client) if constraints is None else \
            self._validated(constraints, profile)
        rows, constraints, questions = self._rows(rep["constraints"], inst)
        warnings = profile.notes() + rep["contradictions"] + self.availability(inst, rows)
        amounts = [m.group() for m in AMOUNT.finditer(request)]
        if re.search(r"[少低减控][^，。]{0,2}[油盐钠]|清淡", request):
            warnings.append(dict(kind="salt_and_oil_not_modelled",
                                 detail="the requirement does not lower salt or cooking oil; sodium only stays below the daily limit"))
        if amounts:
            warnings.append(dict(kind="amounts_not_modelled", text=amounts,
                                 detail="a constraint counts days or meals, not pieces or grams"))
        warnings += [dict(kind="no_effect", **u) for u in rows.vacuous]
        warnings += [dict(kind="impossible_minimum", cid=i.cid, minimum=i.bound, possible=i.n_units(inst))
                     for i in rows.items if i.kind == "incl" and i.bound > i.n_units(inst)]
        for f in inst.frequency:                        # a requirement for more meals of a group than the template allows
            has = corpus.group_g[:, GROUPS.index(f.group)] > 0
            warnings += [dict(kind="limited_by_template", cid=i.cid, group=f.group, minimum=i.bound, maximum=f.b)
                         for i in rows.items if i.kind == "incl" and i.bound > f.b and has[i.mask].all()]
        stages = []
        for k in (self.candidates(inst), 2 * self.candidates(inst)):                 # one retry with larger candidate pools
            pools, _ = pref_pools(inst, corpus, rows, k)
            left = max(1.0, self.limits["time_limit"] - (time.time() - t0))
            res = solve_request(inst, corpus, pools, rows, **{**self.limits, "time_limit": left})
            stages += [dict(candidates=k, **r) for r in res["stages"]]
            if res["status"] != "no_plan_in_pools":
                break
        if res["plan"] is None and not any(w.get("kind") in EXPLAINS for w in warnings):
            warnings.append(self._conflict(profile, constraints))
        # the user gets portions with four decimals, so these are the ones to check
        raw = res["plan"] and [{s: [(i, round(p, 4)) for i, p in day[s]] for s in SLOTS} for day in res["plan"]]
        status = res["status"]
        report = self.check(raw, inst, rows) if raw else {}
        met = {x["cid"] for x in report["request_items"] if x["met"]} if raw else set()
        # small amounts do not count towards the template's meals, so a plan can still meet such a requirement
        warnings = [w for w in warnings if not (w.get("kind") == "limited_by_template" and w["cid"] in met)]
        share = 4 * np.mean(report["information"]["total_sugars_g"]) / inst.energy if raw else 0.0
        if share > SUGAR_WARNING:
            warnings.append(dict(kind="high_total_sugars", percent_of_energy=round(100 * share),
                                 detail="no rule limits total sugars; people with diabetes should not use the plan"))
        if raw and not (report["guideline_ok"] and report["request_hard_ok"]):
            status = "check_failed"
        return PlanResult(
            status=status, plan=self._readable(raw),
            constraints=constraints, questions=questions, rejected=rep["rejected"],
            warnings=warnings, issues=rep["issues"], report=report, stages=stages, seconds=time.time() - t0)

    def _conflict(self, profile: Profile, constraints: list, seconds: float = 60.0) -> dict:
        """Which single request constraint or dietary exclusion must go for a plan to exist (within ``seconds``)."""
        end, single, tried, late = time.time() + seconds, [], 0, 0
        options = [(c["cid"], c.get("source_span") or describe(c), profile, [x for x in constraints if x is not c])
                   for c in constraints if c["type"] != "nutrition_goal"]
        options += [(x, "dietary exclusion", replace(profile, exclusions=[y for y in profile.exclusions if y != x]),
                     constraints) for x in profile.exclusions]
        for name, text, who, rest in options:
            left = end - time.time()
            if left < 2.0:
                break
            tried += 1
            inst = who.instance()
            rows, _, _ = self._rows(copy.deepcopy(rest), inst)
            corpus = self.corpus.for_template(inst.template)
            pools, _ = pref_pools(inst, corpus, rows, self.candidates(inst))
            limit = min(left, max(5.0, seconds / len(options)))
            res = solve_request(inst, corpus, pools, rows, time_limit=limit, stage_time=limit, refine_time=0)
            if res["plan"]:
                single.append(dict(without=name, text=text))
            late += res["status"] == "timeout"
        if single:
            advice = "drop or soften one of these"
        elif late or tried < len(options):
            advice = "the search for the cause ran out of time, so it is not known; ask for less or raise time_limit"
        else:
            advice = "no single constraint or exclusion explains it; ask for less or remove several exclusions"
        return dict(kind="conflict", plan_exists_without=single, tried=tried, timed_out=late, of=len(options),
                    advice=advice)

    def _rows(self, cs: list, inst: Instance) -> tuple:
        """Request rows, the constraints they hold and the questions.  Constraints that the week model
        cannot represent become questions."""
        rows = build_rows("request", cs, inst, self.facts)
        reasons = {u["cid"]: u.get("reason") or u.get("note", "") for u in
                   rows.unresolved + rows.unsupported + rows.clarify}
        for c in cs:
            if c["type"] != "unresolved" and c["cid"] in reasons:
                c["type"], c["params"] = "unresolved", {"note": "not modelled: " + reasons[c["cid"]]}
        return (rows, [c for c in cs if c["type"] != "unresolved"],
                [c for c in cs if c["type"] == "unresolved"])

    def availability(self, inst: Instance, rows) -> list:
        """Food groups of which the request leaves fewer kinds than the guideline minimum."""
        c, ok = self.corpus.for_template(inst.template), np.zeros(len(self.corpus), dtype=bool)
        for d in range(inst.horizon):
            for j, s in enumerate(SLOTS):
                ok |= rows.allowed(d, s, len(c)) & c.slot_mask[:, j]
        ok &= servable(c, inst)
        out = []
        for x in inst.coverage:
            kinds = set()
            for i in np.flatnonzero(ok):
                kinds |= c.covered_species(int(i), x.group, inst.structure.portion_hi)
            if len(kinds) < x.K:
                w = dict(kind="too_few_foods_left", group=x.group, minimum=x.K, left=sorted(kinds))
                out.append({**w, **self._advice(x.group, inst)})
        for x in inst.weekly:                          # amounts that the remaining dishes cannot supply
            if x.X <= 0 or not x.q.startswith("g:"):
                continue
            grams = np.sort(np.where(ok, qty_vector(c, x.q), 0.0))[::-1]
            most = inst.structure.portion_hi * inst.repeat.max_per_week * float(grams[:28].sum())
            if most < x.X:
                out.append(dict(kind="too_little_food_left", group=x.q[2:], minimum_g=round(x.X), possible_g=round(most),
                                **self._advice(x.q[2:], inst)))
        return out

    @staticmethod
    def _advice(group: str, inst: Instance) -> dict:
        """What a user can do when a request rules out a food group that the guideline asks for."""
        tag = PROFILE_FOR.get(group)
        if tag is None:
            return dict(advice="the template has no version without this food group; narrow the request")
        other = " (or vegetarian, which also leaves out fish)" if tag == "pescatarian" else ""
        return dict(advice=f"add {tag}{other} to the dietary exclusions to plan without {group}; "
                           f"this also removes foods that the request allows as an exception",
                    profile_change={"exclusions": inst.exclusions + [tag]})

    def _readable(self, plan):
        if plan is None:
            return None
        c = self.corpus
        return [{s: [dict(dish=c.names[i], fdc_id=int(c.ids[i]), portion=p,
                          grams=round(p * float(c.portion_g[i]), 1)) for i, p in day.get(s, [])]
                 for s in SLOTS} for day in plan]

    def _validated(self, constraints, profile: Profile) -> dict:
        if not isinstance(constraints, list) or not all(isinstance(c, dict) for c in constraints):
            raise TypeError("constraints must be a list of objects, see docs/constraints.md")
        return validate(constraints, self._person(profile))

    def to_internal(self, plan: list) -> list:
        """Convert a readable plan for ``check``.  Every dish needs ``fdc_id`` and ``portion`` or
        ``grams``.  Raises ValueError for unknown meals or dishes and for contradictory amounts."""
        row = {int(f): i for i, f in enumerate(self.corpus.ids)}
        out = []
        if not isinstance(plan, (list, tuple)):
            raise ValueError("a plan is a list of days")
        for d, day in enumerate(plan):
            if not isinstance(day, dict):
                raise ValueError(f"day {d} must be an object with the meals {SLOTS}")
            if set(day) - set(SLOTS):
                raise ValueError(f"day {d}: unknown meal {sorted(set(day) - set(SLOTS))}, use {SLOTS}")
            new = {s: [] for s in SLOTS}
            for s, dishes in day.items():
                if not isinstance(dishes, (list, tuple)) or not all(isinstance(x, dict) for x in dishes):
                    raise ValueError(f"day {d}, {s}: a meal is a list of dishes, each an object")
                for x in dishes:
                    for k in ("fdc_id", "portion", "grams"):
                        if k in x and (isinstance(x[k], bool) or not isinstance(x[k], (int, float, np.number))):
                            raise ValueError(f"day {d}, {s}: {k} must be a number, not {x[k]!r}")
                    if "fdc_id" in x and x["fdc_id"] != x["fdc_id"] // 1:
                        raise ValueError(f"day {d}, {s}: fdc_id must be a whole number, not {x['fdc_id']!r}")
                    if "fdc_id" not in x:
                        raise ValueError(f"day {d}, {s}: a dish has no fdc_id")
                    i = row.get(int(x["fdc_id"])) if np.isfinite(x["fdc_id"]) else None
                    if i is None:
                        raise ValueError(f"day {d}, {s}: dish {x['fdc_id']} is not in the corpus")
                    if x.get("dish", self.corpus.names[i]) != self.corpus.names[i]:
                        raise ValueError(f"day {d}, {s}: fdc_id {x['fdc_id']} is '{self.corpus.names[i]}', not "
                                         f"'{x['dish']}'")
                    serving = float(self.corpus.portion_g[i])
                    if "portion" not in x and "grams" not in x:
                        raise ValueError(f"day {d}, {s}: dish {x['fdc_id']} has no portion or grams")
                    p = float(x["portion"]) if "portion" in x else float(x["grams"]) / serving
                    if "grams" in x and not abs(p * serving - float(x["grams"])) <= 1.0:
                        raise ValueError(f"day {d}, {s}: portion and grams of dish {x['fdc_id']} differ")
                    new[s].append((i, p))
            out.append(new)
        return out

    def check_plan(self, profile: Profile, plan: list, constraints: list | None = None) -> dict:
        """Check a readable plan from any source against a profile and optional constraints.

        Constraints that could not be evaluated are listed under ``questions`` and ``rejected``; then
        ``request_hard_ok`` is None instead of True."""
        inst, internal = profile.instance(), self.to_internal(plan)
        if constraints is None:
            return self.check(internal, inst)
        rep = self._validated(constraints, profile)
        rows, _, questions = self._rows(rep["constraints"], inst)
        out = self.check(internal, inst, rows)
        out.update(questions=questions, rejected=rep["rejected"], issues=rep["issues"])
        if (questions or rep["rejected"]) and out["request_hard_ok"]:
            out["request_hard_ok"] = None
        return out

    def check(self, plan: list, inst: Instance, rows=None) -> dict:
        """Recompute every guideline and request quantity from the plan, without the solver."""
        c = self.corpus.for_template(inst.template)
        v = evaluate(plan, inst, c)
        E = inst.energy
        out = dict(guideline_ok=v.feasible, flags=v.flags,
                   daily={x.q: dict(range=[x.L, x.U], values=[day_value(c, d, x.q) for d in plan])
                          for x in inst.daily},
                   meal_energy={s: dict(range=[E * a, E * b],
                                        values=[meal_energy(c, d.get(s, [])) for d in plan])
                                for s, (a, b) in inst.structure.meal_energy.items()},
                   weekly={x.q: dict(range=list(weekly_limits(c, plan, x)), value=sum(day_value(c, d, x.q) for d in plan))
                           for x in inst.weekly},
                   coverage={x.name: dict(minimum=x.K, value=distinct(c, plan, x))
                             for x in inst.coverage},
                   frequency={x.group: dict(range=[x.a, x.b],
                                            value=meal_count(c, plan, x.group, x.min_g))
                              for x in inst.frequency},
                   information={"total_sugars_g": [day_value(c, d, "sugar") for d in plan]})
        if rows is not None:
            r = check_request(plan, rows)
            finite = all(np.isfinite(p) and p > 0 for d in plan for m in d.values() for _, p in m)
            out["request_hard_ok"], out["request_items"] = r["hard_ok"] and finite, r["items"]
            if not finite:                                     # an impossible portion confirms no requirement
                for item in out["request_items"]:
                    item["met"] = False
        return out
