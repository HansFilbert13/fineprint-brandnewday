"""Accounts, and each owner's data key locked with the master key. Holds no case data and no passwords (PRD 7.7)."""
from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import threading
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .encryption import Cipher, new_key
from .google import GoogleUser
from .store import new_id, now


@dataclass(frozen=True)
class UnlockedOwner:
    user_id: str
    name: str
    email: str
    database: Path
    key: bytes = field(repr=False)


class AccountStore:
    """Google's account number is stored only as a keyed fingerprint, and the name and email address are encrypted."""

    def __init__(self, folder: Path, master_key: bytes):
        self._folder = Path(folder)
        (self._folder / "owners").mkdir(parents=True, exist_ok=True)
        # A new file. An accounts.db from a build with passwords is left alone.
        self._path = self._folder / "google_accounts.db"
        self._lock = Cipher(master_key)
        self._fingerprint_key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"finerint/google-account/v1").derive(master_key)
        self._writing = threading.Lock()
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, google_fingerprint TEXT NOT NULL UNIQUE, profile BLOB NOT NULL, database_file TEXT NOT NULL UNIQUE, locked_key BLOB NOT NULL, created_at TEXT NOT NULL)")

    def _connect(self) -> "_Closing":
        return _Closing(self._path)

    def sign_in(self, person: GoogleUser) -> UnlockedOwner:
        """Opens this Google account's data, and makes an account on the first visit. Call it only with a checked sign-in."""
        mark = hmac.new(self._fingerprint_key, person.google_id.encode(), hashlib.sha256).hexdigest()
        profile = json.dumps({"name": person.name, "email": person.email}).encode()
        with self._writing, self._connect() as db:
            row = db.execute("SELECT id, database_file, locked_key FROM users WHERE google_fingerprint = ?", [mark]).fetchone()
            if row is None:
                user_id = new_id("user")
                row = (user_id, f"{new_id('owner')}.db", self._lock.seal_bytes("users", user_id, "locked_key", new_key()))
                db.execute("INSERT INTO users VALUES (?, ?, ?, ?, ?, ?)", [user_id, mark, self._lock.seal_bytes("users", user_id, "profile", profile), row[1], row[2], now().isoformat()])
            else:  # The name or email address may have changed at Google
                db.execute("UPDATE users SET profile = ? WHERE id = ?", [self._lock.seal_bytes("users", row[0], "profile", profile), row[0]])
        return UnlockedOwner(row[0], person.name, person.email, self._folder / "owners" / row[1], self._lock.open_bytes("users", row[0], "locked_key", row[2]))


class _Closing:
    """A connection that commits (or rolls back) and closes, so no file handle is left open."""

    def __init__(self, path: Path):
        self._db = sqlite3.connect(path, timeout=20)

    def __enter__(self) -> sqlite3.Connection:
        return self._db

    def __exit__(self, kind: object, *_: object) -> None:
        self._db.rollback() if kind else self._db.commit()
        self._db.close()
