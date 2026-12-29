from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from ..schemas import FavoriteUpdate, JobList, TryAgain, TryOnJob
from ..services import Services
from .common import check_id, read_upload, services

router = APIRouter(prefix="/api/tryon", tags=["try-on"])

TRUE = ("1", "true", "yes", "on")
FALSE = ("0", "false", "no", "off", "")


def _flag(name: str, value: str) -> bool:
    v = (value or "").strip().lower()
    if v in TRUE:
        return True
    if v in FALSE:
        return False
    raise HTTPException(400, f"{name} must be true or false")


@router.post("", response_model=TryOnJob, status_code=202, summary="Start a try-on")
async def start_tryon(
    person_id: str | None = Form(None, description="A saved person's id (or upload `person` instead)"),
    person: UploadFile | None = File(None, description="Photo of the person (saved for reuse)"),
    item_id: str | None = Form(None, description="A catalogue item's id (or upload `garment` instead)"),
    garment: UploadFile | None = File(None, description="Clothing photo, if it's not in the catalogue"),
    category: str | None = Form(None, description="tops | bottoms | one-pieces. Required with `garment`; "
                                                  "optional with item_id (overrides the item's)"),
    photo_type: str | None = Form(None, description="model | flat-lay"),
    versions: int = Form(1, ge=1, le=4, description="How many versions to make (1-4)"),
    steps: int = Form(30, ge=10, le=50),
    guidance: float = Form(1.5, ge=1.0, le=3.0, description="Higher follows the garment more strictly"),
    seed: str = Form("", description="Whole number, or empty for random"),
    masked_mode: str = Form("false"),
    color_fix: str = Form("true"),
    face_restore: str = Form("true"),
    upscale: str = Form("true"),
    s: Services = Depends(services),
):
    person_id = check_id(person_id or None, "person")
    item_id = check_id(item_id or None, "catalogue item")
    seed_val = None
    if seed.strip():
        try:
            seed_val = int(seed)
        except ValueError:
            raise HTTPException(400, "seed must be a whole number, or empty for random")
        if not 0 <= seed_val < 2**31:
            raise HTTPException(400, "seed must be between 0 and 2147483647")
    options = {"versions": versions, "steps": steps, "guidance": guidance, "seed": seed_val,
               "masked_mode": _flag("masked_mode", masked_mode), "color_fix": _flag("color_fix", color_fix),
               "face_restore": _flag("face_restore", face_restore), "upscale": _flag("upscale", upscale)}
    max_mb = s.settings.current().max_upload_mb
    person_bytes = await read_upload(person, "photo of the person", max_mb)
    garment_bytes = await read_upload(garment, "clothing photo", max_mb)
    job = s.create_job(person_id=person_id, person_bytes=person_bytes, item_id=item_id,
                       garment_bytes=garment_bytes, category=category or None, photo_type=photo_type or None,
                       options=options)
    s.jobs.submit(job["id"])
    return s.get_job(job["id"])


@router.get("", response_model=JobList, summary="History of try-ons (newest first)")
def history(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
            person_id: str | None = None, item_id: str | None = None,
            favorite: bool | None = None, status: str | None = Query(None, description="queued | running | done | error"),
            s: Services = Depends(services)):
    if status and status not in ("queued", "running", "done", "error"):
        raise HTTPException(400, "status must be queued, running, done or error")
    return s.list_jobs(limit=limit, offset=offset, person_id=check_id(person_id, "person"),
                       item_id=check_id(item_id, "catalogue item"), favorite=favorite, status=status)


@router.get("/{job_id}", response_model=TryOnJob, summary="Status and results of one try-on")
def get_job(job_id: str, s: Services = Depends(services)):
    return s.get_job(check_id(job_id, "try-on"))


@router.post("/{job_id}/again", response_model=TryOnJob, status_code=202,
             summary="Run the same try-on again (more versions, new seed)")
def try_again(job_id: str, body: TryAgain | None = None, s: Services = Depends(services)):
    body = body or TryAgain()
    job = s.create_job_again(check_id(job_id, "try-on"), versions=body.versions, seed=body.seed,
                             new_seed=body.new_seed)
    s.jobs.submit(job["id"])
    return s.get_job(job["id"])


@router.patch("/{job_id}", response_model=TryOnJob, summary="Mark or unmark as favourite")
def update_job(job_id: str, body: FavoriteUpdate, s: Services = Depends(services)):
    return s.set_favorite(check_id(job_id, "try-on"), body.favorite)


@router.delete("/{job_id}", status_code=204, summary="Delete a try-on and its photos (or cancel a queued one)")
def delete_job(job_id: str, s: Services = Depends(services)):
    s.delete_job(check_id(job_id, "try-on"))
