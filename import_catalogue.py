"""Add a folder of clothing photos to the catalogue in one go (the backend doesn't need to be running).

    python import_catalogue.py --folder "C:\\Users\\you\\Pictures\\shop" --category tops

Names come from the file names (blue_punjabi.jpg -> "Blue Punjabi"). For more control, put a
catalogue.csv in the folder with columns: file,name,category,photo_type,price,description
(only `file` is required; empty cells fall back to the command-line values).
"""
import argparse
import csv
import sys
from pathlib import Path

from app.config import Settings, SettingsError, SettingsStore
from app.db import Database
from app.images import ImageError
from app.services import Invalid, Services
from app.storage import Storage

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def nice_name(path: Path) -> str:
    return " ".join(w.capitalize() for w in path.stem.replace("_", " ").replace("-", " ").split()) or path.stem


for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass


def main():
    ap = argparse.ArgumentParser(description="Import clothing photos into the catalogue")
    ap.add_argument("--folder", required=True)
    ap.add_argument("--category", default="tops", choices=["tops", "bottoms", "one-pieces"])
    ap.add_argument("--photo-type", default="model", choices=["model", "flat-lay"])
    ap.add_argument("--price", type=float, default=None)
    args = ap.parse_args()

    folder = Path(args.folder)
    if not folder.is_dir():
        sys.exit(f"Folder not found: {folder}")
    try:
        settings = Settings.from_env()
    except SettingsError as e:
        sys.exit(f"Problem in .env: {e}")
    storage = Storage(settings.data_dir)
    s = Services(settings=SettingsStore(settings), db=Database(storage.db_path), storage=storage)

    rows = []
    csv_path = folder / "catalogue.csv"
    if csv_path.exists():
        with open(csv_path, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                if (row.get("file") or "").strip():
                    rows.append(row)
        print(f"Using {csv_path.name}: {len(rows)} rows")
    else:
        rows = [{"file": p.name} for p in sorted(folder.iterdir()) if p.suffix.lower() in IMAGE_EXT]
        print(f"Found {len(rows)} photos in {folder}")

    added = skipped = 0
    for row in rows:
        path = folder / row["file"].strip()
        try:
            if not path.is_file():
                raise ValueError("file not found")
            price = (row.get("price") or "").strip()
            try:
                price = float(price) if price else args.price
            except ValueError:
                raise ValueError(f"price {price!r} isn't a number")
            item = s.add_item(path.read_bytes(),
                              name=(row.get("name") or "").strip() or nice_name(path),
                              category=(row.get("category") or "").strip() or args.category,
                              photo_type=(row.get("photo_type") or "").strip() or args.photo_type,
                              price=price, description=(row.get("description") or "").strip())
            print(f"  added   {path.name:40s} -> {item['name']} ({item['category']})")
            added += 1
        except (OSError, ImageError, Invalid, ValueError) as e:
            print(f"  skipped {path.name:40s} -> {e}")
            skipped += 1
    print(f"\nDone: {added} added, {skipped} skipped. Saved in {storage.catalogue}")


if __name__ == "__main__":
    main()
