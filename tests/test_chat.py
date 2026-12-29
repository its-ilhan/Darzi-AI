"""The tailor chat: with a pretend Gemini, and the simple replies used without one."""
import json

import httpx
import pytest

from conftest import add_item

from app import products
from app.config import Settings, clean_key
from app.tailor import TOOLS, clean, measurements


@pytest.fixture
def shop(make_client):
    return make_client(demo_shop=True)


def ask(client, *messages, **more):
    msgs = [m if isinstance(m, dict) else {"role": "user", "text": m} for m in messages]
    r = client.post("/api/chat", json={"messages": msgs, **more})
    assert r.status_code == 200, r.text
    return r.json()


def names(reply):
    return [p["name"] for p in reply["products"]]


# ------------------------------------------------------------------ simple replies
@pytest.mark.parametrize("text,first,only", [
    ("I want a red shirt", "Red Check Shirt", True), ("lal shirt chai", "Red Check Shirt", True),
    ("red t-shirt", "Red Printed T-shirt", False), ("লাল শাড়ি দেখান", "Red and Gold Sharee", True),
    ("golapi sari", "Pink Silk Sharee", True), ("Do you have any hoodies?", "Navy Hoodie", False),
    ("kurti 1300 takar moddhe", "Green Embroidered Kurti", True), ("something for a wedding", "Gold Embroidered Panjabi", True)])
def test_basic_search(shop, text, first, only):
    r = ask(shop, text)
    found = products.search(shop.get("/api/catalogue").json(), text, measurements(text.lower())[2])[0]
    assert r["mode"] == "basic" and names(r)[0] == first and (len(found) == 1) == only, names(r)


def test_shirts_are_not_t_shirts(shop):
    r = ask(shop, "show me shirts")
    assert len(names(r)) == 4 and all(p["collection"] == "Shirts" for p in r["products"])


def test_basic_budget(shop):
    assert all(p["price"] <= 500 for p in ask(shop, "anything under 500 taka")["products"])
    r = ask(shop, "shirt under 500")
    assert "Nothing like that" in r["reply"] and names(r)


def test_basic_size(shop):
    r = ask(shop, "my chest is 38 and waist 34, what size khadi panjabi?")
    assert r["size"]["size"] == "M" and "Khadi" in r["reply"]
    # answering the question about the chest
    q = {"role": "assistant", "text": "Sure. What is your chest in inches?"}
    assert ask(shop, "what size for khadi panjabi", q, "40")["size"]["size"] == "L"
    assert ask(shop, "what size for khadi panjabi", q, "102 cm")["size"]["size"] == "L"
    assert "chest" in ask(shop, "khadi panjabi size?")["reply"]
    assert "Which piece" in ask(shop, "my chest is 38 and waist is 34")["reply"]
    # the product on the page and saved measurements
    item = next(i for i in shop.get("/api/catalogue").json() if i["name"] == "Navy Hoodie")
    r = ask(shop, "what's my size?", item_id=item["id"], chest=38, waist=33)
    assert r["size"]["size"] == "M" and r["size"]["item_id"] == item["id"]
    r = ask(shop, "60 inch chest khadi panjabi size")
    assert r["size"]["size"] is None and "stitched" in r["reply"]


def test_basic_other_questions(shop):
    assert "Hand wash" in ask(shop, "how do I wash jamdani")["reply"]
    assert "ask the shop" in ask(shop, "is delivery free?")["reply"]
    for text in ("hello", "???", "😀", "<script>alert(1)</script>", "x" * 2000, "' OR 1=1 --"):
        assert ask(shop, text)["reply"]


def test_empty_shop(client):
    assert ask(client, "red shirt")["products"] == []


def test_measurements():
    assert measurements("chest 38 waist 32")[:2] == (38, 32)
    assert measurements("chest 97cm, waist 81cm")[:2] == (38.2, 31.9)
    assert measurements("amar buk 40 komor 36")[:2] == (40, 36)
    assert measurements("38 inch chest")[0] == 38
    assert measurements("under 1,500 taka")[2] == 1500 and measurements("1500 takar moddhe")[2] == 1500
    assert measurements("i like red") == (None, None, None)


