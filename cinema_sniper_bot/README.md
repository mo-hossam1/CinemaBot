# Egypt IMAX & Cinema Sniper Bot

Monitors **Premiere Cinemas (Americana Plaza)**, **VOX Cinemas Egypt (Mall of Egypt / Almaza)**, and **Scene Cinemas (District 5)** for all movie listings and formats—with priority highlighting for Egypt's 3 IMAX venues—sends instant **Telegram** alerts the moment a new movie is listed or opens for reservation, and includes an automated seat-selection + Paymob/3DS checkout pipeline.

## Features
- **Two-Stage Instant Alerts:** Notifies on Telegram when a movie first appears (`LISTED`) and again the exact moment booking opens (`BOOKABLE`).
- **All Formats + Movie Filtering:** Tracks IMAX, IMAX with Laser, Infinity Vision, 4DX, MAX, MX4D, Cinecomfort, GOLD, Deluxe, and Standard, with optional `movie_keywords` filters for both Telegram alerts and auto-booking.
- **Auto-Reserve & Checkout:** Filters by movie keywords, format, date, time window, and preferred seats (e.g. Row `J`, center seats), fills guest + card details, asks for **CVV** live via Telegram (`/cvv 123`, then deletes your message) if `CARD_CVV` is not stored, and relays **3DS OTP** challenges right through Telegram (`/otp 123456`).
- **GitHub Actions + Local/VPS Ready:** Includes `.github/workflows/cinema_bot.yml` (runs every 5 min and commits `state.json`) plus a `--loop --interval 45` mode for sub-minute VPS/local polling.

## Setup

### 1. Create a Telegram Bot
1. Message `@BotFather` on Telegram → `/newbot` → copy your **Bot Token**.
2. Open your new bot and tap **Start**.
3. Message `idbot` to get your **Chat ID**.

### 2. Configure GitHub Secrets (for GitHub Actions)
In your GitHub repo: **Settings → Secrets and variables → Actions → New repository secret**:
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`
- `BOOKING_FULL_NAME`, `BOOKING_EMAIL`, `BOOKING_PHONE`
- `CARD_NUMBER`, `CARD_EXP_MONTH`, `CARD_EXP_YEAR`, `CARD_HOLDER_NAME` *(leave `CARD_CVV` out to enter it live via Telegram)*

### 3. Local / VPS Run (Recommended for Instant Sub-Minute Detection)
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env
python -m src.main --test-telegram
python -m src.main --loop --interval 45
```

## Safety First
By default in `config.yaml`, `auto_book.enabled` is `false` and `auto_book.dry_run` is `true` so you get instant Telegram notifications without accidentally buying non-refundable tickets. Test with `dry_run: true` first to verify seat-map and payment-page screenshots in `screenshots/` before enabling live payment.
