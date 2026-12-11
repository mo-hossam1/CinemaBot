from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

load_dotenv()


@dataclass
class Credentials:
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    full_name: str = ""
    email: str = ""
    phone: str = ""
    card_number: str = ""
    card_exp_month: str = ""
    card_exp_year: str = ""
    card_cvv: str = ""
    card_holder_name: str = ""
    vox_email: str = ""
    vox_password: str = ""
    scene_email: str = ""
    scene_password: str = ""
    premiere_email: str = ""
    premiere_password: str = ""

    @classmethod
    def from_env(cls) -> "Credentials":
        return cls(
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
            full_name=os.getenv("BOOKING_FULL_NAME", "").strip(),
            email=os.getenv("BOOKING_EMAIL", "").strip(),
            phone=os.getenv("BOOKING_PHONE", "").strip(),
            card_number=os.getenv("CARD_NUMBER", "").replace(" ", "").strip(),
            card_exp_month=os.getenv("CARD_EXP_MONTH", "").strip(),
            card_exp_year=os.getenv("CARD_EXP_YEAR", "").strip(),
            card_cvv=os.getenv("CARD_CVV", "").strip(),
            card_holder_name=os.getenv("CARD_HOLDER_NAME", "").strip(),
            vox_email=os.getenv("VOX_EMAIL", "").strip(),
            vox_password=os.getenv("VOX_PASSWORD", "").strip(),
            scene_email=os.getenv("SCENE_EMAIL", "").strip(),
            scene_password=os.getenv("SCENE_PASSWORD", "").strip(),
            premiere_email=os.getenv("PREMIERE_EMAIL", "").strip(),
            premiere_password=os.getenv("PREMIERE_PASSWORD", "").strip(),
        )


@dataclass
class BotConfig:
    raw: dict[str, Any] = field(default_factory=dict)
    creds: Credentials = field(default_factory=Credentials.from_env)

    @classmethod
    def load(cls, path: str | Path = "config.yaml") -> "BotConfig":
        with open(path, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}

        force_dry = os.getenv("FORCE_DRY_RUN", "").lower()
        if force_dry in ("true", "false"):
            raw.setdefault("auto_book", {})["dry_run"] = force_dry == "true"

        return cls(raw=raw, creds=Credentials.from_env())

    @property
    def telegram(self) -> dict[str, Any]:
        return self.raw.get("telegram", {})

    @property
    def cinemas(self) -> dict[str, Any]:
        return self.raw.get("cinemas", {})

    @property
    def auto_book(self) -> dict[str, Any]:
        return self.raw.get("auto_book", {})
