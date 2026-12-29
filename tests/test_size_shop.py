"""Size advice, garment search, the demo shop, and which websites may use the app."""
import json
import sqlite3

import pytest
from conftest import add_item, jpeg

from app import garments, sizing
from app.config import SettingsError, _sites
from app.db import Database


@pytest.mark.parametrize("garment,chest,waist,size", [
    ("jamdani_kurti", 38, 30, "L"),            # no stretch: an exact chest match goes one size up
    ("jamdani_kurti", 36.5, 28, "M"),          # exactly 1.5 inches of room is enough
    ("panjabi", 38, 36, "L"),                  # the waist decides
    ("georgette_salwar_kameez", 38, 32, "M"),  # stretches: exact size
    ("khadi_panjabi", 39, 34, "M"),            # needs 2 inches
    ("khadi_panjabi", 39.5, 34, "L"),
    ("cotton_lawn_anarkali", 36, 45, "M"),     # sized by the bust, so the waist is ignored
    ("khadi_panjabi", 46, 40, None),           # larger than the largest
])
def test_sizes(garment, chest, waist, size):
    r = sizing.recommend(chest, waist, garment=garments.get(garment))
    assert r["size"] == size and r["reasons"]
    assert (r["status"] == "too_small") == (size is None)


def test_every_garment_gives_sensible_sizes():
    order = ["S", "M", "L", "XL"]
    for g in garments.all_garments():
        last = 0
        for chest in range(30, 46):
            r = sizing.recommend(chest, None, garment=g)
            rank = order.index(r["size"]) if r["size"] else 9
            assert rank >= last, (g["id"], chest)            # a bigger chest never gets a smaller size
            last = rank
            if r["size"]:
                assert g["size_chart"][r["size"]]["chest"] >= chest + g["fit"]["ease_chest"]
        loose = sizing.recommend(34, None, garment=g, preference="loose")
        regular = sizing.recommend(34, None, garment=g)
        assert loose["size"] is None or order.index(loose["size"]) >= order.index(regular["size"])


def test_bad_measurements():
    g = garments.get("panjabi")
    for bad in (5, 200, "abc", None, float("nan")):
        with pytest.raises(sizing.SizeError):
            sizing.recommend(bad, garment=g)
    with pytest.raises(sizing.SizeError, match="centimetres.*38 inches"):
        sizing.recommend(96.5, garment=g)
    with pytest.raises(sizing.SizeError, match="size chart"):
        sizing.recommend(38)


@pytest.mark.parametrize("text,first", [
    ("punjabi", "panjabi"), ("silk punjabi for eid", "silk_panjabi"), ("jamdni kurti", "jamdani_kurti"),
    ("আমার পাঞ্জাবির সাইজ কত?", "panjabi"), ("কাতান শাড়ি", "katan_silk_sharee"), ("কাতান শাড়ি", "katan_silk_sharee"),
    ("salwar kamiz", "georgette_salwar_kameez"), ("khadi", "khadi_panjabi")])
def test_garment_search(text, first):
    assert garments.search(text)[0]["id"] == first


def test_garment_search_ignores_other_topics():
    for text in ("", "hello how are you", "what is the weather", "hoodie"):
        assert garments.search(text) == []


