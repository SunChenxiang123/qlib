"""
Scraper for Jornal de Angola (jornaldeangola.ao).

Flow:
  1. Login via the "Área Reservada / Assinaturas" page.
  2. Find the "LER O JORNAL" button and navigate to the current edition.
  3. Iterate through pages, taking full-page screenshots and extracting
     any visible text.
  4. Return a list of PageData objects (screenshot bytes + raw text).
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import List, Optional

from playwright.async_api import async_playwright, Page, Browser, BrowserContext

from angola_agent import config

logger = logging.getLogger(__name__)


@dataclass
class PageData:
    """Holds data for one newspaper page."""
    page_number: int
    screenshot: bytes          # PNG bytes
    raw_text: str = ""         # Any text directly extractable from the DOM
    image_srcs: List[str] = field(default_factory=list)  # img src URLs on this page


@dataclass
class EditionData:
    """All pages collected from one newspaper edition."""
    edition_date: str          # e.g. "2024-03-15" or label found on page
    pages: List[PageData] = field(default_factory=list)
    is_new: bool = True        # False when the edition hasn't changed since last run


async def _login(page: Page) -> bool:
    """Navigate to the login/subscription page and authenticate."""
    logger.info("Navigating to newspaper subscription page…")
    await page.goto(config.NEWSPAPER_URL, wait_until="networkidle", timeout=60_000)

    # The site may show a cookie banner – dismiss it if present
    try:
        await page.click("button:has-text('Aceitar')", timeout=3_000)
    except Exception:
        pass
    try:
        await page.click("button:has-text('Accept')", timeout=3_000)
    except Exception:
        pass

    # Try to find a login form (email + password fields)
    try:
        await page.fill("input[type='email'], input[name*='email'], input[name*='user']",
                        config.NEWSPAPER_LOGIN, timeout=10_000)
        await page.fill("input[type='password']", config.NEWSPAPER_PASSWORD, timeout=5_000)
        await page.click("button[type='submit'], input[type='submit']", timeout=5_000)
        await page.wait_for_load_state("networkidle", timeout=30_000)
        logger.info("Login submitted.")
        return True
    except Exception as exc:
        logger.warning("Login form interaction failed: %s", exc)
        return False


async def _find_read_button(page: Page) -> Optional[str]:
    """
    After login, locate the 'LER O JORNAL' button / link and return its href.
    """
    selectors = [
        "a:has-text('LER O JORNAL')",
        "a:has-text('Ler o Jornal')",
        "a:has-text('Ler Jornal')",
        "button:has-text('LER O JORNAL')",
        "[href*='ler-jornal']",
        "[href*='jornal-digital']",
        "[href*='edicao']",
        "[href*='digital']",
    ]
    for sel in selectors:
        try:
            el = await page.wait_for_selector(sel, timeout=5_000)
            if el:
                href = await el.get_attribute("href")
                logger.info("Found read button via selector '%s', href=%s", sel, href)
                if href:
                    return href
                # If it's a button without href, click it and return current URL
                await el.click()
                await page.wait_for_load_state("networkidle", timeout=30_000)
                return page.url
        except Exception:
            continue
    # Fallback: look for any link that looks like the digital edition
    links = await page.query_selector_all("a")
    for link in links:
        text = (await link.inner_text()).upper()
        if "JORNAL" in text and ("LER" in text or "DIGITAL" in text or "EDIÇÃO" in text):
            href = await link.get_attribute("href")
            if href:
                logger.info("Fallback: found link with text '%s', href=%s", text, href)
                return href
    return None


async def _collect_pages(page: Page, max_pages: int = 60) -> List[PageData]:
    """
    Attempt to navigate through all newspaper pages.
    We try common patterns:
      - A page flipper with 'next page' buttons
      - A thumbnail sidebar listing individual pages
    """
    collected: List[PageData] = []
    page_num = 1

    while page_num <= max_pages:
        logger.info("Capturing page %d…", page_num)
        await page.wait_for_load_state("networkidle", timeout=20_000)

        # Capture screenshot
        screenshot = await page.screenshot(full_page=True)

        # Extract visible text
        raw_text = await page.evaluate("() => document.body.innerText")

        # Collect image sources (ads / announcements are often images)
        img_srcs = await page.evaluate(
            "() => Array.from(document.images).map(i => i.src)"
        )

        collected.append(PageData(
            page_number=page_num,
            screenshot=screenshot,
            raw_text=raw_text or "",
            image_srcs=img_srcs or [],
        ))

        # Try to advance to next page
        advanced = False
        next_selectors = [
            "button[aria-label*='next']",
            "button[aria-label*='Next']",
            "button[aria-label*='próxima']",
            "a[aria-label*='next']",
            ".next-page",
            ".page-next",
            "[class*='next']",
            "button:has-text('›')",
            "button:has-text('>')",
            "button:has-text('»')",
        ]
        for sel in next_selectors:
            try:
                btn = page.locator(sel).first
                if await btn.is_visible(timeout=2_000):
                    await btn.click()
                    await asyncio.sleep(1.5)
                    advanced = True
                    break
            except Exception:
                continue

        if not advanced:
            logger.info("No more pages after page %d.", page_num)
            break

        page_num += 1

    return collected


async def fetch_latest_edition(last_edition_date: Optional[str] = None) -> EditionData:
    """
    Main entry point for the scraper.

    Args:
        last_edition_date: The edition date string from the previous run.
                           If the fetched edition matches this, EditionData.is_new=False.

    Returns:
        EditionData with all page screenshots and text.
    """
    async with async_playwright() as pw:
        browser: Browser = await pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        context: BrowserContext = await browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )
        page = await context.new_page()

        try:
            logged_in = await _login(page)
            if not logged_in:
                logger.error("Login failed – aborting scrape.")
                return EditionData(edition_date="unknown", pages=[], is_new=False)

            read_url = await _find_read_button(page)
            if read_url:
                if not read_url.startswith("http"):
                    from urllib.parse import urljoin
                    read_url = urljoin("https://jornaldeangola.ao", read_url)
                logger.info("Navigating to edition URL: %s", read_url)
                await page.goto(read_url, wait_until="networkidle", timeout=60_000)
            else:
                logger.warning("Could not find LER O JORNAL button; proceeding on current page.")

            # Try to extract edition date from page title or visible text
            title = await page.title()
            edition_date = title.strip() if title else time.strftime("%Y-%m-%d")
            logger.info("Edition title/date: %s", edition_date)

            is_new = (edition_date != last_edition_date)

            pages_data = []
            if is_new:
                pages_data = await _collect_pages(page)
            else:
                logger.info("Edition unchanged since last run (%s).", last_edition_date)

            return EditionData(edition_date=edition_date, pages=pages_data, is_new=is_new)

        finally:
            await browser.close()
