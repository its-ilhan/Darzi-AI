from pathlib import Path


# ---------------------------------------------------------------------------
# Cache mapping: (garment_type_normalized, body_frame_normalized) -> image path
# ---------------------------------------------------------------------------
TRYON_CACHE: dict[str, str] = {
    ("jamdani kurti", "small"):      "./cache/tryon_jamdani_small.png",
    ("jamdani kurti", "medium"):     "./cache/tryon_jamdani_medium.png",
    ("georgette kurti", "slim"):     "./cache/tryon_georgette_slim.png",
    ("panjabi", "small"):            "./cache/tryon_panjabi_average.jpg",
    ("panjabi", "slim"):             "./cache/tryon_panjabi_average.jpg",
    ("panjabi", "medium"):           "./cache/tryon_panjabi_average.jpg",
    ("panjabi", "average"):          "./cache/tryon_panjabi_average.jpg",
    ("panjabi", "plus size"):        "./cache/tryon_panjabi_average.jpg",
    ("cotton poplin kurti", "plus size"): "./cache/tryon_poplin_plus.jpg",
    ("katan silk", "medium"):        "./cache/tryon_katan_medium.jpg",
}

DEFAULT_RESPONSE = "Image not available in cache for this specific combination."


def get_tryon_image_tool(garment_type: str, body_frame: str) -> str:
    """
    Look up a pre-generated virtual try-on image from the local cache.

    Args:
        garment_type: Name of the garment, e.g. "Jamdani Kurti"
        body_frame:   Body frame descriptor, e.g. "Small", "Medium", "Plus size"

    Returns:
        Local file path string if a cached image exists, otherwise a default
        'not available' message string.
    """
    normalized_garment = garment_type.strip().lower()
    normalized_frame   = body_frame.strip().lower()

    key = (normalized_garment, normalized_frame)
    result = TRYON_CACHE.get(key, DEFAULT_RESPONSE)

    # If a path was found, confirm the file actually exists on disk
    if result != DEFAULT_RESPONSE:
        if not Path(result).exists():
            return (
                f"Cache entry found ({result}) but image file is missing on disk. "
                f"Please ensure pre-generated VTON images are placed in ./cache/"
            )

    return result


# ---------------------------------------------------------------------------
# Quick test block
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    test_cases = [
        # (garment_type, body_frame, description)
        ("Jamdani Kurti",       "Small",     "MATCH expected"),
        ("Jamdani Kurti",       "Medium",    "MATCH expected"),
        ("Georgette Kurti",     "Slim",      "MATCH expected"),
        ("Panjabi",             "Average",   "MATCH expected"),
        ("Cotton Poplin Kurti", "Plus size", "MATCH expected"),
        ("Katan Silk",          "Medium",    "MATCH expected"),
        ("Tant Sharee",         "Large",     "NO MATCH expected"),
        ("  jamdani kurti ",    " small ",   "MATCH with extra whitespace"),
        ("JAMDANI KURTI",       "SMALL",     "MATCH with uppercase input"),
    ]

    print("=" * 60)
    print("  vton_cache.py — Cache Lookup Test")
    print("=" * 60)

    for garment, frame, description in test_cases:
        result = get_tryon_image_tool(garment, frame)
        status = "✓" if "cache" in result.lower() or "./cache" in result else "✗"
        print(f"\n  [{status}] {description}")
        print(f"      Input  : garment='{garment}', frame='{frame}'")
        print(f"      Output : {result}")

    print("\n" + "=" * 60)