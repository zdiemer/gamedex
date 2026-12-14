"""Accounts, sessions and the one-time tokens behind email verification and resets.

Gamedex began as one person's collection with a single seeded admin. It is now
open to sign-ups: every account gets its own library (see libraries.py) and the
original admin keeps the workbook-backed showcase the public sees.

Two roles, and nothing finer:

  * ``admin`` is the owner of the instance. Besides their own library they can
    make writes that change the site for everyone: an enrichment mapping, box
    art on the shared shelf, the Dropbox refresh, NAS and RomM reads.
  * ``user`` owns a library and nothing else. Every write they make lands in
    their own per-user database, so the worst a user can do is spoil their own
    collection.

Tables on their own SQLite file on /data, in the same shape as prefs.py (a
thread-locked connection, schema created or migrated in ``__init__``).
Passwords are bcrypt. Sessions are opaque 256-bit tokens in an HttpOnly cookie,
stored server-side so logout and password changes can actually revoke them.

Verification, reset and email-change links carry a random token. Only its
SHA-256 is stored, so a read of this database cannot be replayed as a link.
Every token is single-use and expires.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

import bcrypt

log = logging.getLogger("gamedex.accounts")

# A valid bcrypt hash of a random string. verify_password() runs checkpw against
# this when the username is unknown, so a missing user costs the same ~time as a
# wrong password and can't be told apart by a stopwatch.
_DUMMY_HASH = bcrypt.hashpw(secrets.token_bytes(16), bcrypt.gensalt(rounds=12))

_BCRYPT_ROUNDS = 12
_MAX_PW_BYTES = 72          # bcrypt silently truncates past this; be explicit
PASSWORD_MIN = 8

ROLE_ADMIN = "admin"
ROLE_USER = "user"

# Lower-case letters, digits, underscore and hyphen; it shows up in URLs and as the
# account coin's initial, so keep it boring.
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,23}$")
# Deliberately loose: the verification email is the real validation. This only
# catches what is obviously not an address.
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s.]{2,}$")
RESERVED = {
    "admin", "administrator", "root", "system", "support", "help", "api", "static",
    "login", "logout", "signup", "register", "account", "settings", "me", "null",
    "undefined", "gamedex", "ludaria", "owner", "staff", "mod", "moderator", "noreply", "no-reply",
}

TOKEN_VERIFY = "verify"
TOKEN_RESET = "reset"
TOKEN_EMAIL = "email"
_TOKEN_TTL = {
    TOKEN_VERIFY: timedelta(days=2),
    TOKEN_RESET: timedelta(hours=1),
    TOKEN_EMAIL: timedelta(days=2),
}
# An account that never confirms its address is removed after this long, so a typo
# or a squatter doesn't hold a username forever.
UNVERIFIED_GRACE = timedelta(days=7)


class AccountError(ValueError):
    """A request the caller can fix: the message is safe to show the user."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalize_email(email: str | None) -> str:
    return (email or "").strip().lower()


def normalize_username(name: str | None) -> str:
    return (name or "").strip().lower()


def check_password(password: str | None) -> None:
    pw = password or ""
    if len(pw) < PASSWORD_MIN:
        raise AccountError(f"password must be at least {PASSWORD_MIN} characters")
    if len(pw.encode("utf-8")) > _MAX_PW_BYTES:
        raise AccountError(f"password must be at most {_MAX_PW_BYTES} bytes")


def check_username(name: str) -> None:
    if not USERNAME_RE.match(name):
        raise AccountError("username must be 3–24 characters: letters, digits, _ or -")
    if name in RESERVED:
        raise AccountError("that username is reserved")


def check_email(email: str) -> None:
    if len(email) > 254 or not EMAIL_RE.match(email):
        raise AccountError("that doesn't look like an email address")


