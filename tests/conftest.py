import io
import os
import socket
import sys
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# local test servers must never go through a system proxy
os.environ["NO_PROXY"] = ",".join(filter(None, [os.environ.get("NO_PROXY", ""), "127.0.0.1", "localhost"]))
os.environ["no_proxy"] = os.environ["NO_PROXY"]

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.fake_model_server import create_fake  # noqa: E402


def jpeg(w=600, h=800, color=(120, 80, 90), fmt="JPEG", mode="RGB") -> bytes:
    buf = io.BytesIO()
    Image.new(mode, (w, h), color).save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture
def make_client(tmp_path):
    clients = []

    def _make(login=True, **overrides):
        values = dict(data_dir=tmp_path / "data", provider="mock", mock_delay_seconds=0.05,
                      poll_interval_seconds=0.05, job_timeout_minutes=1)
        values.update(studio_password="test-password")
        values.update(overrides)
        c = TestClient(create_app(Settings(**values)))
        c.__enter__()
        if login and values["studio_password"]:
            assert c.post("/api/login", json={"password": values["studio_password"]}).status_code == 200
        clients.append(c)
        return c

    yield _make
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def client(make_client):
    return make_client()


def wait_job(client, job_id, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        job = client.get(f"/api/tryon/{job_id}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} didn't finish: {job}")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def fake_server():
    app, state = create_fake(key="testkey")
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    state["server"] = server
    yield f"http://127.0.0.1:{port}", state
    server.should_exit = True
    thread.join(5)


def add_item(client, category="tops", photo_type="model", name="Plum hoodie", **extra):
    r = client.post("/api/catalogue", files={"image": ("g.jpg", jpeg(500, 700))},
                    data={"name": name, "category": category, "photo_type": photo_type, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def add_person(client, name="Ilhan"):
    r = client.post("/api/people", files={"image": ("p.jpg", jpeg(600, 800, (200, 150, 120)))}, data={"name": name})
    assert r.status_code == 201, r.text
    return r.json()
