"""Hash-chained ledger of TraceGuard guard decisions, approvals and executions.

Adapted without format changes from TraceGuard's ``traceguard/receipt.py`` (MIT,
Junseong Park; see the README attribution section).  Each entry
stores the SHA-256 hash of the previous entry (``prev_hash``) and its own hash
over the previous hash plus the canonical JSON of the entry body.  Changing,
removing or reordering any entry breaks the chain; ``verify`` reports the first
broken position.  Tamper-evident local log, not a signature scheme.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

GENESIS_HASH = "0" * 64


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_hash(prev_hash: str, entry: dict[str, Any]) -> str:
    body = {key: value for key, value in entry.items() if key != "hash"}
    material = prev_hash + "\n" + canonical_json(body)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _durable_append(path: Path, entry: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


class ReceiptLedger:
    def __init__(self, entries: list[dict[str, Any]] | None = None, *, path: str | os.PathLike[str] | None = None) -> None:
        self.entries: list[dict[str, Any]] = list(entries or [])
        self.path: Path | None = Path(path) if path is not None else None

    def _new_entry(self, record: dict[str, Any]) -> dict[str, Any]:
        if "seq" in record or "hash" in record or "prev_hash" in record:
            raise ValueError("record must not set seq, prev_hash or hash")
        entry = {"seq": len(self.entries) + 1, **record}
        entry["prev_hash"] = self.entries[-1]["hash"] if self.entries else GENESIS_HASH
        entry["hash"] = compute_hash(entry["prev_hash"], entry)
        return entry

    def append(self, record: dict[str, Any]) -> dict[str, Any]:
        entry = self._new_entry(record)
        self.entries.append(entry)
        if self.path is not None:
            _durable_append(self.path, entry)
        return entry

    def verify(self) -> tuple[bool, str]:
        prev = GENESIS_HASH
        for index, entry in enumerate(self.entries, start=1):
            if entry.get("seq") != index:
                return False, f"entry {index}: seq is {entry.get('seq')!r}, expected {index}"
            if entry.get("prev_hash") != prev:
                return False, f"entry {index}: prev_hash does not match entry {index - 1}"
            expected = compute_hash(prev, entry)
            if entry.get("hash") != expected:
                return False, f"entry {index}: hash mismatch, the entry was changed"
            prev = entry["hash"]
        return True, f"OK: {len(self.entries)} entries, chain intact"

    @classmethod
    def load(cls, path: str | os.PathLike[str]) -> "ReceiptLedger":
        target = Path(path)
        if not target.exists():
            return cls(path=target)
        entries = [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines() if line.strip()]
        return cls(entries, path=target)
