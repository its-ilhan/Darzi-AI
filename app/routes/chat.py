from fastapi import APIRouter, Depends, HTTPException, Request

from ..gemini import Gemini, GeminiError
from ..schemas import ChatReply, ChatRequest, ChatStatus
from ..services import Services
from ..sizing import CHEST_RANGE, WAIST_RANGE
from ..tailor import answer
from .common import services

router = APIRouter(prefix="/api/chat", tags=["tailor chat"])
PER_MINUTE = 20


def make_gemini(request: Request, s: Services) -> Gemini | None:
    settings = s.settings.current()
    if not settings.gemini_api_key:
        return None
    return Gemini(settings.gemini_api_key, settings.gemini_chat_model, settings.gemini_base_url,
                  transport=getattr(request.app.state, "gemini_transport", None))     # tests use a pretend Google


def _sane(value: float | None, limits: tuple[int, int]) -> float | None:
    return value if value is not None and limits[0] <= value <= limits[1] else None


@router.post("", response_model=ChatReply, summary="Ask the tailor")
async def chat(body: ChatRequest, request: Request, s: Services = Depends(services)):
    request.app.state.chat_limit.use(request)
    if body.messages[-1].role != "user" or not body.messages[-1].text.strip():
        raise HTTPException(400, "Write a message first.")
    gemini = make_gemini(request, s)
    if gemini and not s.use_chat_ai():
        gemini = None
    return await answer(s, [m.model_dump() for m in body.messages], item_id=body.item_id,
                        chest=_sane(body.chest, CHEST_RANGE), waist=_sane(body.waist, WAIST_RANGE),
                        gemini=gemini)


@router.get("/status", response_model=ChatStatus, summary="Is the AI behind the chat working?")
async def status(request: Request, s: Services = Depends(services)):
    gemini = make_gemini(request, s)
    if not gemini:
        return {"mode": "basic", "ok": True, "model": None, "error": None}
    try:
        await gemini.check()
    except GeminiError as e:
        return {"mode": "ai", "ok": False, "model": gemini.model, "error": str(e)}
    return {"mode": "ai", "ok": True, "model": gemini.model, "error": None}
