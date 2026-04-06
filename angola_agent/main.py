"""
Angola Newspaper Agent – entry point.

Usage:
  # Start the scheduler (runs indefinitely):
  python -m angola_agent.main

  # Run once immediately (useful for testing):
  python -m angola_agent.main --now

  # Run once as retry:
  python -m angola_agent.main --now --retry
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("angola_agent")


def _check_env() -> bool:
    """Warn about missing critical environment variables."""
    from angola_agent import config
    missing = []
    if not config.NEWSPAPER_PASSWORD:
        missing.append("ANGOLA_NEWSPAPER_PASSWORD")
    if config.TRANSLATION_BACKEND == "openai" and not config.OPENAI_API_KEY:
        missing.append("OPENAI_API_KEY")
    if config.TRANSLATION_BACKEND == "gemini" and not config.GEMINI_API_KEY:
        missing.append("GEMINI_API_KEY")
    if not config.EMAIL_SENDER:
        missing.append("EMAIL_SENDER")
    if not config.EMAIL_SENDER_PASSWORD:
        missing.append("EMAIL_SENDER_PASSWORD")
    if missing:
        logger.warning(
            "The following environment variables are not set: %s\n"
            "Set them before running in production.",
            ", ".join(missing),
        )
        return False
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Angola Newspaper Agent")
    parser.add_argument(
        "--now",
        action="store_true",
        help="Run one scrape cycle immediately instead of starting the scheduler",
    )
    parser.add_argument(
        "--retry",
        action="store_true",
        help="Mark the immediate run as a retry (only relevant with --now)",
    )
    args = parser.parse_args()

    _check_env()

    if args.now:
        from angola_agent.scheduler import run_once
        asyncio.run(run_once(is_retry=args.retry))
    else:
        from angola_agent.scheduler import start_scheduler
        start_scheduler()


if __name__ == "__main__":
    main()
