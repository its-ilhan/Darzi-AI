"""Start the app:  python run.py   (or double-click start.bat). Then open http://127.0.0.1:8080"""
import argparse
import sys
import threading
import webbrowser

import uvicorn

from app.config import Settings, SettingsError, SettingsStore
from app.login import StudioLogin


for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass


def main():
    ap = argparse.ArgumentParser(description="Start Darzi-AI")
    ap.add_argument("--open", action="store_true", help="open the app in the browser once it's running")
    args = ap.parse_args()
    try:
        base = Settings.from_env()
    except SettingsError as e:
        sys.exit(f"Problem in .env: {e}")
    if base.behind_proxy and len(base.studio_password) < 10:
        sys.exit("This app is online (BEHIND_PROXY=on), so set STUDIO_PASSWORD to at least 10 characters.")
    settings = SettingsStore(base).current()   # includes changes saved with PUT /api/settings
    print(f"Darzi-AI starting. Shop: http://{settings.host}:{settings.port}   Studio: http://{settings.host}:{settings.port}/studio")
    if not base.behind_proxy and not StudioLogin(settings.data_dir, settings.studio_password).is_set:
        print("  studio password: not chosen yet. Open the studio on this computer to choose one.")
    print(f"  model provider: {settings.provider}"
          + ("   (saved with /api/settings, overrides .env)" if settings.provider != base.provider else ""))
    if settings.provider == "kaggle":
        print(f"  model server:   {settings.model_server_url or '(not set)'}"
              + ("   (saved with /api/settings, overrides .env)"
                 if settings.model_server_url != base.model_server_url else ""))
    print(f"  data folder:    {settings.data_dir}")
    print(f"  API reference: http://{settings.host}:{settings.port}/docs   (Ctrl+C or close this window to stop)")
    if args.open:
        host = "127.0.0.1" if settings.host in ("0.0.0.0", "::") else settings.host
        threading.Timer(2.5, webbrowser.open, args=(f"http://{host}:{settings.port}",)).start()
    uvicorn.run("app.main:create_app", factory=True, host=settings.host, port=settings.port, log_level="info",
                # The proxy says whether the visitor came over https, which the login cookie needs to know
                forwarded_allow_ips="*" if settings.behind_proxy else None)


if __name__ == "__main__":
    main()