def test_size_api(client):
    assert len(client.get("/api/garments").json()) == 20
    item = add_item(client, name="Eid panjabi", garment_type="silk_panjabi", collection="Panjabi")
    assert item["sizes"] == ["S", "M", "L", "XL"] and item["collection"] == "Panjabi"
    r = client.post("/api/size", json={"item_id": item["id"], "chest": 38, "waist": 34}).json()
    assert r["size"] == "M" and r["chart_source"] == "standard"
    # the shop's own chart wins
    own = {"38": {"chest": 38, "waist": 34}, "42": {"chest": 42, "waist": 38}}
    r = client.patch(f"/api/catalogue/{item['id']}", json={"size_chart": own})
    assert r.json()["sizes"] == ["38", "42"]
    r = client.post("/api/size", json={"item_id": item["id"], "chest": 38, "waist": 34}).json()
    assert r["size"] == "42" and r["chart_source"] == "shop"
    client.patch(f"/api/catalogue/{item['id']}", json={"size_chart": None, "garment_type": None})
    r = client.post("/api/size", json={"item_id": item["id"], "chest": 38})
    assert r.status_code == 400 and "size chart" in r.json()["detail"]
    assert client.post("/api/size", json={"chest": 38}).status_code == 400
    assert client.post("/api/size", json={"garment_type": "panjabi", "chest": 97}).status_code == 400
    assert client.post("/api/size", json={"garment_type": "spacesuit", "chest": 38}).status_code == 400
    assert client.post("/api/size", json={"item_id": "aaaaaaaaaaaa", "chest": 38}).status_code == 404


def test_size_chart_when_adding(client):
    item = add_item(client, size_chart=json.dumps({"L": {"chest": 42}, "M": {"chest": 39}}))
    assert item["sizes"] == ["M", "L"]
    for bad in ("nope", "[1]", '{"M": {"chest": 500}}'):
        r = client.post("/api/catalogue", files={"image": ("g.jpg", jpeg())},
                        data={"name": "x", "category": "tops", "size_chart": bad})
        assert r.status_code == 400, bad


def test_demo_shop_fills_once(make_client):
    c = make_client(demo_shop=True)
    items = c.get("/api/catalogue").json()
    assert len(items) == 20 and items[0]["name"] == "Maroon Silk Panjabi"
    for i in items:
        assert i["collection"] and i["price"] and i["sizes"] and i["credit"]["license"], i["name"]
        assert c.get(i["image_url"]).status_code == 200
        assert c.post("/api/size", json={"item_id": i["id"], "chest": 36, "waist": 30}).json()["size"], i["name"]
        c.delete(f"/api/catalogue/{i['id']}")
    assert make_client(demo_shop=True).get("/api/catalogue").json() == []      # deleted products stay deleted


def test_demo_shop_leaves_your_catalogue_alone(make_client):
    add_item(make_client())
    assert len(make_client(demo_shop=True).get("/api/catalogue").json()) == 1


def test_only_known_websites(make_client):
    c = make_client(allowed_sites=("https://myshop.com",))
    body = {"garment_type": "panjabi", "chest": 38}
    assert c.post("/api/size", json=body).status_code == 200                                          # not a browser
    assert c.post("/api/size", json=body, headers={"Origin": "http://testserver"}).status_code == 200  # the app itself
    r = c.post("/api/size", json=body, headers={"Origin": "https://myshop.com"})
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == "https://myshop.com"
    for other in ("https://evil.com", "null", "https://myshop.com.evil.com"):
        assert c.post("/api/size", json=body, headers={"Origin": other}).status_code == 403, other
        assert "access-control-allow-origin" not in c.get("/api/people", headers={"Origin": other}).headers


def test_allowed_sites_setting():
    assert _sites("https://a.com/shop, http://b.com:3000 ,") == ("https://a.com", "http://b.com:3000")
    with pytest.raises(SettingsError):
        _sites("a.com")


def test_old_database_gets_the_new_columns(tmp_path):
    path = tmp_path / "app.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE catalogue_items (id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, "
                     "photo_type TEXT NOT NULL, price REAL, description TEXT NOT NULL DEFAULT '', image_file TEXT NOT NULL, "
                     "thumb_file TEXT NOT NULL, created_at TEXT NOT NULL)")
        conn.execute("INSERT INTO catalogue_items VALUES ('a', 'Old hoodie', 'tops', 'model', 5, '', 'x', 'y', 'z')")
    row = Database(path).get("catalogue_items", "a")
    assert row["name"] == "Old hoodie" and row["collection"] == "" and row["garment_type"] is None
    Database(path)      # and again, without complaints