class Accounts:
    def __init__(self, db_path: str):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS users("
            " id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,"
            " pw_hash TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        # Columns added when sign-ups opened. The original single admin predates them,
        # so a missing column means "this is that account": it becomes role=admin and
        # counts as verified (it never had an address to verify).
        cols = {r[1] for r in self._db.execute("PRAGMA table_info(users)")}
        if "role" not in cols:
            self._db.execute(f"ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT '{ROLE_USER}'")
            self._db.execute("UPDATE users SET role=?", (ROLE_ADMIN,))
        if "email" not in cols:
            self._db.execute("ALTER TABLE users ADD COLUMN email TEXT")
        if "verified_at" not in cols:
            self._db.execute("ALTER TABLE users ADD COLUMN verified_at TEXT")
            self._db.execute("UPDATE users SET verified_at=created_at WHERE role=?", (ROLE_ADMIN,))
        if "last_login_at" not in cols:
            self._db.execute("ALTER TABLE users ADD COLUMN last_login_at TEXT")
        self._db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_users_email ON users(email) WHERE email IS NOT NULL"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS sessions("
            " token TEXT PRIMARY KEY, user_id INTEGER NOT NULL,"
            " created_at TEXT NOT NULL, expires_at TEXT NOT NULL)"
        )
        self._db.execute(
            "CREATE INDEX IF NOT EXISTS ix_sessions_exp ON sessions(expires_at)"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS tokens("
            " token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, purpose TEXT NOT NULL,"
            " payload TEXT, created_at TEXT NOT NULL, expires_at TEXT NOT NULL)"
        )
        self._db.execute("CREATE INDEX IF NOT EXISTS ix_tokens_user ON tokens(user_id, purpose)")
        self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # ---- helpers ----------------------------------------------------------
    @staticmethod
    def _hash(password: str) -> str:
        pw = password.encode("utf-8")[:_MAX_PW_BYTES]
        return bcrypt.hashpw(pw, bcrypt.gensalt(rounds=_BCRYPT_ROUNDS)).decode("ascii")

    _USER_COLS = "id, username, email, role, verified_at, created_at"

    @staticmethod
    def _user(row) -> dict | None:
        if row is None:
            return None
        uid, username, email, role, verified_at, created_at = row
        return {"user_id": uid, "username": username, "email": email, "role": role,
                "verified": bool(verified_at), "created_at": created_at}

    # ---- bootstrap --------------------------------------------------------
    def user_count(self) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    def bootstrap(self, username: str, password: str) -> bool:
        """Create the admin the first time only. A no-op once any admin exists, so
        it's safe to call every boot and rotating the seed env never resets the
        password. Returns True iff it created the account."""
        if not username or not password:
            return False
        with self._lock:
            if self._db.execute("SELECT COUNT(*) FROM users WHERE role=?",
                                (ROLE_ADMIN,)).fetchone()[0]:
                return False
            now = _iso(_now())
            self._db.execute(
                "INSERT INTO users(username, pw_hash, created_at, role, verified_at)"
                " VALUES(?,?,?,?,?)",
                (username, self._hash(password), now, ROLE_ADMIN, now),
            )
            self._db.commit()
        return True

    def owner_id(self) -> int | None:
        """The instance owner: the first admin. Their library is the Dropbox workbook,
        which is also what a signed-out visitor sees."""
        with self._lock:
            row = self._db.execute(
                "SELECT MIN(id) FROM users WHERE role=?", (ROLE_ADMIN,)).fetchone()
        return row[0] if row else None

    # ---- sign-up ----------------------------------------------------------
    def create_user(self, username: str, email: str, password: str) -> int:
        """A new, unverified user. Raises AccountError with a message fit for the form."""
        username = normalize_username(username)
        email = normalize_email(email)
        check_username(username)
        check_email(email)
        check_password(password)
        pw_hash = self._hash(password)            # outside the lock: it's the slow part
        with self._lock:
            if self._db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                raise AccountError("that username is taken")
            if self._db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
                # Same answer the form would give for a taken username. Sign-up cannot be
                # made fully enumeration-proof without a confirm-by-email-first flow, and
                # the throttle on this endpoint is what makes probing it slow.
                raise AccountError("an account with that email already exists")
            try:
                cur = self._db.execute(
                    "INSERT INTO users(username, pw_hash, created_at, role, email)"
                    " VALUES(?,?,?,?,?)",
                    (username, pw_hash, _iso(_now()), ROLE_USER, email),
                )
            except sqlite3.IntegrityError as exc:
                self._db.rollback()
                raise AccountError("that username or email is taken") from exc
            self._db.commit()
            return cur.lastrowid

    def delete_user(self, user_id: int) -> None:
        with self._lock:
            self._db.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
            self._db.execute("DELETE FROM tokens WHERE user_id=?", (user_id,))
            self._db.execute("DELETE FROM users WHERE id=?", (user_id,))
            self._db.commit()

    def get_user(self, user_id: int) -> dict | None:
        with self._lock:
            row = self._db.execute(
                f"SELECT {self._USER_COLS} FROM users WHERE id=?", (user_id,)).fetchone()
        return self._user(row)

    def find_by_email(self, email: str) -> dict | None:
        with self._lock:
            row = self._db.execute(
                f"SELECT {self._USER_COLS} FROM users WHERE email=?",
                (normalize_email(email),)).fetchone()
        return self._user(row)

    def user_ids(self) -> list[int]:
        with self._lock:
            return [r[0] for r in self._db.execute("SELECT id FROM users ORDER BY id")]

    def mark_verified(self, user_id: int) -> None:
        with self._lock:
            self._db.execute(
                "UPDATE users SET verified_at=COALESCE(verified_at, ?) WHERE id=?",
                (_iso(_now()), user_id))
            self._db.commit()

    def set_email(self, user_id: int, email: str) -> None:
        email = normalize_email(email)
        check_email(email)
        with self._lock:
            clash = self._db.execute(
                "SELECT id FROM users WHERE email=? AND id<>?", (email, user_id)).fetchone()
            if clash:
                raise AccountError("an account with that email already exists")
            self._db.execute(
                "UPDATE users SET email=?, verified_at=COALESCE(verified_at, ?) WHERE id=?",
                (email, _iso(_now()), user_id))
            self._db.commit()

    # ---- auth -------------------------------------------------------------
    def verify_password(self, login: str, password: str) -> int | None:
        """Return the user id on a correct password, else None. `login` is a username or
        an email address. Always runs a bcrypt check (against a dummy hash for an
        unknown user) so timing doesn't leak whether the account exists."""
        ident = (login or "").strip()
        col = "email" if "@" in ident else "username"
        ident = normalize_email(ident) if col == "email" else ident
        with self._lock:
            row = self._db.execute(
                f"SELECT id, pw_hash FROM users WHERE {col}=?", (ident,)
            ).fetchone()
            if row is None and col == "username":
                # Usernames are stored lower-case for new accounts, but the seeded admin's
                # is whatever the env said. Try the folded form second.
                row = self._db.execute(
                    "SELECT id, pw_hash FROM users WHERE username=?",
                    (normalize_username(ident),)).fetchone()
        pw = (password or "").encode("utf-8")[:_MAX_PW_BYTES]
        if row is None:
            bcrypt.checkpw(pw, _DUMMY_HASH)          # burn the same time, then fail
            return None
        uid, pw_hash = row
        if bcrypt.checkpw(pw, pw_hash.encode("ascii")):
            return uid
        return None

    def set_password(self, user_id: int, new_password: str) -> None:
        check_password(new_password)
        with self._lock:
            self._db.execute(
                "UPDATE users SET pw_hash=? WHERE id=?",
                (self._hash(new_password), user_id),
            )
            self._db.commit()

    # ---- one-time tokens --------------------------------------------------
    def issue_token(self, user_id: int, purpose: str, payload: dict | None = None) -> str:
        """A fresh single-use link token. Issuing one revokes the user's earlier tokens
        of the same purpose, so only the newest email in the inbox works."""
        token = secrets.token_urlsafe(32)
        now = _now()
        with self._lock:
            self._db.execute("DELETE FROM tokens WHERE user_id=? AND purpose=?", (user_id, purpose))
            self._db.execute(
                "INSERT INTO tokens(token_hash, user_id, purpose, payload, created_at, expires_at)"
                " VALUES(?,?,?,?,?,?)",
                (_sha(token), user_id, purpose, json.dumps(payload) if payload else None,
                 _iso(now), _iso(now + _TOKEN_TTL[purpose])))
            self._db.commit()
        return token

    def last_token_at(self, user_id: int, purpose: str) -> datetime | None:
        with self._lock:
            row = self._db.execute(
                "SELECT created_at FROM tokens WHERE user_id=? AND purpose=?",
                (user_id, purpose)).fetchone()
        try:
            return datetime.fromisoformat(row[0]) if row else None
        except ValueError:
            return None

    def consume_token(self, token: str, purpose: str) -> tuple[int, dict | None] | None:
        """(user_id, payload) for a live token, which is deleted on the way out. None
        for an unknown, expired, or wrong-purpose token."""
        if not token:
            return None
        with self._lock:
            row = self._db.execute(
                "SELECT user_id, purpose, payload, expires_at FROM tokens WHERE token_hash=?",
                (_sha(token),)).fetchone()
            if row is None:
                return None
            user_id, kind, payload, expires_at = row
            if kind != purpose:
                return None
            self._db.execute("DELETE FROM tokens WHERE token_hash=?", (_sha(token),))
            self._db.commit()
        try:
            if datetime.fromisoformat(expires_at) <= _now():
                return None
        except ValueError:
            return None
        return user_id, (json.loads(payload) if payload else None)

    # ---- sessions ---------------------------------------------------------
    def create_session(self, user_id: int, ttl_days: int = 30) -> str:
        token = secrets.token_urlsafe(32)           # 256 bits, opaque, server-side
        now = _now()
        with self._lock:
            self._db.execute(
                "INSERT INTO sessions(token, user_id, created_at, expires_at)"
                " VALUES(?,?,?,?)",
                (token, user_id, _iso(now), _iso(now + timedelta(days=ttl_days))),
            )
            self._db.execute("UPDATE users SET last_login_at=? WHERE id=?", (_iso(now), user_id))
            self._db.commit()
        return token

    def resolve_session(self, token: str | None) -> dict | None:
        """The user behind a live session ({'user_id','username','email','role',
        'verified'}), else None. An expired row is deleted on the way out so the table
        can't accrete dead sessions."""
        if not token:
            return None
        with self._lock:
            row = self._db.execute(
                "SELECT s.expires_at, u.id, u.username, u.email, u.role, u.verified_at,"
                " u.created_at FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=?",
                (token,),
            ).fetchone()
            if row is None:
                return None
            expires_at = row[0]
            try:
                expired = datetime.fromisoformat(expires_at) <= _now()
            except ValueError:
                expired = True
            if expired:
                self._db.execute("DELETE FROM sessions WHERE token=?", (token,))
                self._db.commit()
                return None
        return self._user(row[1:])

    def revoke_session(self, token: str) -> None:
        if not token:
            return
        with self._lock:
            self._db.execute("DELETE FROM sessions WHERE token=?", (token,))
            self._db.commit()

    def revoke_user_sessions(self, user_id: int, keep: str | None = None) -> None:
        """Drop every session for a user except optionally one (the caller's own,
        so changing your password doesn't log YOU out — just everyone else)."""
        with self._lock:
            if keep:
                self._db.execute(
                    "DELETE FROM sessions WHERE user_id=? AND token<>?", (user_id, keep)
                )
            else:
                self._db.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
            self._db.commit()

    # ---- housekeeping -----------------------------------------------------
    def _purge_unverified_locked(self) -> list[int]:
        cutoff = _iso(_now() - UNVERIFIED_GRACE)
        ids = [r[0] for r in self._db.execute(
            "SELECT id FROM users WHERE verified_at IS NULL AND role=? AND created_at<=?",
            (ROLE_USER, cutoff))]
        for uid in ids:
            self._db.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
            self._db.execute("DELETE FROM tokens WHERE user_id=?", (uid,))
            self._db.execute("DELETE FROM users WHERE id=?", (uid,))
        if ids:
            self._db.commit()
        return ids

    def purge_expired(self) -> list[int]:
        """Drop expired sessions and tokens, and accounts that never verified. Returns
        the ids of the accounts removed, so the caller can delete their libraries."""
        now = _iso(_now())
        with self._lock:
            self._db.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
            self._db.execute("DELETE FROM tokens WHERE expires_at<=?", (now,))
            self._db.commit()
            return self._purge_unverified_locked()