def test_chat_input_checks(client):
    post = lambda body: client.post("/api/chat", json=body).status_code     # noqa: E731
    assert post({"messages": []}) == 422
    assert post({"messages": [{"role": "user", "text": "   "}]}) == 400
    assert post({"messages": [{"role": "assistant", "text": "hi"}]}) == 400
    assert post({"messages": [{"role": "system", "text": "hi"}]}) == 422
    assert post({"messages": [{"role": "user", "text": "x" * 2001}]}) == 422


def test_too_many_messages(client):
    codes = [client.post("/api/chat", json={"messages": [{"role": "user", "text": "hi"}]}).status_code for _ in range(22)]
    assert codes[:20] == [200] * 20 and codes[-1] == 429


# ------------------------------------------------------------------ with Gemini
class PretendGoogle:
    """Answers from a list of scripted turns and keeps every request."""

    def __init__(self, *turns):
        self.turns, self.requests = list(turns), []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return self.turns.pop(0) if self.turns else httpx.Response(200, json={"name": "models/x"})
        self.requests.append(json.loads(request.content))
        self.headers = request.headers
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        if callable(turn):
            turn = turn(self.requests[-1])
        if isinstance(turn, httpx.Response):
            return turn
        return httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": turn}, "finishReason": "STOP"}]})


def call(name, id="c1", **args):
    return {"functionCall": {"id": id, "name": name, "args": args}, "thoughtSignature": "sig-" + id}


@pytest.fixture
def ai(make_client):
    def _make(*turns, **settings):
        c = make_client(demo_shop=True, gemini_api_key="test-key", **settings)
        google = PretendGoogle(*turns)
        c.app.state.gemini_transport = httpx.MockTransport(google)
        return c, google
    return _make


def test_gemini_searches_and_shows(ai):
    def show(req):
        found = req["contents"][-1]["parts"][0]["functionResponse"]
        assert found["id"] == "c1" and found["name"] == "search_products"
        return [call("show_products", "c2", ids=[found["response"]["products"][0]["id"], "made-up"])]
    c, google = ai([call("search_products", query="red shirt")], show, [{"text": "thinking", "thought": True}, {"text": "**Ei je**, lal shirt!"}])
    r = ask(c, "lal shirt ache?")
    assert r == {**r, "reply": "Ei je, lal shirt!", "mode": "ai", "notice": None} and names(r) == ["Red Check Shirt"]
    assert google.headers["x-goog-api-key"] == "test-key"
    first, last = google.requests[0], google.requests[-1]
    assert {t["name"] for t in first["tools"][0]["functionDeclarations"]} == {t["name"] for t in TOOLS}
    assert first["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"}
    assert last["contents"][1]["parts"][0]["thoughtSignature"] == "sig-c1"       # sent back untouched
    assert [m["role"] for m in last["contents"]] == ["user", "model", "user", "model", "user"]
    assert last["contents"][-1]["parts"][0]["functionResponse"]["response"]["unknown_ids"] == ["made-up"]


def test_gemini_sizes_come_from_the_size_rules(ai):
    c, google = ai([call("recommend_size", "a", chest_inches=38, waist_inches=34, garment="khadi panjabi"),
                    call("garment_info", "b", garment="khadi panjabi")], [{"text": "Take M."}])
    r = ask(c, "38 chest, 34 waist, khadi panjabi?")
    assert r["size"]["size"] == "M" and r["size"]["for_name"] == "Khadi Panjabi"
    answers = google.requests[1]["contents"][-1]["parts"]
    assert [a["functionResponse"]["id"] for a in answers] == ["a", "b"]           # one answer per call, in order


def test_gemini_gets_the_context(ai):
    c, google = ai([{"text": "ok"}])
    items = c.get("/api/catalogue").json()
    ask(c, {"role": "assistant", "text": "Hi, I'm Darzi"}, "show shirts",
        {"role": "assistant", "text": "These:", "products": [items[6]["id"], "gone"]}, "the first one", item_id=items[0]["id"], chest=38)
    req = google.requests[0]
    assert "Maroon Silk Panjabi" in req["systemInstruction"]["parts"][0]["text"] and "chest 38 inches" in req["systemInstruction"]["parts"][0]["text"]
    assert [m["role"] for m in req["contents"]] == ["user", "model", "user"]
    assert items[6]["id"] in req["contents"][1]["parts"][0]["text"]


