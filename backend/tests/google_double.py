"""Stands in for Google in tests. The credential is plain JSON, so no Google account is needed. Never part of the app.

Test runs through a real server start it with: uvicorn tests.google_double:app
"""
from __future__ import annotations

import json
from dataclasses import replace

from app.data.google import GoogleUser, NotGoogle


def verify(credential: str, client_id: str) -> GoogleUser:
    try:
        given = json.loads(credential)
        return GoogleUser(given["id"], given["email"], given["name"], given["nonce"])
    except (ValueError, KeyError):
        raise NotGoogle("This Google sign-in isn't valid or is too old") from None


def sign_in(client, name: str):
    """Signs in through the real requests, like the web app does."""
    nonce = client.get("/api/auth/google").json()["nonce"]
    return client.post("/api/auth/google", json={"credential": json.dumps({"id": f"google-{name}", "email": f"{name}@example.com", "name": name.capitalize(), "nonce": nonce})})


def __getattr__(attribute: str):
    if attribute == "app":
        from app.main import create_app
        from app.settings import secrets
        keys = secrets()
        return create_app(replace(keys, google_client_id=keys.google_client_id or "test-client"), verify=verify)
    raise AttributeError(attribute)
