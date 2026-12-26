"""Persistent idempotency state store with SHA-256 fingerprinting and TTL pruning."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from automation.schemas import AutomationEvent


def compute_fingerprint(event: AutomationEvent) -> str:
    """Create a stable SHA-256 fingerprint for deduplication."""
    if event.event_id:
        basis = f"id:{event.source}:{event.workflow}:{event.event_id}"
    else:
        canonical_meta = json.dumps(event.metadata, sort_keys=True, ensure_ascii=True)
        basis = f"content:{event.source}:{event.workflow}:{event.text}:{canonical_meta}"
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:24]


class IdempotencyStore:
    """Tracks recently processed event fingerprints with TTL expiration."""

    def __init__(self, path: Path, ttl_days: int = 30, max_entries: int = 5000) -> None:
        self.path = path
        self.ttl_days = ttl_days
        self.max_entries = max_entries
        self._records: dict[str, str] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self._records = {}
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("records"), dict):
                self._records = {str(k): str(v) for k, v in raw["records"].items()}
            else:
                self._records = {}
        except (json.JSONDecodeError, OSError):
            self._records = {}
        self.prune()

    def prune(self) -> None:
        cutoff = datetime.now(UTC) - timedelta(days=self.ttl_days)
        kept: dict[str, str] = {}
        for fp, ts in self._records.items():
            try:
                dt = datetime.fromisoformat(ts)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=UTC)
                if dt >= cutoff:
                    kept[fp] = dt.isoformat()
            except ValueError:
                continue

        if len(kept) > self.max_entries:
            ordered = sorted(kept.items(), key=lambda item: item[1], reverse=True)
            kept = dict(ordered[: self.max_entries])

        self._records = kept

    def has_seen(self, fingerprint: str) -> bool:
        return fingerprint in self._records

    def mark_processed(self, fingerprint: str) -> None:
        self._records[fingerprint] = datetime.now(UTC).isoformat()
        self.prune()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": datetime.now(UTC).isoformat(),
            "count": len(self._records),
            "records": self._records,
        }
        self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
