from .conftest import make_recording


def test_end_to_end_calibrate_and_generate(api, db):
    recording = make_recording(db)
    rid = recording.id

    detection = api.post(f"/api/v1/recordings/{rid}/cues/detect").json()
    assert detection["detected"] is True
    cues = detection["cues"]
    thoda = next(c for c in cues if c["phrase"] == "thoda sa")
    assert thoda["status"] == "UNRESOLVED" and thoda["ingredient"] == "sugar"
    assert thoda["context"] == "sweet"

    url = f"/api/v1/cues/{thoda['cue_id']}/calibration"
    body = {"ingredient": "sugar", "quantity": 0.5, "unit": "katori", "context_key": "sweet"}
    created = api.post(url, json=body)
    assert created.status_code == 201 and created.json()["version"] == 1
    assert created.json()["quantity"] == 0.5
    assert api.post(url, json=body).status_code == 200

    conflict = api.post(url, json={**body, "quantity": 1})
    assert conflict.status_code == 409
    err = conflict.json()["error"]
    assert err["code"] == "CALIBRATION_CONFLICT" and err["details"]["current_version"] == 1

    rule_id = err["details"]["calibration_rule_id"]
    stale = api.post(
        f"/api/v1/calibration-rules/{rule_id}/versions",
        json={
            "quantity": 1,
            "unit": "katori",
            "expected_current_version": 5,
            "confirm_update": True,
        },
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "VERSION_MISMATCH"
    v2 = api.post(
        f"/api/v1/calibration-rules/{rule_id}/versions",
        json={
            "quantity": 1,
            "unit": "katori",
            "expected_current_version": 1,
            "confirm_update": True,
        },
    )
    assert v2.status_code == 201 and v2.json()["version"] == 2
    history = api.get(f"/api/v1/calibration-rules/{rule_id}/versions").json()
    assert [(v["version"], v["is_current"]) for v in history] == [(1, False), (2, True)]

    profile = api.get(f"/api/v1/speakers/{recording.speaker_id}/calibrations").json()
    assert profile["rules"][0]["quantity"] == 1

    accepted = api.post(f"/api/v1/recordings/{rid}/recipe")
    assert accepted.status_code == 202
    recipe_id = accepted.json()["recipe_id"]
    assert api.post(f"/api/v1/recordings/{rid}/recipe").status_code == 200  # one per recording

    recipe = api.get(f"/api/v1/recipes/{recipe_id}").json()
    assert recipe["status"] == "COMPLETED"
    sugar = next(i for i in recipe["ingredients"] if i["ingredient"] == "sugar")
    assert sugar == {
        "ingredient": "sugar",
        "quantity": 1,
        "unit": "katori",
        "calibration_status": "CALIBRATED",
        "calibration_version_id": v2.json()["calibration_version_id"],
    }

    mode = api.get(f"/api/v1/recipes/{recipe_id}/cooking-mode").json()
    assert mode["steps"][0]["position"] == 1
    assert all(s["dadi_said"] for s in mode["steps"])
    step = mode["steps"][1]
    ev = api.get(f"/api/v1/recipes/{recipe_id}/steps/{step['step_id']}/evidence").json()
    assert ev["evidence"][0]["clip_end_ms"] > ev["evidence"][0]["clip_start_ms"]


def test_empty_cue_detection_is_successful_and_explicit(api, db):
    recording = make_recording(db, lines=["पानी को पांच मिनट उबालो और नमक डालो।"])
    response = api.post(f"/api/v1/recordings/{recording.id}/cues/detect")
    assert response.status_code == 200
    assert response.json() == {
        "recording_id": str(recording.id),
        "detected": False,
        "message": "No ambiguous instructions detected.",
        "cues": [],
    }


def test_not_found_uses_error_envelope(api):
    r = api.get("/api/v1/recipes/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
