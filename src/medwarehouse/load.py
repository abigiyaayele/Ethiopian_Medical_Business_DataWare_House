"""Load validated posts into the raw schema of the warehouse."""

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from medwarehouse.contract import COLUMNS, ContractError, validate

logger = logging.getLogger(__name__)

_DDL = """
create schema if not exists raw;

create table if not exists raw.load_audit (
    load_id uuid primary key,
    source_file text not null,
    file_sha256 text not null,
    rows_read integer not null,
    rows_loaded integer not null,
    rows_rejected integer not null,
    loaded_at timestamptz not null default now()
);

create table if not exists raw.telegram_posts (
    channel_id bigint not null,
    channel_name text not null,
    msg_id bigint not null,
    posted_at timestamptz not null,
    message text,
    views integer not null,
    forwards integer not null,
    replies integer not null,
    is_forward boolean not null,
    forwarded_from text,
    media_type text,
    url text,
    extracted_on date not null,
    load_id uuid not null references raw.load_audit,
    primary key (channel_id, msg_id)
);

create table if not exists raw.rejected_posts (
    load_id uuid not null references raw.load_audit,
    reason text not null,
    record jsonb not null
);
"""


@dataclass(frozen=True)
class LoadResult:
    source_file: str
    rows_read: int
    rows_loaded: int
    rows_rejected: int


def _to_python(frame: pd.DataFrame) -> list[tuple[Any, ...]]:
    """Rows as plain Python values, with every kind of missing value as None."""
    plain = frame.astype(object).where(frame.notna(), None)
    return list(plain.itertuples(index=False, name=None))


def load_file(
    connection: psycopg.Connection[Any], path: Path, *, max_reject_rate: float
) -> LoadResult:
    """Validate and upsert one file in a single transaction.

    Loading a file twice leaves the same rows. When two extracts contain the same post, the
    later extract wins, because view counts only grow.
    """
    content = path.read_bytes()
    try:
        result = validate(pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""]))
    except ContractError as error:
        raise ContractError(f"{path.name}: {error}") from error
    read = len(result.valid) + len(result.rejected)
    if len(result.rejected) > read * max_reject_rate:
        raise ContractError(
            f"{path.name}: {len(result.rejected)} of {read} rows are invalid. "
            f"Reasons: {result.rejected['reason'].value_counts().to_dict()}"
        )

    load_id = uuid4()
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute(_DDL)
        cursor.execute(
            "insert into raw.load_audit"
            " (load_id, source_file, file_sha256, rows_read, rows_loaded, rows_rejected)"
            " values (%s, %s, %s, %s, %s, %s)",
            (
                load_id,
                path.name,
                hashlib.sha256(content).hexdigest(),
                read,
                len(result.valid),
                len(result.rejected),
            ),
        )
        cursor.execute("create temporary table incoming (like raw.telegram_posts) on commit drop")
        names = ", ".join([*COLUMNS, "load_id"])
        with cursor.copy(f"copy incoming ({names}) from stdin") as copy:
            for row in _to_python(result.valid[COLUMNS]):
                copy.write_row((*row, load_id))
        updates = ", ".join(
            f"{name} = excluded.{name}"
            for name in [*COLUMNS, "load_id"]
            if name not in ("channel_id", "msg_id")
        )
        cursor.execute(
            f"insert into raw.telegram_posts ({names}) select {names} from incoming"
            f" on conflict (channel_id, msg_id) do update set {updates}"
            " where excluded.extracted_on >= telegram_posts.extracted_on"
        )
        for record in result.rejected.to_dict(orient="records"):
            reason = record.pop("reason")
            clean = {key: None if pd.isna(value) else value for key, value in record.items()}
            cursor.execute(
                "insert into raw.rejected_posts (load_id, reason, record) values (%s, %s, %s)",
                (load_id, reason, Jsonb(clean)),
            )
        # Explicit so that a second file can be loaded inside the same outer transaction.
        cursor.execute("drop table incoming")
    logger.info("%s: loaded %d, rejected %d", path.name, len(result.valid), len(result.rejected))
    return LoadResult(path.name, read, len(result.valid), len(result.rejected))


def load_detections(connection: psycopg.Connection[Any], path: Path) -> int:
    """Replace the detections with the contents of the file. Without a file the table is empty."""
    rows: list[tuple[Any, ...]] = []
    if path.exists():
        rows = _to_python(pd.read_csv(path))
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute(
            "create table if not exists raw.photo_detections ("
            " channel_name text not null, msg_id bigint not null, object_class text,"
            " confidence real check (confidence between 0 and 1), model text not null)"
        )
        cursor.execute("truncate raw.photo_detections")
        with cursor.copy(
            "copy raw.photo_detections (channel_name, msg_id, object_class, confidence, model)"
            " from stdin"
        ) as copy:
            for row in rows:
                copy.write_row(row)
    logger.info("Loaded %d photo detections", len(rows))
    return len(rows)
