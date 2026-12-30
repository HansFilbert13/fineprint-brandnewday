"""Sign in with Google. There are no passwords, and no separate registration: the first sign-in makes the account."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from ..data.google import NotGoogle
from ..data.net import ServiceError
from ..settings import config
from .deps import COOKIE, CurrentOwner, session_token
from .errors import ApiError

router = APIRouter(prefix="/api/auth", tags=["auth"])
page = APIRouter(include_in_schema=False)


class GoogleSetup(BaseModel):
    client_id: str
    nonce: str = Field(description="Use it once, within 10 minutes. Give it to Google's button")


class GoogleCredential(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credential: SecretStr = Field(min_length=1, max_length=8000, description="What Google's button gives back")


class User(BaseModel):
    name: str
    email: str


class LoggedIn(User):
    token: str
    token_type: str = "bearer"


def _client_id(request: Request) -> str:
    if not (client_id := request.app.state.keys.google_client_id):
        raise ApiError(503, "Google sign-in isn't set up. Add GOOGLE_CLIENT_ID to backend/.env", "google_not_set_up")
    return client_id


@router.get("/google")
def google_setup(request: Request) -> GoogleSetup:
    """What the Google button needs: the app's client ID and a one-time code."""
    return GoogleSetup(client_id=_client_id(request), nonce=request.app.state.nonces.new())


@router.post("/google")
def google_sign_in(body: GoogleCredential, request: Request, response: Response) -> LoggedIn:
    """Signs in with what Google's button gave back. The first time, this also makes the account."""
    state = request.app.state
    try:
        person = state.verify_google(body.credential.get_secret_value(), _client_id(request))
    except NotGoogle as error:
        raise ApiError(401, str(error), "google_refused") from None
    except ServiceError as error:
        raise ApiError(503, str(error), "google_unavailable") from None
    if not state.nonces.use(person.nonce):
        raise ApiError(401, "This Google sign-in was already used or is too old. Try again", "google_refused")
    if state.keys.allowed_emails and person.email.casefold() not in state.keys.allowed_emails:
        raise ApiError(403, "This Google account isn't on the list of people who may use this app", "not_allowed")
    unlocked = state.accounts.sign_in(person)
    token = state.sessions.open(unlocked)
    state.jobs.resume_all(state.sessions.owner(token))  # Runs that a server restart interrupted
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=state.keys.cookie_secure, max_age=config()["limits"]["session_hours"] * 3600, path="/")
    return LoggedIn(name=unlocked.name, email=unlocked.email, token=token)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response) -> None:
    if token := session_token(request):
        request.app.state.sessions.close(token)
    response.delete_cookie(COOKIE, path="/")


@router.get("/me")
def me(owner: CurrentOwner) -> User:
    return User(name=owner.name, email=owner.email)


@page.get("/login", response_class=HTMLResponse)
def login_page() -> HTMLResponse:
    """A plain sign-in page, to try the server before the web app has one."""
    return HTMLResponse((Path(__file__).parent / "login.html").read_text(encoding="utf-8"), headers={"Referrer-Policy": "no-referrer-when-downgrade", "Cache-Control": "no-store"})
