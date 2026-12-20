from fastapi import APIRouter

from app.api.v1.endpoints.calibration import router as calibration_router
from app.api.v1.endpoints.cues import router as cues_router
from app.api.v1.endpoints.demo import router as demo_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.recipes import router as recipes_router
from app.api.v1.endpoints.recordings import router as recordings_router
from app.api.v1.endpoints.transcription import router as transcription_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(recordings_router, prefix="/recordings", tags=["recordings"])
api_router.include_router(cues_router, tags=["cues"])
api_router.include_router(calibration_router, tags=["calibration"])
api_router.include_router(recipes_router, tags=["recipes"])
api_router.include_router(transcription_router, prefix="/recordings", tags=["transcription"])
api_router.include_router(demo_router, tags=["speakers", "demo"])
