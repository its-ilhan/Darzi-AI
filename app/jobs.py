"""Background worker: runs try-ons one at a time, in the order they were requested."""
import asyncio
import logging
import traceback
from typing import Callable

from .config import Settings
from .db import now
from .images import ImageError, check_image_bytes, save_thumb
from .providers import ProviderError, TryOnProvider, TryOnRequest, make_provider
from .services import Services

log = logging.getLogger("tryon.jobs")


class JobManager:
    def __init__(self, services: Services,
                 provider_factory: Callable[[Settings], TryOnProvider] = make_provider):
        self.s = services
        self.provider_factory = provider_factory
        self.loop: asyncio.AbstractEventLoop | None = None
        self.queue: asyncio.Queue | None = None
        self.task: asyncio.Task | None = None
        self.tidy_task: asyncio.Task | None = None

    async def start(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.queue = asyncio.Queue()
        self.task = asyncio.create_task(self._worker(), name="tryon-worker")
        self.tidy_task = asyncio.create_task(self._tidy(), name="tidy")
        # Pick up work left over from the last time the backend ran
        for job in self.s.db.query("SELECT id, status, provider, remote_job_id FROM tryon_jobs "
                                   "WHERE status IN ('queued', 'running') ORDER BY rowid"):
            if job["status"] == "running" and not job["remote_job_id"]:
                self._fail(job["id"], "The backend stopped before this try-on was sent. Please try again.")
                continue
            if job["status"] == "running":
                self.s.db.update("tryon_jobs", job["id"], {"message": "Resuming after a restart"})
            self.queue.put_nowait(job["id"])

    async def stop(self) -> None:
        if self.tidy_task:
            self.tidy_task.cancel()
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):
                pass
            self.task = None

    def submit(self, job_id: str) -> None:
        if self.queue is None:
            raise RuntimeError("job worker isn't running")
        # Requests may run in another thread; this wakes the worker right away from anywhere
        self.loop.call_soon_threadsafe(self.queue.put_nowait, job_id)

    async def _worker(self) -> None:
        while True:
            job_id = await self.queue.get()
            try:
                await self._process(job_id)
            except asyncio.CancelledError:
                raise
            except Exception as e:   # never let one bad job stop the worker
                log.error("job %s crashed: %s", job_id, traceback.format_exc())
                self._fail(job_id, f"Unexpected error: {type(e).__name__}: {e}")
            finally:
                self.queue.task_done()
            self._drop_if_photo_deleted(job_id)

    def _drop_if_photo_deleted(self, job_id: str) -> None:
        """The shopper deleted their photo while it was running: the pictures must go too."""
        try:
            job = self.s.db.get("tryon_jobs", job_id)
            if job and job["source"] == "shopper" and not self.s.db.get("people", job["person_id"]):
                self.s.delete_job(job_id)
        except Exception as e:
            log.error("couldn't delete try-on %s: %s", job_id, e)

    async def _tidy(self) -> None:
        while True:
            try:
                n = await asyncio.to_thread(self.s.delete_old_shopper_photos)
                if n:
                    log.info("Deleted %d old shopper photos", n)
            except Exception:
                log.error("tidying up failed: %s", traceback.format_exc())
            await asyncio.sleep(3 * 3600)

    def _fail(self, job_id: str, message: str) -> None:
        self.s.db.update("tryon_jobs", job_id, {"status": "error", "stage": "error", "message": message,
                                                "error": message, "finished_at": now()})

    async def _process(self, job_id: str) -> None:
        job = self.s.db.get("tryon_jobs", job_id)
        if not job or job["status"] not in ("queued", "running"):
            return   # deleted or already finished
        settings = self.s.settings.current()
        resume_id = None
        if job["status"] == "running" and job["remote_job_id"]:
            if job["provider"] != settings.provider:
                self._fail(job_id, "The model setting changed while this try-on was running. Please try again.")
                return
            resume_id = job["remote_job_id"]

        provider = self.provider_factory(settings)
        if resume_id and not provider.can_resume:
            resume_id = None   # start over (mock)
        job_dir = self.s.storage.job_dir(job_id)
        opts = job["options"]
        request = TryOnRequest(
            person_path=job_dir / "person.jpg", garment_path=job_dir / "garment.jpg",
            category=job["category"], photo_type=job["photo_type"],
            versions=opts["versions"], steps=opts["steps"], guidance=opts["guidance"], seed=opts.get("seed"),
            masked_mode=opts["masked_mode"], color_fix=opts["color_fix"],
            face_restore=opts["face_restore"], upscale=opts["upscale"], garment_name=job["item_name"] or "")

        update = {"status": "running", "provider": provider.name}
        if not job["started_at"]:
            update["started_at"] = now()
        self.s.db.update("tryon_jobs", job_id, update)
        last = {"stage": None, "message": None}

        async def progress(stage: str, message: str, remote_job_id: str | None) -> None:
            values = {}
            if stage != last["stage"] or message != last["message"]:
                values.update(stage=stage, message=message)
                last.update(stage=stage, message=message)
            if remote_job_id and remote_job_id != job.get("remote_job_id"):
                values["remote_job_id"] = remote_job_id
                job["remote_job_id"] = remote_job_id
            if values:
                self.s.db.update("tryon_jobs", job_id, values)

        limit = settings.job_timeout_minutes * 60 + 120
        try:
            out = await asyncio.wait_for(provider.run(request, progress, remote_job_id=resume_id), timeout=limit)
        except ProviderError as e:
            self._fail(job_id, str(e))
            return
        except asyncio.TimeoutError:
            self._fail(job_id, "The try-on took too long and was stopped.")
            return

        if not self.s.db.get("tryon_jobs", job_id):
            return   # deleted while running is blocked, but be safe
        results = []
        try:
            for i, img in enumerate(out.images):
                first = check_image_bytes(img.final)
                final_path = job_dir / f"v{i + 1}.jpg"
                final_path.write_bytes(img.final)
                plain_rel = None
                if img.plain:
                    check_image_bytes(img.plain)
                    plain_path = job_dir / f"v{i + 1}_plain.jpg"
                    plain_path.write_bytes(img.plain)
                    plain_rel = self.s.storage.rel(plain_path)
                results.append({"final": self.s.storage.rel(final_path), "plain": plain_rel})
                if i == 0:
                    save_thumb(first, job_dir / "thumb.jpg")
        except ImageError as e:
            self._fail(job_id, str(e))
            return
        self.s.db.update("tryon_jobs", job_id, {
            "status": "done", "stage": "done", "message": "Done", "error": None, "results": results,
            "notes": out.notes, "seed": out.seed, "gen_seconds": out.gen_seconds, "precision": out.precision,
            "model": out.model, "finished_at": now()})
