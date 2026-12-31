"""Collect posts from public Telegram channels into files that follow the data contract."""

import csv
import logging
from collections.abc import Iterable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from medwarehouse.config import Settings
from medwarehouse.contract import COLUMNS
from medwarehouse.privacy import redact

logger = logging.getLogger(__name__)


def to_row(message: Any, channel: Any, extracted_on: date) -> dict[str, Any]:
    """Convert a Telethon message to one contract row."""
    # Only channels are recorded as a forwarding source. A forward from a person would identify
    # a private individual.
    source = getattr(getattr(message, "forward", None), "chat", None)
    webpage = getattr(getattr(message, "media", None), "webpage", None)
    return {
        "channel_id": channel.id,
        "channel_name": channel.username,
        "msg_id": message.id,
        "posted_at": message.date.astimezone(UTC).isoformat(),
        "message": redact(message.message) if message.message else None,
        "views": message.views or 0,
        "forwards": message.forwards or 0,
        "replies": message.replies.replies if message.replies else 0,
        "is_forward": message.forward is not None,
        "forwarded_from": getattr(source, "username", None),
        "media_type": type(message.media).__name__ if message.media else None,
        "url": getattr(webpage, "url", None),
        "extracted_on": extracted_on.isoformat(),
    }


def write_rows(rows: Iterable[dict[str, Any]], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
            count += 1
    return count


def extract_channel(
    settings: Settings, channel_name: str, *, since: datetime | None, limit: int | None
) -> Path | None:
    """Download new posts of one public channel. Returns None when there is nothing new."""
    try:
        from telethon.sync import TelegramClient  # noqa: PLC0415  (optional dependency)
    except ImportError as error:
        raise RuntimeError("Telegram support is not installed: uv sync --extra extract") from error

    api_hash = settings.telegram_api_hash.get_secret_value()
    if not settings.telegram_api_id or not api_hash:
        raise RuntimeError("Set TELEGRAM_API_ID and TELEGRAM_API_HASH in .env")

    today = datetime.now(UTC).date()
    # Telethon asks for the phone number and login code on first use, and waits by itself when
    # Telegram asks it to slow down.
    with TelegramClient("medwarehouse", int(settings.telegram_api_id), api_hash) as client:
        channel = client.get_entity(channel_name)
        if not getattr(channel, "username", None):
            raise ValueError(f"{channel_name} is not a public channel")
        messages = client.iter_messages(
            channel, offset_date=since, reverse=since is not None, limit=limit
        )
        rows = [to_row(message, channel, today) for message in messages if message.action is None]
    if not rows:
        logger.info("%s: nothing new", channel_name)
        return None
    path = settings.landing_dir / f"{channel_name}_{today:%Y%m%d}.csv"
    logger.info("%s: wrote %d posts to %s", channel_name, write_rows(rows, path), path)
    return path
