"""Try-on with Google's Gemini image model. Paid: Google charges for every picture, and there is no free tier."""
import asyncio
import base64
import io
import time

from PIL import Image

from ..gemini import Gemini, GeminiError
from .base import ProgressCallback, ProviderError, ResultImage, TryOnOutput, TryOnProvider, TryOnRequest

RATIOS = {"1:1": 1, "2:3": 2 / 3, "3:2": 3 / 2, "3:4": 3 / 4, "4:3": 4 / 3, "4:5": 4 / 5, "5:4": 5 / 4,
          "9:16": 9 / 16, "16:9": 16 / 9}
WHAT = {"tops": "Replace only what they wear on the upper body. Keep their trousers, skirt or other lower clothes.",
        "bottoms": "Replace only what they wear on the lower body. Keep their top.",
        "one-pieces": "Replace their whole outfit with this one."}
CHECK_SECONDS = 300
_checked: dict[tuple[str, str], tuple[float, str | None]] = {}     # so the studio doesn't ask Google every 20 seconds


def prompt(category: str, photo_type: str, garment_name: str = "") -> str:
    name = " ".join(garment_name.replace('"', "").split())[:100]
    source = ("The second photo shows the garment worn by someone else or by a mannequin. Take only the garment from it, "
              "never that person's face, body, hands or background." if photo_type == "model"
              else "The second photo shows the garment laid flat or on a hanger.")
    return (
        "Edit the first photo so the person in it is wearing the garment from the second photo.\n"
        + (f'The shop calls the garment "{name}".\n' if name else "")
        + f"{source}\n{WHAT[category]}\n"
        "Keep the person exactly as they are: the same face, hair, glasses, skin tone, body shape, hands and pose. "
        "Keep the same background, camera angle and framing.\n"
        "Copy the garment exactly: its colour, pattern, embroidery, buttons, collar, sleeve length and overall length. "
        "If part of the garment is cut off in its photo, continue it in the same style.\n"
        "Drape a sharee the traditional way, over a matching blouse. "
        "Make the fit, folds, shadows and lighting natural for this photo. The result must look like a real photograph, "
        "with no added text, logo or border.")


def nearest_ratio(width: int, height: int) -> str:
    return min(RATIOS, key=lambda r: abs(RATIOS[r] / (width / height) - 1))


def _photo_part(path) -> dict:
    return {"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(path.read_bytes()).decode("ascii")}}


def _as_jpeg(data: bytes) -> bytes:
    img = Image.open(io.BytesIO(data)).convert("RGB")
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=95, subsampling=0)
    return out.getvalue()


class GeminiImageProvider(TryOnProvider):
    name = "gemini"
    can_resume = False          # a restart must never pay for the same picture twice

    def __init__(self, gemini: Gemini):
        self.gemini = gemini

    async def health(self) -> dict:
        """Checks the key and the model's name. Whether billing is on only shows when a picture is made."""
        base = {"model": self.gemini.model, "paid": True}
        if not self.gemini.key:
            return {**base, "reachable": False, "error": "no Gemini key yet"}
        slot = (self.gemini.key, self.gemini.model)
        at, error = _checked.get(slot, (0.0, None))
        if not at or time.monotonic() - at > (CHECK_SECONDS if error is None else 15):
            try:
                await self.gemini.check()
                error = None
            except GeminiError as e:
                error = str(e)
            _checked.clear()
            _checked[slot] = (time.monotonic(), error)
        return {**base, "reachable": error is None, **({"error": error} if error else {})}

    async def run(self, request: TryOnRequest, progress: ProgressCallback, remote_job_id: str | None = None) -> TryOnOutput:
        if not self.gemini.key:
            raise ProviderError("There's no Gemini key yet. Add one in Settings.")
        await progress("uploading", "Sending the photos to Gemini", None)
        with Image.open(request.person_path) as img:
            ratio = nearest_ratio(*img.size)
        parts = [{"text": prompt(request.category, request.photo_type, request.garment_name)},
                 _photo_part(request.person_path), _photo_part(request.garment_path)]
        await progress("generating", "Generating", None)
        started = time.monotonic()
        done = await asyncio.gather(*(self._one(parts, ratio) for _ in range(request.versions)), return_exceptions=True)
        images, problems = [], []
        for d in done:
            if isinstance(d, bytes):
                images.append(ResultImage(final=d))
            elif isinstance(d, (GeminiError, ProviderError)):
                problems.append(str(d))
            else:
                raise d
        if not images:
            raise ProviderError(problems[0])
        notes = [f"{len(problems)} of {len(done)} versions didn't work: {problems[0]}"] if problems else []
        await progress("downloading", "Finishing", None)
        return TryOnOutput(images=images, model=self.gemini.model, notes=notes,
                           gen_seconds=round(time.monotonic() - started, 1))

    async def _one(self, parts: list[dict], ratio: str) -> bytes:
        for p in await self.gemini.picture(parts, ratio):
            data = (p.get("inlineData") or p.get("inline_data") or {}).get("data")
            if data and not p.get("thought"):
                try:
                    return await asyncio.to_thread(_as_jpeg, base64.b64decode(data))
                except Exception:
                    raise ProviderError("Gemini sent a picture that couldn't be opened. Please try again.")
        raise ProviderError("Gemini answered without a picture. Try again, or use a clearer photo.")
