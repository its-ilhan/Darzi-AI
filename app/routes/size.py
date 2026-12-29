from fastapi import APIRouter, Depends, HTTPException

from .. import garments
from ..schemas import GarmentType, SizeAdvice, SizeRequest
from ..services import Services
from .common import check_id, services

router = APIRouter(prefix="/api", tags=["size advice"])


@router.get("/garments", response_model=list[GarmentType], summary="Garment types Darzi can size")
def list_garments():
    return garments.all_garments()


@router.post("/size", response_model=SizeAdvice, summary="Which size to get, and why")
def recommend(body: SizeRequest, s: Services = Depends(services)):
    if not body.item_id and not body.garment_type:
        raise HTTPException(400, "Give an item_id or a garment_type.")
    return s.recommend_size(body.chest, body.waist, body.preference,
                            item_id=check_id(body.item_id or None, "catalogue item"),
                            garment_type=body.garment_type)
