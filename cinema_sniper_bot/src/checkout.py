from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

from .config import Credentials
from .notifier import TelegramNotifier


def select_best_seats(
    page: Page,
    seat_prefs: dict[str, Any],
    ticket_count: int = 1,
) -> list[str]:
    specific = seat_prefs.get("specific_seats", [])
    preferred_rows = seat_prefs.get("preferred_rows", ["J", "H", "K"])
    selected: list[str] = []

    for seat_id in specific:
        if len(selected) >= ticket_count:
            break
        loc = page.locator(
            f"[data-seat='{seat_id}'], [aria-label*='{seat_id}'], [title*='{seat_id}'], button:text-is('{seat_id}')"
        ).first
        if loc.count() > 0 and loc.is_enabled():
            try:
                loc.click(timeout=2000)
                selected.append(seat_id)
            except Exception:
                pass

    if len(selected) < ticket_count:
        for row in preferred_rows:
            if len(selected) >= ticket_count:
                break
            candidates = page.locator(
                f"[data-row='{row}']:not(.occupied):not(.unavailable):not([disabled]), "
                f"[aria-label^='Row {row}']:not([disabled])"
            )
            total = candidates.count()
            if total == 0:
                continue
            mid = total // 2 if seat_prefs.get("prefer_center", True) else 0
            order = sorted(range(total), key=lambda i: abs(i - mid))
            for idx in order:
                if len(selected) >= ticket_count:
                    break
                try:
                    el = candidates.nth(idx)
                    label = el.get_attribute("data-seat") or el.get_attribute("aria-label") or f"{row}#{idx}"
                    el.click(timeout=2000)
                    selected.append(label)
                except Exception:
                    continue

    return selected


def complete_checkout_and_pay(
    page: Page,
    creds: Credentials,
    notifier: TelegramNotifier,
    dry_run: bool = True,
    otp_timeout: int = 180,
) -> dict[str, Any]:
    Path("screenshots").mkdir(exist_ok=True)

    for label in ("Continue", "Confirm", "Proceed", "Next", "Checkout"):
        btn = page.get_by_role("button", name=re.compile(label, re.I)).first
        if btn.count() > 0 and btn.is_enabled():
            btn.click()
            page.wait_for_timeout(2000)
            break

    _fill_if_present(page, "input[name*='name' i], input[placeholder*='name' i]", creds.full_name)
    _fill_if_present(page, "input[type='email'], input[name*='email' i]", creds.email)
    _fill_if_present(page, "input[type='tel'], input[name*='phone' i], input[name*='mobile' i]", creds.phone)

    for label in ("Pay", "Proceed to Payment", "Continue to Payment"):
        btn = page.get_by_role("button", name=re.compile(label, re.I)).first
        if btn.count() > 0 and btn.is_enabled():
            btn.click()
            page.wait_for_timeout(3000)
            break

    pre_pay_shot = "screenshots/pre_payment.png"
    page.screenshot(path=pre_pay_shot, full_page=True)

    if dry_run:
        notifier.send_photo(pre_pay_shot, caption="🧪 <b>Dry Run:</b> Reached payment page and stopped safely.")
        return {"status": "dry_run_reached_payment", "screenshot": pre_pay_shot}

    cvv_value = creds.card_cvv
    if not cvv_value:
        cvv_value = notifier.wait_for_cvv(timeout_seconds=otp_timeout) or ""
        if not cvv_value:
            return {"status": "cvv_timeout"}

    _fill_card_fields(page, creds, cvv_value)

    pay_btn = page.get_by_role("button", name=re.compile(r"pay|submit|confirm", re.I)).first
    if pay_btn.count() > 0:
        pay_btn.click()
        page.wait_for_timeout(4000)

    otp_input = page.locator("input[name*='otp' i], input[id*='otp' i], input[placeholder*='code' i]").first
    if otp_input.count() == 0:
        for frame in page.frames:
            candidate = frame.locator("input[name*='otp' i], input[id*='otp' i], input[type='password']").first
            if candidate.count() > 0:
                otp_input = candidate
                break

    if otp_input.count() > 0:
        otp_code = notifier.wait_for_otp(timeout_seconds=otp_timeout)
        if not otp_code:
            return {"status": "otp_timeout"}
        otp_input.fill(otp_code)
        submit_otp = page.get_by_role("button", name=re.compile(r"submit|verify|confirm", re.I)).first
        if submit_otp.count() > 0:
            submit_otp.click()
            page.wait_for_timeout(5000)

    final_shot = "screenshots/post_payment.png"
    page.screenshot(path=final_shot, full_page=True)
    notifier.send_photo(final_shot, caption="🎟️ <b>Checkout Attempt Finished</b> — check screenshot for confirmation.")
    return {"status": "paid", "screenshot": final_shot}


def _fill_if_present(page: Page, selector: str, value: str) -> None:
    if not value:
        return
    el = page.locator(selector).first
    if el.count() > 0 and el.is_visible():
        el.fill(value)


def _fill_card_fields(page: Page, creds: Credentials, cvv_value: str) -> None:
    targets = [page, *page.frames]
    for ctx in targets:
        try:
            num = ctx.locator("input[name*='card' i], input[autocomplete='cc-number'], input[placeholder*='Card Number' i]").first
            if num.count() > 0 and creds.card_number:
                num.fill(creds.card_number)
            exp = ctx.locator("input[autocomplete='cc-exp'], input[placeholder*='MM/YY' i]").first
            if exp.count() > 0 and creds.card_exp_month and creds.card_exp_year:
                exp.fill(f"{creds.card_exp_month}/{creds.card_exp_year[-2:]}")
            cvv = ctx.locator("input[autocomplete='cc-csc'], input[name*='cvv' i], input[name*='cvc' i]").first
            if cvv.count() > 0 and cvv_value:
                cvv.fill(cvv_value)
            holder = ctx.locator("input[autocomplete='cc-name'], input[name*='holder' i]").first
            if holder.count() > 0 and creds.card_holder_name:
                holder.fill(creds.card_holder_name)
        except Exception:
            continue
