"""The real Kaggle provider code, talking over real HTTP to a fake Phase 1 server."""
import asyncio

from app.config import Settings
from app.db import now
from app.main import create_app
from app.providers import KaggleFashnProvider, TryOnRequest
from conftest import add_item, add_person, jpeg, wait_job
from fastapi.testclient import TestClient


def kaggle(make_client, url, key="testkey"):
    return make_client(provider="kaggle", model_server_url=url, model_server_key=key)


def test_full_tryon_through_fake_kaggle(make_client, fake_server):
    url, state = fake_server
    c = kaggle(make_client, url)
    h = c.get("/api/health").json()
    assert h["model_server"]["reachable"] is True and h["model_server"]["gpu"] == "Fake T4"
    item, person = add_item(c, category="one-pieces", photo_type="flat-lay"), add_person(c)
    r = c.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"], "versions": "3", "steps": "40",
                                   "guidance": "2.0", "seed": "77", "masked_mode": "true", "face_restore": "false"})
    job = wait_job(c, r.json()["id"])
    assert job["status"] == "done", job
    assert len(job["results"]) == 3 and all(x["plain_url"] for x in job["results"])
    assert job["notes"] == ["fake note"] and job["seed"] == 77 and job["precision"] == "float16"
    assert job["model"] == "FASHN VTON v1.5" and job["provider"] == "kaggle"
    sent = state["requests"][-1]
    assert sent == {**sent, "category": "one-pieces", "garment_photo_type": "flat-lay", "versions": 3, "steps": 40,
                    "guidance": 2.0, "seed": "77", "masked_mode": "true", "color_fix": "true",
                    "upscale": "true", "face_restore": "false"}
    for res in job["results"]:
        assert c.get(res["image_url"]).status_code == 200


def test_wrong_key(make_client, fake_server):
    url, _ = fake_server
    c = kaggle(make_client, url, key="wrong")
    item, person = add_item(c), add_person(c)
    job = wait_job(c, c.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"]}).json()["id"])
    assert job["status"] == "error" and "API key" in job["error"]


def test_server_unreachable(make_client):
    c = kaggle(make_client, "http://127.0.0.1:9")    # nothing listens there
    assert c.get("/api/health").json()["model_server"]["reachable"] is False
    item, person = add_item(c), add_person(c)
    job = wait_job(c, c.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"]}).json()["id"])
    assert job["status"] == "error" and "Can't reach the model server" in job["error"]


def test_link_or_key_not_set(make_client):
    c = make_client(provider="kaggle")
    item, person = add_item(c), add_person(c)
    job = wait_job(c, c.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"]}).json()["id"])
    assert job["status"] == "error" and "link isn't set" in job["error"]


def test_model_error_lost_job_and_bad_image(make_client, fake_server):
    url, state = fake_server
    c = kaggle(make_client, url)
    item, person = add_item(c), add_person(c)
    def run():
        return wait_job(c, c.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"]}).json()["id"])
    state["fail_jobs"] = True
    job = run()
    assert job["status"] == "error" and "CUDA error" in job["error"]
    state["fail_jobs"], state["lose_jobs"] = False, True
    job = run()
    assert job["status"] == "error" and "restarted" in job["error"]
    state["lose_jobs"], state["broken_images"] = False, True
    job = run()
    assert job["status"] == "error" and "isn't an image" in job["error"]
    state["broken_images"] = False
    assert run()["status"] == "done"     # recovers once the server is fine


def test_switch_settings_at_runtime(make_client, fake_server):
    url, _ = fake_server
    c = make_client()   # starts on mock
    c.put("/api/settings", json={"provider": "kaggle", "model_server_url": url, "model_server_key": "testkey"})
    assert c.get("/api/settings").json()["model_server"]["reachable"] is True
    item, person = add_item(c), add_person(c)
    job = wait_job(c, c.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"]}).json()["id"])
    assert job["status"] == "done" and job["provider"] == "kaggle"


def test_resume_after_backend_restart(tmp_path, fake_server):
    """A try-on that was running on Kaggle when the backend stopped is picked up again."""
    url, state = fake_server
    settings = Settings(data_dir=tmp_path / "data", studio_password="test-password", provider="kaggle", model_server_url=url,
                        model_server_key="testkey", poll_interval_seconds=0.05, job_timeout_minutes=1)
    with TestClient(create_app(settings)) as c1:
        c1.post("/api/login", json={"password": "test-password"})
        item, person = add_item(c1), add_person(c1)
        # Submit straight to the fake server, then record the job as "running" like a backend that crashed mid-way
        provider = KaggleFashnProvider(url, "testkey")
        req = TryOnRequest(person_path=tmp_path / "p.jpg", garment_path=tmp_path / "g.jpg", category="tops",
                           photo_type="model")
        (tmp_path / "p.jpg").write_bytes(jpeg())
        (tmp_path / "g.jpg").write_bytes(jpeg())

        async def submit():
            async def progress(*a):
                pass
            async with provider._client() as hc:
                return await provider._submit(hc, req, progress)
        remote_id = asyncio.run(submit())
        services = c1.app.state.services
        job = services.create_job(person_id=person["id"], person_bytes=None, item_id=item["id"], garment_bytes=None,
                                  category=None, photo_type=None,
                                  options={"versions": 1, "steps": 30, "guidance": 1.5, "seed": None,
                                           "masked_mode": False, "color_fix": True, "face_restore": True,
                                           "upscale": True})
        services.db.update("tryon_jobs", job["id"], {"status": "running", "stage": "generating",
                                                     "remote_job_id": remote_id, "provider": "kaggle",
                                                     "started_at": now()})
    submitted_before = len(state["requests"])
    with TestClient(create_app(settings)) as c2:      # "restart"
        c2.post("/api/login", json={"password": "test-password"})
        done = wait_job(c2, job["id"])
    assert done["status"] == "done", done
    assert len(state["requests"]) == submitted_before   # it polled the existing job, didn't re-submit


def test_interrupted_before_sending_is_marked_failed(tmp_path):
    settings = Settings(data_dir=tmp_path / "data", studio_password="test-password", provider="mock", mock_delay_seconds=0.05)
    with TestClient(create_app(settings)) as c1:
        c1.post("/api/login", json={"password": "test-password"})
        item, person = add_item(c1), add_person(c1)
        s = c1.app.state.services
        job = s.create_job(person_id=person["id"], person_bytes=None, item_id=item["id"], garment_bytes=None,
                           category=None, photo_type=None,
                           options={"versions": 1, "steps": 30, "guidance": 1.5, "seed": None, "masked_mode": False,
                                    "color_fix": True, "face_restore": True, "upscale": True})
        s.db.update("tryon_jobs", job["id"], {"status": "running", "stage": "uploading"})
        queued = s.create_job(person_id=person["id"], person_bytes=None, item_id=item["id"], garment_bytes=None,
                              category=None, photo_type=None, options=job["options"])
    with TestClient(create_app(settings)) as c2:
        c2.post("/api/login", json={"password": "test-password"})
        assert wait_job(c2, job["id"])["status"] == "error"
        assert wait_job(c2, queued["id"])["status"] == "done"    # queued work is picked up after a restart


def test_health_catches_wrong_key(make_client, fake_server):
    url, _ = fake_server
    c = kaggle(make_client, url, key="wrong")
    m = c.get("/api/health").json()["model_server"]
    assert m["reachable"] is True and m["key_ok"] is False and "API key is wrong" in m["error"]
    c.put("/api/settings", json={"model_server_key": "testkey"})
    m = c.get("/api/settings").json()["model_server"]
    assert m["key_ok"] is True and "error" not in m
