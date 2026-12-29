from fastapi import APIRouter, Depends, Query

from .. import __version__
from ..schemas import Health, Insights, SettingsOut, SettingsUpdate
from ..services import Services
from .common import services

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=Health, summary="Is everything working?")
async def health(s: Services = Depends(services)):
    settings = s.settings.current()
    model = await s.jobs.provider_factory(settings).health()
    waiting = s.db.scalar("SELECT COUNT(*) AS n FROM tryon_jobs WHERE status IN ('queued', 'running')")
    return {"backend": "ok", "version": __version__, "provider": settings.provider,
            "model_server": model, "jobs_waiting": waiting,
            "avg_seconds_per_version": s.avg_seconds_per_version(settings.provider)}


@router.get("/insights", response_model=Insights, summary="What shoppers try on (numbers only)")
def insights(days: int = Query(30, ge=1, le=365), s: Services = Depends(services)):
    return s.insights(days)


async def _settings_out(s: Services) -> dict:
    settings = s.settings.current()
    return {"provider": settings.provider, "model_server_url": settings.model_server_url,
            "model_server_key_set": bool(settings.model_server_key),
            "gemini_key_set": bool(settings.gemini_api_key),
            "gemini_image_model": settings.gemini_image_model,
            "paid_today": s.paid_today(), "paid_limit": settings.paid_pictures_per_day,
            "model_server": await s.jobs.provider_factory(settings).health()}


@router.get("/settings", response_model=SettingsOut, summary="Current model settings (the key is never shown)")
async def get_settings(s: Services = Depends(services)):
    return await _settings_out(s)


@router.put("/settings", response_model=SettingsOut,
            summary="Set the model server link and key (do this each time Kaggle restarts)")
async def put_settings(body: SettingsUpdate, s: Services = Depends(services)):
    s.settings.update(provider=body.provider, model_server_url=body.model_server_url,
                      model_server_key=body.model_server_key, gemini_api_key=body.gemini_api_key)
    return await _settings_out(s)
