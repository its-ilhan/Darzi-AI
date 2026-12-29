"""Creates the FastAPI app. Start it with `python run.py`."""
import logging
import mimetypes
from contextlib import asynccontextmanager
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, demo
from .config import PROJECT_ROOT, Settings, SettingsError, SettingsStore
from .db import Database
from .images import ImageError
from .jobs import JobManager
from .limits import Limiter
from .login import StudioLogin
from .providers import TryOnProvider, make_provider
from .routes import catalogue, chat, login, people, shop, size, system, tryon
from .routes.login import logged_in
from .services import Invalid, NotFound, Services
from .sizing import SizeError
from .storage import Storage

STATIC_DIR = PROJECT_ROOT / "app" / "static"

# Windows can register .js as text/plain in its registry; browsers then refuse to run the app's scripts.
for _type, _ext in (("text/javascript", ".js"), ("text/css", ".css"), ("image/svg+xml", ".svg"),
                    ("font/woff2", ".woff2"), ("application/json", ".json")):
    mimetypes.add_type(_type, _ext)


def create_app(settings: Settings | None = None,
               provider_factory: Callable[[Settings], TryOnProvider] | None = None) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = settings or Settings.from_env()
    storage = Storage(settings.data_dir)
    services = Services(settings=SettingsStore(settings), db=Database(storage.db_path), storage=storage)
    app = FastAPI(title="Darzi-AI", version=__version__,
                  description="Virtual try-on, size advice and a tailor chat for clothing shops. "
                              "Shoppers use /api/shop/. Everything else needs the studio login.")
    # Tests put a pretend Google in app.state.gemini_transport
    services.jobs = JobManager(services, provider_factory or (
        lambda current: make_provider(current, transport=getattr(app.state, "gemini_transport", None))))
    if settings.demo_shop:
        demo.fill(services)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await services.jobs.start()
        yield
        await services.jobs.stop()

    app.router.lifespan_context = lifespan
    app.state.services = services
    app.state.login = StudioLogin(settings.data_dir, settings.studio_password)
    app.state.login_limit = Limiter(8, 15 * 60, "Too many wrong passwords. Wait 15 minutes, then try again.")
    app.state.chat_limit = Limiter(chat.PER_MINUTE, 60, "That's a lot of messages. Please wait a minute.")
    app.state.photo_limit = Limiter(settings.tryons_per_hour, 3600, "That's a lot of photos. Please try again later.")
    app.state.tryon_limit = Limiter(settings.tryons_per_hour, 3600, "That's a lot of try-ons. Please try again later.")

    @app.middleware("http")
    async def studio_only(request: Request, call_next):
        # Closed unless listed here, so a new address can't be left open by mistake
        path = request.url.path
        private = path.startswith(("/api", "/docs", "/redoc", "/openapi")) and not path.startswith(("/api/shop/", "/api/login"))
        if private and request.method != "OPTIONS" and not logged_in(request):
            return JSONResponse(status_code=401, content={"detail": "Please log in to the studio."})
        return await call_next(request)

    if settings.allowed_sites:
        app.add_middleware(CORSMiddleware, allow_origins=list(settings.allowed_sites),
                           allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type"])

    @app.middleware("http")
    async def only_known_sites(request: Request, call_next):
        # Without this, any website open in the same browser could start try-ons or change settings here
        origin = (request.headers.get("origin") or "").lower()
        if request.method not in ("GET", "HEAD", "OPTIONS") and origin:
            if origin.split("://")[-1] != (request.headers.get("host") or "").lower() \
                    and origin not in settings.allowed_sites:
                return JSONResponse(status_code=403, content={
                    "detail": "This website isn't allowed to use Darzi-AI. Add it to ALLOWED_SITES in .env."})
        return await call_next(request)

    @app.exception_handler(NotFound)
    async def _not_found(request: Request, exc: NotFound):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(Invalid)
    @app.exception_handler(ImageError)
    @app.exception_handler(SettingsError)
    @app.exception_handler(SizeError)
    async def _invalid(request: Request, exc: Exception):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    for module in (shop, login, system, catalogue, size, chat, people, tryon):
        app.include_router(module.router)

    # Only these folders are public. app.db and settings.json (which holds the key) are never served.
    app.mount("/media/catalogue", StaticFiles(directory=storage.catalogue), name="media-catalogue")
    app.mount("/media/people", StaticFiles(directory=storage.people), name="media-people")
    app.mount("/media/jobs", StaticFiles(directory=storage.jobs), name="media-jobs")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.middleware("http")
    async def no_stale_app(request: Request, call_next):
        # After an update the browser must load the new app files, not old cached ones
        response = await call_next(request)
        if request.url.path in ("/", "/studio") or request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache"
        elif request.url.path.startswith("/media/"):
            # Photos of people: no shared caches, no search engines, and the address isn't passed on to other sites
            response.headers["Cache-Control"] = "private, max-age=3600"
            response.headers["X-Robots-Tag"] = "noindex"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.url.path == "/studio":
            response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.get("/", include_in_schema=False)
    def shop_page():
        return FileResponse(STATIC_DIR / "shop" / "index.html")

    @app.get("/studio", include_in_schema=False)
    def studio(request: Request):
        return FileResponse(STATIC_DIR / ("index.html" if logged_in(request) else "login.html"))

    return app
