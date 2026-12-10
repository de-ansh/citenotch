"""Private, opt-in review storage in the account database."""

from __future__ import annotations

import hmac
import json
import re
import secrets
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from .models import Status

MAX_SAVE = 8_000_000
MAX_REVIEWS = 25
MAX_TOTAL_BYTES = 20_000_000
_REVIEW_ID = re.compile(r"[0-9a-f]{32}")
_HASH = re.compile(r"[0-9a-f]{64}")
_STATUSES = {status.value for status in Status} | {"unchecked"}


class SaveError(ValueError):
    pass


class SavedReviews:
    def __init__(self, path: Path):
        self.path = path
        self.key = secrets.token_bytes(32)
        with self.connection(write=True) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS saved_reviews (
                    id TEXT PRIMARY KEY,
                    owner INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    snapshot TEXT NOT NULL,
                    annotations TEXT NOT NULL,
                    unresolved INTEGER NOT NULL,
                    version INTEGER NOT NULL,
                    updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS saved_reviews_owner ON saved_reviews(owner, updated)")

    @contextmanager
    def connection(self, *, write: bool = False):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            # Keep deleted review text out of unused SQLite pages where practical.
            db.execute("PRAGMA secure_delete = ON")
            if write:
                db.execute("BEGIN IMMEDIATE")
            with db:
                yield db

    def proof(self, owner: int, snapshot: str) -> str:
        return hmac.digest(self.key, f"{owner}:".encode() + snapshot.encode(), "sha256").hex()

    def get(self, owner: int, review_id: str):
        with self.connection() as db:
            return db.execute("SELECT * FROM saved_reviews WHERE owner=? AND id=?", (owner, review_id)).fetchone()

    def list(self, owner: int, query: str = ""):
        with self.connection() as db:
            return db.execute(
                "SELECT id, title, updated, unresolved FROM saved_reviews WHERE owner=? "
                "AND instr(lower(title), lower(?)) > 0 ORDER BY updated DESC, id DESC",
                (owner, query),
            ).fetchall()

    def export(self, owner: int) -> list[dict]:
        with self.connection() as db:
            rows = db.execute(
                "SELECT title, updated, snapshot, annotations FROM saved_reviews WHERE owner=? ORDER BY updated DESC",
                (owner,),
            )
            return [
                {"title": row["title"], "updated": row["updated"], "report": json.loads(row["snapshot"])["report"],
                 **json.loads(row["annotations"])}
                for row in rows
            ]

    def delete(self, owner: int, review_id: str | None = None) -> bool:
        with self.connection(write=True) as db:
            if review_id is None:
                return bool(db.execute("DELETE FROM saved_reviews WHERE owner=?", (owner,)).rowcount)
            return bool(db.execute("DELETE FROM saved_reviews WHERE owner=? AND id=?", (owner, review_id)).rowcount)

    def save(self, owner: int, payload: dict) -> dict:
        title = payload.get("title")
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
            raise SaveError("Enter a review title of 1 to 120 characters.")
        title = title.strip()
        title.encode()
        review_id = payload.get("id")
        with self.connection(write=True) as db:
            if review_id is None:
                snapshot, signature = payload.get("snapshot"), payload.get("proof")
                if (not isinstance(snapshot, str) or not isinstance(signature, str)
                        or not _HASH.fullmatch(signature) or not hmac.compare_digest(signature, self.proof(owner, snapshot))):
                    raise SaveError("Run a new check before saving this report.")
                count = db.execute("SELECT count(*) FROM saved_reviews WHERE owner=?", (owner,)).fetchone()[0]
                if count >= MAX_REVIEWS:
                    raise SaveError(f"You can save up to {MAX_REVIEWS} reviews. Delete one to make room.")
                review_id = uuid4().hex
                version = 1
            else:
                if not isinstance(review_id, str) or not _REVIEW_ID.fullmatch(review_id):
                    raise KeyError
                row = db.execute(
                    "SELECT snapshot, version FROM saved_reviews WHERE owner=? AND id=?", (owner, review_id)
                ).fetchone()
                if row is None:
                    raise KeyError
                if type(payload.get("version")) is not int or payload["version"] != row["version"]:
                    raise SaveError("This review changed in another tab. Reopen it before saving.")
                snapshot, version = row["snapshot"], row["version"] + 1
            report = json.loads(snapshot)["report"]
            reviews, unresolved = _annotations(payload.get("reviews"), report)
            baseline = _baseline(payload.get("baseline"))
            annotations = json.dumps({"reviews": reviews, "baseline": baseline})
            previous_bytes = db.execute(
                "SELECT coalesce(sum(length(CAST(snapshot AS BLOB)) + length(CAST(annotations AS BLOB))), 0) "
                "FROM saved_reviews WHERE owner=? AND id<>?", (owner, review_id)
            ).fetchone()[0]
            if previous_bytes + len(snapshot.encode()) + len(annotations.encode()) > MAX_TOTAL_BYTES:
                raise SaveError("Your saved reviews are at the storage limit. Delete an older review or download this one.")
            if version == 1:
                db.execute(
                    "INSERT INTO saved_reviews(id, owner, title, snapshot, annotations, unresolved, version) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (review_id, owner, title, snapshot, annotations, unresolved, version),
                )
            else:
                db.execute(
                    "UPDATE saved_reviews SET title=?, annotations=?, unresolved=?, version=?, "
                    "updated=CURRENT_TIMESTAMP WHERE owner=? AND id=?",
                    (title, annotations, unresolved, version, owner, review_id),
                )
        return {"id": review_id, "title": title, "version": version}


def _annotations(items, report: dict) -> tuple[list[dict], int]:
    sizes = {"finding": len(report["findings"]), "unchecked": len(report["unchecked"])}
    if not isinstance(items, list) or len(items) > sum(sizes.values()):
        raise SaveError("The review annotations could not be read.")
    remaining = {("finding", i) for i, f in enumerate(report["findings"]) if f["status"] != "verified"}
    remaining.update(("unchecked", i) for i in range(sizes["unchecked"]))
    seen = set()
    result = []
    for item in items:
        if not isinstance(item, dict):
            raise SaveError("The review annotations could not be read.")
        target, index, decision, note = (item.get(field) for field in ("target", "index", "decision", "note"))
        if (not isinstance(target, str) or target not in sizes or type(index) is not int
                or not 0 <= index < sizes[target] or (target, index) in seen
                or decision not in ("", "confirmed", "corrected", "unresolved")
                or not isinstance(note, str) or len(note) > 2000):
            raise SaveError("The review annotations could not be read.")
        seen.add((target, index))
        if decision in ("confirmed", "corrected"):
            remaining.discard((target, index))
        elif decision == "unresolved":
            remaining.add((target, index))
        result.append({"target": target, "index": index, "decision": decision, "note": note})
    unreadable = len(report.get("pdf", {}).get("unreadable_pages", []))
    return result, len(remaining) + unreadable + int(not any(sizes.values()) and not unreadable)


def _baseline(value):
    if value is None:
        return None
    if (not isinstance(value, dict) or not isinstance(value.get("hash"), str) or not _HASH.fullmatch(value["hash"])
            or not isinstance(value.get("entries"), list)):
        raise SaveError("The comparison baseline could not be read.")
    entries = []
    for entry in value["entries"]:
        if (not isinstance(entry, dict) or not isinstance(entry.get("status"), str) or entry["status"] not in _STATUSES
                or any(not isinstance(entry.get(field), str) for field in ("key", "wording", "label"))):
            raise SaveError("The comparison baseline could not be read.")
        entries.append({field: entry[field] for field in ("key", "wording", "label", "status")})
    result = {"hash": value["hash"], "entries": entries}
    if "corpus_sha256" in value:
        digest = value["corpus_sha256"]
        if not isinstance(digest, str) or not _HASH.fullmatch(digest):
            raise SaveError("The comparison baseline could not be read.")
        result["corpus_sha256"] = digest
    return result
