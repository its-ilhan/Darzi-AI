"""A stand-in model for testing without Kaggle: pastes the garment photo onto the person.

Results are clearly labelled MOCK. Use it to try the backend and the UI while the GPU is off.
"""
import asyncio
import io
import random

from PIL import Image, ImageDraw, ImageOps

from .base import ProgressCallback, ResultImage, TryOnOutput, TryOnProvider, TryOnRequest


class MockProvider(TryOnProvider):
    name = "mock"
    can_resume = False

    def __init__(self, delay_seconds: float = 2.0):
        self.delay = max(0.0, delay_seconds)

    async def health(self) -> dict:
        return {"reachable": True, "model": "mock (no AI, for testing)"}

    async def run(self, request: TryOnRequest, progress: ProgressCallback,
                  remote_job_id: str | None = None) -> TryOnOutput:
        await progress("uploading", "Sending photos (mock)", None)
        await asyncio.sleep(self.delay * 0.2)
        await progress("generating", "Generating (mock)", "mock")
        await asyncio.sleep(self.delay * 0.8)
        seed = request.seed if request.seed is not None else random.randint(0, 2**31 - 1)
        images = await asyncio.to_thread(self._make, request, seed)
        notes = ["mock model: the garment is pasted on, no AI was used"]
        return TryOnOutput(images=images, model="mock", notes=notes, seed=seed,
                           gen_seconds=round(self.delay, 1), precision="none")

    @staticmethod
    def _make(req: TryOnRequest, seed: int) -> list[ResultImage]:
        person = Image.open(req.person_path).convert("RGB")
        garment = Image.open(req.garment_path).convert("RGB")
        if req.upscale:
            person = person.resize((person.width * 2, person.height * 2), Image.LANCZOS)
        w, h = person.size
        top, bottom = {"tops": (0.25, 0.62), "bottoms": (0.55, 0.98), "one-pieces": (0.25, 0.95)}[req.category]
        box = (int(w * 0.25), int(h * top), int(w * 0.75), int(h * bottom))
        out = []
        for i in range(req.versions):
            rng = random.Random(seed + i)
            g = ImageOps.contain(garment, (box[2] - box[0], box[3] - box[1]))
            dx = rng.randint(-w // 40, w // 40)
            final = person.copy()
            final.paste(g, (box[0] + (box[2] - box[0] - g.width) // 2 + dx, box[1]))
            ImageDraw.Draw(final).text((10, 10), f"MOCK v{i + 1}", fill=(255, 0, 0))
            plain = None
            if req.color_fix:
                plain = ImageOps.grayscale(final).convert("RGB")
            out.append(ResultImage(final=_jpeg(final), plain=_jpeg(plain) if plain else None))
        return out


def _jpeg(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()
