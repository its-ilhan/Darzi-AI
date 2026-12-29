"""Phase 3: the app's files, 'make more versions', time estimates, photo quality."""
import io

from PIL import Image

from conftest import add_item, add_person, jpeg, wait_job

APP_FILES = ["/static/css/app.css", "/static/js/app.js", "/static/js/api.js", "/static/js/ui.js",
             "/static/js/store.js", "/static/js/viewer.js", "/static/js/views/studio.js",
             "/static/js/views/catalogue.js", "/static/js/views/history.js", "/static/js/views/detail.js",
             "/static/js/views/people.js", "/static/js/views/settings.js", "/static/img/icon.svg",
             "/static/js/login.js", "/static/login.html", "/static/shop/shop.js", "/static/shop/shop.css", "/static/widget/darzi.js",
             "/static/fonts/bodoni-moda.woff2", "/static/fonts/hanken-grotesk.woff2"]


def test_app_files_are_served_with_the_right_types(client):
    home = client.get("/studio")
    assert home.status_code == 200 and "text/html" in home.headers["content-type"]
    assert home.headers["cache-control"] == "no-cache"
    for path in APP_FILES:
        r = client.get(path)
        assert r.status_code == 200, path
        assert r.headers["cache-control"] == "no-cache", path
    assert "javascript" in client.get("/static/js/app.js").headers["content-type"]   # module scripts need this
    assert client.get("/static/css/app.css").headers["content-type"].startswith("text/css")
    assert client.get("/static/fonts/hanken-grotesk.woff2").headers["content-type"] == "font/woff2"
    assert client.get("/api/health").headers.get("cache-control") != "no-cache"


def test_every_script_import_exists(client):
    """Each `import ... from "./x.js"` in the app must point to a file the server actually serves."""
    import re
    for path in [p for p in APP_FILES if p.endswith(".js")]:
        src = client.get(path).text
        base = path.rsplit("/", 1)[0]
        for rel in re.findall(r'from\s+"(\.{1,2}/[^"]+)"', src):
            parts = (base + "/" + rel).split("/")
            out = []
            for part in parts:
                if part == "..":
                    out.pop()
                elif part not in (".", ""):
                    out.append(part)
            target = "/" + "/".join(out)
            assert client.get(target).status_code == 200, f"{path} imports missing {target}"


def test_make_more_versions(client):
    item, person = add_item(client), add_person(client)
    first = wait_job(client, client.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"],
                                                             "versions": "2", "seed": "7", "guidance": "2.0"}).json()["id"])
    r = client.post(f"/api/tryon/{first['id']}/again", json={})
    assert r.status_code == 202, r.text
    again = wait_job(client, r.json()["id"])
    assert again["status"] == "done" and again["id"] != first["id"]
    assert again["options"]["versions"] == 2 and again["options"]["guidance"] == 2.0
    assert again["options"]["seed"] is None and again["seed"] != 7            # new random seed
    assert again["garment"]["item_name"] == "Plum hoodie" and again["person"]["id"] == person["id"]
    same = wait_job(client, client.post(f"/api/tryon/{first['id']}/again", json={"new_seed": False, "versions": 1}).json()["id"])
    assert same["seed"] == 7 and len(same["results"]) == 1
    fixed = wait_job(client, client.post(f"/api/tryon/{first['id']}/again", json={"seed": 99}).json()["id"])
    assert fixed["seed"] == 99
    assert client.post(f"/api/tryon/{first['id']}/again", json={"versions": 9}).status_code == 422
    assert client.post("/api/tryon/aaaaaaaaaaaa/again", json={}).status_code == 404
    # works without a body too, and after the catalogue item is gone
    client.delete(f"/api/catalogue/{item['id']}")
    assert wait_job(client, client.post(f"/api/tryon/{first['id']}/again").json()["id"])["status"] == "done"


def test_again_with_an_uploaded_garment(client):
    person = add_person(client)
    first = wait_job(client, client.post("/api/tryon", data={"person_id": person["id"], "category": "bottoms"},
                                         files={"garment": ("g.jpg", jpeg())}).json()["id"])
    again = wait_job(client, client.post(f"/api/tryon/{first['id']}/again", json={"versions": 3}).json()["id"])
    assert again["status"] == "done" and again["category"] == "bottoms" and len(again["results"]) == 3
    assert again["garment"]["item_id"] is None


def test_time_estimate_comes_from_real_try_ons(client):
    assert client.get("/api/health").json()["avg_seconds_per_version"] is None
    item, person = add_item(client), add_person(client)
    wait_job(client, client.post("/api/tryon", data={"person_id": person["id"], "item_id": item["id"], "versions": "2"}).json()["id"])
    avg = client.get("/api/health").json()["avg_seconds_per_version"]
    assert avg is not None and avg >= 0


def test_photos_are_kept_near_lossless(client):
    # a fine red/green pattern loses colour detail with ordinary JPEG (4:2:0); it must survive here
    img = Image.new("RGB", (400, 600))
    px = img.load()
    for y in range(600):
        for x in range(400):
            px[x, y] = (255, 0, 0) if (x // 2 + y // 2) % 2 else (0, 255, 0)
    buf = io.BytesIO(); img.save(buf, format="PNG")
    r = client.post("/api/people", files={"image": ("p.png", buf.getvalue())})
    saved = Image.open(io.BytesIO(client.get(r.json()["image_url"]).content)).convert("RGB")
    diffs = [abs(a - b) for p1, p2 in zip(img.getdata(), saved.getdata()) for a, b in zip(p1, p2)]
    assert sum(diffs) / len(diffs) < 12, sum(diffs) / len(diffs)
