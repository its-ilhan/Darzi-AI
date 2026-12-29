from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from ..schemas import Person
from ..services import Services
from .common import check_id, read_upload, services

router = APIRouter(prefix="/api/people", tags=["people"])


@router.get("", response_model=list[Person], summary="Saved photos of people")
def list_people(s: Services = Depends(services)):
    return s.list_people()


@router.post("", response_model=Person, status_code=201, summary="Save a photo of a person")
async def add_person(image: UploadFile = File(..., description="Photo of the person"),
                     name: str = Form(""), s: Services = Depends(services)):
    data = await read_upload(image, "photo of the person", s.settings.current().max_upload_mb)
    return s.add_person(data, name=name)


@router.get("/{person_id}", response_model=Person, summary="One saved person")
def get_person(person_id: str, s: Services = Depends(services)):
    return s.get_person(check_id(person_id, "person"))


@router.delete("/{person_id}", summary="Delete a saved person (and optionally their try-ons)")
def delete_person(person_id: str,
                  delete_history: bool = Query(False, description="Also delete this person's finished try-ons"),
                  s: Services = Depends(services)):
    removed = s.delete_person(check_id(person_id, "person"), delete_history=delete_history)
    return {"deleted": True, "tryons_deleted": removed}
