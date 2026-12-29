"""Shapes of the API's requests and answers (they also drive the /docs page)."""
from typing import Literal

from pydantic import BaseModel, Field


class CatalogueItem(BaseModel):
    id: str
    name: str
    category: str
    photo_type: str
    price: float | None
    description: str
    image_url: str
    thumb_url: str
    created_at: str
    garment_type: str | None = Field(None, description="Fabric and cut, for size advice (see /api/garments)")
    size_chart: dict | None = Field(None, description="The shop's own sizes, in inches")
    collection: str = ""
    credit: dict | None = None
    sizes: list[str] = Field([], description="Sizes it comes in")


class CatalogueItemUpdate(BaseModel):
    name: str | None = None
    category: str | None = Field(None, description="tops | bottoms | one-pieces")
    photo_type: str | None = Field(None, description="model | flat-lay")
    price: float | None = None
    description: str | None = None
    garment_type: str | None = None
    size_chart: dict | None = Field(None, description='{"M": {"chest": 38, "waist": 32}} in inches')
    collection: str | None = None


class Person(BaseModel):
    id: str
    name: str
    image_url: str
    thumb_url: str
    created_at: str


class JobPerson(BaseModel):
    id: str | None
    image_url: str
    thumb_url: str


class JobGarment(BaseModel):
    item_id: str | None
    item_name: str | None
    image_url: str
    thumb_url: str


class ResultVersion(BaseModel):
    version: int
    image_url: str
    plain_url: str | None = Field(None, description="Same result without colour fix (if colour fix was on)")


class TryOnJob(BaseModel):
    id: str
    status: str = Field(description="queued | running | done | error")
    stage: str = Field(description="queued | uploading | waiting | generating | downloading | done | error")
    message: str
    error: str | None
    queue_position: int | None = Field(description="Try-ons ahead of this one (only while queued)")
    person: JobPerson
    garment: JobGarment
    category: str
    photo_type: str
    options: dict
    results: list[ResultVersion]
    thumb_url: str | None
    notes: list[str]
    seed: int | None
    gen_seconds: float | None
    total_seconds: float | None
    precision: str | None
    model: str | None
    provider: str
    favorite: bool
    created_at: str
    started_at: str | None
    finished_at: str | None


class JobList(BaseModel):
    total: int
    items: list[TryOnJob]


class FavoriteUpdate(BaseModel):
    favorite: bool


class TryAgain(BaseModel):
    versions: int | None = Field(None, ge=1, le=4, description="Defaults to the same number as before")
    seed: int | None = Field(None, description="Leave empty for a new random seed")
    new_seed: bool = Field(True, description="False repeats the exact same seed (same result)")


class SettingsOut(BaseModel):
    provider: str = Field(description="kaggle | gemini (paid) | mock")
    model_server_url: str
    model_server_key_set: bool
    gemini_key_set: bool = Field(description="Is there a Gemini key for the tailor chat and paid try-ons?")
    gemini_image_model: str
    paid_today: int = Field(description="Paid pictures made today")
    paid_limit: int = Field(description="The most paid pictures per day")
    model_server: dict = Field(description="Result of contacting the model server now")


class SettingsUpdate(BaseModel):
    provider: str | None = Field(None, description="kaggle | gemini (paid) | mock")
    model_server_url: str | None = Field(None, description="PUBLIC URL from Kaggle cell 7")
    model_server_key: str | None = Field(None, description="API KEY from Kaggle cell 7")
    gemini_api_key: str | None = Field(None, max_length=400, description="From Google AI Studio. Empty removes it")


class Health(BaseModel):
    backend: str
    version: str
    provider: str
    model_server: dict
    jobs_waiting: int
    avg_seconds_per_version: float | None = Field(None, description="From recent try-ons; for time estimates")


class GarmentType(BaseModel):
    id: str
    name: str
    category: str
    fabric: str
    stretch_percent: int


class SizeRequest(BaseModel):
    chest: float = Field(description="Around the fullest part of the chest, in inches")
    waist: float | None = Field(None, description="Around the natural waist, in inches")
    preference: str = Field("regular", description="regular | loose")
    item_id: str | None = Field(None, description="A catalogue item")
    garment_type: str | None = Field(None, description="Or a garment type from /api/garments")


class SizeRow(BaseModel):
    size: str
    chest: float
    waist: float | None
    length: float | None
    room_chest: float
    room_waist: float | None
    verdict: str = Field(description="tight | good | loose")


class SizeAdvice(BaseModel):
    size: str | None = Field(description="Empty when even the largest size is too small")
    status: str = Field(description="good | loose | too_small")
    what: str
    garment_id: str | None
    garment_name: str | None
    chart_source: str = Field(description="shop (the item's own chart) | standard (the garment type's)")
    chest: float
    waist: float | None
    preference: str
    room_needed_chest: float
    room_needed_waist: float | None
    sizes: list[SizeRow]
    reasons: list[str]
    tips: list[str]
    made_to_measure: bool
    care: str | None


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=2000)
    products: list[str] = Field([], max_length=12, description="Ids of the products shown with this message")


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=60, description="The chat so far, oldest first")
    item_id: str | None = Field(None, max_length=40, description="The product on the page, if there is one")
    chest: float | None = Field(None, description="Saved measurement, in inches")
    waist: float | None = None


class ChatSize(BaseModel):
    size: str | None
    what: str
    reasons: list[str]
    item_id: str | None
    for_name: str | None


class ChatReply(BaseModel):
    reply: str
    mode: str = Field(description="ai | basic")
    notice: str | None
    size: ChatSize | None
    products: list[CatalogueItem]


class ChatStatus(BaseModel):
    mode: str
    ok: bool
    model: str | None
    error: str | None


class TopItem(BaseModel):
    item_id: str
    name: str
    tryons: int


class Insights(BaseModel):
    days: int
    tryons: int
    top: list[TopItem]
    paid_today: int
    paid_limit: int
