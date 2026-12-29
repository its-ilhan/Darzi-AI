from conftest import add_item, add_person, jpeg


def test_add_list_get_update_delete_item(client):
    item = add_item(client, price="1450", description="Oversized fleece")
    assert item["category"] == "tops" and item["photo_type"] == "model" and item["price"] == 1450
    assert client.get(item["image_url"]).status_code == 200
    assert client.get(item["thumb_url"]).status_code == 200

    add_item(client, category="one-pieces", name="Salwar kameez")
    assert len(client.get("/api/catalogue").json()) == 2
    assert [i["name"] for i in client.get("/api/catalogue", params={"category": "one-pieces"}).json()] == ["Salwar kameez"]
    assert [i["name"] for i in client.get("/api/catalogue", params={"q": "fleece"}).json()] == ["Plum hoodie"]
    assert client.get(f"/api/catalogue/{item['id']}").json()["name"] == "Plum hoodie"

    r = client.patch(f"/api/catalogue/{item['id']}", json={"name": "Plum hoodie XL", "price": None, "category": "one-pieces"})
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Plum hoodie XL" and r.json()["price"] is None and r.json()["category"] == "one-pieces"

    assert client.delete(f"/api/catalogue/{item['id']}").status_code == 204
    assert client.get(f"/api/catalogue/{item['id']}").status_code == 404
    assert client.get(item["image_url"]).status_code == 404   # file removed too


def test_item_validation(client):
    def post(**data):
        data = {"name": "x", "category": "tops", **data}
        return client.post("/api/catalogue", files={"image": ("g.jpg", jpeg())}, data=data)
    assert post(category="saree").status_code == 400
    assert post(photo_type="hanger").status_code == 400
    assert post(name="   ").status_code == 400
    assert post(price="-5").status_code == 400
    r = client.post("/api/catalogue", files={"image": ("g.txt", b"hello")}, data={"name": "x", "category": "tops"})
    assert r.status_code == 400 and "isn't a supported image" in r.json()["detail"]
    r = client.post("/api/catalogue", files={"image": ("g.jpg", jpeg(30, 30))}, data={"name": "x", "category": "tops"})
    assert r.status_code == 400 and "too small" in r.json()["detail"]
    assert client.patch("/api/catalogue/aaaaaaaaaaaa", json={"name": "y"}).status_code == 404
    item = add_item(client)
    assert client.patch(f"/api/catalogue/{item['id']}", json={}).status_code == 400
    assert client.patch(f"/api/catalogue/{item['id']}", json={"category": "hats"}).status_code == 400
    assert client.get("/api/catalogue/../../app.db").status_code == 404
    assert client.get("/api/catalogue", params={"category": "hats"}).status_code == 400


def test_upload_size_limit(make_client):
    c = make_client(max_upload_mb=0.01)
    r = c.post("/api/catalogue", files={"image": ("g.jpg", b"x" * 20_000)}, data={"name": "x", "category": "tops"})
    assert r.status_code == 413


def test_private_files_are_not_served(client):
    add_item(client)
    client.put("/api/settings", json={"model_server_key": "secret"})
    for path in ("/media/app.db", "/media/settings.json", "/media/catalogue/../app.db",
                 "/media/catalogue/../settings.json", "/media/jobs/../settings.json"):
        r = client.get(path)
        assert r.status_code == 404, path
        assert b"secret" not in r.content


def test_people(client):
    p = add_person(client)
    assert client.get(p["image_url"]).status_code == 200
    assert [x["id"] for x in client.get("/api/people").json()] == [p["id"]]
    assert client.get(f"/api/people/{p['id']}").json()["name"] == "Ilhan"
    r = client.delete(f"/api/people/{p['id']}")
    assert r.status_code == 200 and r.json() == {"deleted": True, "tryons_deleted": 0}
    assert client.get(f"/api/people/{p['id']}").status_code == 404
    assert client.get(p["image_url"]).status_code == 404


def test_photo_handling(client):
    # transparent PNG -> white background; huge photo -> shrunk to 2048 on the long side
    r = client.post("/api/people", files={"image": ("p.png", jpeg(800, 800, (0, 0, 0, 0), fmt="PNG", mode="RGBA"))})
    assert r.status_code == 201
    from PIL import Image
    import io
    img = Image.open(io.BytesIO(client.get(r.json()["image_url"]).content))
    assert img.getpixel((5, 5))[0] > 240
    r = client.post("/api/people", files={"image": ("big.jpg", jpeg(3000, 4000))})
    img = Image.open(io.BytesIO(client.get(r.json()["image_url"]).content))
    assert max(img.size) == 2048 and img.size == (1536, 2048)


def test_exif_rotation(client):
    from PIL import Image
    import io
    img = Image.new("RGB", (800, 600), (10, 200, 10))
    exif = img.getexif()
    exif[0x0112] = 6   # "rotate 90 degrees" like a phone held upright
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    r = client.post("/api/people", files={"image": ("phone.jpg", buf.getvalue())})
    saved = Image.open(io.BytesIO(client.get(r.json()["image_url"]).content))
    assert saved.size == (600, 800)
