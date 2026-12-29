"""Catalogue, people and try-on records: the logic behind the API (also used by import_catalogue.py)."""
import shutil
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import garments, sizing
from .config import SettingsStore
from .db import Database, new_id, now
from .images import load_image, save_jpeg, save_thumb
from .providers import CATEGORIES, PAID, PHOTO_TYPES
from .storage import Storage


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _midnight_utc() -> str:
    midnight = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.astimezone(timezone.utc).isoformat(timespec="milliseconds")


class NotFound(LookupError):
    pass


class Invalid(ValueError):
    """Bad input. The message is shown to the user."""


@dataclass
class Services:
    settings: SettingsStore
    db: Database
    storage: Storage
    jobs: "object" = None   # JobManager, set by main.create_app

    # ------------------------------------------------------------------ catalogue
    def check_category(self, category: str) -> str:
        category = (category or "").strip().lower()
        if category not in CATEGORIES:
            raise Invalid(f"category must be one of {', '.join(CATEGORIES)}")
        return category

    def check_photo_type(self, photo_type: str) -> str:
        photo_type = (photo_type or "").strip().lower()
        if photo_type not in PHOTO_TYPES:
            raise Invalid(f"photo_type must be one of {', '.join(PHOTO_TYPES)}")
        return photo_type

    def check_garment_type(self, garment_type: str | None) -> str | None:
        garment_type = (garment_type or "").strip() or None
        if garment_type and not garments.get(garment_type):
            raise Invalid("That garment type isn't one we know. See /api/garments.")
        return garment_type

    def recommend_size(self, chest, waist=None, preference: str = "regular", item_id: str | None = None,
                       garment_type: str | None = None) -> dict:
        """A size for a catalogue item (its own chart, or its garment type's) or for a garment type."""
        chart = None
        if item_id:
            item = self.get_item(item_id)
            chart, garment_type = item["size_chart"], garment_type or item["garment_type"]
        return sizing.recommend(chest, waist, garment=garments.get(self.check_garment_type(garment_type)),
                                chart=chart, preference=preference)

    def add_ready_item(self, photo: Path, thumb: Path, **fields) -> None:
        """For the demo products: their pictures are already checked and sized, so the app starts quickly."""
        item_id = new_id()
        image, small = self.storage.catalogue / f"{item_id}.jpg", self.storage.catalogue / f"{item_id}_thumb.jpg"
        shutil.copyfile(photo, image)
        shutil.copyfile(thumb, small)
        self.db.insert("catalogue_items", {"id": item_id, "created_at": now(), "image_file": self.storage.rel(image),
                                           "thumb_file": self.storage.rel(small), **fields})

    def add_item(self, image_bytes: bytes, name: str, category: str, photo_type: str = "model",
                 price: float | None = None, description: str = "", garment_type: str | None = None,
                 size_chart: dict | None = None, collection: str = "", credit: dict | None = None) -> dict:
        name = (name or "").strip()
        if not name:
            raise Invalid("name is required")
        category, photo_type = self.check_category(category), self.check_photo_type(photo_type)
        if price is not None and price < 0:
            raise Invalid("price can't be negative")
        garment_type, size_chart = self.check_garment_type(garment_type), sizing.clean_chart(size_chart)
        img = load_image(image_bytes, "clothing photo")
        item_id = new_id()
        image = save_jpeg(img, self.storage.catalogue / f"{item_id}.jpg")
        thumb = save_thumb(img, self.storage.catalogue / f"{item_id}_thumb.jpg")
        self.db.insert("catalogue_items", {
            "id": item_id, "name": name[:200], "category": category, "photo_type": photo_type,
            "price": price, "description": (description or "").strip()[:2000],
            "image_file": self.storage.rel(image), "thumb_file": self.storage.rel(thumb), "created_at": now(),
            "garment_type": garment_type, "size_chart": size_chart,
            "collection": (collection or "").strip()[:60], "credit": credit})
        return self.get_item(item_id)

    def get_item(self, item_id: str) -> dict:
        row = self.db.get("catalogue_items", item_id)
        if not row:
            raise NotFound("catalogue item not found")
        return self._item_out(row)

    def list_items(self, category: str | None = None, q: str | None = None) -> list[dict]:
        sql, params = "SELECT * FROM catalogue_items WHERE 1=1", []
        if category:
            sql += " AND category = ?"
            params.append(self.check_category(category))
        if q and q.strip():
            sql += " AND (name LIKE ? OR description LIKE ?)"
            like = f"%{q.strip()}%"
            params += [like, like]
        sql += " ORDER BY created_at DESC, rowid DESC"
        return [self._item_out(r) for r in self.db.query(sql, params)]

    def update_item(self, item_id: str, changes: dict) -> dict:
        self.get_item(item_id)
        clean = {}
        if "name" in changes and changes["name"] is not None:
            name = str(changes["name"]).strip()
            if not name:
                raise Invalid("name can't be empty")
            clean["name"] = name[:200]
        if changes.get("category") is not None:
            clean["category"] = self.check_category(changes["category"])
        if changes.get("photo_type") is not None:
            clean["photo_type"] = self.check_photo_type(changes["photo_type"])
        if "price" in changes:
            price = changes["price"]
            if price is not None and price < 0:
                raise Invalid("price can't be negative")
            clean["price"] = price
        if changes.get("description") is not None:
            clean["description"] = str(changes["description"]).strip()[:2000]
        if "garment_type" in changes:
            clean["garment_type"] = self.check_garment_type(changes["garment_type"])
        if "size_chart" in changes:
            clean["size_chart"] = sizing.clean_chart(changes["size_chart"])
        if changes.get("collection") is not None:
            clean["collection"] = str(changes["collection"]).strip()[:60]
        self.db.update("catalogue_items", item_id, clean)
        return self.get_item(item_id)

    def delete_item(self, item_id: str) -> None:
        row = self.db.get("catalogue_items", item_id)
        if not row:
            raise NotFound("catalogue item not found")
        self.db.delete("catalogue_items", item_id)
        self.storage.delete_files(row["image_file"], row["thumb_file"])
        # past try-ons keep their own copy of the garment photo, so history stays intact

    def _item_out(self, row: dict) -> dict:
        return {"id": row["id"], "name": row["name"], "category": row["category"],
                "photo_type": row["photo_type"], "price": row["price"], "description": row["description"],
                "image_url": self.storage.url(row["image_file"]), "thumb_url": self.storage.url(row["thumb_file"]),
                "created_at": row["created_at"], "garment_type": row["garment_type"],
                "size_chart": row["size_chart"], "collection": row["collection"], "credit": row["credit"],
                "sizes": list(row["size_chart"] or (garments.get(row["garment_type"]) or {}).get("size_chart", {}))}

    # ------------------------------------------------------------------ people
    def add_person(self, image_bytes: bytes, name: str = "", source: str = "staff") -> dict:
        img = load_image(image_bytes, "photo of the person")
        person_id = new_id()
        image = save_jpeg(img, self.storage.people / f"{person_id}.jpg")
        thumb = save_thumb(img, self.storage.people / f"{person_id}_thumb.jpg")
        self.db.insert("people", {"id": person_id, "name": (name or "").strip()[:200],
                                  "image_file": self.storage.rel(image), "thumb_file": self.storage.rel(thumb),
                                  "created_at": now(), "source": source})
        return self.get_person(person_id)

    def get_person(self, person_id: str, source: str | None = None) -> dict:
        row = self.db.get("people", person_id)
        if not row or (source and row["source"] != source):
            raise NotFound("person not found")
        return self._person_out(row)

    def list_people(self) -> list[dict]:
        """The staff's own photos. Shoppers' photos are theirs, so the studio doesn't show them."""
        return [self._person_out(r) for r in self.db.query("SELECT * FROM people WHERE source = 'staff' "
                                                           "ORDER BY created_at DESC, rowid DESC")]

    def delete_person(self, person_id: str, delete_history: bool = False) -> int:
        row = self.db.get("people", person_id)
        if not row:
            raise NotFound("person not found")
        removed = 0
        if delete_history:
            for job in self.db.query("SELECT id, status FROM tryon_jobs WHERE person_id = ?", (person_id,)):
                if job["status"] != "running":              # a running one is deleted when it finishes (jobs.py)
                    self.delete_job(job["id"])
                    removed += 1
        self.db.delete("people", person_id)
        self.storage.delete_files(row["image_file"], row["thumb_file"])
        return removed

    def _person_out(self, row: dict) -> dict:
        return {"id": row["id"], "name": row["name"], "image_url": self.storage.url(row["image_file"]),
                "thumb_url": self.storage.url(row["thumb_file"]), "created_at": row["created_at"]}

    # ------------------------------------------------------------------ try-on jobs
    def create_job(self, *, person_id: str | None, person_bytes: bytes | None, item_id: str | None,
                   garment_bytes: bytes | None, category: str | None, photo_type: str | None,
                   options: dict, source: str = "staff") -> dict:
        if (person_id is None) == (person_bytes is None):
            raise Invalid("Give either person_id (a saved person) or a person photo, not both.")
        if (item_id is None) == (garment_bytes is None):
            raise Invalid("Give either item_id (a catalogue item) or a garment photo, not both.")

        self.check_paid_limit(options["versions"])
        item = None
        if item_id is not None:
            item = self.db.get("catalogue_items", item_id)
            if not item:
                raise NotFound("catalogue item not found")
            category = self.check_category(category) if category else item["category"]
            photo_type = self.check_photo_type(photo_type) if photo_type else item["photo_type"]
        else:
            if not category:
                raise Invalid("category is required when you upload a garment photo")
            category = self.check_category(category)
            photo_type = self.check_photo_type(photo_type or "model")
            garment_img = load_image(garment_bytes, "clothing photo")   # validate before saving anything

        if person_id is not None:
            person = self.db.get("people", person_id)
            if not person:
                raise NotFound("person not found")
        else:
            person = self.db.get("people", self.add_person(person_bytes)["id"])

        job_id = new_id()
        job_dir = self.storage.job_dir(job_id)
        job_dir.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copyfile(self.storage.abs(person["image_file"]), job_dir / "person.jpg")
            shutil.copyfile(self.storage.abs(person["thumb_file"]), job_dir / "person_thumb.jpg")
            if item is not None:
                shutil.copyfile(self.storage.abs(item["image_file"]), job_dir / "garment.jpg")
                shutil.copyfile(self.storage.abs(item["thumb_file"]), job_dir / "garment_thumb.jpg")
            else:
                save_jpeg(garment_img, job_dir / "garment.jpg")
                save_thumb(garment_img, job_dir / "garment_thumb.jpg")
            self.db.insert("tryon_jobs", {
                "id": job_id, "status": "queued", "stage": "queued", "message": "Waiting for its turn",
                "provider": self.settings.current().provider, "person_id": person["id"],
                "item_id": item["id"] if item else None, "item_name": item["name"] if item else None,
                "category": category, "photo_type": photo_type, "options": options, "created_at": now(),
                "source": source})
        except Exception:
            self.storage.delete_job_dir(job_id)
            raise
        return self.get_job(job_id)

    def create_job_again(self, job_id: str, versions: int | None = None, seed: int | None = None,
                         new_seed: bool = True) -> dict:
        """Same person, garment and settings as an earlier try-on (new random seed unless one is given)."""
        old = self.db.get("tryon_jobs", job_id)
        if not old:
            raise NotFound("try-on not found")
        old_dir = self.storage.job_dir(job_id)
        files = ("person.jpg", "person_thumb.jpg", "garment.jpg", "garment_thumb.jpg")
        if not all((old_dir / f).exists() for f in files):
            raise Invalid("The photos of that try-on are missing, so it can't be repeated.")
        if versions is not None and not 1 <= versions <= 4:
            raise Invalid("versions must be 1-4")
        if seed is not None and not 0 <= seed < 2**31:
            raise Invalid("seed must be between 0 and 2147483647")
        options = dict(old["options"])
        if versions is not None:
            options["versions"] = versions
        if seed is not None:
            options["seed"] = seed
        elif new_seed:
            options["seed"] = None
        self.check_paid_limit(options["versions"])
        new_id_ = new_id()
        new_dir = self.storage.job_dir(new_id_)
        new_dir.mkdir(parents=True, exist_ok=True)
        try:
            for f in files:
                shutil.copyfile(old_dir / f, new_dir / f)
            self.db.insert("tryon_jobs", {
                "id": new_id_, "status": "queued", "stage": "queued", "message": "Waiting for its turn",
                "provider": self.settings.current().provider, "person_id": old["person_id"],
                "item_id": old["item_id"], "item_name": old["item_name"], "category": old["category"],
                "photo_type": old["photo_type"], "options": options, "created_at": now()})
        except Exception:
            self.storage.delete_job_dir(new_id_)
            raise
        return self.get_job(new_id_)

    # ------------------------------------------------------------------ limits, clean-up and numbers
    def waiting(self) -> int:
        return self.db.scalar("SELECT COUNT(*) AS n FROM tryon_jobs WHERE status IN ('queued', 'running')")

    def paid_today(self) -> int:
        """Pictures made with a paid model since midnight on this computer, plus the ones still being made."""
        rows = self.db.query("SELECT status, options, results FROM tryon_jobs WHERE created_at >= ? AND provider IN "
                             f"({', '.join('?' for _ in PAID)})",
                             (_midnight_utc(), *PAID))
        deleted = self.db.scalar("SELECT COALESCE(SUM(n), 0) AS n FROM tryon_counts WHERE day = ? AND item_id = 'paid-deleted'",
                                 (_today(),))
        return deleted + sum(len(r["results"]) if r["status"] in ("done", "error") else int(r["options"].get("versions", 1))
                             for r in rows)

    def paid_left(self) -> int:
        return max(0, self.settings.current().paid_pictures_per_day - self.paid_today())

    def check_paid_limit(self, versions: int) -> None:
        settings = self.settings.current()
        if settings.provider in PAID and versions > (left := self.paid_left()):
            raise Invalid(f"Today's limit of {settings.paid_pictures_per_day} paid pictures "
                          + (f"has {left} left, and this needs {versions}." if left else "is used up.")
                          + " Change PAID_PICTURES_PER_DAY in .env if you want more.")

    def _count(self, item_id: str, item_name: str, n: int = 1) -> None:
        self.db.execute("INSERT INTO tryon_counts (day, item_id, item_name, n) VALUES (?, ?, ?, ?) "
                        "ON CONFLICT (day, item_id) DO UPDATE SET n = n + excluded.n, item_name = excluded.item_name",
                        (_today(), item_id, item_name, n))

    def use_chat_ai(self) -> bool:
        """Counts one AI answer. False when today's are used up."""
        used = self.db.scalar("SELECT COALESCE(SUM(n), 0) AS n FROM tryon_counts WHERE day = ? AND item_id = 'chat-ai'", (_today(),))
        if used >= self.settings.current().chat_messages_per_day:
            return False
        self._count("chat-ai", "")
        return True

    def count_tryon(self, item_id: str, item_name: str) -> None:
        self._count(item_id, item_name)

    def insights(self, days: int = 30) -> dict:
        since = (datetime.now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
        rows = self.db.query("SELECT item_id, item_name, SUM(n) AS n FROM tryon_counts WHERE day >= ? AND item_id NOT IN ('paid-deleted', 'chat-ai') "
                             "GROUP BY item_id ORDER BY n DESC, item_name", (since,))
        settings = self.settings.current()
        return {"days": days, "tryons": sum(r["n"] for r in rows),
                "top": [{"item_id": r["item_id"], "name": r["item_name"], "tryons": r["n"]} for r in rows[:5]],
                "paid_today": self.paid_today(), "paid_limit": settings.paid_pictures_per_day}

    def delete_old_shopper_photos(self) -> int:
        days = self.settings.current().keep_photos_days
        if not days:
            return 0
        before = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="milliseconds")
        old = self.db.query("SELECT id FROM people WHERE source = 'shopper' AND created_at < ?", (before,))
        for p in old:
            self.delete_person(p["id"], delete_history=True)
        for j in self.db.query("SELECT id FROM tryon_jobs WHERE source = 'shopper' AND created_at < ? "
                               "AND status IN ('done', 'error')", (before,)):
            self.delete_job(j["id"])
        return len(old)

    def avg_seconds_per_version(self, provider: str) -> float | None:
        """Average generation time per version over recent finished try-ons (for time estimates)."""
        rows = self.db.query("SELECT gen_seconds, options FROM tryon_jobs WHERE status = 'done' AND provider = ? "
                             "AND gen_seconds IS NOT NULL ORDER BY rowid DESC LIMIT 20", (provider,))
        values = [r["gen_seconds"] / max(1, int(r["options"].get("versions", 1))) for r in rows]
        return round(sum(values) / len(values), 1) if values else None

    def get_job(self, job_id: str, source: str | None = None) -> dict:
        row = self.db.get("tryon_jobs", job_id)
        if not row or (source and row["source"] != source):
            raise NotFound("try-on not found")
        return self._job_out(row)

    def list_jobs(self, limit: int = 50, offset: int = 0, person_id: str | None = None,
                  item_id: str | None = None, favorite: bool | None = None, status: str | None = None) -> dict:
        where, params = ["source = 'staff'"], []
        for col, val in (("person_id", person_id), ("item_id", item_id), ("status", status)):
            if val:
                where.append(f"{col} = ?")
                params.append(val)
        if favorite is not None:
            where.append("favorite = ?")
            params.append(1 if favorite else 0)
        cond = " AND ".join(where)
        total = self.db.scalar(f"SELECT COUNT(*) AS n FROM tryon_jobs WHERE {cond}", params)
        rows = self.db.query(f"SELECT * FROM tryon_jobs WHERE {cond} ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?",
                             [*params, limit, offset])
        return {"total": total, "items": [self._job_out(r) for r in rows]}

    def set_favorite(self, job_id: str, favorite: bool) -> dict:
        self.get_job(job_id)
        self.db.update("tryon_jobs", job_id, {"favorite": 1 if favorite else 0})
        return self.get_job(job_id)

    def cancel_or_check_deletable(self, job_id: str) -> None:
        row = self.db.get("tryon_jobs", job_id)
        if not row:
            raise NotFound("try-on not found")
        if row["status"] == "running":
            raise Invalid("This try-on is running right now. Wait for it to finish, then delete it.")

    def delete_job(self, job_id: str) -> None:
        self.cancel_or_check_deletable(job_id)
        row = self.db.get("tryon_jobs", job_id)
        if row["provider"] in PAID and row["results"] and row["created_at"] >= _midnight_utc():
            self._count("paid-deleted", "", len(row["results"]))        # deleting a picture doesn't refund it
        self.db.delete("tryon_jobs", job_id)
        self.storage.delete_job_dir(job_id)

    def queue_position(self, row: dict) -> int | None:
        if row["status"] != "queued":
            return None
        return self.db.scalar(
            "SELECT COUNT(*) AS n FROM tryon_jobs WHERE status IN ('queued', 'running') "
            "AND rowid < (SELECT rowid FROM tryon_jobs WHERE id = ?)", (row["id"],))

    def _job_out(self, row: dict) -> dict:
        base = f"jobs/{row['id']}"
        url = self.storage.url
        results = [{"version": i + 1, "image_url": url(r["final"]), "plain_url": url(r.get("plain"))}
                   for i, r in enumerate(row["results"])]
        total = None
        if row["started_at"] and row["finished_at"]:
            total = round((datetime.fromisoformat(row["finished_at"]) -
                           datetime.fromisoformat(row["started_at"])).total_seconds(), 1)
        return {
            "id": row["id"], "status": row["status"], "stage": row["stage"], "message": row["message"],
            "error": row["error"], "queue_position": self.queue_position(row),
            "person": {"id": row["person_id"], "image_url": url(f"{base}/person.jpg"),
                       "thumb_url": url(f"{base}/person_thumb.jpg")},
            "garment": {"item_id": row["item_id"], "item_name": row["item_name"],
                        "image_url": url(f"{base}/garment.jpg"), "thumb_url": url(f"{base}/garment_thumb.jpg")},
            "category": row["category"], "photo_type": row["photo_type"], "options": row["options"],
            "results": results, "thumb_url": url(f"{base}/thumb.jpg") if results else None,
            "notes": row["notes"], "seed": row["seed"], "gen_seconds": row["gen_seconds"],
            "total_seconds": total, "precision": row["precision"], "model": row["model"],
            "provider": row["provider"], "favorite": bool(row["favorite"]),
            "created_at": row["created_at"], "started_at": row["started_at"], "finished_at": row["finished_at"],
        }
