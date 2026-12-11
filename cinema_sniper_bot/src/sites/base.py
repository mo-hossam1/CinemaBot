from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from playwright.sync_api import Page


@dataclass
class MovieListing:
    cinema_id: str
    cinema_name: str
    title: str
    status: str             # "LISTED" | "BOOKABLE"
    formats: list[str] = field(default_factory=list)
    url: str = ""
    showtimes: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def is_imax(self) -> bool:
        joined = f"{self.title} {' '.join(self.formats)}".lower()
        return "imax" in joined or "infinity vision" in joined

    @property
    def unique_key(self) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", self.title.lower()).strip("-")
        fmt = "imax" if self.is_imax else "std"
        return f"{self.cinema_id}:{slug}:{fmt}"


class BaseCinemaAdapter(ABC):
    cinema_id: str = ""
    cinema_name: str = ""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    @abstractmethod
    def fetch_listings(self, page: Page) -> list[MovieListing]:
        raise NotImplementedError

    @abstractmethod
    def navigate_to_seat_map(
        self,
        page: Page,
        listing: MovieListing,
        preferred_dates: list[str],
        time_window: dict[str, str],
    ) -> bool:
        raise NotImplementedError
