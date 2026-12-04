"""User accounts and sessions in one SQLite file. Accounts exist only by invitation.

    python -m claimcheck.accounts --db accounts/accounts.db link you@example.com --admin --url https://claimcheck.example

prints a one-time link that sets the password. The same command resets a forgotten password. Passwords are kept as
scrypt hashes; session and link tokens only as SHA-256, so the file alone does not let anyone sign in.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

IDLE = 12 * 3600
ABSOLUTE = 7 * 86400
LINK_LIFE = 72 * 3600
MIN_PASSWORD, MAX_PASSWORD = 12, 200
WINDOW = 15 * 60
LIMITS = {"pair": 8, "email": 50, "ip": 30, "mail_ip": 5, "mail_to": 2, "checks": 20}
# Per 15 minutes: failed sign-ins (the email limit is high so strangers cannot easily lock a user out), emails sent, briefs checked.
_N, _R, _P = 2**15, 8, 1
_EMAIL = re.compile(r"[^@\s<>\"']{1,64}@[a-z0-9-]+(\.[a-z0-9-]+)+")
_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL UNIQUE, password TEXT NOT NULL,
    admin INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, created REAL NOT NULL, seen REAL NOT NULL);
CREATE TABLE IF NOT EXISTS identities (
    issuer TEXT NOT NULL, subject TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, PRIMARY KEY (issuer, subject));
CREATE TABLE IF NOT EXISTS links (token TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, admin INTEGER NOT NULL, expires REAL NOT NULL);
"""


class AccountError(ValueError):
    """A problem the person at the keyboard can be told about."""


class Throttled(AccountError):
    pass


class Busy(AccountError):
    pass


@dataclass(frozen=True)
class User:
    id: int
    email: str
    admin: bool
    active: bool
    password: str = field(default="", repr=False)  # the hash that was checked; empty unless just signed in


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalise_email(email: str) -> str:
    email = email.strip().lower()
    if len(email) > 254 or not _EMAIL.fullmatch(email):
        raise AccountError("Enter a valid email address.")
    return email


_hashing = threading.BoundedSemaphore(2)  # each hash takes 32 MB


def _scrypt(password: str, salt: bytes) -> bytes:
    if not _hashing.acquire(timeout=10):
        raise Busy("The server is busy. Please try again shortly.")
    try:
        return hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, maxmem=2**26, dklen=32)
    finally:
        _hashing.release()


def hash_password(password: str, email: str) -> str:
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise AccountError(f"Use {MIN_PASSWORD} to {MAX_PASSWORD} characters.")
    name = email.split("@")[0]
    if len(set(password)) < 5 or (len(name) > 3 and name in password.lower()):
        raise AccountError("That password is too easy to guess. Do not use your email name or repeat a few characters.")
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(password, salt).hex()}"


def password_matches(password: str, stored: str) -> bool:
    salt, _, digest = stored.partition("$")
    if not digest:  # an account that only signs in through a provider
        _scrypt(password, bytes(16))
        return False
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)).hex(), digest)


def _new_session(db: sqlite3.Connection, user_id: int) -> str:
    token, now = secrets.token_urlsafe(32), time.time()
    db.execute("DELETE FROM sessions WHERE seen < ? OR created < ?", (now - IDLE, now - ABSOLUTE))
    db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)", (_sha(token), user_id, now, now))
    return token


_NOBODY = f"{'00' * 16}${'00' * 32}"  # checked when there is no such user, so the time taken says nothing


