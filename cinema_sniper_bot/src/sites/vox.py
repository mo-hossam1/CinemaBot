from __future__ import annotations

import re
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout

from .base import BaseCinemaAdapter, MovieListing
from .premiere import _time_in_window


class VoxAdapter(BaseCinemaAdapter):
    cinema_id = "vox"
    cinema_name = "VOX Cinemas Egypt"

    def fetch_listings(self, page: Page) -> list[MovieListing]:
        url = self.config.get("url", "https://egy.voxcinemas.com/")
        listings: dict[str, MovieListing] = {}

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=35000)
            page.wait_for_timeout(3000)
        except PlaywrightTimeout:
            return []

        cards = page.evaluate(
            """() => {
                const items = [];
                const articles = document.querySelectorAll('article.movie-summary, [class*="movie-card"], a[href*="/movies/"]');
                articles.forEach(el => {
                    const text = (el.innerText || '').trim();
                    if (!text) return;
                    const titleEl = el.querySelector('h2, h3, .title, [class*="title"]');
                    const title = titleEl ? titleEl.innerText.trim() : text.split('\n')[0].trim();
                    const linkEl = el.tagName === 'A' ? el : el.querySelector('a[href*="/movies/"], a[href*="book"]');
                    const href = linkEl ? linkEl.href : '';
                    if (!title || title.length < 2) return;
                    const upper = text.toUpperCase();
                    const isBookable = upper.includes('BOOK') || upper.includes('TIMES') || href.includes('showtimes');
                    const formats = [];
                    if (upper.includes('IMAX')) formats.push('IMAX');
                    if (upper.includes('INFINITY VISION')) formats.push('Infinity Vision');
                    if (upper.includes('MAX')) formats.push('MAX');
                    if (upper.includes('4DX')) formats.push('4DX');
                    if (upper.includes('GOLD')) formats.push('GOLD');
                    items.push({ title, href, isBookable, formats });
                });
                return items;
            }"""
        )

        for item in cards:
            title = re.sub(r"\s+", " ", item["title"]).strip()
            if not title or title.lower() in ("view movie", "book", "close"):
                continue
            status = "BOOKABLE" if item["isBookable"] else "LISTED"
            listing = MovieListing(
                cinema_id=self.cinema_id,
                cinema_name=self.cinema_name,
                title=title,
                status=status,
                formats=item["formats"] or ["Standard"],
                url=item["href"] or url,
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
        page.wait_for_timeout(2500)

        for venue in self.config.get("preferred_venues", ["Mall of Egypt", "City Centre Almaza"]):
            venue_el = page.get_by_text(re.compile(venue, re.I)).first
            if venue_el.count() > 0:
                try:
                    venue_el.scroll_into_view_if_needed()
                    break
                except Exception:
                    pass

        time_links = page.locator("a.action-button, a[href*='booking'], button").filter(
            has_text=re.compile(r"\b\d{1,2}:\d{2}\b")
        )
        for idx in range(time_links.count()):
            btn = time_links.nth(idx)
            if _time_in_window(btn.inner_text().strip(), time_window):
                btn.click()
                page.wait_for_timeout(3000)
                return True

        return False
