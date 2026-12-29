"""The one interface every try-on model goes through.

To switch models later (e.g. FASHN on a rented GPU, or a paid API), write a new class with
these two methods and register it in providers/__init__.py. Nothing else changes.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable

CATEGORIES = ("tops", "bottoms", "one-pieces")
PHOTO_TYPES = ("model", "flat-lay")


@dataclass
class TryOnRequest:
    person_path: Path
    garment_path: Path
    category: str
    photo_type: str
    versions: int = 1
    steps: int = 30
    guidance: float = 1.5
    seed: int | None = None
    masked_mode: bool = False
    color_fix: bool = True
    face_restore: bool = True
    upscale: bool = True
    garment_name: str = ""


@dataclass
class ResultImage:
    final: bytes                 # JPEG
    plain: bytes | None = None   # same result without colour fix, when colour fix was on


@dataclass
class TryOnOutput:
    images: list[ResultImage]
    model: str
    notes: list[str] = field(default_factory=list)
    seed: int | None = None
    gen_seconds: float | None = None
    precision: str | None = None


class ProviderError(Exception):
    """Something went wrong talking to the model. str(e) is a plain-English message for the user."""


# progress(stage, message, remote_job_id) -- stage: uploading | waiting | generating | downloading
ProgressCallback = Callable[[str, str, "str | None"], Awaitable[None]]


class TryOnProvider(ABC):
    name: str = "base"
    can_resume: bool = False   # True if a job can be picked up again after the backend restarts

    @abstractmethod
    async def health(self) -> dict:
        """{"reachable": bool, ...details}. Must not raise."""

    @abstractmethod
    async def run(self, request: TryOnRequest, progress: ProgressCallback,
                  remote_job_id: str | None = None) -> TryOnOutput:
        """Do one try-on. If remote_job_id is given, continue that job instead of starting a new one."""
