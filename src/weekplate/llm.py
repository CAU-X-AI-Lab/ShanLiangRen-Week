"""Minimal client for the optional language model compiler (needs the ``anthropic`` package and an API key).

Any object with ``call(system, user) -> {"text": str, "meta": dict}`` works, so
another provider can be used by passing ``client=``.
"""
from __future__ import annotations


class AnthropicClient:
    def __init__(self, model: str = "claude-opus-5-6", effort: str = "low", max_tokens: int = 8000):
        try:
            import anthropic                   # reads ANTHROPIC_API_KEY from the environment
        except ImportError:
            raise RuntimeError("the llm compiler needs the anthropic package: "
                               "pip install 'weekplate[llm]'") from None
        self._sdk = anthropic.Anthropic()
        self.model, self.effort, self.max_tokens = model, effort, max_tokens

    def call(self, system: str, user: str) -> dict:
        r = self._sdk.messages.create(
            model=self.model, max_tokens=self.max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user}], output_config={"effort": self.effort})
        text = "".join(b.text for b in r.content if b.type == "text")
        return {"text": text, "meta": {"model": r.model, "stop_reason": r.stop_reason}}
