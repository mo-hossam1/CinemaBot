from __future__ import annotations

import re
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout

from .base import BaseCinemaAdapter, MovieListing
from .premiere import _time_in_window


class SceneAdapter(BaseCinemaAdapter):
    cinema_id = "scene"
    cinema_name = "Scene Cinemas - District 5"

    def fetch_listings(self, page: Page) -> list[MovieListing]:
        url = self.config.get("url", "https://district5.scenecinemas.com/")
        branch_url = self.config.get("branch_url", "https://district5.scenecinemas.com/branches/scene-district-5.html")
        listings: dict[str, MovieListing] = {}

        for target_url in (url, branch_url):
            try:
                page.goto(target_url, wait_until="domcontentloaded", timeout=35000)
                page.wait_for_timeout(2500)
            except PlaywrightTimeout:
                continue

            body_text = page.locator("body").inner_text()
            under_maintenance = "unable to process bookings through the website" in body_text.lower()

            cards = page.evaluate(
                """() => {
                    const items = [];
                    const els = document.querySelectorAll('[class*="movie"], .card, article, a[href*="movie"]');
                    els.forEach(el => {
                        const text = (el.innerText || '').trim();
                        if (!text) return;
                        const titleEl = el.querySelector('h2, h3, h4, .movie-title, [class*="title"]');
                        const title = titleEl ? titleEl.innerText.trim() : text.split('\n')[0].trim();
                        const linkEl = el.tagName === 'A' ? el : el.querySelector('a[href]');
                        const href = linkEl ? linkEl.href : '';
                        if (!title || title.length < 2) return;
                        const upper = text.toUpperCase();
                        const isBookable = upper.includes('BOOK NOW') || upper.includes('GET TICKET');
                        const formats = [];
                        if (upper.includes('IMAX')) formats.push('IMAX with Laser');
                        if (upper.includes('PREMIERE')) formats.push('Premiere');
                        if (upper.includes('DELUXE')) formats.push('Deluxe');
                        items.push({ title, href, isBookable, formats });
                    });
                    return items;
                }"""
            )

            for item in cards:
                title = re.sub(r"\s+", " ", item["title"]).strip()
                if not title or title.lower() in ("now showing", "coming soon", "book now"):
                    continue
                status = "LISTED" if under_maintenance else ("BOOKABLE" if item["isBookable"] else "LISTED")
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

        imax_tab = page.get_by_text(re.compile(r"IMAX", re.I)).first
        if imax_tab.count() > 0:
            try:
                imax_tab.click(timeout=2000)
                page.wait_for_timeout(800)
            except Exception:
                pass

        for d in preferred_dates:
            btn = page.locator("button, a").filter(has_text=re.compile(re.escape(d))).first
            if btn.count() > 0:
                try:
                    btn.click(timeout=2000)
                    page.wait_for_timeout(800)
                    break
                except Exception:
                    pass

        showtimes = page.locator("button, a").filter(has_text=re.compile(r"\b\d{1,2}:\d{2}\b"))
        for idx in range(showtimes.count()):
            btn = showtimes.nth(idx)
            if _time_in_window(btn.inner_text().strip(), time_window):
                btn.click()
                page.wait_for_timeout(2500)
                return True

        return False
