"""Deterministic detection of ambiguous quantity cues in Hinglish transcript text.

Pure functions only: no database, no network. The same text always gives the same cues,
so cue ingredient/context can be recomputed safely whenever a cue is read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

from app.modules.cue_detection import lexicon

# Bare intensifiers are only quantity cues when an ingredient follows closely
# ("thoda namak" yes, "thoda pakne do" no).
WEAK_VARIANTS = frozenset(
    {
        "thoda",
        "thodi",
        "thode",
        "zara",
        "itna",
        "itni",
        "itne",
        "aise",
        "aisa",
        "थोड़ा",
        "थोड़ी",
        "थोड़े",
        "थोड़ा",
        "थोड़ी",
        "थोड़े",
        "इतना",
        "इतनी",
        "इतने",
        "ऐसा",
        "ऐसे",
    }
)
WEAK_LOOKAHEAD_WORDS = 3
INGREDIENT_WINDOW_CHARS = 40


@dataclass(frozen=True)
class DetectedCue:
    phrase: str  # surface text as spoken, e.g. "thoda sa"
    phrase_key: str  # stable key, e.g. "thoda_sa"
    category: str
    start: int  # character offsets in the source text
    end: int
    ingredient: str | None
    context_key: str | None


@dataclass(frozen=True)
class IngredientMention:
    ingredient: str
    surface: str
    start: int
    end: int


@dataclass(frozen=True)
class StatedQuantity:
    ingredient: str
    quantity: Decimal
    unit: str
    start: int
    end: int


def _alternation(words) -> str:
    ordered = sorted(set(words), key=len, reverse=True)
    return "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in ordered)


@lru_cache
def _phrase_regex() -> re.Pattern[str]:
    variants = [v for _, vs in lexicon.AMBIGUOUS_PHRASES.values() for v in vs]
    # Exclude Devanagari punctuation (U+0964/U+0965) from the word character class.
    boundary = r"[\w\u0900-\u0963]"
    return re.compile(rf"(?<!{boundary})(?:{_alternation(variants)})(?!{boundary})", re.IGNORECASE)


@lru_cache
def _variant_to_key() -> dict[str, str]:
    return {
        _norm(v): key for key, (_, variants) in lexicon.AMBIGUOUS_PHRASES.items() for v in variants
    }


@lru_cache
def _ingredient_regex() -> re.Pattern[str]:
    variants = [v for vs in lexicon.INGREDIENTS.values() for v in vs]
    boundary = r"[\w\u0900-\u0963]"
    return re.compile(rf"(?<!{boundary})(?:{_alternation(variants)})(?!{boundary})", re.IGNORECASE)


@lru_cache
def _ingredient_lookup() -> dict[str, str]:
    return {_norm(v): key for key, variants in lexicon.INGREDIENTS.items() for v in variants}


@lru_cache
def _stated_regex() -> re.Pattern[str]:
    number = rf"(?:\d+(?:\.\d+)?|{_alternation(lexicon.NUMBER_WORDS)})"
    unit = _alternation(lexicon.UNITS)
    return re.compile(rf"\b(?P<num>{number})\s*(?P<unit>{unit})\b", re.IGNORECASE)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def normalize_phrase(phrase: str) -> str:
    """Map any spoken variant to its phrase_key; unknown phrases get a slug."""
    norm = _norm(phrase)
    return _variant_to_key().get(norm) or re.sub(r"[^\w]+", "_", norm, flags=re.UNICODE).strip("_")


def category_for_phrase_key(phrase_key: str) -> str:
    entry = lexicon.AMBIGUOUS_PHRASES.get(phrase_key)
    return entry[0] if entry else lexicon.SUBJECTIVE_QUANTITY


def normalize_ingredient(name: str) -> str:
    norm = _norm(name)
    return _ingredient_lookup().get(norm, norm)


def find_ingredients(text: str) -> list[IngredientMention]:
    lookup = _ingredient_lookup()
    return [
        IngredientMention(lookup[_norm(m.group(0))], m.group(0), m.start(), m.end())
        for m in _ingredient_regex().finditer(text)
    ]


def extract_context(text: str) -> str | None:
    lowered = _norm(text)
    for key, triggers in lexicon.CONTEXTS.items():
        if any(re.search(rf"\b{re.escape(t)}\b", lowered) for t in triggers):
            return key
    return None


def _nearest_ingredient(
    mentions: list[IngredientMention], start: int, end: int, text: str
) -> IngredientMention | None:
    """Prefer the ingredient right after the cue ("thoda sa namak"), else right before."""
    after = [
        m
        for m in mentions
        if m.start >= end
        and m.start - end <= INGREDIENT_WINDOW_CHARS
        and not re.search(r"[।.!?;\n]", text[end : m.start])
    ]
    if after:
        return min(after, key=lambda m: m.start)
    before = [
        m
        for m in mentions
        if m.end <= start
        and start - m.end <= INGREDIENT_WINDOW_CHARS
        and not re.search(r"[।.!?;\n]", text[m.end : start])
    ]
    return max(before, key=lambda m: m.end) if before else None


def _ingredient_follows_closely(text: str, end: int, mentions: list[IngredientMention]) -> bool:
    for m in mentions:
        if m.start >= end:
            gap_words = len(text[end : m.start].split())
            if gap_words <= WEAK_LOOKAHEAD_WORDS - 1:
                return True
    return False


def detect_cues(text: str) -> list[DetectedCue]:
    mentions = find_ingredients(text)
    context = extract_context(text)
    lookup = _variant_to_key()
    cues: list[DetectedCue] = []
    for match in _phrase_regex().finditer(text):
        surface = match.group(0)
        key = lookup[_norm(surface)]
        weak = _norm(surface) in {
            _norm(value) for value in WEAK_VARIANTS
        } or lexicon.AMBIGUOUS_PHRASES[key][0] == (lexicon.DEICTIC_QUANTITY)
        if weak and not _ingredient_follows_closely(text, match.end(), mentions):
            continue
        ingredient = _nearest_ingredient(mentions, match.start(), match.end(), text)
        cues.append(
            DetectedCue(
                phrase=surface,
                phrase_key=key,
                category=lexicon.AMBIGUOUS_PHRASES[key][0],
                start=match.start(),
                end=match.end(),
                ingredient=ingredient.ingredient if ingredient else None,
                context_key=context,
            )
        )
    # Sensory checkpoints are also recognized by grammatical context ("until ...",
    # "jab tak ..."), so detection is not limited to a fixed phrase list.
    for pattern in lexicon.CHECKPOINT_PATTERNS:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            if any(match.start() < cue.end and cue.start < match.end() for cue in cues):
                continue
            surface = match.group(0).strip()
            if not surface:
                continue
            start = match.start() + len(match.group(0)) - len(match.group(0).lstrip())
            end = start + len(surface)
            ingredient = _nearest_ingredient(mentions, start, end, text)
            cues.append(
                DetectedCue(
                    phrase=surface,
                    phrase_key=normalize_phrase(surface),
                    category=lexicon.JUDGEMENT,
                    start=start,
                    end=end,
                    ingredient=ingredient.ingredient if ingredient else None,
                    context_key=context,
                )
            )
    cues.sort(key=lambda cue: cue.start)
    return cues


def find_stated_quantities(text: str) -> list[StatedQuantity]:
    """Amounts the cook said out loud ("2 cup doodh"). Never inferred, only parsed."""
    mentions = find_ingredients(text)
    stated: list[StatedQuantity] = []
    for m in _stated_regex().finditer(text):
        ingredient = _nearest_ingredient(mentions, m.start(), m.end(), text)
        if ingredient is None:
            continue
        num = _norm(m.group("num"))
        value = Decimal(lexicon.NUMBER_WORDS.get(num, num))
        stated.append(
            StatedQuantity(ingredient.ingredient, value, _norm(m.group("unit")), m.start(), m.end())
        )
    return stated


def extract_checkpoint(text: str) -> str | None:
    for pattern in lexicon.CHECKPOINT_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(0).strip()
    return None


def is_actionable(text: str) -> bool:
    """True when a transcript line describes a cooking action rather than chatter.
    Naming an ingredient alone ("aaj gajar ka halwa banayenge") is not an action."""
    lowered = _norm(text)
    if any(re.search(rf"\b{re.escape(w)}\b", lowered) for w in lexicon.ACTION_WORDS):
        return True
    return extract_checkpoint(text) is not None


def detect_dish(text: str) -> str | None:
    lowered = _norm(text)
    for dish, variants in lexicon.DISHES.items():
        if any(re.search(rf"\b{re.escape(v)}\b", lowered) for v in variants):
            return dish
    return None
