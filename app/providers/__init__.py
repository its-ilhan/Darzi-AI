from ..config import Settings
from ..gemini import Gemini
from .base import (CATEGORIES, PHOTO_TYPES, ProviderError, ResultImage, TryOnOutput,  # noqa: F401
                   TryOnProvider, TryOnRequest)
from .gemini_image import GeminiImageProvider
from .kaggle_fashn import KaggleFashnProvider
from .mock import MockProvider

PAID = ("gemini",)          # these cost money for every picture, so a daily limit applies


def make_provider(settings: Settings, transport=None) -> TryOnProvider:
    """Pick the model from the current settings. Add new providers here."""
    if settings.provider == "kaggle":
        return KaggleFashnProvider(settings.model_server_url, settings.model_server_key,
                                   poll_interval=settings.poll_interval_seconds,
                                   timeout_minutes=settings.job_timeout_minutes)
    if settings.provider == "gemini":
        return GeminiImageProvider(Gemini(settings.gemini_api_key, settings.gemini_image_model, settings.gemini_base_url,
                                          timeout=180, transport=transport))
    if settings.provider == "mock":
        return MockProvider(delay_seconds=settings.mock_delay_seconds)
    raise ValueError(f"unknown provider {settings.provider!r}")
