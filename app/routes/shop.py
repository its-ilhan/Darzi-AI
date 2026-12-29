"""Everything a shopper's browser may use. All other /api/ addresses need the studio login (see main.py).

A shopper has no account. The long random id of their photo or try-on is their key to it, and nothing here
ever lists other people's ids.
"""
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from .. import garments
from ..providers import PAID
from ..schemas import CatalogueItem, ChatReply, GarmentType, SizeAdvice
from ..services import Services
from . import chat, size
from .common import check_id, read_upload, services

router = APIRouter(prefix="/api/shop", tags=["shop"])
MAX_WAITING = 30
FAILED = "That didn't work this time. Try again, or use a photo where you stand straight and face the camera in good light."


class ShopInfo(BaseModel):
    test_mode: bool
    seconds: float = Field(description="About how long one try-on takes")
    keep_days: int = Field(description="Photos are deleted after this many days (0: never)")


class Photo(BaseModel):
    id: str
    image_url: str
    thumb_url: str


class StartTryOn(BaseModel):
    photo_id: str = Field(max_length=40)
    item_id: str = Field(max_length=40)


class ShopTryOn(BaseModel):
    id: str
    status: str = Field(description="queued | running | done | error")
    ahead: int = 0
    pictures: list[str] = []
    error: str | None = None
    created_at: str
    started_at: str | None


@router.get("/info", response_model=ShopInfo, summary="What the try-on window needs to know")
def info(s: Services = Depends(services)):
    settings = s.settings.current()
    usual = {"mock": settings.mock_delay_seconds + 1, "gemini": 25}.get(settings.provider, 95)
    return {"test_mode": settings.provider == "mock", "keep_days": settings.keep_photos_days,
            "seconds": s.avg_seconds_per_version(settings.provider) or usual}


@router.get("/items", response_model=list[CatalogueItem], summary="The shop's clothes")
def items(s: Services = Depends(services)):
    return s.list_items()


@router.get("/items/{item_id}", response_model=CatalogueItem, summary="One piece of clothing")
def item(item_id: str, s: Services = Depends(services)):
    return s.get_item(check_id(item_id, "item"))


@router.get("/garments", response_model=list[GarmentType], summary="Fabric facts")
def garment_types():
    return garments.all_garments()


router.add_api_route("/size", size.recommend, methods=["POST"], response_model=SizeAdvice, summary="Which size to get")
router.add_api_route("/chat", chat.chat, methods=["POST"], response_model=ChatReply, summary="Ask the tailor")


@router.post("/photos", response_model=Photo, status_code=201, summary="Add a photo of yourself")
async def add_photo(request: Request, image: UploadFile = File(...), s: Services = Depends(services)):
    request.app.state.photo_limit.use(request)
    data = await read_upload(image, "photo", s.settings.current().max_upload_mb)
    return s.add_person(data, source="shopper")


@router.get("/photos/{photo_id}", response_model=Photo, summary="Is my photo still there?")
def get_photo(photo_id: str, s: Services = Depends(services)):
    return s.get_person(check_id(photo_id, "photo"), source="shopper")


@router.delete("/photos/{photo_id}", status_code=204, summary="Delete my photo and my try-on pictures")
def delete_photo(photo_id: str, s: Services = Depends(services)):
    s.get_person(check_id(photo_id, "photo"), source="shopper")
    s.delete_person(photo_id, delete_history=True)


def _for_shopper(job: dict) -> dict:
    """No settings, no model names, and no error details meant for the shop's staff."""
    return {"id": job["id"], "status": job["status"], "ahead": job["queue_position"] or 0,
            "pictures": [r["image_url"] for r in job["results"]], "error": FAILED if job["status"] == "error" else None,
            "created_at": job["created_at"], "started_at": job["started_at"]}


@router.post("/tryons", response_model=ShopTryOn, status_code=202, summary="Try something on")
def start(body: StartTryOn, request: Request, s: Services = Depends(services)):
    s.get_person(check_id(body.photo_id, "photo"), source="shopper")
    check_id(body.item_id, "item")
    request.app.state.tryon_limit.check(request)
    if s.waiting() >= MAX_WAITING:
        raise HTTPException(503, "Lots of people are trying clothes on right now. Please try again in a few minutes.")
    settings = s.settings.current()
    if settings.provider in PAID and s.paid_left() < 1:
        raise HTTPException(503, "Try-ons are finished for today. Please come back tomorrow.")
    job = s.create_job(person_id=body.photo_id, person_bytes=None, item_id=body.item_id, garment_bytes=None,
                       category=None, photo_type=None, source="shopper",
                       options={"versions": 1, "steps": 30, "guidance": 1.5, "seed": None, "masked_mode": False,
                                "color_fix": True, "face_restore": True, "upscale": True})
    request.app.state.tryon_limit.add(request)
    s.count_tryon(job["garment"]["item_id"], job["garment"]["item_name"])
    s.jobs.submit(job["id"])
    return _for_shopper(s.get_job(job["id"]))


@router.get("/tryons/{job_id}", response_model=ShopTryOn, summary="Is it ready?")
def get(job_id: str, s: Services = Depends(services)):
    return _for_shopper(s.get_job(check_id(job_id, "try-on"), source="shopper"))
