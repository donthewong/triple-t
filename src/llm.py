"""Shared Claude client — the single place the pipeline talks to the LLM.

Design goals:
  * One integration point. M2 (extraction), M3 (trace inference) and M5
    (semantic gap judgement) all call `get_llm().structured(...)`.
  * Grounded + parseable. We use Claude's structured outputs
    (`output_config.format`) so every response is valid JSON matching a schema.
  * Never crashes the demo. If there is no API key, the network is down, or the
    request fails, `structured()` returns None and the caller falls back to a
    deterministic heuristic. The pipeline therefore runs identically offline.
"""
from __future__ import annotations

import json
from typing import Any, Optional

import config


class LLM:
    def __init__(self) -> None:
        self.offline = config.OFFLINE
        self.model = config.MODEL
        self._client = None
        if not self.offline:
            try:
                import anthropic

                self._client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
            except Exception:
                # Library missing or key rejected at construction — degrade.
                self.offline = True

    # ------------------------------------------------------------------ #
    @property
    def online(self) -> bool:
        return not self.offline and self._client is not None

    def structured(
        self,
        system: str,
        prompt: str,
        schema: dict[str, Any],
        *,
        thinking: bool = False,
        max_tokens: int = 4096,
    ) -> Optional[dict[str, Any]]:
        """Return a dict matching `schema`, or None if offline / on any failure."""
        if not self.online:
            return None
        try:
            if thinking:
                # Extended thinking needs budget_tokens < max_tokens.
                budget = 2048
                if budget >= max_tokens:
                    max_tokens = budget + 1024
            kwargs: dict[str, Any] = dict(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={"format": {"type": "json_schema", "schema": schema}},
            )
            if thinking:
                kwargs["thinking"] = {"type": "enabled", "budget_tokens": budget}
            resp = self._client.messages.create(**kwargs)
            if getattr(resp, "stop_reason", None) == "refusal":
                return None
            text = next((b.text for b in resp.content if b.type == "text"), None)
            return json.loads(text) if text else None
        except Exception as exc:  # noqa: BLE001 - demo robustness over precision
            print(f"[llm] falling back to heuristic ({type(exc).__name__}: {exc})")
            return None

    def complete(
        self, system: str, prompt: str, *, max_tokens: int = 700
    ) -> Optional[str]:
        """Free-text completion (used for agent dialogue turns). None if offline."""
        if not self.online:
            return None
        try:
            resp = self._client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
            )
            return next((b.text for b in resp.content if b.type == "text"), None)
        except Exception as exc:  # noqa: BLE001
            print(f"[llm] complete() fell back ({type(exc).__name__}: {exc})")
            return None

    def web_answer(self, query: str, *, max_tokens: int = 700) -> Optional[str]:
        """Best-effort live literature/web search via Claude's server-side tool.

        Returns a short grounded answer with citations, or None if offline, if
        web search is disabled, or on any failure (the Theory Agent then falls
        back to the curated white-paper reference list, so the demo never breaks).
        """
        if not self.online or not config.WEB_SEARCH:
            return None
        try:
            resp = self._client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=(
                    "You are a physics-literature scout for an EIC systems-engineering "
                    "review. Search for recent papers that bear on the question and "
                    "answer in 3-4 sentences, citing source titles."
                ),
                messages=[{"role": "user", "content": query}],
                tools=[{"type": "web_search_20250305", "name": "web_search",
                        "max_uses": 3}],
            )
            parts = [b.text for b in resp.content if getattr(b, "type", "") == "text"]
            text = " ".join(p.strip() for p in parts if p).strip()
            return text or None
        except Exception as exc:  # noqa: BLE001
            print(f"[llm] web_answer() unavailable ({type(exc).__name__}: {exc})")
            return None


_SINGLETON: Optional[LLM] = None


def get_llm() -> LLM:
    global _SINGLETON
    if _SINGLETON is None:
        _SINGLETON = LLM()
    return _SINGLETON
