from decimal import Decimal

from app.models import Recipe
from app.modules.calibration.service import create_version, submit_cue_calibration
from app.modules.cue_detection.service import detect_and_store_cues
from app.modules.recipe.language_model import (
    BedrockClaudeLanguageModel,
    Interpretation,
    RuleBasedLanguageModel,
    StepDraft,
    parse_interpretation,
    validate_instruction,
)
from app.modules.recipe.reconstruction import reconstruct_recipe

from .conftest import make_recording


def _build(db, recording, model=None):
    recipe = Recipe(recording_id=recording.id, title="x", status="QUEUED")
    db.add(recipe)
    db.commit()
    return reconstruct_recipe(db, recipe.id, model or RuleBasedLanguageModel())


def _ingredients(recipe):
    return {i.ingredient: i for i in recipe.ingredients}


def test_uncalibrated_amounts_stay_null_and_labelled(db):
    recording = make_recording(db)
    detect_and_store_cues(db, recording.id)
    recipe = _build(db, recording)
    items = _ingredients(recipe)
    assert recipe.status == "COMPLETED" and recipe.title == "Gajar ka Halwa"
    assert items["sugar"].quantity is None and items["sugar"].calibration_status == "APPROXIMATE"
    assert items["khoya"].quantity is None and items["khoya"].calibration_status == "UNRESOLVED"
    assert items["milk"].quantity == Decimal("1") and items["milk"].calibration_status == "STATED"
    assert all(i.quantity is None for i in recipe.ingredients if i.calibration_status != "STATED")


def test_calibrated_amount_is_used_and_version_pinned(db):
    recording = make_recording(db)
    cue = next(c for c in detect_and_store_cues(db, recording.id) if c.phrase == "thoda sa")
    result = submit_cue_calibration(db, cue, "sugar", Decimal("0.5"), "katori", None)
    recipe = _build(db, recording)
    sugar = _ingredients(recipe)["sugar"]
    assert sugar.calibration_status == "CALIBRATED"
    assert sugar.quantity == Decimal("0.5") and sugar.unit == "katori"
    assert sugar.calibration_version_id == result.version.id
    step = next(s for s in recipe.steps if "0.5 katori" in s.instruction)
    assert "cheeni" in step.instruction

    # A later calibration update must not rewrite the historical recipe.
    create_version(db, result.rule, Decimal("1"), "katori", 1, True)
    db.refresh(recipe)
    assert _ingredients(recipe)["sugar"].calibration_version_id == result.version.id


def test_steps_keep_checkpoints_and_evidence(db):
    recording = make_recording(db)
    detect_and_store_cues(db, recording.id)
    recipe = _build(db, recording)
    steps = sorted(recipe.steps, key=lambda s: s.step_number)
    assert [s.step_number for s in steps] == list(range(1, len(steps) + 1))
    milk = next(s for s in steps if "doodh" in s.instruction)
    assert milk.visual_checkpoint == "jab tak gajar naram na ho jaye"
    # chatter line "Beta dhyan se, haan." is attached as evidence, not a step
    assert not any("dhyan" in s.instruction for s in steps)
    assert sum(len(s.evidence) for s in steps) == len(recording.transcript_segments)


def test_regeneration_is_idempotent(db):
    recording = make_recording(db)
    detect_and_store_cues(db, recording.id)
    recipe = _build(db, recording)
    n_steps, n_ing = len(recipe.steps), len(recipe.ingredients)
    recipe = reconstruct_recipe(db, recipe.id, RuleBasedLanguageModel())
    assert (len(recipe.steps), len(recipe.ingredients)) == (n_steps, n_ing)


def test_model_output_cannot_invent_numbers_or_drop_placeholders():
    src = "ab {{Q1}} cheeni daalo"
    assert validate_instruction(src, "Add {{Q1}} sugar.") == "Add {{Q1}} sugar."
    assert validate_instruction(src, "Add 2 tsp sugar.") is None
    assert validate_instruction(src, "Add {{Q1}} sugar, about 2 tsp.") is None
    assert validate_instruction("1 litre doodh daalo", "Pour in 1 litre of milk.")


def test_parse_interpretation_falls_back_on_bad_json():
    drafts = [StepDraft("ghee garam karo", None)]
    assert parse_interpretation("not json", drafts).instructions == [None]
    good = parse_interpretation('{"title": "Halwa", "steps": ["Heat the ghee."]}', drafts)
    assert good.title == "Halwa" and good.instructions == ["Heat the ghee."]


class _FakeBedrock:
    """Stands in for AnthropicBedrockMantle; echoes English with placeholders kept."""

    def __init__(self):
        self.messages = self
        self.calls = 0

    def create(self, **kwargs):
        import json
        from types import SimpleNamespace

        self.calls += 1
        lines = json.loads(kwargs["messages"][0]["content"])["lines"]
        steps = []
        for line in lines:
            tokens = [t for t in line["text"].split() if t.startswith("{{Q")]
            steps.append(("Do this " + " ".join(tokens)).strip() + ".")
        steps[0] = "Heat 9999 grams of ghee."  # invented number: must be rejected
        payload = json.dumps({"title": "Gajar Halwa", "steps": steps})
        return SimpleNamespace(
            stop_reason="end_turn", content=[SimpleNamespace(type="text", text=payload)]
        )


def test_bedrock_provider_output_is_guarded(db, monkeypatch):
    from app.core.config import Settings

    fake = _FakeBedrock()
    model = BedrockClaudeLanguageModel(Settings(), client=fake)
    recording = make_recording(db)
    detect_and_store_cues(db, recording.id)
    recipe = _build(db, recording, model)
    steps = sorted(recipe.steps, key=lambda s: s.step_number)
    assert fake.calls == 1 and recipe.title == "Gajar Halwa"
    assert "9999" not in " ".join(s.instruction for s in steps)
    assert steps[0].instruction.startswith("Kadhai mein")  # rejected line fell back
    assert any('"thoda sa" (approx.)' in s.instruction for s in steps)


def test_interpretation_defaults():
    assert RuleBasedLanguageModel().interpret([], None) == Interpretation(None, [])
