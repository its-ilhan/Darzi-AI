from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..limits import Limiter
from ..login import COOKIE, SESSION_DAYS, LoginError, StudioLogin

router = APIRouter(prefix="/api/login", tags=["studio login"])
LOCAL = ("127.0.0.1", "::1", "localhost")


class Password(BaseModel):
    password: str = Field(max_length=500)


class NewPassword(BaseModel):
    current: str = Field(max_length=500)
    new: str = Field(max_length=500)


def _login(request: Request) -> StudioLogin:
    return request.app.state.login


def _limit(request: Request) -> Limiter:
    return request.app.state.login_limit


def is_this_computer(request: Request) -> bool:
    """Only someone sitting at the computer that runs the app may choose the first password.
    A proxy also connects from this computer, so any sign of one counts as a stranger."""
    host = (request.headers.get("host") or "").lower()
    name = host.split("]")[0].strip("[") if host.startswith("[") else host.split(":")[0]
    forwarded = any(h in request.headers for h in ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip", "cf-ray"))
    return bool(request.client) and request.client.host in LOCAL and name in LOCAL and not forwarded


def logged_in(request: Request) -> bool:
    return _login(request).valid(request.cookies.get(COOKIE))


def _start(request: Request, response: Response) -> dict:
    response.set_cookie(COOKIE, _login(request).new_session(), max_age=SESSION_DAYS * 86400, httponly=True,
                        samesite="lax", secure=request.url.scheme == "https", path="/")
    return {"logged_in": True}


@router.get("", summary="Is there a password, and am I logged in?")
def status(request: Request):
    login = _login(request)
    return {"logged_in": logged_in(request), "password_set": login.is_set, "fixed": login.fixed,
            "can_create": not login.is_set and is_this_computer(request)}


@router.post("", summary="Log in to the studio")
def log_in(body: Password, request: Request, response: Response):
    _limit(request).check(request)
    if not _login(request).check(body.password):
        _limit(request).add(request)
        raise HTTPException(401, "That password isn't right.")
    _limit(request).forget(request)
    return _start(request, response)


@router.post("/create", summary="Choose the first password (only on the computer that runs the app)")
def create(body: Password, request: Request, response: Response):
    if not is_this_computer(request):
        raise HTTPException(403, "The first password can only be chosen on the computer that runs Darzi-AI, "
                                 "or with STUDIO_PASSWORD in .env.")
    _set(request, body.password, first_time=True)
    return _start(request, response)


@router.put("", summary="Change the password")
def change(body: NewPassword, request: Request, response: Response):
    if not logged_in(request):
        raise HTTPException(401, "Please log in.")
    _limit(request).check(request)
    if not _login(request).check(body.current):
        _limit(request).add(request)
        raise HTTPException(400, "The current password isn't right.")
    _set(request, body.new)
    return _start(request, response)


@router.delete("", summary="Log out")
def log_out(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"logged_in": False}


def _set(request: Request, password: str, first_time: bool = False) -> None:
    try:
        _login(request).set_password(password, first_time=first_time)
    except LoginError as e:
        raise HTTPException(400, str(e))