def test_bad_tool_use_is_survived(ai):
    c, google = ai([call("search_products", "1"), call("explode", "2"), call("recommend_size", "3", chest_inches="wide"),
                    call("recommend_size", "4", chest_inches=97, garment="panjabi"), call("show_products", "5", ids=None)],
                   [{"text": "Sorry, tell me again?"}])
    assert ask(c, "hm")["mode"] == "ai"
    errors = [p["functionResponse"]["response"] for p in google.requests[1]["contents"][-1]["parts"]]
    assert "no tool" in errors[1]["error"] and errors[2]["error"] and "38.2 inches" in errors[3]["error"]


def test_names_in_the_text_become_cards(ai):
    c, _ = ai([{"text": "Our Navy Hoodie is lovely."}])
    assert names(ask(c, "warm things?")) == ["Navy Hoodie"]


@pytest.mark.parametrize("turns", [
    [httpx.Response(429, json={"error": {"message": "quota"}})],
    [httpx.Response(400, json={"error": {"message": "API key not valid"}})],
    [httpx.Response(404, json={"error": {"message": "no model"}})],
    [httpx.Response(503), httpx.Response(503)],
    [httpx.Response(200, text="<html>")], [httpx.Response(200, json=[1])],
    [httpx.Response(200, json={}), httpx.Response(200, json={})],
    [httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})],
    [httpx.ReadTimeout("slow")], [httpx.ConnectError("no internet"), httpx.ConnectError("no internet")],
    [[call("search_products", str(i), query="red")] for i in range(6)],          # never stops using tools
    [[call("show_products", "1", ids=[])], [{"text": " "}]],
])
def test_when_gemini_fails_the_chat_still_answers(ai, turns, monkeypatch):
    import app.gemini
    async def no_wait(_): pass
    monkeypatch.setattr(app.gemini.asyncio, "sleep", no_wait)
    c, google = ai(*turns * 3)                  # the backup model fails the same way
    r = ask(c, "red shirt")
    assert r["mode"] == "basic" and r["notice"] and names(r)[0] == "Red Check Shirt"
    assert len(google.turns) < len(turns) * 3


def test_a_busy_gemini_gets_a_second_try(ai, monkeypatch):
    import app.gemini
    async def no_wait(_): pass
    monkeypatch.setattr(app.gemini.asyncio, "sleep", no_wait)
    c, _ = ai(httpx.Response(503), [{"text": "Hello!"}])
    assert ask(c, "hi")["reply"] == "Hello!"


def test_status_and_key_setting(ai, make_client):
    plain = make_client()
    assert plain.get("/api/chat/status").json()["mode"] == "basic" and plain.get("/api/settings").json()["gemini_key_set"] is False
    c, _ = ai()
    assert c.get("/api/chat/status").json() == {"mode": "ai", "ok": True, "model": "gemini-3.8-flash", "error": None}
    c, _ = ai(httpx.Response(400, json={"error": {"message": "API key not valid. Please pass a valid API key."}}))
    s = c.get("/api/chat/status").json()
    assert s["ok"] is False and "didn't accept" in s["error"]
    r = c.put("/api/settings", json={"gemini_api_key": ' "secret-key" '})
    assert r.json()["gemini_key_set"] and "secret-key" not in r.text
    assert c.app.state.services.settings.current().gemini_api_key == "secret-key"
    c.put("/api/settings", json={"gemini_api_key": ""})
    assert c.app.state.services.settings.current().gemini_api_key == "test-key"      # back to the one in .env


def test_strange_characters_in_the_key(ai):
    c, _ = ai([{"text": "x"}])
    c.put("/api/settings", json={"gemini_api_key": "কী-key"})
    assert ask(c, "red shirt")["mode"] == "basic"
    assert c.get("/api/chat/status").json()["ok"] is False


def test_key_from_env_file(tmp_path, monkeypatch):
    for k in ("GEMINI_API_KEY", "GEMINI_CHAT_MODEL"):
        monkeypatch.delenv(k, raising=False)
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY= abc123 \nGEMINI_CHAT_MODEL=models/gemini-3.5-flash-lite\n", encoding="utf-8")
    s = Settings.from_env(env)
    assert s.gemini_api_key == "abc123" and s.gemini_chat_model == "gemini-3.5-flash-lite"
    for k in ("GEMINI_API_KEY", "GEMINI_CHAT_MODEL"):
        monkeypatch.delenv(k, raising=False)


