import pandas as pd
import pytest

from medwarehouse.contract import ContractError, validate
from tests.conftest import PROJECT_DIR, make_frame, make_row


def test_valid_rows_are_typed():
    result = validate(make_frame(make_row(message=None, is_forward="True")))
    row = result.valid.iloc[0]
    assert result.rejected.empty
    assert row["views"] == 100
    assert row["is_forward"]
    assert row["message"] is None
    assert row["posted_at"] == pd.Timestamp("2024-06-01 08:00", tz="UTC")


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"views": "-1"}, "views"),
        ({"views": "1.5"}, "views"),
        ({"views": "many"}, "views"),
        ({"msg_id": None}, "msg_id"),
        ({"posted_at": "not a date"}, "posted_at"),
        ({"posted_at": "1999-01-01T00:00:00+00:00"}, "posted_at"),
        ({"is_forward": "maybe"}, "is_forward"),
        ({"channel_name": None}, "channel_name"),
        ({"posted_at": "2024-07-01T00:00:00+00:00"}, "posted_after_extraction"),
    ],
)
def test_bad_rows_are_rejected_with_a_reason(changes, reason):
    result = validate(make_frame(make_row(), make_row(msg_id="2") | changes))
    assert len(result.valid) == 1
    assert len(result.rejected) == 1
    assert reason in result.rejected["reason"].iloc[0]


def test_duplicate_posts_are_rejected_once():
    result = validate(make_frame(make_row(), make_row(), make_row(msg_id="2")))
    assert result.valid["msg_id"].tolist() == [1, 2]
    assert "duplicate_post" in result.rejected["reason"].iloc[0]


def test_unredacted_contact_details_are_rejected_and_not_kept():
    result = validate(make_frame(make_row(message="call 0911000000"), make_row(msg_id="2")))
    assert "contact_details" in result.rejected["reason"].iloc[0]
    assert result.rejected["message"].iloc[0] == "call [phone]"


def test_missing_text_is_not_filled_from_the_previous_post():
    """Regression: the first version forward-filled, so photo posts got another post's text."""
    result = validate(make_frame(make_row(), make_row(msg_id="2", message=None)))
    assert result.valid["message"].iloc[1] is None


def test_wrong_columns_stop_the_load():
    with pytest.raises(ContractError, match="missing=\\['views'\\]"):
        validate(make_frame(make_row()).drop(columns="views"))


def test_empty_file_stops_the_load():
    with pytest.raises(ContractError, match="no rows"):
        validate(make_frame())


def test_committed_snapshot_meets_the_contract():
    files = sorted((PROJECT_DIR / "data/raw/posts").glob("*.csv"))
    results = [
        validate(pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""]))
        for path in files
    ]
    assert len(files) == 5
    assert sum(len(result.valid) for result in results) == 6722
    assert all(result.rejected.empty for result in results)
