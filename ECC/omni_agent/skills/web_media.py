"""YouTube playback automation and desktop media control for OmniDesk.

Supports hands-free YouTube search, Playwright-based first-result auto-click & play,
and native Windows media controls (play/pause, next track, volume).
"""

from __future__ import annotations

import logging
import urllib.parse
import webbrowser
from typing import Any, Dict

from omni_agent.skills.system_ops import system_control

logger = logging.getLogger("OmniDesk.Skills.WebMedia")


async def play_youtube(query: str, auto_click_first: bool = True) -> Dict[str, Any]:
    """Searches YouTube and triggers playback of the requested song/artist.

    If Playwright is installed, it automates clicking the top result for instant playback.
    Otherwise, it opens the YouTube search results directly in the default Windows browser.
    """
    clean_query = query.strip()
    if not clean_query:
        return {"success": False, "message": "No search query provided for YouTube."}

    encoded_query = urllib.parse.quote_plus(clean_query)
    search_url = f"https://www.youtube.com/results?search_query={encoded_query}"

    # Try Playwright-powered auto-play if requested
    if auto_click_first:
        try:
            from playwright.async_api import async_playwright

            logger.info("Attempting Playwright autoplay for: '%s'", clean_query)
            async with async_playwright() as p:
                # Launch modern Chromium instance
                browser = await p.chromium.launch(headless=False)
                context = await browser.new_context()
                page = await context.new_page()

                await page.goto(search_url, wait_until="domcontentloaded", timeout=12000)

                # Wait for video titles to populate
                video_selector = "a#video-title"
                await page.wait_for_selector(video_selector, timeout=8000)

                # Click the first matching video
                first_video = page.locator(video_selector).first
                title = await first_video.text_content()
                await first_video.click()
                logger.info("Playwright clicked first YouTube result: '%s'", title)

                return {
                    "success": True,
                    "query": clean_query,
                    "title": title.strip() if title else clean_query,
                    "message": f"Playing '{title.strip() if title else clean_query}' on YouTube",
                }
        except Exception as pw_err:
            logger.debug("Playwright autoplay unavailable or timed out (%s). Falling back to default browser.", pw_err)

    # Standard browser fallback (zero-dependency)
    try:
        webbrowser.open(search_url)
        logger.info("Opened YouTube search in default browser: %s", search_url)
        return {
            "success": True,
            "query": clean_query,
            "url": search_url,
            "message": f"Searching YouTube for '{clean_query}'",
        }
    except Exception as exc:
        logger.error("Failed to open browser: %s", exc)
        return {"success": False, "message": f"Could not open browser for YouTube: {exc}"}


def control_media(action: str) -> Dict[str, Any]:
    """Proxies media and volume actions to system_ops."""
    return system_control(action)

