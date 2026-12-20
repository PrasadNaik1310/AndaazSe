import uuid
from collections.abc import Callable

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.endpoints.errors import error_response, not_found
from app.db.session import SessionLocal, get_db
from app.models import Recipe, RecipeIngredient, RecipeStep, Recording
from app.modules import statuses
from app.modules.cue_detection.detector import find_ingredients
from app.modules.recipe.language_model import get_language_model
from app.modules.recipe.reconstruction import reconstruct_recipe
from app.schemas.intelligence import (
    CookingModeOut,
    CookingModeStepOut,
    EvidenceOut,
    IngredientOut,
    IngredientsOut,
    RecipeAcceptedOut,
    RecipeOut,
    StepEvidenceOut,
    StepOut,
    StepsOut,
)

router = APIRouter()


def get_session_factory() -> Callable[[], Session]:
    """Sessions for background work outlive the request; overridable in tests."""
    return SessionLocal


def run_reconstruction(session_factory: Callable[[], Session], recipe_id: uuid.UUID) -> None:
    db = session_factory()
    try:
        reconstruct_recipe(db, recipe_id, get_language_model())
    except Exception:  # status already set to FAILED and logged by the service
        pass
    finally:
        db.close()


@router.post("/recordings/{recording_id}/recipe", status_code=202)
def generate_recipe(
    recording_id: uuid.UUID,
    background: BackgroundTasks,
    regenerate: bool = False,
    db: Session = Depends(get_db),
    session_factory: Callable[[], Session] = Depends(get_session_factory),
):
    """Start reconstruction. One recipe per recording: repeat calls return the existing one
    unless regenerate=true (e.g. after new calibrations), which rebuilds it in place."""
    recording = db.get(Recording, recording_id)
    if recording is None:
        return not_found("Recording")
    recipe = db.scalar(select(Recipe).where(Recipe.recording_id == recording_id))
    if recipe is not None:
        busy = recipe.status in (statuses.RECIPE_QUEUED, statuses.RECIPE_PROCESSING)
        if busy and regenerate:
            return error_response(409, "INVALID_STATE", "Recipe generation is already in progress.")
        if not regenerate and recipe.status != statuses.RECIPE_FAILED:
            body = RecipeAcceptedOut(recipe_id=recipe.id, job_id=None, status=recipe.status)
            return JSONResponse(status_code=200, content=body.model_dump(mode="json"))
        recipe.status = statuses.RECIPE_QUEUED
    else:
        recipe = Recipe(
            recording_id=recording_id,
            title=f"{recording.speaker.display_name}'s recipe",
            status=statuses.RECIPE_QUEUED,
        )
        db.add(recipe)
    db.commit()
    background.add_task(run_reconstruction, session_factory, recipe.id)
    return RecipeAcceptedOut(recipe_id=recipe.id, job_id=None, status=recipe.status)


def _ingredients(recipe: Recipe) -> list[IngredientOut]:
    return [
        IngredientOut(
            ingredient=i.ingredient,
            quantity=i.quantity,
            unit=i.unit,
            calibration_status=i.calibration_status,
            calibration_version_id=i.calibration_version_id,
        )
        for i in recipe.ingredients
    ]


def _evidence(step: RecipeStep) -> list[EvidenceOut]:
    return [
        EvidenceOut(
            transcript_segment_id=e.transcript_segment_id,
            clip_start_ms=e.clip_start_ms,
            clip_end_ms=e.clip_end_ms,
            original_text=e.transcript_segment.original_text,
        )
        for e in sorted(step.evidence, key=lambda e: e.clip_start_ms)
    ]


def _steps(recipe: Recipe) -> list[StepOut]:
    return [
        StepOut(
            step_id=s.id,
            step_number=s.step_number,
            instruction=s.instruction,
            visual_checkpoint=s.visual_checkpoint,
            evidence=_evidence(s),
        )
        for s in sorted(recipe.steps, key=lambda s: s.step_number)
    ]


def _load(db: Session, recipe_id: uuid.UUID) -> Recipe | None:
    return db.get(Recipe, recipe_id)


@router.get("/recipes/{recipe_id}", response_model=RecipeOut)
def get_recipe(recipe_id: uuid.UUID, db: Session = Depends(get_db)):
    recipe = _load(db, recipe_id)
    if recipe is None:
        return not_found("Recipe")
    return RecipeOut(
        recipe_id=recipe.id,
        recording_id=recipe.recording_id,
        title=recipe.title,
        status=recipe.status,
        created_at=recipe.created_at,
        ingredients=_ingredients(recipe),
        steps=_steps(recipe),
    )


@router.get("/recipes/{recipe_id}/ingredients", response_model=IngredientsOut)
def get_ingredients(recipe_id: uuid.UUID, db: Session = Depends(get_db)):
    recipe = _load(db, recipe_id)
    if recipe is None:
        return not_found("Recipe")
    return IngredientsOut(items=_ingredients(recipe))


@router.get("/recipes/{recipe_id}/steps", response_model=StepsOut)
def get_steps(recipe_id: uuid.UUID, db: Session = Depends(get_db)):
    recipe = _load(db, recipe_id)
    if recipe is None:
        return not_found("Recipe")
    return StepsOut(items=_steps(recipe))


@router.get("/recipes/{recipe_id}/cooking-mode", response_model=CookingModeOut)
def cooking_mode(recipe_id: uuid.UUID, db: Session = Depends(get_db)):
    """First-timer view: one instruction per screen, with what Dadi said and the amounts
    (and their Calibrated / Stated / Approximate labels) needed for that step."""
    recipe = _load(db, recipe_id)
    if recipe is None:
        return not_found("Recipe")
    by_name: dict[str, RecipeIngredient] = {i.ingredient: i for i in recipe.ingredients}
    steps = _steps(recipe)
    out = []
    for step in steps:
        names: list[str] = []
        for ev in step.evidence:
            for m in find_ingredients(ev.original_text):
                if m.ingredient in by_name and m.ingredient not in names:
                    names.append(m.ingredient)
        amounts = [
            IngredientOut(
                ingredient=n,
                quantity=by_name[n].quantity,
                unit=by_name[n].unit,
                calibration_status=by_name[n].calibration_status,
                calibration_version_id=by_name[n].calibration_version_id,
            )
            for n in names
        ]
        out.append(
            CookingModeStepOut(
                step_id=step.step_id,
                position=step.step_number,
                total_steps=len(steps),
                instruction=step.instruction,
                visual_checkpoint=step.visual_checkpoint,
                dadi_said=step.evidence,
                amounts=amounts,
            )
        )
    return CookingModeOut(recipe_id=recipe.id, title=recipe.title, steps=out)


@router.get("/recipes/{recipe_id}/steps/{step_id}/evidence", response_model=StepEvidenceOut)
def step_evidence(recipe_id: uuid.UUID, step_id: uuid.UUID, db: Session = Depends(get_db)):
    step = db.get(RecipeStep, step_id)
    if step is None or step.recipe_id != recipe_id:
        return not_found("Step")
    return StepEvidenceOut(
        step_id=step.id, recording_id=step.recipe.recording_id, evidence=_evidence(step)
    )
