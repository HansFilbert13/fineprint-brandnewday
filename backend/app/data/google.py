"""Checks a Google sign-in. Google's signed token says who the person is, so the app never asks for or stores a password."""
from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

import httpx

from .net import ServiceError, tls

ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


class NotGoogle(Exception):
    """The token wasn't signed by Google for this app, or it is too old. The message never repeats the token."""


@dataclass(frozen=True)
class GoogleUser:
    google_id: str  # Google's own number for the account. An email address can change, this can't
    email: str
    name: str
    nonce: str


@dataclass
class _Reply:
    status: int
    headers: Any
    data: bytes


class _Keys:
    """Fetches Google's public keys, and keeps them for an hour."""

    def __init__(self) -> None:
        self._kept: tuple[float, _Reply] | None = None

    def __call__(self, url: str, method: str = "GET", body: Any = None, headers: Any = None, timeout: Any = None, **_: Any) -> _Reply:
        if self._kept and self._kept[0] > time.monotonic():
            return self._kept[1]
        try:
            reply = httpx.get(url, verify=tls(), timeout=15)
        except httpx.HTTPError:
            raise ServiceError("Google's sign-in keys couldn't be fetched") from None
        found = _Reply(reply.status_code, reply.headers, reply.content)
        if found.status == 200:
            self._kept = (time.monotonic() + 3600, found)
        return found


_keys = _Keys()


def verify_google(credential: str, client_id: str, keys: Callable[..., Any] = _keys) -> GoogleUser:
    """The signature, the app it was made for, its issuer and its age. Then the person."""
    from google.auth.exceptions import GoogleAuthError
    from google.oauth2 import id_token

    try:
        claims = id_token.verify_oauth2_token(credential, keys, client_id, clock_skew_in_seconds=10)
    except (ValueError, GoogleAuthError):
        raise NotGoogle("This Google sign-in isn't valid or is too old") from None
    if claims.get("iss") not in ISSUERS or not claims.get("sub") or not claims.get("email") or claims.get("email_verified") is not True:
        raise NotGoogle("This Google account has no confirmed email address")
    return GoogleUser(str(claims["sub"]), str(claims["email"]), str(claims.get("name") or claims["email"]), str(claims.get("nonce") or ""))


class Nonces:
    """One-time codes. Each sign-in carries one, so a copied token can't be used again."""

    def __init__(self, seconds: int = 600, most: int = 10_000, clock: Callable[[], float] = time.monotonic):
        self._seconds, self._most, self._clock = seconds, most, clock
        self._open: dict[str, float] = {}
        self._lock = threading.Lock()

    def new(self) -> str:
        code = secrets.token_urlsafe(24)
        with self._lock:
            self._open = {name: end for name, end in self._open.items() if end > self._clock()}
            while len(self._open) >= self._most:
                self._open.pop(next(iter(self._open)))
            self._open[code] = self._clock() + self._seconds
        return code

    def use(self, code: str) -> bool:
        with self._lock:
            return self._open.pop(code, 0) > self._clock()
