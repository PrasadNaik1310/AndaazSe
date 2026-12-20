from decimal import Decimal

from app.modules.cue_detection.detector import (
    detect_cues,
    detect_dish,
    extract_checkpoint,
    extract_context,
    find_stated_quantities,
    is_actionable,
    normalize_phrase,
)


def test_detects_core_phrases_with_ingredients():
    cues = detect_cues("Ab thoda sa namak aur ek mutthi bhar kaju daal do")
    assert [(c.phrase_key, c.ingredient) for c in cues] == [
        ("thoda_sa", "salt"),
        ("mutthi_bhar", "cashews"),
    ]


def test_deictic_and_to_taste_categories():
    cues = {c.phrase_key: c for c in detect_cues("itna haldi daalo, cheeni swaad anusaar")}
    assert cues["itna"].category == "DEICTIC_QUANTITY"
    assert cues["itna"].ingredient == "turmeric"
    assert cues["swaad_anusaar"].category == "TO_TASTE"
    assert cues["swaad_anusaar"].ingredient == "sugar"


def test_bare_thoda_without_ingredient_is_not_a_quantity_cue():
    assert detect_cues("thoda pakne do") == []
    assert detect_cues("aise hi chalate raho") == []


def test_variants_share_a_phrase_key():
    assert normalize_phrase("Thodi Si") == "thoda_sa"
    assert normalize_phrase("muthi bhar") == "mutthi_bhar"


def test_context_extraction():
    assert extract_context("tadke mein thoda hing") == "tempering"
    assert extract_context("gajar ka halwa") == "sweet"
    assert extract_context("bas daal do") is None


def test_stated_quantities_are_parsed_not_inferred():
    stated = find_stated_quantities("Phir 1 litre doodh aur do chammach ghee")
    assert [(s.ingredient, s.quantity, s.unit) for s in stated] == [
        ("milk", Decimal("1"), "litre"),
        ("ghee", Decimal("2"), "chammach"),
    ]


def test_checkpoints_and_actions():
    assert extract_checkpoint("pakao jab tak gajar naram na ho jaye") == (
        "jab tak gajar naram na ho jaye"
    )
    assert is_actionable("ghee garam karo")
    assert not is_actionable("beta dhyan se, haan")
    assert detect_dish("aaj gajar ka halwa banayenge") == "Gajar ka Halwa"


def test_verb_daal_is_not_lentils_and_intro_is_not_a_step():
    from app.modules.cue_detection.detector import find_ingredients

    assert [m.ingredient for m in find_ingredients("namak daal do")] == ["salt"]
    assert [m.ingredient for m in find_ingredients("moong dal bhigo do")] == ["lentils"]
    assert not is_actionable("Aaj hum gajar ka halwa banayenge")


def test_detects_devanagari_and_subjective_instructions_from_aws_transcript():
    # Representative original Hindi-script segments from the real AWS Transcribe result.
    transcript = [
        "हाँ थोड़ा सा ज्यादा डालना।",
        "दाल के ऊपर इतना पानी होना चाहिए।",
        "बस थोड़ी सी हल्दी, नमक भी डाल देना।",
        "कढ़ाई में थोड़ा सा तेल डालो।",
        "एक छोटी सी चम्मच के आस पास।",
        "हल्का सुनहरा होने तक भूनो।",
        "जितना तुम्हें पसंद हो।",
        "पानी को पांच मिनट उबालो।",
    ]
    detected = [cue for segment in transcript for cue in detect_cues(segment)]
    phrases = [cue.phrase for cue in detected]
    assert "थोड़ा सा" in phrases or "थोड़ा" in phrases
    assert "इतना" in phrases
    assert "थोड़ी सी" in phrases
    assert "थोड़ा सा" in phrases or "थोड़ा" in phrases
    assert "हल्का सुनहरा" in phrases
    assert "जितना तुम्हें पसंद हो" in phrases
    assert all(
        cue.start < cue.end and cue.phrase in transcript[i]
        for i, segment in enumerate(transcript)
        for cue in detect_cues(segment)
    )
    assert not any("पांच मिनट" in cue.phrase for cue in detected)


def test_devanagari_unknown_ingredient_does_not_drop_cue():
    cues = detect_cues("थोड़ा और डाल दो")
    assert len(cues) == 1
    assert cues[0].phrase == "थोड़ा और"
    assert cues[0].ingredient is None
