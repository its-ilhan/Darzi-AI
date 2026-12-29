"""Settings: read from .env, plus a few that can be changed while the app runs.

The model server's link and key change every time the Kaggle notebook restarts, so they
can be updated from the API (PUT /api/settings). Those runtime values are saved in
data/settings.json and win over .env.
"""
import json
import os
import threading
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROVIDERS = ("kaggle", "gemini", "mock")
RUNTIME_KEYS = ("provider", "model_server_url", "model_server_key", "gemini_api_key")
DEFAULT_CHAT_MODEL = "gemini-3.8-flash"
BACKUP_CHAT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_IMAGE_MODEL = "gemini-nano-banana-3"


class SettingsError(ValueError):
    """A setting has an invalid value. The message is shown to the user."""


def _number(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        raise SettingsError(f"{name} in .env must be a number, got {raw!r}")


def _sites(raw: str) -> tuple[str, ...]:
    """https://shop.com, https://www.shop.com -> the exact origins browsers send."""
    out = []
    for site in filter(None, (s.strip() for s in raw.split(","))):
        parts = urlsplit(site)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise SettingsError(f"ALLOWED_SITES in .env must be full addresses like https://myshop.com, got {site!r}")
        out.append(f"{parts.scheme}://{parts.netloc}".lower())
    return tuple(out)


def clean_key(key: str) -> str:
    """Forgives what usually goes wrong when pasting: spaces, quotes, or the whole GEMINI_API_KEY=... line."""
    key = (key or "").strip()
    if key.upper().startswith("GEMINI_API_KEY"):
        key = key.split("=", 1)[-1]
    return key.strip().strip("\"'").strip()


def normalize_url(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    if not url:
        return ""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise SettingsError("The model server link must look like https://something.trycloudflare.com")
    if parts.query or parts.fragment:
        raise SettingsError("Paste only the link itself, without ? or # parts")
    return url


def normalize_provider(provider: str) -> str:
    provider = (provider or "").strip().lower()
    if provider not in PROVIDERS:
        raise SettingsError(f"provider must be one of {', '.join(PROVIDERS)}, got {provider!r}")
    return provider


@dataclass(frozen=True)
class Settings:
    provider: str = "mock"
    model_server_url: str = ""
    model_server_key: str = ""
    host: str = "127.0.0.1"
    port: int = 8080
    data_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "data")
    max_upload_mb: float = 15
    mock_delay_seconds: float = 2
    job_timeout_minutes: float = 20
    poll_interval_seconds: float = 2
    demo_shop: bool = False                 # fill an empty catalogue with the demo products
    allowed_sites: tuple[str, ...] = ()     # other websites that may use the try-on button
    gemini_api_key: str = ""                # for the tailor chat; empty = simple built-in replies
    gemini_chat_model: str = DEFAULT_CHAT_MODEL
    gemini_chat_backup: str = BACKUP_CHAT_MODEL     # used while the first one is overloaded or out of quota
    gemini_image_model: str = DEFAULT_IMAGE_MODEL
    paid_pictures_per_day: int = 50         # stops surprise bills when a paid model is on
    studio_password: str = ""               # empty = chosen on screen the first time
    keep_photos_days: int = 7               # shoppers' photos and pictures are deleted after this; 0 = never
    chat_messages_per_day: int = 300        # AI answers a day; after that the chat gives simple replies
    behind_proxy: bool = False              # on for hosts like Render, where visitors arrive through a proxy
    tryons_per_hour: int = 60               # per visitor (one shop or one phone network can be one visitor)
    gemini_base_url: str = "https://generativelanguage.googleapis.com"

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> "Settings":
        load_dotenv(env_file or PROJECT_ROOT / ".env", override=False)
        data_dir = Path(os.getenv("DATA_DIR", "").strip() or PROJECT_ROOT / "data")
        if not data_dir.is_absolute():
            data_dir = PROJECT_ROOT / data_dir
        return cls(
            provider=normalize_provider(os.getenv("PROVIDER", "mock")),
            model_server_url=normalize_url(os.getenv("MODEL_SERVER_URL", "")),
            model_server_key=os.getenv("MODEL_SERVER_KEY", "").strip(),
            host=os.getenv("HOST", "127.0.0.1").strip() or "127.0.0.1",
            port=int(_number("PORT", 8080)),
            data_dir=data_dir,
            max_upload_mb=_number("MAX_UPLOAD_MB", 15),
            mock_delay_seconds=_number("MOCK_DELAY_SECONDS", 2),
            job_timeout_minutes=_number("JOB_TIMEOUT_MINUTES", 20),
            poll_interval_seconds=_number("POLL_INTERVAL_SECONDS", 2),
            demo_shop=os.getenv("DEMO_SHOP", "on").strip().lower() in ("1", "true", "yes", "on"),
            allowed_sites=_sites(os.getenv("ALLOWED_SITES", "")),
            gemini_api_key=clean_key(os.getenv("GEMINI_API_KEY", "")),
            gemini_chat_model=os.getenv("GEMINI_CHAT_MODEL", "").strip().removeprefix("models/") or DEFAULT_CHAT_MODEL,
            gemini_chat_backup=os.getenv("GEMINI_CHAT_BACKUP", BACKUP_CHAT_MODEL).strip().removeprefix("models/"),
            gemini_image_model=os.getenv("GEMINI_IMAGE_MODEL", "").strip().removeprefix("models/") or DEFAULT_IMAGE_MODEL,
            paid_pictures_per_day=max(0, int(_number("PAID_PICTURES_PER_DAY", 50))),
            studio_password=os.getenv("STUDIO_PASSWORD", "").strip(),
            keep_photos_days=max(0, int(_number("KEEP_PHOTOS_DAYS", 7))),
            chat_messages_per_day=max(0, int(_number("CHAT_MESSAGES_PER_DAY", 300))),
            behind_proxy=os.getenv("BEHIND_PROXY", "").strip().lower() in ("1", "true", "yes", "on"),
            tryons_per_hour=max(1, int(_number("TRYONS_PER_HOUR", 60))),
            gemini_base_url=os.getenv("GEMINI_BASE_URL", "").strip() or cls.gemini_base_url,
        )


class SettingsStore:
    """The .env settings plus runtime overrides saved in data/settings.json."""

    def __init__(self, base: Settings):
        self._base = base
        self._lock = threading.Lock()
        self._path = Path(base.data_dir) / "settings.json"
        self._overrides: dict = {}
        if self._path.exists():
            try:
                saved = json.loads(self._path.read_text(encoding="utf-8"))
                if not isinstance(saved, dict):
                    raise ValueError("not an object")
                if "provider" in saved:
                    self._overrides["provider"] = normalize_provider(str(saved["provider"]))
                if "model_server_url" in saved:
                    self._overrides["model_server_url"] = normalize_url(str(saved["model_server_url"]))
                if "model_server_key" in saved:
                    self._overrides["model_server_key"] = str(saved["model_server_key"]).strip()
                if saved.get("gemini_api_key"):
                    self._overrides["gemini_api_key"] = clean_key(str(saved["gemini_api_key"]))
            except (OSError, ValueError):
                self._overrides = {}   # a broken file shouldn't stop the app; .env values are used

    def current(self) -> Settings:
        with self._lock:
            return replace(self._base, **self._overrides)

    def update(self, provider: str | None = None, model_server_url: str | None = None,
               model_server_key: str | None = None, gemini_api_key: str | None = None) -> Settings:
        changes = {}
        if provider is not None:
            changes["provider"] = normalize_provider(provider)
        if model_server_url is not None:
            changes["model_server_url"] = normalize_url(model_server_url)
        if model_server_key is not None:
            changes["model_server_key"] = model_server_key.strip()
        if gemini_api_key is not None:
            changes["gemini_api_key"] = clean_key(gemini_api_key)
        with self._lock:
            self._overrides.update(changes)
            if not self._overrides.get("gemini_api_key"):
                self._overrides.pop("gemini_api_key", None)      # cleared: back to the one in .env, if any
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._overrides, indent=2), encoding="utf-8")
            os.replace(tmp, self._path)
            return replace(self._base, **self._overrides)
