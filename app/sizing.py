"""Works out a size from real measurements. Plain arithmetic, no AI, so the answer is always the same
and can be explained.

Each garment type says how much room it needs over the body ("ease"), based on its fabric. A size fits
when the chest (and waist, if it matters) it's made for is at least body + ease. The smallest one wins.
All measurements are in inches.
"""
from dataclasses import dataclass

CHEST_RANGE = (24, 70)
WAIST_RANGE = (18, 70)
LOOSE_EXTRA = 2.0          # extra room for the "loose" preference
ROOMY = 3.0                # this much beyond the needed room feels loose
DEFAULT_EASE = 1.0         # for clothes without a garment type
PREFERENCES = ("regular", "loose")


class SizeError(ValueError):
    """Bad measurements or no size chart. The message is shown to the user."""


@dataclass(frozen=True)
class Fit:
    ease_chest: float = DEFAULT_EASE
    ease_waist: float | None = DEFAULT_EASE      # None: the waist doesn't decide the size


def _inches(x: float) -> str:
    return f"{_n(x)} inch" + ("" if _n(x) == "1" else "es")


def _n(x: float) -> str:
    return f"{round(x, 1):g}"


def check_measure(value, what: str, low: float, high: float) -> float:
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise SizeError(f"The {what} measurement must be a number.")
    if not low <= value <= high:                 # also refuses NaN
        hint = f" Is it in centimetres? That would be {_n(value / 2.54)} inches." if high < value <= high * 2.54 else ""
        raise SizeError(f"The {what} should be between {low} and {high} inches "
                        f"({round(low * 2.54)} to {round(high * 2.54)} cm).{hint}")
    return round(value, 2)


def clean_chart(chart: dict | None) -> dict | None:
    """Check a shop's own size chart: {"M": {"chest": 40, "waist": 36}}. Returns None when empty."""
    if not chart:
        return None
    out = {}
    for name, row in chart.items():
        name = str(name).strip()[:12]
        if not name or not isinstance(row, dict) or row.get("chest") in (None, ""):
            continue
        clean = {"chest": check_measure(row["chest"], f"{name} chest", *CHEST_RANGE)}
        if row.get("waist") not in (None, ""):
            clean["waist"] = check_measure(row["waist"], f"{name} waist", *WAIST_RANGE)
        out[name] = clean
    if len(out) > 12:
        raise SizeError("A size chart can have at most 12 sizes.")
    return dict(sorted(out.items(), key=lambda kv: kv[1]["chest"])) or None


def recommend(chest, waist=None, *, garment: dict | None = None, chart: dict | None = None,
              preference: str = "regular") -> dict:
    """Pick a size. `chart` is the shop's own chart and wins over the garment type's standard one."""
    chest = check_measure(chest, "chest", *CHEST_RANGE)
    waist = check_measure(waist, "waist", *WAIST_RANGE) if waist not in (None, "") else None
    if preference not in PREFERENCES:
        raise SizeError("The fit must be regular or loose.")
    own_chart = bool(chart)
    chart = chart or (garment or {}).get("size_chart")
    if not chart:
        raise SizeError("There's no size chart for this item yet. Choose the closest garment type.")
    info = (garment or {}).get("fit", {})
    fit = Fit(info["ease_chest"], info["ease_waist"]) if info else Fit()
    extra = LOOSE_EXTRA if preference == "loose" else 0.0
    need_chest = fit.ease_chest + extra
    need_waist = None if fit.ease_waist is None or waist is None else fit.ease_waist + extra

    rows = []
    for name, size in sorted(chart.items(), key=lambda kv: kv[1]["chest"]):
        room_chest = round(size["chest"] - chest, 1)
        room_waist = round(size["waist"] - waist, 1) if need_waist is not None and size.get("waist") else None
        chest_ok = room_chest >= need_chest - 1e-6
        waist_ok = room_waist is None or room_waist >= need_waist - 1e-6
        if not (chest_ok and waist_ok):
            verdict = "tight"
        elif room_chest - need_chest > ROOMY:
            verdict = "loose"
        else:
            verdict = "good"
        rows.append({"size": name, "chest": size["chest"], "waist": size.get("waist"), "length": size.get("length"),
                     "room_chest": room_chest, "room_waist": room_waist, "verdict": verdict,
                     "_chest_ok": chest_ok})
    pick = next((r for r in rows if r["verdict"] != "tight"), None)
    by_chest = next((r for r in rows if r["_chest_ok"]), None)
    blouse = info.get("chart_for") == "blouse"
    what = "blouse size" if blouse else "size"

    reasons = []
    if pick is None:
        status, size = "too_small", None
        biggest = rows[-1]
        need = f"a {_n(chest + need_chest)} inch chest"
        if need_waist is not None:
            need += f" and a {_n(waist + need_waist)} inch waist"
        reasons.append(f"The largest size, {biggest['size']}, is made for a {_n(biggest['chest'])} inch chest"
                       + (f" and a {_n(biggest['waist'])} inch waist" if biggest["waist"] and need_waist is not None else "")
                       + f". You need {need}.")
        reasons.append("Have it stitched to your measurements instead.")
    else:
        size = pick["size"]
        status = "loose" if pick["verdict"] == "loose" else "good"
        reasons.append(f"Size {size} is made for a {_n(pick['chest'])} inch chest. Yours is {_n(chest)}, so you get "
                       + (f"{_inches(pick['room_chest'])} of room." if pick["room_chest"] else "an exact match."))
        if pick is not by_chest and by_chest is not None:
            reasons.append(f"By chest alone you'd be {by_chest['size']}, but your waist needs {size}.")
        elif pick["room_waist"] is not None:
            reasons.append(f"At the waist you get {_inches(pick['room_waist'])} of room.")
        if status == "loose":
            reasons.append("Even the closest size will sit loose on you. A tailor can take it in.")
    if info.get("why"):
        reasons.append(info["why"])
    elif pick is not None:
        reasons.append("We leave about an inch of room so you can move comfortably.")
    if preference == "loose" and pick is not None:
        reasons.append("Includes 2 extra inches for the loose fit you asked for.")
    if waist is None and fit.ease_waist is not None:
        reasons.append("Add your waist for a surer answer.")
    for r in rows:
        del r["_chest_ok"]
    return {"size": size, "status": status, "what": what,
            "garment_id": garment["id"] if garment else None, "garment_name": garment["name"] if garment else None,
            "chart_source": "shop" if own_chart else "standard", "chest": chest, "waist": waist,
            "preference": preference, "room_needed_chest": need_chest, "room_needed_waist": need_waist,
            "sizes": rows, "reasons": reasons, "tips": list(info.get("tips", [])),
            "made_to_measure": bool(info.get("made_to_measure")), "care": (garment or {}).get("care")}
