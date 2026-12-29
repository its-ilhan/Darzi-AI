import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from ..schemas import CatalogueItem, CatalogueItemUpdate
from ..services import Services
from .common import check_id, read_upload, services

router = APIRouter(prefix="/api/catalogue", tags=["catalogue"])


@router.get("", response_model=list[CatalogueItem], summary="List the shop's clothes")
def list_items(category: str | None = Query(None, description="tops | bottoms | one-pieces"),
               q: str | None = Query(None, description="search in name and description"),
               s: Services = Depends(services)):
    return s.list_items(category=category, q=q)


@router.post("", response_model=CatalogueItem, status_code=201, summary="Add a clothing item")
async def add_item(image: UploadFile = File(..., description="Clothing photo"),
                   name: str = Form(...),
                   category: str = Form(..., description="tops | bottoms | one-pieces"),
                   photo_type: str = Form("model", description="model (someone wearing it) | flat-lay"),
                   price: float | None = Form(None),
                   description: str = Form(""),
                   garment_type: str = Form("", description="For size advice, see /api/garments"),
                   size_chart: str = Form("", description='JSON: {"M": {"chest": 38, "waist": 32}} in inches'),
                   collection: str = Form("", description="Shop section, e.g. Panjabi"),
                   s: Services = Depends(services)):
    data = await read_upload(image, "clothing photo", s.settings.current().max_upload_mb)
    try:
        chart = json.loads(size_chart) if size_chart.strip() else None
        if chart is not None and not isinstance(chart, dict):
            raise ValueError
    except ValueError:
        raise HTTPException(400, "size_chart must be a JSON object of sizes")
    return s.add_item(data, name=name, category=category, photo_type=photo_type, price=price,
                      description=description, garment_type=garment_type, size_chart=chart, collection=collection)


@router.get("/{item_id}", response_model=CatalogueItem, summary="One clothing item")
def get_item(item_id: str, s: Services = Depends(services)):
    return s.get_item(check_id(item_id, "catalogue item"))


@router.patch("/{item_id}", response_model=CatalogueItem, summary="Change an item's details")
def update_item(item_id: str, body: CatalogueItemUpdate, s: Services = Depends(services)):
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "Nothing to change.")
    return s.update_item(check_id(item_id, "catalogue item"), changes)


@router.delete("/{item_id}", status_code=204, summary="Remove a clothing item")
def delete_item(item_id: str, s: Services = Depends(services)):
    s.delete_item(check_id(item_id, "catalogue item"))
