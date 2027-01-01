"""Language model compiler: profile summary and request text to a list of typed constraints."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import schema as S

PROMPT_DIR = Path(__file__).with_name("prompts")


def _vocab_block() -> tuple[str, str, str]:
    v = S.vocab()
    lines = []
    for sec, label in (("ingredients", "食材 (kind=ingredient)"),
                       ("food_groups", "食物组 (kind=food_group)"),
                       ("attributes_rule", "规则属性 (kind=attribute)"),
                       ("attributes_subjective", "主观属性 (kind=attribute)")):
        lines.append(f"{label}:")
        lines += [f"  {k}: {'、'.join(syn)}" for k, syn in v[sec].items()]
    members = "\n".join(f"  {k} ⊃ {', '.join(m)}" for k, m in v["members"].items())
    forbids = "\n".join(f"  {k}: 禁止 {', '.join(m)}" for k, m in v["diet_forbids"].items())
    return "\n".join(lines), members, forbids


def system_prompt() -> str:
    vocab, members, forbids = _vocab_block()
    guide = (PROMPT_DIR / "guide.md").read_text(encoding="utf-8").strip()
    return ((PROMPT_DIR / "compile.md").read_text(encoding="utf-8")
            .replace("{GUIDE}", guide).replace("{VOCAB}", vocab)
            .replace("{MEMBERS}", members).replace("{FORBIDS}", forbids))


def user_prompt(request: str, person: dict) -> str:
    exc = "、".join(person["exclusions"]) or "无"
    sex = "男" if person["sex"] == "M" else "女"
    return (f"人物档案：模板 {person['template']}，目标 {person['goal']}，饮食限制 {exc}，"
            f"{person['age']} 岁，{sex}\n诉求：{request}\n请按系统说明输出 JSON。")


def parse_output(text: str) -> list:
    """The constraint list of a model answer; raises ValueError if there is none."""
    i, j = text.find("{"), text.rfind("}")
    if i < 0 or j <= i:
        raise ValueError("the model returned no JSON object")
    obj = json.loads(text[i:j + 1])
    cs = obj.get("constraints") if isinstance(obj, dict) else None
    if not isinstance(cs, list):
        raise ValueError("the model returned no constraint list")
    return cs


def compile_request(client, request: str, person: dict) -> list:
    """One model call.  The caller validates the returned constraints."""
    if not re.search(r"\S", request):
        return []
    res = client.call(system_prompt(), user_prompt(request, person))
    if not isinstance(res, dict) or not isinstance(res.get("text"), str):
        raise TypeError('client.call must return {"text": str} with an optional "meta" dict')
    if (res.get("meta") or {}).get("stop_reason") == "refusal":
        raise ValueError("the model declined the request")
    return parse_output(res["text"])
