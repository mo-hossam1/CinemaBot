from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class StateStore:
    path: Path = Path("state.json")
    data: dict[str, Any] = field(default_factory=lambda: {"listings": {}, "bookings": []})

    def load(self) -> None:
        if self.path.exists():
            with open(self.path, "r", encoding="utf-8") as f:
                self.data = json.load(f)
        self.data.setdefault("listings", {})
        self.data.setdefault("bookings", [])

    def save(self) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)

    def get_listing_status(self, key: str) -> str | None:
        entry = self.data["listings"].get(key)
        return entry.get("status") if entry else None

    def upsert_listing(self, key: str, payload: dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        existing = self.data["listings"].get(key, {})
        self.data["listings"][key] = {
            **existing,
            **payload,
            "first_seen": existing.get("first_seen", now),
            "last_seen": now,
        }

    def has_booked(self, key: str) -> bool:
        return any(b.get("listing_key") == key and b.get("status") == "paid" for b in self.data["bookings"])

    def record_booking(self, record: dict[str, Any]) -> None:
        record["timestamp"] = datetime.now(timezone.utc).isoformat()
        self.data["bookings"].append(record)
