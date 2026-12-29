from fastapi import APIRouter, Depends, HTTPException, Request

from ..gemini import Gemini, GeminiError
from ..schemas import ChatReply, ChatRequest, ChatStatus
from ..services import Services
from ..sizing import CHEST_RANGE, WAIST_RANGE
from ..tailor import answer
from .common import services

router = APIRouter(prefix="/api/chat", tags=["tailor chat"])
PER_MINUTE = 20


def make_gemini(request: Request, s: Services, backup: bool = False) -> Gemini | None:
    settings = s.settings.current()
    model = settings.gemini_chat_backup if backup else settings.gemini_chat_model
    if not settings.gemini_api_key or not model or (backup and model == settings.gemini_chat_model):
        return None
    return Gemini(settings.gemini_api_key, model, settings.gemini_base_url,
                  transport=getattr(request.app.state, "gemini_transport", None))     # tests use a pretend Google


def _sane(value: float | None, limits: tuple[int, int]) -> float | None:
    return value if value is not None and limits[0] <= value <= limits[1] else None


@router.post("", response_model=ChatReply, summary="Ask the tailor")
async def chat(body: ChatRequest, request: Request, s: Services = Depends(services)):
    request.app.state.chat_limit.use(request)
    if body.messages[-1].role != "user" or not body.messages[-1].text.strip():
        raise HTTPException(400, "Write a message first.")
    models = [g for g in (make_gemini(request, s), make_gemini(request, s, backup=True)) if g]
    if models and not s.use_chat_ai():
        models = []
    if not hasattr(request.app.state, "resting_models"):
        request.app.state.resting_models = {}
    return await answer(s, [m.model_dump() for m in body.messages], item_id=body.item_id,
                        chest=_sane(body.chest, CHEST_RANGE), waist=_sane(body.waist, WAIST_RANGE),
                        models=models, resting=request.app.state.resting_models)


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
