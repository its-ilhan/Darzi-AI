"""Darzi's knowledge: 20 Bangladeshi garments with fabric, size chart and fitting advice.

The data is in knowledge/garments.json. Searching it needs no database or model: there are few
garments, so matching words (with spelling variants and Bangla) is instant and easy to test.
"""
import difflib
import json
import math
import re
from functools import lru_cache
from pathlib import Path

DATA_FILE = Path(__file__).parent / "knowledge" / "garments.json"

# Spellings people really type, in English letters and in Bangla
SYNONYMS = {
    "punjabi": "panjabi", "panjabis": "panjabi", "punjabis": "panjabi", "pajabi": "panjabi", "kurta": "panjabi",
    "sari": "sharee", "saree": "sharee", "shari": "sharee", "saris": "sharee", "sarees": "sharee", "sharees": "sharee",
    "kurtis": "kurti", "kurthi": "kurti", "shalwar": "salwar", "selwar": "salwar", "kamiz": "kameez",
    "kamij": "kameez", "jamdany": "jamdani", "zamdani": "jamdani", "moslin": "muslin", "khaddar": "khadi",
    "rayon": "viscose", "fleecy": "fleece",
    "পাঞ্জাবি": "panjabi", "পাঞ্জাবী": "panjabi", "শাড়ি": "sharee", "শাড়ী": "sharee", "কুর্তি": "kurti",
    "জামদানি": "jamdani", "জামদানী": "jamdani", "কাতান": "katan", "সালোয়ার": "salwar", "কামিজ": "kameez",
    "মসলিন": "muslin", "খাদি": "khadi", "লিনেন": "linen", "সিল্ক": "silk", "তাঁত": "tant", "জর্জেট": "georgette",
    "শিফন": "chiffon", "আনারকলি": "anarkali", "সুতি": "cotton", "বালুচরি": "baluchari",
}
# Bangla letters like ড় can be typed as one character or two: store both forms the same way
_BN_FORMS = {"\u09a1\u09bc": "\u09dc", "\u09a2\u09bc": "\u09dd", "\u09af\u09bc": "\u09df"}


def _one_form(text: str) -> str:
    for two, one in _BN_FORMS.items():
        text = text.replace(two, one)
    return text


SYNONYMS = {_one_form(k): v for k, v in SYNONYMS.items()}


def words(text: str) -> list[str]:
    found = re.findall(r"[a-z]+|[\u0980-\u09ff]+", _one_form((text or "").lower()))
    out = []
    for w in found:
        if w not in SYNONYMS and "\u0980" <= w[0] <= "\u09ff":     # Bangla endings: পাঞ্জাবির -> পাঞ্জাবি
            w = next((s for s in SYNONYMS if len(s) >= 3 and w.startswith(s)), w)
        out.append(SYNONYMS.get(w, w))
    return out


@lru_cache(maxsize=1)
def all_garments() -> tuple[dict, ...]:
    return tuple(json.loads(DATA_FILE.read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def _index() -> tuple[dict[str, dict[str, float]], dict[str, float]]:
    """For each garment, its words with a weight (name > aliases > fabric); plus how rare each word is."""
    docs: dict[str, dict[str, float]] = {}
    for g in all_garments():
        weights: dict[str, float] = {}
        for text, weight in ((g["fabric"], 0.6), (" ".join(g["aliases"]), 0.8), (g["name"], 1.0)):
            for w in words(text):
                weights[w] = max(weights.get(w, 0), weight)
        docs[g["id"]] = weights
    seen: dict[str, int] = {}
    for d in docs.values():
        for w in d:
            seen[w] = seen.get(w, 0) + 1
    return docs, {w: 1 + math.log(len(docs) / n) for w, n in seen.items()}


def get(garment_id: str | None) -> dict | None:
    return next((g for g in all_garments() if g["id"] == garment_id), None)


def search(query: str, limit: int = 3) -> list[dict]:
    """Best matches first. Empty when nothing in the question is about a garment we know."""
    docs, rarity = _index()
    wanted = []
    for w in dict.fromkeys(words(query)):
        if w in rarity:
            wanted.append((w, 1.0))
        elif len(w) >= 5:                                            # small typos: "jamdni", "georgete"
            close = difflib.get_close_matches(w, rarity, n=1, cutoff=0.84)
            if close:
                wanted.append((close[0], 0.8))
    scored = []
    for order, g in enumerate(all_garments()):
        score = sum(docs[g["id"]].get(w, 0) * rarity[w] * strength for w, strength in wanted)
        if score > 0:
            scored.append((-score, order, g))
    scored.sort(key=lambda x: x[:2])
    if not scored or -scored[0][0] < 1.0:
        return []
    return [g for _, _, g in scored[:limit]]
