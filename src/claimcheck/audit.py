"""Append-only, hash-chained audit log (JSON Lines).

Each entry commits to the previous entry's hash, so editing, deleting or reordering any past line breaks
verification of everything after it. This proves integrity of the log file, not that the recorded
events were truthful; for stronger guarantees, anchor the latest hash somewhere you do not control.
"""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

GENESIS = "0" * 64


def _digest(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    canon = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


class AuditLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()  # one writing process, but the web page has many threads
        self._seq = 0
        self._prev = GENESIS
        if self.path.exists():
            ok, msg = verify_chain(self.path)
            if not ok:
                raise ValueError(f"refusing to append to a corrupt audit log: {msg}")
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    e = json.loads(line)
                    self._seq, self._prev = e["seq"], e["hash"]

    def append(self, event: str, data: dict) -> dict:
        with self._lock:
            return self._append(event, data)

    def _append(self, event: str, data: dict) -> dict:
        entry = {
            "seq": self._seq + 1,
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": event,
            "data": data,
            "prev": self._prev,
        }
        entry["hash"] = _digest(entry)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")
        self._seq, self._prev = entry["seq"], entry["hash"]
        return entry


def verify_chain(path: str | Path) -> tuple[bool, str]:
    prev, expected_seq = GENESIS, 1
    p = Path(path)
    if not p.exists():
        return False, "file does not exist"
    for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            return False, f"line {n}: not valid JSON"
        if e.get("seq") != expected_seq:
            return False, f"line {n}: expected seq {expected_seq}, found {e.get('seq')}"
        if e.get("prev") != prev:
            return False, f"line {n}: previous-hash link is broken"
        if _digest(e) != e.get("hash"):
            return False, f"line {n}: entry was modified (hash mismatch)"
        prev, expected_seq = e["hash"], expected_seq + 1
    return True, f"{expected_seq - 1} entries, chain intact"
