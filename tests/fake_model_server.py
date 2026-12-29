"""A fake Phase 1 model server with the same API as the Kaggle notebook (no GPU, instant images)."""
import io
import uuid

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response
from PIL import Image


def _jpeg(color) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (576, 768), color).save(buf, format="JPEG")
    return buf.getvalue()


def create_fake(key: str = "testkey", polls_until_done: int = 3):
    state = {"jobs": {}, "requests": [], "lose_jobs": False, "fail_jobs": False, "polls_until_done": polls_until_done,
             "broken_images": False}
    app = FastAPI()

    def auth(k):
        if k != key:
            raise HTTPException(401, "Wrong or missing X-API-Key")

    @app.get("/health")
    def health():
        return {"status": "ok", "model": "FASHN VTON v1.5", "gpu": "Fake T4", "precision": "float16",
                "upscaler": "Real-ESRGAN x2", "jobs_waiting": 0}

    @app.post("/tryon")
    async def submit(person: UploadFile = File(...), garment: UploadFile = File(...),
                     category: str = Form("tops"), garment_photo_type: str = Form("model"),
                     versions: int = Form(1), steps: int = Form(30), guidance: float = Form(1.5),
                     seed: str = Form(""), masked_mode: str = Form("false"), color_fix: str = Form("true"),
                     upscale: str = Form("true"), face_restore: str = Form("true"),
                     x_api_key: str = Header(None)):
        auth(x_api_key)
        if category not in ("tops", "bottoms", "one-pieces"):
            raise HTTPException(400, f"category must be one of ('tops', 'bottoms', 'one-pieces'), got {category!r}")
        p, g = await person.read(), await garment.read()
        Image.open(io.BytesIO(p)).load()
        Image.open(io.BytesIO(g)).load()
        jid = uuid.uuid4().hex[:12]
        state["requests"].append(dict(category=category, garment_photo_type=garment_photo_type, versions=versions,
                                      steps=steps, guidance=guidance, seed=seed, masked_mode=masked_mode,
                                      color_fix=color_fix, upscale=upscale, face_restore=face_restore,
                                      person_bytes=len(p), garment_bytes=len(g)))
        state["jobs"][jid] = {"polls": 0, "versions": versions, "color_fix": color_fix == "true",
                              "seed": int(seed) if seed else 1234}
        return {"job_id": jid, "jobs_ahead": 0}

    @app.get("/jobs/{jid}")
    def job(jid: str, x_api_key: str = Header(None)):
        auth(x_api_key)
        j = state["jobs"].get(jid)
        if state["lose_jobs"] or not j:
            raise HTTPException(404, "Unknown or expired job")
        j["polls"] += 1
        if j["polls"] == 1:
            return {"job_id": jid, "status": "queued"}
        if j["polls"] < state["polls_until_done"]:
            return {"job_id": jid, "status": "running"}
        if state["fail_jobs"]:
            return {"job_id": jid, "status": "error", "error": "RuntimeError: CUDA error", "seconds": 1.0}
        return {"job_id": jid, "status": "done", "seconds": 2.0, "versions": j["versions"],
                "has_plain": [j["color_fix"]] * j["versions"], "notes": ["fake note"], "seed": j["seed"],
                "gen_seconds": 1.5, "precision": "float16"}

    @app.get("/jobs/{jid}/image/{i}")
    def image(jid: str, i: int, variant: str = "final", x_api_key: str = Header(None)):
        auth(x_api_key)
        j = state["jobs"].get(jid)
        if not j or not 0 <= i < j["versions"]:
            raise HTTPException(404, "No such version")
        if state["broken_images"]:
            return Response(b"not an image", media_type="image/jpeg")
        color = (110, 75, 95) if variant == "final" else (120, 80, 70)
        return Response(_jpeg(color), media_type="image/jpeg")

    return app, state
