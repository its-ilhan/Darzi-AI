"""Finds products from the words a shopper uses: "lal shirt", "blue kurti under 1500", "লাল শাড়ি"."""
import re

from . import garments

# Words for the same thing. Colours also match close shades, at a lower score.
WORDS = {
    "tee": "tshirt", "tees": "tshirt", "genji": "tshirt", "polo": "polo", "gown": "dress", "frock": "dress", "jama": "dress",
    "hoody": "hoodie", "lehenga": "lehenga", "lehnga": "lehenga", "ghagra": "lehenga",
    "lal": "red", "laal": "red", "nil": "blue", "neel": "blue", "shobuj": "green", "sobuj": "green", "holud": "yellow",
    "golapi": "pink", "beguni": "purple", "komola": "orange", "shonali": "gold", "sonali": "gold", "golden": "gold",
    "kalo": "black", "shada": "white", "sada": "white", "violet": "purple", "akashi": "sky",
    "biye": "wedding", "biyer": "wedding", "gaye": "holud_event",
    "শার্ট": "shirt", "টিশার্ট": "tshirt", "হুডি": "hoodie", "লেহেঙ্গা": "lehenga", "ড্রেস": "dress", "জামা": "dress",
    "লাল": "red", "নীল": "blue", "সবুজ": "green", "হলুদ": "yellow", "গোলাপি": "pink", "বেগুনি": "purple",
    "কমলা": "orange", "সোনালি": "gold", "কালো": "black", "সাদা": "white", "আকাশি": "sky", "ঈদ": "eid", "ঈদের": "eid",
    "বিয়ের": "wedding", "বিয়ে": "wedding",
}
WORDS = {garments._one_form(k): v for k, v in WORDS.items()}
SHADES = {"red": ("maroon",), "blue": ("navy", "sky", "teal"), "green": ("teal",), "yellow": ("mustard", "gold"),
          "gold": ("yellow", "mustard"), "purple": ("violet",)}
# Everyday words that also appear in product descriptions, but say nothing about what someone wants
STOP = set("a an and any anything are around as at be buy by can chest choice cm do down for from get give good have her him his "
           "how i in inch is it its just large like made me medium men my need of on one or over price see show size small some "
           "something that the their them there this to top two up want waist wear what which white_ with women you your "
           "front back made ar er jonno amar ami".split())
COLOURS = {"red", "maroon", "blue", "navy", "sky", "teal", "green", "yellow", "mustard", "gold", "pink", "purple",
           "orange", "black", "white", "grey", "gray", "brown", "beige", "cream", "silver"}


def tokens(text: str) -> list[str]:
    text = garments._one_form((text or "").lower())
    text = re.sub(r"\bt[\s-]?shirts?\b|টি[\s-]?শার্ট", " tshirt ", text)
    out = []
    for w in garments.words(text):
        w = WORDS.get(w, w)
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = garments.SYNONYMS.get(w[:-1], WORDS.get(w[:-1], w[:-1]))
        out.append(w)
    return out


def _weights(item: dict) -> dict[str, float]:
    g = garments.get(item.get("garment_type")) or {}
    found: dict[str, float] = {}
    for text, weight in ((item["description"], 1.0), (g.get("name", "") + " " + g.get("fabric", ""), 1.0),
                         (item["collection"], 3.0), (item["name"], 3.0)):
        for w in tokens(text):
            found[w] = max(found.get(w, 0), weight)
    if item["collection"].lower().startswith("t-shirt"):
        found.pop("shirt", None)                    # a t-shirt isn't a shirt when someone asks for shirts
    return found


def search(items: list[dict], query: str, max_price: float | None = None, limit: int = 12) -> tuple[list[dict], bool]:
    """Best matches first, and whether they match everything that was asked for."""
    weights = [(_weights(i), i) for i in items]
    known = {w for ws, _ in weights for w in ws}        # from the whole shop, before the price is applied
    if max_price is not None:
        weights = [(ws, i) for ws, i in weights if i["price"] is not None and i["price"] <= max_price]
    wanted = list(dict.fromkeys(tokens(query)))
    asked = [w for w in wanted if w not in STOP and (w in known or w in COLOURS)]
    if not asked:
        return ([i for _, i in weights[:limit]], True) if max_price is not None and weights else ([], False)
    scored = []
    for order, (ws, item) in enumerate(weights):
        score, matched = 0.0, 0
        for w in asked:
            hit = ws.get(w, 0)
            if not hit:
                hit = 0.6 * max((ws.get(s, 0) for s in SHADES.get(w, ())), default=0)
            score += hit
            matched += hit >= 1
        if score:
            scored.append((-matched, -score, order, item))
    scored.sort(key=lambda x: x[:3])
    if not scored:
        return [], False
    best = -scored[0][0]
    exact = best == len(asked)
    keep = [s for s in scored if -s[0] == best]
    return [s[3] for s in keep[:limit]], exact


# When someone asks for one kind, these are close enough to suggest as well
NEAR = {"shirt": ("tshirt", "polo"), "tshirt": ("shirt", "polo"), "polo": ("tshirt", "shirt"), "kurti": ("tunic", "dress"),
        "dress": ("kurti", "lehenga"), "sharee": ("lehenga",), "lehenga": ("sharee",), "hoodie": ("tshirt",)}


def similar(items: list[dict], query: str, exclude: list[str], max_price: float | None = None, limit: int = 3) -> list[dict]:
    """Things they might also like: the same colour in a close kind first, then the same kind in other colours."""
    wanted = [w for w in tokens(query) if w not in STOP]
    colours = {w for w in wanted if w in COLOURS}
    shades = colours | {s for c in colours for s in SHADES.get(c, ())}
    kinds = {w for w in wanted if w in NEAR or w == "panjabi"}
    near = {n for k in kinds for n in NEAR.get(k, ())}
    if not kinds:
        return []
    scored = []
    for order, item in enumerate(items):
        if item["id"] in exclude or (max_price is not None and (item["price"] is None or item["price"] > max_price)):
            continue
        ws = {w for w, weight in _weights(item).items() if weight >= 3}      # name and section only
        same_kind, close_kind, colour = bool(ws & kinds), bool(ws & near), bool(ws & shades)
        if same_kind or (close_kind and (colour or not colours)):
            exact_colour = bool(ws & colours)
            scored.append((-(4 * colour + 2 * same_kind + exact_colour), order, item))
    scored.sort(key=lambda x: x[:2])
    if colours and any(-s[0] >= 4 for s in scored):
        scored = [s for s in scored if -s[0] >= 4]                              # there are some in the right colour
    return [s[2] for s in scored[:limit]]
