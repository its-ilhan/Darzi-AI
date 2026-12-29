import time

from conftest import add_item, add_person, jpeg, wait_job


def test_tryon_with_catalogue_item_and_saved_person(client):
    item, person = add_item(client), add_person(client)
    r = client.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"], "versions": "2", "seed": "42"})
    assert r.status_code == 202, r.text
    assert r.json()["status"] in ("queued", "running")
    job = wait_job(client, r.json()["id"])
    assert job["status"] == "done", job
    assert job["category"] == "tops" and job["garment"]["item_name"] == "Plum hoodie"
    assert len(job["results"]) == 2 and job["seed"] == 42 and job["model"] == "mock"
    assert job["options"] == {"versions": 2, "steps": 30, "guidance": 1.5, "seed": 42, "masked_mode": False,
                              "color_fix": True, "face_restore": True, "upscale": True}
    for res in job["results"]:
        assert client.get(res["image_url"]).status_code == 200
        assert client.get(res["plain_url"]).status_code == 200
    for url in (job["thumb_url"], job["person"]["image_url"], job["garment"]["thumb_url"]):
        assert client.get(url).status_code == 200
    assert job["total_seconds"] is not None and job["stage"] == "done"


def test_tryon_with_uploads(client):
    r = client.post("/api/tryon", files={"person": ("p.jpg", jpeg()), "garment": ("g.png", jpeg(fmt="PNG"))},
                    data={"category": "bottoms", "photo_type": "flat-lay", "color_fix": "false"})
    assert r.status_code == 202, r.text
    job = wait_job(client, r.json()["id"])
    assert job["status"] == "done" and job["category"] == "bottoms" and job["photo_type"] == "flat-lay"
    assert job["results"][0]["plain_url"] is None
    assert job["garment"]["item_id"] is None
    assert len(client.get("/api/people").json()) == 1   # uploaded person was saved for reuse


def test_tryon_validation(client):
    item, person = add_item(client), add_person(client)
    def post(data=None, files=None):
        return client.post("/api/tryon", data=data or {}, files=files)
    assert post({"item_id": item["id"]}).status_code == 400                        # no person
    assert post({"person_id": person["id"]}).status_code == 400                    # no garment
    r = post({"person_id": person["id"], "item_id": item["id"]}, files={"garment": ("g.jpg", jpeg())})
    assert r.status_code == 400                                                    # both item and garment
    r = post({"person_id": person["id"]}, files={"garment": ("g.jpg", jpeg())})
    assert r.status_code == 400 and "category is required" in r.json()["detail"]
    assert post({"person_id": "aaaaaaaaaaaa", "item_id": item["id"]}).status_code == 404
    assert post({"person_id": person["id"], "item_id": "bbbbbbbbbbbb"}).status_code == 404
    assert post({"person_id": "../../etc", "item_id": item["id"]}).status_code == 404
    base = {"person_id": person["id"], "item_id": item["id"]}
    assert post({**base, "versions": "5"}).status_code == 422
    assert post({**base, "steps": "5"}).status_code == 422
    assert post({**base, "guidance": "9"}).status_code == 422
    assert post({**base, "seed": "abc"}).status_code == 400
    assert post({**base, "seed": "-1"}).status_code == 400
    assert post({**base, "color_fix": "maybe"}).status_code == 400
    assert post({**base, "category": "hats"}).status_code == 400
    r = post({"person_id": person["id"]}, files={"garment": ("g.txt", b"nope")})
    assert r.status_code == 400
    assert client.get("/api/tryon").json()["total"] == 0    # nothing was created by bad requests


def test_item_category_override_and_deleted_item_keeps_history(client):
    item, person = add_item(client), add_person(client)
    job = wait_job(client, client.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"],
                                                           "category": "one-pieces"}).json()["id"])
    assert job["category"] == "one-pieces"
    client.delete(f"/api/catalogue/{item['id']}")
    job = client.get(f"/api/tryon/{job['id']}").json()
    assert client.get(job["garment"]["image_url"]).status_code == 200


