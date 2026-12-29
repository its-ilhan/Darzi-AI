"""Talks to the Phase 1 model server (FASHN VTON v1.5 on Kaggle) over its public link.

Phase 1 API:
  POST /tryon                      photos + settings -> {"job_id", "jobs_ahead"}
  GET  /jobs/{id}                  queued | running | done | error
  GET  /jobs/{id}/image/{i}        JPEG (?variant=plain for the version without colour fix)
  GET  /health
"""
import asyncio
import time

import httpx

from .base import ProviderError, ProgressCallback, ResultImage, TryOnOutput, TryOnProvider, TryOnRequest

MAX_POLL_FAILURES = 10   # consecutive network hiccups tolerated while waiting


def _detail(r: httpx.Response) -> str:
    try:
        d = r.json().get("detail")
        if d:
            return str(d)
    except Exception:
        pass
    return (r.text or "").strip()[:200] or f"HTTP {r.status_code}"


class KaggleFashnProvider(TryOnProvider):
    name = "kaggle"
    can_resume = True

    def __init__(self, url: str, key: str, poll_interval: float = 2.0, timeout_minutes: float = 20,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.url = (url or "").rstrip("/")
        self.key = key or ""
        self.poll_interval = poll_interval
        self.timeout_seconds = timeout_minutes * 60
        self.transport = transport

    # ---------- helpers ----------
    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.url, headers={"X-API-Key": self.key},
                                 timeout=httpx.Timeout(60, connect=20), transport=self.transport)

    def _unreachable(self) -> ProviderError:
        return ProviderError(
            f"Can't reach the model server at {self.url}. Is the Kaggle notebook still running, "
            "and is the link in Settings the latest one from cell 7?")

    def _check(self, r: httpx.Response, job_id: str | None = None) -> None:
        if r.status_code == 200:
            return
        if r.status_code == 401:
            raise ProviderError("The model server rejected the API key. Copy the latest key from "
                                "Kaggle cell 7 into Settings.")
        if r.status_code == 404 and job_id:
            raise ProviderError("The model server lost this try-on (it was probably restarted). Please try again.")
        if r.status_code in (400, 413, 422):
            raise ProviderError(f"The model server refused the request: {_detail(r)}")
        if r.status_code >= 500 or r.status_code == 404:
            # Cloudflare answers 502/530/404 when the Kaggle side of the tunnel is gone
            raise self._unreachable()
        raise ProviderError(f"Unexpected answer from the model server: {_detail(r)}")

    def _require_url(self):
        if not self.url:
            raise ProviderError("The model server link isn't set. Paste the PUBLIC URL from Kaggle cell 7 "
                                "into Settings (PUT /api/settings).")
        if not self.key:
            raise ProviderError("The model server API key isn't set. Paste the API KEY from Kaggle cell 7 "
                                "into Settings (PUT /api/settings).")

    # ---------- interface ----------
    async def health(self) -> dict:
        if not self.url:
            return {"reachable": False, "error": "model server link not set"}
        try:
            async with self._client() as c:
                r = await c.get("/health", timeout=15)
            if r.status_code != 200:
                return {"reachable": False, "error": f"HTTP {r.status_code}"}
            info = r.json()
            if not isinstance(info, dict) or info.get("status") != "ok":
                return {"reachable": False, "error": "that link doesn't look like the try-on model server"}
            # /health doesn't need the key, so check the key separately: an unknown job id answers
            # 401 for a wrong key and 404 for a right one.
            async with self._client() as c:
                k = await c.get("/jobs/000000000000", timeout=15)
            key_ok = k.status_code != 401
            out = {"reachable": True, "key_ok": key_ok, **info}
            if not key_ok:
                out["error"] = "the API key is wrong: copy the latest one from Kaggle cell 7"
            return out
        except Exception as e:
            return {"reachable": False, "error": f"{type(e).__name__}: {e}"[:200]}

    async def run(self, request: TryOnRequest, progress: ProgressCallback,
                  remote_job_id: str | None = None) -> TryOnOutput:
        self._require_url()
        deadline = time.monotonic() + self.timeout_seconds
        async with self._client() as c:
            if remote_job_id is None:
                remote_job_id = await self._submit(c, request, progress)
            info = await self._wait(c, remote_job_id, progress, deadline)
            await progress("downloading", "Downloading the results", remote_job_id)
            images = []
            has_plain = info.get("has_plain") or []
            for i in range(int(info.get("versions", 0))):
                final = await self._image(c, remote_job_id, i, "final")
                plain = await self._image(c, remote_job_id, i, "plain") if i < len(has_plain) and has_plain[i] else None
                images.append(ResultImage(final=final, plain=plain))
        if not images:
            raise ProviderError("The model server finished but sent no images.")
        return TryOnOutput(images=images, model=str(info.get("model") or "FASHN VTON v1.5"),
                           notes=list(info.get("notes") or []), seed=info.get("seed"),
                           gen_seconds=info.get("gen_seconds"), precision=info.get("precision"))

    async def _submit(self, c: httpx.AsyncClient, req: TryOnRequest, progress: ProgressCallback) -> str:
        await progress("uploading", "Sending photos to the model server", None)
        data = {
            "category": req.category, "garment_photo_type": req.photo_type,
            "versions": str(req.versions), "steps": str(req.steps), "guidance": str(req.guidance),
            "seed": "" if req.seed is None else str(req.seed),
            "masked_mode": str(req.masked_mode).lower(), "color_fix": str(req.color_fix).lower(),
            "face_restore": str(req.face_restore).lower(), "upscale": str(req.upscale).lower(),
        }
        files = {"person": ("person.jpg", req.person_path.read_bytes(), "image/jpeg"),
                 "garment": ("garment.jpg", req.garment_path.read_bytes(), "image/jpeg")}
        try:
            r = await c.post("/tryon", data=data, files=files, timeout=httpx.Timeout(180, connect=20))
        except httpx.TransportError:
            raise self._unreachable()
        self._check(r)
        try:
            body = r.json()
            job_id = str(body["job_id"])
        except (ValueError, KeyError, TypeError):
            raise ProviderError("The model server gave an unexpected answer. Is the link pointing to the try-on server?")
        ahead = body.get("jobs_ahead") or 0
        await progress("waiting", f"In the model server's queue ({ahead} ahead)" if ahead else "Starting", job_id)
        return job_id

    async def _wait(self, c: httpx.AsyncClient, job_id: str, progress: ProgressCallback, deadline: float) -> dict:
        failures = 0
        while True:
            if time.monotonic() > deadline:
                raise ProviderError("The try-on took too long and was stopped. The model server may be overloaded.")
            await asyncio.sleep(self.poll_interval)
            try:
                r = await c.get(f"/jobs/{job_id}", timeout=30)
                if r.status_code >= 500:
                    raise httpx.TransportError(f"HTTP {r.status_code}")
            except httpx.TransportError:
                failures += 1
                if failures >= MAX_POLL_FAILURES:
                    raise self._unreachable()
                continue
            failures = 0
            self._check(r, job_id)
            try:
                info = r.json()
                status = info["status"]
            except (ValueError, KeyError, TypeError):
                raise ProviderError("The model server gave an unexpected answer while working.")
            if status == "done":
                return info
            if status == "error":
                raise ProviderError(f"The model failed on these photos: {info.get('error') or 'unknown error'}")
            if status == "queued":
                await progress("waiting", "Waiting in the model server's queue", job_id)
            else:
                await progress("generating", "Generating", job_id)

    async def _image(self, c: httpx.AsyncClient, job_id: str, i: int, variant: str) -> bytes:
        for attempt in range(3):
            try:
                r = await c.get(f"/jobs/{job_id}/image/{i}", params={"variant": variant}, timeout=120)
            except httpx.TransportError:
                if attempt == 2:
                    raise self._unreachable()
                await asyncio.sleep(2)
                continue
            self._check(r, job_id)
            return r.content
        raise self._unreachable()
