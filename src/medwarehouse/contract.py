"""The data contract between extraction and the warehouse."""

from dataclasses import dataclass

import pandas as pd
import pandera.pandas as pa

from medwarehouse.privacy import redact

COLUMNS = [
    "channel_id",
    "channel_name",
    "msg_id",
    "posted_at",
    "message",
    "views",
    "forwards",
    "replies",
    "is_forward",
    "forwarded_from",
    "media_type",
    "url",
    "extracted_on",
]

# Telegram opened to the public in August 2013, so an earlier post date is a parsing error.
_EARLIEST_POST = pd.Timestamp("2013-08-01", tz="UTC")

POSTS = pa.DataFrameSchema(
    {
        "channel_id": pa.Column("Int64", pa.Check.gt(0)),
        "channel_name": pa.Column(str, pa.Check.str_length(min_value=1)),
        "msg_id": pa.Column("Int64", pa.Check.gt(0)),
        "posted_at": pa.Column(pd.DatetimeTZDtype(tz="UTC"), pa.Check.ge(_EARLIEST_POST)),
        "message": pa.Column(
            object,
            pa.Check(lambda s: s.map(lambda text: redact(text) == text), name="contact_details"),
            nullable=True,
        ),
        "views": pa.Column("Int64", pa.Check.ge(0)),
        "forwards": pa.Column("Int64", pa.Check.ge(0)),
        "replies": pa.Column("Int64", pa.Check.ge(0)),
        "is_forward": pa.Column("boolean"),
        "forwarded_from": pa.Column(object, nullable=True),
        "media_type": pa.Column(object, nullable=True),
        "url": pa.Column(object, nullable=True),
        "extracted_on": pa.Column("datetime64[ns]"),
    },
    checks=[
        pa.Check(
            lambda df: ~df.duplicated(["channel_id", "msg_id"]),
            name="duplicate_post",
        ),
        pa.Check(
            lambda df: df["posted_at"].dt.tz_localize(None).dt.normalize() <= df["extracted_on"],
            name="posted_after_extraction",
        ),
    ],
    strict=True,
)


class ContractError(ValueError):
    """The file as a whole does not match the contract."""


@dataclass(frozen=True)
class ValidationResult:
    valid: pd.DataFrame
    rejected: pd.DataFrame  # the original values plus a `reason` column


def _parse(raw: pd.DataFrame) -> pd.DataFrame:
    """Convert text columns to typed ones. Unparseable values become null and fail the schema."""
    parsed = raw.astype(object).where(raw.notna(), None)
    for column in ("channel_id", "msg_id", "views", "forwards", "replies"):
        numbers = pd.to_numeric(raw[column], errors="coerce")
        parsed[column] = numbers.where(numbers % 1 == 0).astype("Int64")
    parsed["posted_at"] = pd.to_datetime(
        raw["posted_at"], errors="coerce", utc=True, format="ISO8601"
    ).astype("datetime64[ns, UTC]")
    parsed["extracted_on"] = pd.to_datetime(
        raw["extracted_on"], errors="coerce", format="%Y-%m-%d"
    ).astype("datetime64[ns]")
    parsed["is_forward"] = (
        raw["is_forward"].str.lower().map({"true": True, "false": False}).astype("boolean")
    )
    parsed["channel_name"] = raw["channel_name"].fillna("").astype(str)
    return parsed


def validate(raw: pd.DataFrame) -> ValidationResult:
    """Split an all-text frame into rows that meet the contract and rows that do not."""
    if list(raw.columns) != COLUMNS:
        missing = sorted(set(COLUMNS) - set(raw.columns))
        extra = sorted(set(raw.columns) - set(COLUMNS))
        raise ContractError(f"unexpected columns: missing={missing}, extra={extra}")
    if raw.empty:
        raise ContractError("file has no rows")

    raw = raw.reset_index(drop=True)
    parsed = _parse(raw)
    try:
        return ValidationResult(POSTS.validate(parsed, lazy=True), raw.head(0).assign(reason=""))
    except pa.errors.SchemaErrors as error:
        cases = error.failure_cases
        if cases["index"].isna().any():
            raise ContractError(f"contract failure:\n{cases}") from error
        labels = cases["column"].fillna("row").astype(str) + ": " + cases["check"].astype(str)
        reasons = labels.groupby(cases["index"].astype(int)).agg(
            lambda values: "; ".join(sorted(set(values)))
        )
    bad = parsed.index.isin(reasons.index)
    rejected = raw[bad].assign(reason=reasons)
    # Never store contact details, even for a row that was rejected because it contained them.
    rejected["message"] = rejected["message"].map(redact, na_action="ignore")
    return ValidationResult(parsed[~bad].reset_index(drop=True), rejected)
