"""
Scheduler for the Angola newspaper agent.

Schedule:
  - Primary check: 16:00 Beijing time (CST = UTC+8) → 08:00 UTC
  - If the edition has not been updated, retry 2 hours later (10:00 UTC).
  - At most one retry per day to avoid infinite loops.

State is persisted to a small JSON file so restarts don't re-send the same
edition.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from angola_agent import config
from angola_agent.scraper import fetch_latest_edition
from angola_agent.keyword_filter import filter_pages
from angola_agent.ocr_translate import analyse_pages
from angola_agent.email_sender import send_briefing

logger = logging.getLogger(__name__)

STATE_FILE = Path(os.environ.get("ANGOLA_STATE_FILE", "/tmp/angola_agent_state.json"))


def _load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except Exception:
            pass
    return {"last_edition_date": None, "last_run_date": None, "retry_done": False}


def _save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2))


async def run_once(is_retry: bool = False) -> None:
    """
    Perform one full scrape-analyse-send cycle.

    Args:
        is_retry: True when this is the automatic retry run (2 h after primary).
    """
    state = _load_state()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # Skip retry if it was already done today
    if is_retry and state.get("retry_done") and state.get("last_run_date") == today:
        logger.info("Retry already performed today – skipping.")
        return

    logger.info("Starting Angola newspaper scrape (retry=%s)…", is_retry)

    edition = await fetch_latest_edition(last_edition_date=state.get("last_edition_date"))

    if not edition.is_new:
        logger.info("Edition '%s' is unchanged.", edition.edition_date)
        if not is_retry:
            logger.info("Will retry in %d hours.", config.RETRY_DELAY_HOURS)
            # Update state so the retry knows a primary run happened
            state["last_run_date"] = today
            state["retry_done"] = False
            _save_state(state)
        else:
            # Even after retry the edition is the same; mark retry as done
            state["retry_done"] = True
            state["last_run_date"] = today
            _save_state(state)
            logger.info("Edition still unchanged after retry; nothing to send today.")
        return

    if not edition.pages:
        logger.warning("Edition is 'new' but no pages were collected.")
        return

    logger.info(
        "New edition found: '%s' with %d pages.",
        edition.edition_date,
        len(edition.pages),
    )

    # Pre-filter by keyword (fast, no API cost)
    candidate_pages = filter_pages(edition.pages)
    logger.info(
        "%d / %d pages passed keyword pre-filter.",
        len(candidate_pages),
        len(edition.pages),
    )

    # Full LLM analysis (OCR + relevance detection + translation)
    relevant_analyses = analyse_pages(candidate_pages)
    logger.info(
        "%d pages confirmed relevant after LLM analysis.",
        len(relevant_analyses),
    )

    # Send email (even when 0 relevant pages, to confirm the run)
    send_briefing(edition.edition_date, relevant_analyses)

    # Persist state
    state["last_edition_date"] = edition.edition_date
    state["last_run_date"] = today
    state["retry_done"] = is_retry
    _save_state(state)
    logger.info("Run complete.")


async def run_primary() -> None:
    await run_once(is_retry=False)


async def run_retry() -> None:
    await run_once(is_retry=True)


def start_scheduler() -> None:
    """
    Start the APScheduler event loop.

    Primary job  : 08:00 UTC daily  (= 16:00 Beijing CST)
    Retry job    : 10:00 UTC daily  (= 18:00 Beijing CST, i.e. +2 h)
    """
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    scheduler = AsyncIOScheduler(event_loop=loop, timezone="UTC")

    scheduler.add_job(
        run_primary,
        CronTrigger(hour=config.SCHEDULE_HOUR_UTC, minute=config.SCHEDULE_MINUTE_UTC),
        id="primary_check",
        name="Angola newspaper primary check (16:00 CST)",
        replace_existing=True,
    )

    retry_hour = (config.SCHEDULE_HOUR_UTC + config.RETRY_DELAY_HOURS) % 24
    scheduler.add_job(
        run_retry,
        CronTrigger(hour=retry_hour, minute=config.SCHEDULE_MINUTE_UTC),
        id="retry_check",
        name=f"Angola newspaper retry check ({retry_hour:02d}:00 UTC)",
        replace_existing=True,
    )

    scheduler.start()
    logger.info(
        "Scheduler started. Primary: %02d:%02d UTC | Retry: %02d:%02d UTC",
        config.SCHEDULE_HOUR_UTC, config.SCHEDULE_MINUTE_UTC,
        retry_hour, config.SCHEDULE_MINUTE_UTC,
    )

    try:
        loop.run_forever()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped.")
    finally:
        scheduler.shutdown()
        loop.close()