def test_queue_runs_in_order(make_client):
    c = make_client(mock_delay_seconds=0.3)
    item, person = add_item(c), add_person(c)
    ids = [c.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"]}).json()["id"] for _ in range(3)]
    positions = [c.get(f"/api/tryon/{i}").json()["queue_position"] for i in ids]
    assert positions[0] in (None, 0) and positions[1] == 1 and positions[2] == 2
    jobs = [wait_job(c, i) for i in ids]
    assert all(j["status"] == "done" for j in jobs)
    starts = [j["started_at"] for j in jobs]
    assert starts == sorted(starts)
    assert c.get("/api/health").json()["jobs_waiting"] == 0


def test_history_favorite_delete(client):
    item, person = add_item(client), add_person(client)
    other = add_person(client, "Friend")
    a = wait_job(client, client.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"]}).json()["id"])
    b = wait_job(client, client.post("/api/tryon", data={"person_id": other["id"], "item_id": item["id"]}).json()["id"])
    hist = client.get("/api/tryon").json()
    assert hist["total"] == 2 and hist["items"][0]["id"] == b["id"]     # newest first
    assert client.get("/api/tryon", params={"person_id": person["id"]}).json()["total"] == 1
    assert client.get("/api/tryon", params={"limit": 1, "offset": 1}).json()["items"][0]["id"] == a["id"]
    assert client.get("/api/tryon", params={"status": "nope"}).status_code == 400
    assert client.patch(f"/api/tryon/{a['id']}", json={"favorite": True}).json()["favorite"] is True
    assert [j["id"] for j in client.get("/api/tryon", params={"favorite": "true"}).json()["items"]] == [a["id"]]
    assert client.delete(f"/api/tryon/{a['id']}").status_code == 204
    assert client.get(f"/api/tryon/{a['id']}").status_code == 404
    assert client.get(a["results"][0]["image_url"]).status_code == 404
    r = client.delete(f"/api/people/{other['id']}", params={"delete_history": "true"})
    assert r.json()["tryons_deleted"] == 1 and client.get("/api/tryon").json()["total"] == 0


def test_cancel_queued_and_refuse_deleting_running(make_client):
    c = make_client(mock_delay_seconds=0.6)
    item, person = add_item(c), add_person(c)
    first = c.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"]}).json()["id"]
    second = c.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"]}).json()["id"]
    for _ in range(100):
        if c.get(f"/api/tryon/{first}").json()["status"] == "running":
            break
        time.sleep(0.02)
    r = c.delete(f"/api/tryon/{first}")
    assert r.status_code == 400 and "running" in r.json()["detail"]
    assert c.delete(f"/api/tryon/{second}").status_code == 204     # queued one can be cancelled
    assert wait_job(c, first)["status"] == "done"
    assert c.get("/api/tryon").json()["total"] == 1


def test_settings(client):
    s = client.get("/api/settings").json()
    assert s["provider"] == "mock" and s["model_server"]["reachable"] is True
    r = client.put("/api/settings", json={"model_server_url": "ftp://x"})
    assert r.status_code == 400
    r = client.put("/api/settings", json={"provider": "gpt"})
    assert r.status_code == 400
    r = client.put("/api/settings", json={"provider": "kaggle", "model_server_url": "http://127.0.0.1:9/",
                                          "model_server_key": "  k1  "})
    s = r.json()
    assert r.status_code == 200 and s["provider"] == "kaggle"
    assert s["model_server_url"] == "http://127.0.0.1:9" and s["model_server_key_set"] is True
    assert "k1" not in r.text                                       # the key is never sent back
    assert s["model_server"]["reachable"] is False                  # nothing at that address


def test_settings_survive_restart(make_client, tmp_path):
    c1 = make_client()
    c1.put("/api/settings", json={"provider": "kaggle", "model_server_url": "http://127.0.0.1:9", "model_server_key": "k"})
    c2 = make_client()
    s = c2.get("/api/settings").json()
    assert s["provider"] == "kaggle" and s["model_server_url"] == "http://127.0.0.1:9" and s["model_server_key_set"]


def test_home_and_health(client):
    assert "Darzi-AI Studio" in client.get("/studio").text
    assert "widget/darzi.js" in client.get("/").text
    h = client.get("/api/health").json()
    assert h["backend"] == "ok" and h["provider"] == "mock" and h["model_server"]["reachable"] is True
    assert client.get("/docs").status_code == 200


def test_bad_links_and_broken_settings_file(make_client, tmp_path):
    c = make_client()
    for bad in ("https://", "abc.trycloudflare.com", "https://x.com/?a=1"):
        assert c.put("/api/settings", json={"model_server_url": bad}).status_code == 400, bad
    # a hand-edited, broken settings.json falls back to .env values instead of crashing
    (tmp_path / "data" / "settings.json").write_text('{"provider": "gpt", "model_server_url": 5}', encoding="utf-8")
    c2 = make_client()
    assert c2.get("/api/health").json()["provider"] == "mock"
    (tmp_path / "data" / "settings.json").write_text("not json", encoding="utf-8")
    assert make_client().get("/api/health").status_code == 200


def test_queue_positions_with_identical_timestamps(make_client):
    c = make_client(mock_delay_seconds=0.5)
    item, person = add_item(c), add_person(c)
    ids = [c.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"]}).json()["id"] for _ in range(3)]
    s = c.app.state.services
    s.db.query("UPDATE tryon_jobs SET created_at = '2026-01-01T00:00:00.000+00:00' WHERE status = 'queued'")
    positions = [c.get(f"/api/tryon/{i}").json()["queue_position"] for i in ids]
    assert positions[1:] == [1, 2], positions
    for i in ids:
        wait_job(c, i)