class Accounts:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            os.close(os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600))
        with self._db() as db:
            db.executescript(_SCHEMA)
        # shortcut: failures are kept in memory, so a restart clears them; store them if there is ever more than one process
        self._fails: dict[tuple, list[float]] = {}
        self._lock = threading.Lock()

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")  # checks such as "last administrator" must not race
            yield db
            db.commit()
        finally:
            db.close()

    # -- sign in ------------------------------------------------------------------------------------
    def limit(self, *keys: tuple) -> None:
        """Count an action (an email sent, a brief checked) against its limit per window, or refuse it."""
        self._count(list(keys))

    def _count(self, keys: list[tuple]) -> float:
        """Record an attempt, or refuse it. Counted before the password is tried, so parallel guesses do not slip through."""
        now = time.time()
        with self._lock:
            if len(self._fails) > 20_000:
                self._fails = {k: v for k, v in self._fails.items() if v[-1] > now - WINDOW}
            for k in keys:
                recent = [t for t in self._fails.get(k, []) if t > now - WINDOW]
                if len(recent) >= LIMITS[k[0]]:
                    raise Throttled("Too many attempts. Please wait 15 minutes and try again.")
            for k in keys:
                self._fails[k] = [t for t in self._fails.get(k, []) if t > now - WINDOW] + [now]
        return now

    def _forgive(self, keys: list[tuple], stamp: float) -> None:
        with self._lock:
            for k in keys:
                left = [] if k[0] != "ip" else [t for t in self._fails.get(k, []) if t != stamp]
                if left:
                    self._fails[k] = left
                else:
                    self._fails.pop(k, None)

    def check_password(self, email: str, password: str, ip: str) -> User | None:
        email = email.strip().lower()[:254]
        keys = [("ip", ip), ("pair", email, ip), ("email", email)]
        stamp = self._count(keys)
        with self._db() as db:
            row = db.execute("SELECT id, email, admin, active, password FROM users WHERE email = ?", (email,)).fetchone()
        try:
            good = password_matches(password[: MAX_PASSWORD + 1], row[4] if row else _NOBODY)
        except Busy:
            self._forgive([("ip", ip)], stamp)
            raise
        if not (row and good and row[3]):
            return None
        self._forgive(keys, stamp)
        return User(row[0], row[1], bool(row[2]), True, row[4])

    def sign_in(self, email: str, password: str, ip: str) -> tuple[User, str] | None:
        user = self.check_password(email, password, ip)
        if user is None:
            return None
        with self._db() as db:
            # The password may have been reset, or the user deactivated, while the hash ran.
            row = db.execute("SELECT password, active FROM users WHERE id = ?", (user.id,)).fetchone()
            if row != (user.password, 1):
                return None
            return user, _new_session(db, user.id)

    def sign_in_external(self, issuer: str, subject: str, email: str, open_signup: bool = False) -> tuple[User, str] | None:
        """Sign in someone a provider vouches for. The first time, their verified address must match an account or an
        invitation, unless anyone may sign up; after that the provider's account id decides, so a later change of
        address there changes nothing here."""
        email = email.strip().lower()
        with self._db() as db:
            row = db.execute("SELECT user_id FROM identities WHERE issuer = ? AND subject = ?", (issuer, subject)).fetchone()
            if row is None:
                known = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
                if known is None:
                    invite = db.execute("DELETE FROM links WHERE email = ? AND expires > ? RETURNING admin", (email, time.time())).fetchone()
                    if invite is None and not open_signup:
                        return None
                    # No password: this person signs in through the provider, or later asks for a reset link.
                    known = db.execute("INSERT INTO users (email, password, admin, created) VALUES (?, '', ?, ?) RETURNING id",
                                       (email, invite[0] if invite else 0, time.time())).fetchone()
                row = known
                db.execute("INSERT INTO identities VALUES (?, ?, ?)", (issuer, subject, row[0]))
            user = db.execute("SELECT id, email, admin, active FROM users WHERE id = ?", (row[0],)).fetchone()
            if not user[3]:
                return None
            return User(user[0], user[1], bool(user[2]), True), _new_session(db, user[0])

    def session_user(self, token: str) -> User | None:
        if not token:
            return None
        now = time.time()
        with self._db() as db:
            row = db.execute(
                "SELECT u.id, u.email, u.admin, u.active, s.seen FROM sessions s JOIN users u ON u.id = s.user_id "
                "WHERE s.token = ? AND u.active AND s.seen > ? AND s.created > ?", (_sha(token), now - IDLE, now - ABSOLUTE)).fetchone()
            if row and now - row[4] > 60:
                db.execute("UPDATE sessions SET seen = ? WHERE token = ?", (now, _sha(token)))
        return User(row[0], row[1], bool(row[2]), True) if row else None

    def sign_out(self, token: str) -> None:
        with self._db() as db:
            db.execute("DELETE FROM sessions WHERE token = ?", (_sha(token),))

    def change_password(self, user: User, old: str, new: str, ip: str) -> None:
        """Ends every session, this one included."""
        if old == "" and self._has_no_password(user.id):
            pass  # set a first password; the session already proves who this is
        elif self.check_password(user.email, old, ip) is None:
            raise AccountError("The current password is wrong.")
        stored = hash_password(new, user.email)
        with self._db() as db:
            db.execute("UPDATE users SET password = ? WHERE id = ?", (stored, user.id))
            db.execute("DELETE FROM sessions WHERE user_id = ?", (user.id,))

    def _has_no_password(self, user_id: int) -> bool:
        with self._db() as db:
            return db.execute("SELECT password = '' FROM users WHERE id = ?", (user_id,)).fetchone() == (1,)

    # -- invitations and resets ---------------------------------------------------------------------
    def make_link(self, email: str, admin: bool = False) -> str:
        """A one-time token that sets a password: an invitation for a new address, a reset for a known one.
        A newer link replaces the older one. A reset never changes the role."""
        email, token = normalise_email(email), secrets.token_urlsafe(32)
        with self._db() as db:
            known = db.execute("SELECT active FROM users WHERE email = ?", (email,)).fetchone()
            if known and not known[0]:
                raise AccountError("That account is deactivated. Reactivate it first.")
            db.execute("INSERT OR REPLACE INTO links VALUES (?, ?, ?, ?)", (_sha(token), email, int(admin), time.time() + LINK_LIFE))
        return token

    def request_link(self, email: str, ip: str, open_signup: bool) -> tuple[str, str] | None:
        """For the public form: (email, token) of a link to email, or None when nothing should be sent. Signing up and
        resetting are one request, so the answer never tells a stranger whether an address has an account."""
        try:
            email = normalise_email(email)
        except AccountError:
            return None
        self.limit(("mail_ip", ip), ("mail_to", email))
        with self._db() as db:
            known = db.execute("SELECT active FROM users WHERE email = ?", (email,)).fetchone()
        if (known is None and not open_signup) or (known and not known[0]):
            return None
        return email, self.make_link(email)

    def link_email(self, token: str) -> str | None:
        with self._db() as db:
            row = db.execute("SELECT email FROM links WHERE token = ? AND expires > ?", (_sha(token), time.time())).fetchone()
        return row[0] if row else None

    def use_link(self, token: str, password: str) -> User:
        gone = AccountError("This link has expired or was already used. Ask your administrator for a new one.")
        email = self.link_email(token)
        if email is None:
            raise gone
        stored = hash_password(password, email)
        with self._db() as db:
            row = db.execute("DELETE FROM links WHERE token = ? AND expires > ? RETURNING email, admin", (_sha(token), time.time())).fetchone()
            if row is None:  # used while the hash ran
                raise gone
            db.execute("INSERT INTO users (email, password, admin, created) VALUES (?, ?, ?, ?) "
                       "ON CONFLICT (email) DO UPDATE SET password = excluded.password", (email, stored, row[1], time.time()))
            user = db.execute("SELECT id, email, admin, active FROM users WHERE email = ?", (email,)).fetchone()
            db.execute("DELETE FROM sessions WHERE user_id = ?", (user[0],))
        return User(user[0], user[1], bool(user[2]), bool(user[3]))

    # -- administration -----------------------------------------------------------------------------
    def users(self) -> list[User]:
        with self._db() as db:
            rows = db.execute("SELECT id, email, admin, active FROM users ORDER BY email").fetchall()
        return [User(r[0], r[1], bool(r[2]), bool(r[3])) for r in rows]

    def pending(self) -> list[str]:
        with self._db() as db:
            rows = db.execute("SELECT email FROM links WHERE expires > ? AND email NOT IN (SELECT email FROM users) ORDER BY email",
                              (time.time(),)).fetchall()
        return [r[0] for r in rows]

    def cancel_invite(self, email: str) -> None:
        with self._db() as db:
            db.execute("DELETE FROM links WHERE email = ?", (email,))

    def update(self, user_id: int, *, admin: bool | None = None, active: bool | None = None) -> User:
        with self._db() as db:
            row = db.execute("SELECT id, email, admin, active FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                raise AccountError("No such user.")
            new = User(row[0], row[1], bool(row[2]) if admin is None else admin, bool(row[3]) if active is None else active)
            db.execute("UPDATE users SET admin = ?, active = ? WHERE id = ?", (new.admin, new.active, user_id))
            if not db.execute("SELECT 1 FROM users WHERE admin AND active").fetchone():
                raise AccountError("There must be at least one active administrator.")  # leaving without commit undoes the change
            if not new.active:
                db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
                db.execute("DELETE FROM links WHERE email = ?", (new.email,))
        return new


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="accounts/accounts.db")
    sub = ap.add_subparsers(dest="cmd", required=True)
    link = sub.add_parser("link", help="make a one-time link that creates an account or resets its password")
    link.add_argument("email")
    link.add_argument("--admin", action="store_true", help="a new account becomes an administrator")
    link.add_argument("--url", default="http://127.0.0.1:8000")
    sub.add_parser("list", help="list accounts")
    args = ap.parse_args(argv)
    accounts = Accounts(args.db)
    try:
        if args.cmd == "link":
            print(f"{args.url.rstrip('/')}/set-password?token={accounts.make_link(args.email, args.admin)}")
        else:
            for u in accounts.users():
                print(u.id, u.email, "admin" if u.admin else "member", "active" if u.active else "deactivated")
    except AccountError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
