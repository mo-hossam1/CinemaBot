from __future__ import annotations

import argparse
import time

from playwright.sync_api import sync_playwright

from .checkout import complete_checkout_and_pay, select_best_seats
from .config import BotConfig
from .notifier import TelegramNotifier
from .sites import MovieListing, PremiereAdapter, SceneAdapter, VoxAdapter
from .state import StateStore


def build_adapters(cfg: BotConfig):
    adapters = []
    if cfg.cinemas.get("premiere", {}).get("enabled", True):
        adapters.append(PremiereAdapter(cfg.cinemas.get("premiere", {})))
    if cfg.cinemas.get("vox", {}).get("enabled", True):
        adapters.append(VoxAdapter(cfg.cinemas.get("vox", {})))
    if cfg.cinemas.get("scene", {}).get("enabled", True):
        adapters.append(SceneAdapter(cfg.cinemas.get("scene", {})))
    return adapters


def matches_telegram_filter(listing: MovieListing, cfg: BotConfig) -> bool:
    tg_cfg = cfg.telegram
    if tg_cfg.get("imax_priority_only", False) and not listing.is_imax:
        return False
    keywords = [k.lower() for k in tg_cfg.get("movie_keywords", [])]
    if keywords and not any(k in listing.title.lower() for k in keywords):
        return False
    return True


def matches_auto_book(listing: MovieListing, cfg: BotConfig) -> bool:
    rules = cfg.auto_book
    if not rules.get("enabled", False):
        return False
    if listing.status != "BOOKABLE":
        return False

    keywords = [k.lower() for k in rules.get("movie_keywords", [])]
    if keywords and not any(k in listing.title.lower() for k in keywords):
        return False

    if rules.get("require_format_match", False):
        allowed = [f.lower() for f in rules.get("allowed_formats", ["IMAX"])]
        listing_fmts = [f.lower() for f in listing.formats]
        if not any(a in fmt or a in listing.title.lower() for a in allowed for fmt in listing_fmts):
            return False

    return True


def run_cycle(cfg: BotConfig, state: StateStore, notifier: TelegramNotifier) -> None:
    adapters = build_adapters(cfg)
    tg_cfg = cfg.telegram

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1366, "height": 900},
        )
        page = context.new_page()

        for adapter in adapters:
            print(f"[Scan] {adapter.cinema_name}...")
            try:
                listings = adapter.fetch_listings(page)
            except Exception as exc:
                print(f"[Error] {adapter.cinema_id}: {exc}")
                continue

            print(f"[Found] {len(listings)} listings at {adapter.cinema_id}")
            for item in listings:
                if not matches_telegram_filter(item, cfg):
                    continue

                prev_status = state.get_listing_status(item.unique_key)
                badge = "🎬 <b>[IMAX]</b> " if item.is_imax else "🎞️ "
                fmts = ", ".join(item.formats)

                if prev_status is None and tg_cfg.get("notify_on_new_listing", True):
                    status_line = "✅ <b>READY FOR RESERVATION!</b>" if item.status == "BOOKABLE" else "👀 Listed (not bookable yet)"
                    notifier.send(
                        f"{badge}<b>New Movie Listing</b>\n"
                        f"<b>Movie:</b> {item.title}\n"
                        f"<b>Cinema:</b> {item.cinema_name}\n"
                        f"<b>Formats:</b> {fmts}\n"
                        f"<b>Status:</b> {status_line}\n"
                        f"<a href='{item.url}'>Open Cinema Page</a>"
                    )

                elif prev_status == "LISTED" and item.status == "BOOKABLE" and tg_cfg.get("notify_on_bookable", True):
                    notifier.send(
                        f"🚨 {badge}<b>RESERVATION OPEN NOW!</b>\n"
                        f"<b>Movie:</b> {item.title}\n"
                        f"<b>Cinema:</b> {item.cinema_name}\n"
                        f"<b>Formats:</b> {fmts}\n"
                        f"<a href='{item.url}'>Book Tickets Now</a>"
                    )

                state.upsert_listing(
                    item.unique_key,
                    {
                        "cinema": item.cinema_id,
                        "title": item.title,
                        "status": item.status,
                        "formats": item.formats,
                        "is_imax": item.is_imax,
                        "url": item.url,
                    },
                )

                if matches_auto_book(item, cfg) and not state.has_booked(item.unique_key):
                    notifier.send(f"🤖 Attempting auto-reservation for <b>{item.title}</b> at <b>{item.cinema_name}</b>...")
                    reached = adapter.navigate_to_seat_map(
                        page,
                        item,
                        cfg.auto_book.get("preferred_dates", []),
                        cfg.auto_book.get("preferred_time_window", {}),
                    )
                    if reached:
                        seats = select_best_seats(
                            page,
                            cfg.auto_book.get("seat_preferences", {}),
                            cfg.auto_book.get("ticket_count", 1),
                        )
                        if seats:
                            notifier.send(f"💺 Selected seats: <b>{', '.join(seats)}</b>. Proceeding to checkout...")
                            result = complete_checkout_and_pay(
                                page,
                                cfg.creds,
                                notifier,
                                dry_run=cfg.auto_book.get("dry_run", True),
                                otp_timeout=cfg.auto_book.get("otp_timeout_seconds", 180),
                            )
                            state.record_booking(
                                {
                                    "listing_key": item.unique_key,
                                    "seats": seats,
                                    **result,
                                }
                            )
                        else:
                            notifier.send(f"⚠️ Reached seat map for <b>{item.title}</b>, but no preferred seats were available.")
                    else:
                        notifier.send(f"⚠️ Could not reach seat map automatically for <b>{item.title}</b>: {item.url}")

        browser.close()
    state.save()


def main() -> None:
    parser = argparse.ArgumentParser(description="Egypt IMAX & Cinema Sniper Bot")
    parser.add_argument("--once", action="store_true", help="Run one scan cycle and exit")
    parser.add_argument("--loop", action="store_true", help="Poll continuously")
    parser.add_argument("--interval", type=int, default=45, help="Seconds between polls in --loop mode")
    parser.add_argument("--test-telegram", action="store_true", help="Send a test Telegram message and exit")
    args = parser.parse_args()

    cfg = BotConfig.load("config.yaml")
    notifier = TelegramNotifier(cfg.creds.telegram_bot_token, cfg.creds.telegram_chat_id)

    if args.test_telegram:
        ok = notifier.send("🎬 <b>Cinema Sniper Bot</b> is connected to Telegram!")
        print("Telegram test:", "OK" if ok else "FAILED")
        return

    state = StateStore()
    state.load()

    if args.loop:
        print(f"Starting continuous loop every {args.interval}s...")
        while True:
            run_cycle(cfg, state, notifier)
            time.sleep(args.interval)
    else:
        run_cycle(cfg, state, notifier)


if __name__ == "__main__":
    main()
