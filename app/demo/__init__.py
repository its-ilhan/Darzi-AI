"""Fills an empty catalogue with the demo shop's products, once."""
import json
import logging
from pathlib import Path

from ..services import Services

HERE = Path(__file__).parent
log = logging.getLogger("darzi.demo")


def products() -> list[dict]:
    return json.loads((HERE / "products.json").read_text(encoding="utf-8"))


def fill(s: Services) -> int:
    """Runs only the first time, so products you delete don't come back. Your own catalogue is left alone."""
    marker = s.storage.root / "demo_added"
    if marker.exists() or s.db.scalar("SELECT COUNT(*) AS n FROM catalogue_items"):
        return 0
    added = 0
    for p in reversed(products()):          # the catalogue lists the newest first
        file = f"{p['photo']}.jpg"
        s.add_ready_item(HERE / "photos" / file, HERE / "thumbs" / file, **{k: v for k, v in p.items() if k != "photo"})
        added += 1
    marker.write_text("The demo products were added once. Delete this file and the products to add them again.\n",
                      encoding="utf-8")
    log.info("Added %d demo products", added)
    return added
