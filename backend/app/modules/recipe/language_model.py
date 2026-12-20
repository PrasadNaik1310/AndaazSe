"""Replaceable language-model interface for recipe reconstruction.

The model only rephrases. Quantities never pass through it: each ambiguous phrase is swapped
for a {{Qn}} placeholder before the call and filled in afterwards from confirmed data. Any
output that drops a placeholder or introduces a number not in the input is rejected.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Protocol

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

PLACEHOLDER_RE = re.compile(r"\{\{Q\d+\}\}")
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")


@dataclass(frozen=True)
class StepDraft:
    """One cooking line with ambiguous phrases already replaced by {{Qn}} placeholders."""

    text: str
    checkpoint: str | None


@dataclass(frozen=True)
class Interpretation:
    title: str | None
    instructions: list[str | None]  # one per draft; None means "use the fallback for this line"


class RecipeLanguageModel(Protocol):
    name: str

    def interpret(self, drafts: list[StepDraft], dish_hint: str | None) -> Interpretation: ...


class RuleBasedLanguageModel:
    """Offline default. Leaves every line to the deterministic fallback."""

    name = "rules"

    def interpret(self, drafts: list[StepDraft], dish_hint: str | None) -> Interpretation:
        return Interpretation(title=None, instructions=[None] * len(drafts))


SYSTEM_PROMPT = """You turn a home cook's spoken Hinglish cooking instructions into clear English \
steps for a first-time cook.

Rules:
- Return one English instruction per input line, in the same order, imperative voice, one or \
two short sentences each.
- Copy every placeholder like {{Q1}} exactly once, verbatim, where that amount belongs. Never \
replace, explain or drop a placeholder.
- Never add a quantity, number, time or temperature that is not in the input line.
- Keep sensory cues the cook gave (colour, smell, texture), translated to English.
- Do not add steps, ingredients or advice that the cook did not say.
- Also give a short dish title, or null if the dish is unclear.

Reply with JSON only: {"title": string or null, "steps": [string, ...]}"""


def validate_instruction(source: str, candidate: object) -> str | None:
    """Accept the model's line only if it keeps all placeholders and invents no numbers."""
    if not isinstance(candidate, str) or not candidate.strip():
        return None
    if sorted(PLACEHOLDER_RE.findall(source)) != sorted(PLACEHOLDER_RE.findall(candidate)):
        return None
    allowed = set(NUMBER_RE.findall(PLACEHOLDER_RE.sub("", source)))
    produced = set(NUMBER_RE.findall(PLACEHOLDER_RE.sub("", candidate)))
    if not produced <= allowed:
        return None
    return candidate.strip()


def parse_interpretation(raw: str, drafts: list[StepDraft]) -> Interpretation:
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return RuleBasedLanguageModel().interpret(drafts, None)
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return RuleBasedLanguageModel().interpret(drafts, None)
    steps = data.get("steps") if isinstance(data, dict) else None
    if not isinstance(steps, list) or len(steps) != len(drafts):
        return RuleBasedLanguageModel().interpret(drafts, None)
    title = data.get("title")
    title = title.strip() if isinstance(title, str) and title.strip() else None
    if title and NUMBER_RE.search(title):
        title = None
    return Interpretation(
        title=title,
        instructions=[validate_instruction(d.text, s) for d, s in zip(drafts, steps, strict=True)],
    )


class BedrockClaudeLanguageModel:
    """Claude on Amazon Bedrock (Messages API via the Bedrock Mantle endpoint)."""

    name = "bedrock"

    def __init__(self, settings: Settings, client=None):
        self.model_id = settings.bedrock_model_id
        if client is None:
            from anthropic import AnthropicBedrockMantle

            client = AnthropicBedrockMantle(
                aws_region=settings.bedrock_region or settings.aws_region
            )
        self.client = client

    def interpret(self, drafts: list[StepDraft], dish_hint: str | None) -> Interpretation:
        if not drafts:
            return Interpretation(title=None, instructions=[])
        lines = [
            {"line": i + 1, "text": d.text, "checkpoint": d.checkpoint}
            for i, d in enumerate(drafts)
        ]
        user = json.dumps({"dish_hint": dish_hint, "lines": lines}, ensure_ascii=False)
        try:
            response = self.client.messages.create(
                model=self.model_id,
                max_tokens=8000,
                output_config={"effort": "low"},
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user}],
            )
        except Exception:  # provider failure must never block a recipe; fall back to rules
            logger.exception("Bedrock interpretation failed; using rule-based fallback")
            return RuleBasedLanguageModel().interpret(drafts, dish_hint)
        if response.stop_reason == "refusal":
            return RuleBasedLanguageModel().interpret(drafts, dish_hint)
        text = "".join(b.text for b in response.content if b.type == "text")
        return parse_interpretation(text, drafts)


def get_language_model(settings: Settings | None = None) -> RecipeLanguageModel:
    settings = settings or get_settings()
    if settings.recipe_llm_provider.lower() == "bedrock":
        return BedrockClaudeLanguageModel(settings)
    return RuleBasedLanguageModel()
