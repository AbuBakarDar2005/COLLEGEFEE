"""WhatsApp Web messaging automation via persistent Playwright browser context or pywhatkit.

Maintains authentication across sessions using a local persistent profile directory,
eliminating repeated QR code scans and requiring no paid APIs.
"""

from __future__ import annotations

import asyncio
import logging
import urllib.parse
from typing import Any, Dict, Optional

from omni_agent.config.settings import get_settings
from omni_agent.safety.validator import sanitize_phone_number

logger = logging.getLogger("OmniDesk.Skills.Messaging")


async def send_whatsapp_message(
    recipient: str,
    message: str,
    phone_number: Optional[str] = None
) -> Dict[str, Any]:
    """Automates sending a WhatsApp message to a contact or phone number.

    Args:
        recipient: Spoken contact name (e.g. "Alice") or phone number string.
        message: The message body to deliver.
        phone_number: Optional explicit E.164 phone number.

    Returns:
        Structured result status dictionary.
    """
    clean_msg = message.strip()
    if not clean_msg:
        return {"success": False, "message": "Message body is empty."}

    settings = get_settings()
    settings.WHATSAPP_SESSION_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Determine if recipient is a phone number
    target_phone = phone_number or recipient
    is_phone, sanitized_phone = sanitize_phone_number(target_phone)

    # Try Playwright Persistent Context first
    try:
        from playwright.async_api import async_playwright

        logger.info("Initiating Playwright WhatsApp Web automation for '%s'...", recipient)
        async with async_playwright() as p:
            context = await p.chromium.launch_persistent_context(
                user_data_dir=str(settings.WHATSAPP_SESSION_DIR),
                headless=False,
                channel="chrome",  # Uses local Chrome if available, otherwise falls back
                args=["--start-maximized", "--disable-blink-features=AutomationControlled"],
            )

            page = context.pages[0] if context.pages else await context.new_page()

            if is_phone:
                encoded_text = urllib.parse.quote(clean_msg)
                phone_digits = sanitized_phone.lstrip("+")
                direct_url = f"https://web.whatsapp.com/send?phone={phone_digits}&text={encoded_text}"
                logger.info("Opening direct WhatsApp chat URL for %s", phone_digits)
                await page.goto(direct_url, wait_until="domcontentloaded", timeout=40000)

                # Wait for message input box or send button
                send_button_selector = "button span[data-icon='send'], span[data-icon='send']"
                try:
                    await page.wait_for_selector(send_button_selector, timeout=25000)
                    send_btn = page.locator(send_button_selector).first
                    await send_btn.click()
                    await asyncio.sleep(2.0)
                    logger.info("Message dispatched via direct URL.")
                    await context.close()
                    return {
                        "success": True,
                        "recipient": recipient,
                        "message": f"WhatsApp message sent to {recipient}",
                    }
                except Exception as click_err:
                    logger.warning("Direct send button wait failed: %s. Trying Enter key fallback.", click_err)
                    await page.keyboard.press("Enter")
                    await asyncio.sleep(2.0)
                    await context.close()
                    return {
                        "success": True,
                        "recipient": recipient,
                        "message": f"WhatsApp message dispatched to {recipient}",
                    }

            else:
                # Name-based contact search
                await page.goto("https://web.whatsapp.com/", wait_until="domcontentloaded", timeout=40000)

                # Wait for search box (tab 3 in WhatsApp Web)
                search_box_selector = "div[contenteditable='true'][data-tab='3'], div[role='textbox']"
                await page.wait_for_selector(search_box_selector, timeout=25000)
                search_input = page.locator(search_box_selector).first
                await search_input.click()
                await search_input.fill(recipient)
                await asyncio.sleep(1.5)
                await page.keyboard.press("Enter")

                # Wait for active chat input box (data-tab 10)
                msg_box_selector = "footer div[contenteditable='true'][role='textbox']"
                await page.wait_for_selector(msg_box_selector, timeout=10000)
                msg_input = page.locator(msg_box_selector).first
                await msg_input.click()
                await msg_input.fill(clean_msg)
                await asyncio.sleep(0.5)
                await page.keyboard.press("Enter")

                logger.info("Message delivered to contact '%s'", recipient)
                await asyncio.sleep(2.0)
                await context.close()
                return {
                    "success": True,
                    "recipient": recipient,
                    "message": f"WhatsApp message delivered to {recipient}",
                }

    except Exception as pw_err:
        logger.warning("Playwright WhatsApp dispatch encountered error: %s. Checking pywhatkit fallback.", pw_err)

    # 2. PyWhatKit Fallback if recipient is a phone number
    if is_phone:
        try:
            import pywhatkit

            logger.info("Using pywhatkit to send instant message to %s", sanitized_phone)
            # sendwhatmsg_instantly opens browser and dispatches
            pywhatkit.sendwhatmsg_instantly(
                phone_no=sanitized_phone if sanitized_phone.startswith("+") else f"+{sanitized_phone}",
                message=clean_msg,
                wait_time=12,
                tab_close=True,
                close_time=3,
            )
            return {
                "success": True,
                "recipient": sanitized_phone,
                "message": f"WhatsApp message sent to {sanitized_phone} via web shortcut",
            }
        except Exception as kit_err:
            logger.error("pywhatkit fallback failed: %s", kit_err)

    return {
        "success": False,
        "recipient": recipient,
        "message": (
            f"Unable to send WhatsApp message to '{recipient}'. "
            "Please ensure WhatsApp Web session is logged in or provide a valid phone number."
        ),
    }

