from __future__ import annotations

import time
from typing import Optional

import requests


class TelegramNotifier:
    def __init__(self, bot_token: str, chat_id: str) -> None:
        self.bot_token = bot_token
        self.chat_id = str(chat_id)
        self.base_url = f"https://api.telegram.org/bot{bot_token}" if bot_token else ""
        self._last_update_id: Optional[int] = None

    @property
    def enabled(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    def send(self, text: str, disable_preview: bool = False) -> bool:
        if not self.enabled:
            print(f"[Telegram disabled] {text}")
            return False

        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": disable_preview,
        }
        try:
            resp = requests.post(f"{self.base_url}/sendMessage", json=payload, timeout=15)
            resp.raise_for_status()
            return True
        except Exception as exc:
            print(f"[Telegram error] Failed to send message: {exc}")
            return False

    def send_photo(self, photo_path: str, caption: str = "") -> bool:
        if not self.enabled:
            return False
        try:
            with open(photo_path, "rb") as img:
                resp = requests.post(
                    f"{self.base_url}/sendPhoto",
                    data={"chat_id": self.chat_id, "caption": caption, "parse_mode": "HTML"},
                    files={"photo": img},
                    timeout=20,
                )
            resp.raise_for_status()
            return True
        except Exception as exc:
            print(f"[Telegram error] Failed to send photo: {exc}")
            return False

    def delete_message(self, message_id: int) -> None:
        if not self.enabled:
            return
        try:
            requests.post(
                f"{self.base_url}/deleteMessage",
                json={"chat_id": self.chat_id, "message_id": message_id},
                timeout=10,
            )
        except Exception:
            pass

    def flush_updates(self) -> None:
        if not self.enabled:
            return
        try:
            resp = requests.get(f"{self.base_url}/getUpdates", timeout=10).json()
            results = resp.get("result", [])
            if results:
                self._last_update_id = results[-1]["update_id"]
        except Exception:
            pass

    def _wait_for_code(
        self,
        command: str,
        prompt_html: str,
        min_len: int,
        max_len: int,
        timeout_seconds: int,
        delete_reply: bool = False,
    ) -> Optional[str]:
        if not self.enabled:
            return None

        self.flush_updates()
        self.send(prompt_html)
        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            try:
                params = {"timeout": 15}
                if self._last_update_id is not None:
                    params["offset"] = self._last_update_id + 1
                resp = requests.get(f"{self.base_url}/getUpdates", params=params, timeout=20).json()
                for update in resp.get("result", []):
                    self._last_update_id = update["update_id"]
                    msg = update.get("message", {})
                    if str(msg.get("chat", {}).get("id", "")) != self.chat_id:
                        continue
                    text = (msg.get("text") or "").strip()
                    code = None
                    if text.lower().startswith(command):
                        parts = text.split(maxsplit=1)
                        if len(parts) == 2 and parts[1].strip().isdigit():
                            code = parts[1].strip()
                    elif text.isdigit() and min_len <= len(text) <= max_len:
                        code = text
                    if code:
                        if delete_reply and "message_id" in msg:
                            self.delete_message(msg["message_id"])
                        return code
            except Exception:
                time.sleep(3)
        return None

    def wait_for_cvv(self, timeout_seconds: int = 180) -> Optional[str]:
        return self._wait_for_code(
            command="/cvv",
            prompt_html=(
                "💳 <b>CVV Required to Pay!</b>\n"
                "Reply with <code>/cvv 123</code> (or just the 3-4 digits) "
                f"within {timeout_seconds}s. Your message will be deleted right after reading."
            ),
            min_len=3,
            max_len=4,
            timeout_seconds=timeout_seconds,
            delete_reply=True,
        )

    def wait_for_otp(self, timeout_seconds: int = 180) -> Optional[str]:
        return self._wait_for_code(
            command="/otp",
            prompt_html=(
                "🔐 <b>3DS OTP Required!</b>\n"
                "Reply here with <code>/otp 123456</code> (or just the digits) "
                f"within {timeout_seconds}s to complete payment."
            ),
            min_len=4,
            max_len=8,
            timeout_seconds=timeout_seconds,
            delete_reply=False,
        )