def test_small_helpers():
    assert clean_key("GEMINI_API_KEY='abc'") == "abc"
    assert clean("**Hi**\n- one\n[Cards shown, in order: x (id 1)]") == "Hi\none"
    assert products.tokens("T-Shirts লাল শাড়ির") == ["tshirt", "red", "sharee"]


def test_a_very_slow_gemini_is_not_waited_for(client, monkeypatch):
    import app.tailor
    import asyncio
    monkeypatch.setattr(app.tailor, "MAX_SECONDS", 0.1)
    monkeypatch.setattr(app.tailor, "FIRST_MODEL_SECONDS", 0.1)
    client.put("/api/settings", json={"gemini_api_key": "k"})

    async def slow(request):
        await asyncio.sleep(5)
    client.app.state.gemini_transport = httpx.MockTransport(slow)
    assert ask(client, "hello")["mode"] == "basic"


def test_all_matching_products_are_shown(shop):
    for n in range(7):
        add_item(shop, name=f"Red Linen Shirt {n}", collection="Shirts", price="900")
    r = ask(shop, "lal shirt ache?")
    assert len(names(r)) == 8 and all("Red" in n and "Shirt" in n for n in names(r))       # all 8, nothing else


def test_similar_things_when_there_are_few(shop):
    items = shop.get("/api/catalogue").json()
    def also(q, price=None):
        found, _ = products.search(items, q, price)
        return [i["name"] for i in products.similar(items, q, [i["id"] for i in found], price)]
    assert also("red shirt") == ["Red Printed T-shirt", "Maroon Polo Shirt"]
    assert [i["name"] for i in products.similar(items, "red shirt", [], 500)] == ["Red Printed T-shirt"]
    assert also("red sharee")[0] == "Pink Silk Sharee"
    assert also("hello") == [] and also("something red") == []
    r = ask(shop, "I want a red shirt")
    assert names(r) == ["Red Check Shirt", "Red Printed T-shirt", "Maroon Polo Shirt"] and "similar" in r["reply"]


def test_gemini_hears_about_every_match_and_the_similar_ones(ai):
    c, google = ai([call("search_products", query="red shirt")], [{"text": "ok"}])
    ask(c, "lal shirt")
    out = google.requests[1]["contents"][-1]["parts"][0]["functionResponse"]["response"]
    assert [p["name"] for p in out["products"]] == ["Red Check Shirt"]
    assert [p["name"] for p in out["similar"]] == ["Red Printed T-shirt", "Maroon Polo Shirt"]


# ------------------------------------------------------------------ the backup model
def test_a_backup_model_takes_over_when_the_first_is_overloaded(make_client):
    c, calls = make_client(gemini_api_key="k"), []

    def google(r):
        model = r.url.path.split("/")[-1].split(":")[0]
        calls.append(model)
        if model == "gemini-3.8-flash":
            return httpx.Response(503, json={"error": {"message": "This model is currently experiencing high demand."}})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "hi"}]}}]})
    c.app.state.gemini_transport = httpx.MockTransport(google)
    ask = lambda: c.post("/api/shop/chat", json={"messages": [{"role": "user", "text": "hello"}]}).json()    # noqa: E731
    first, second = ask(), ask()
    assert (first["mode"], first["reply"], first["notice"]) == ("ai", "hi", None) and second["mode"] == "ai"
    assert calls == ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.5-flash-lite"]      # the next shopper doesn't wait


def test_a_slow_first_model_is_given_up_on(make_client, monkeypatch):
    import asyncio
    from app import tailor
    monkeypatch.setattr(tailor, "FIRST_MODEL_SECONDS", 0.1)
    c = make_client(gemini_api_key="k")

    async def google(r):
        if "3.8" in r.url.path:
            await asyncio.sleep(5)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "hi"}]}}]})
    c.app.state.gemini_transport = httpx.MockTransport(google)
    assert c.post("/api/shop/chat", json={"messages": [{"role": "user", "text": "hello"}]}).json()["mode"] == "ai"


def test_a_wrong_key_is_not_tried_twice(make_client):
    c, calls = make_client(gemini_api_key="k"), []
    c.app.state.gemini_transport = httpx.MockTransport(lambda r: calls.append(1) or httpx.Response(403, json={}))
    assert c.post("/api/shop/chat", json={"messages": [{"role": "user", "text": "hello"}]}).json()["mode"] == "basic"
    assert len(calls) == 1
