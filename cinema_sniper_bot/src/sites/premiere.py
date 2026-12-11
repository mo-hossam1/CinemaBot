from __future__ import annotations

import re

from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout

from .base import BaseCinemaAdapter, MovieListing


class PremiereAdapter(BaseCinemaAdapter):
    cinema_id = "premiere"
    cinema_name = "Premiere Cinemas - Americana Plaza"

    def fetch_listings(self, page: Page) -> list[MovieListing]:
        url = self.config.get("url", "https://www.premiere-cinemas.com/en/cinemas/2")
        home_url = self.config.get("home_url", "https://www.premiere-cinemas.com/")
        listings: dict[str, MovieListing] = {}

        for target_url in (url, home_url):
            try:
                page.goto(target_url, wait_until="domcontentloaded", timeout=35000)
                page.wait_for_timeout(2500)
            except PlaywrightTimeout:
                continue

            cards = page.evaluate(
                """() => {
                    const items = [];
                    const links = document.querySelectorAll('a[href*="/movies/"], a[href*="/en/movies/"]');
                    links.forEach(a => {
                        const card = a.closest('div, article, section') || a;
                        const text = (card.innerText || a.innerText || '').trim();
                        const titleEl = card.querySelector('h2, h3, h4, [class*="title"], [class*="Title"]');
                        const title = titleEl ? titleEl.innerText.trim() : text.split('\n')[0].trim();
                        if (!title || title.length < 2) return;
                        const upper = text.toUpperCase();
                        const isBookable = (
                            upper.includes('GET TICKET') ||
                            upper.includes('PRE-BOOK') ||
                            upper.includes('BOOK NOW')
                        );
                        const formats = [];
                        if (upper.includes('IMAX')) formats.push('IMAX');
                        if (upper.includes('MX4D')) formats.push('MX4D');
                        if (upper.includes('CINECOMFORT')) formats.push('Cinecomfort');
                        items.push({
                            title,
                            href: a.href,
                            isBookable,
                            formats,
                            raw: text.slice(0, 300)
                        });
                    });
                    return items;
                }"""
            )

            for item in cards:
                title = re.sub(r"\s+", " ", item["title"]).strip()
                if not title or title.lower() in ("view all", "now showing", "coming soon"):
                    continue
                status = "BOOKABLE" if item["isBookable"] else "LISTED"
                listing = MovieListing(
                    cinema_id=self.cinema_id,
                    cinema_name=self.cinema_name,
                    title=title,
                    status=status,
                    formats=item["formats"] or ["Standard"],
                    url=item["href"] or target_url,
                )
                prev = listings.get(listing.unique_key)
                if not prev or (prev.status == "LISTED" and listing.status == "BOOKABLE"):
                    listings[listing.unique_key] = listing

        return list(listings.values())

    def navigate_to_seat_map(
        self,
        page: Page,
        listing: MovieListing,
        preferred_dates: list[str],
        time_window: dict[str, str],
    ) -> bool:
        page.goto(listing.url, wait_until="domcontentloaded", timeout=35000)
        page.wait_for_timeout(2000)

        for label in ("Americana", "Premiere Plaza", "IMAX"):
            btn = page.get_by_text(re.compile(label, re.I)).first
            if btn.count() > 0:
                try:
                    btn.click(timeout=2500)
                    page.wait_for_timeout(800)
                except Exception:
                    pass

        for d in preferred_dates:
            day_num = d.split("-")[-1].lstrip("0")
            date_btn = page.locator("button, a").filter(has_text=re.compile(rf"\b{day_num}\b")).first
            if date_btn.count() > 0:
                try:
                    date_btn.click(timeout=2000)
                    page.wait_for_timeout(800)
                    break
                except Exception:
                    pass

        time_btns = page.locator("button, a").filter(has_text=re.compile(r"\b\d{1,2}:\d{2}\b"))
        for idx in range(time_btns.count()):
            candidate = time_btns.nth(idx)
            txt = candidate.inner_text().strip()
            if _time_in_window(txt, time_window):
                candidate.click()
                page.wait_for_timeout(2500)
                return True

        return False


def _time_in_window(label: str, window: dict[str, str]) -> bool:
    m = re.search(r"(\d{1,2}):(\d{2})\s*(AM|PM)?", label, re.I)
    if not m:
        return False
    hour, minute = int(m.group(1)), int(m.group(2))
    ampm = (m.group(3) or "").upper()
    if ampm == "PM" and hour != 12:
        hour += 12
    elif ampm == "AM" and hour == 12:
        hour = 0
    hhmm = f"{hour:02d}:{minute:02d}"
    start = window.get("start", "00:00")
    end = window.get("end", "23:59")
    return start <= hhmm <= end
