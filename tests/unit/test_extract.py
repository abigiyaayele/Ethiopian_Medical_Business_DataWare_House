from datetime import UTC, date, datetime
from types import SimpleNamespace

import pandas as pd
import pytest

from medwarehouse.config import Settings
from medwarehouse.contract import validate
from medwarehouse.extract import extract_channel, to_row, write_rows

CHANNEL = SimpleNamespace(id=10, username="shop")


def fake_message(**changes):
    fields = {
        "id": 5,
        "date": datetime(2024, 6, 1, 8, tzinfo=UTC),
        "message": "Zinc\nPrice 900 birr\ncall 0911000000",
        "views": 12,
        "forwards": None,
        "replies": None,
        "forward": None,
        "media": None,
    }
    return SimpleNamespace(**fields | changes)


def test_row_follows_the_contract_and_has_no_contact_details(tmp_path):
    path = tmp_path / "landing" / "shop.csv"
    write_rows([to_row(fake_message(), CHANNEL, date(2024, 6, 2))], path)
    result = validate(pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""]))
    assert result.rejected.empty
    assert result.valid["message"].iloc[0].endswith("call [phone]")
    assert result.valid["forwards"].iloc[0] == 0


def test_forward_from_a_person_does_not_name_them():
    person = SimpleNamespace(chat=None, sender=SimpleNamespace(username="private_person"))
    row = to_row(fake_message(forward=person), CHANNEL, date(2024, 6, 2))
    assert row["is_forward"]
    assert "private_person" not in map(str, row.values())


def test_forward_from_a_channel_is_recorded():
    source = SimpleNamespace(chat=SimpleNamespace(username="EMA_Ethiopia"))
    row = to_row(fake_message(forward=source), CHANNEL, date(2024, 6, 2))
    assert row["forwarded_from"] == "EMA_Ethiopia"


def test_missing_credentials_are_explained():
    pytest.importorskip("telethon")
    settings = Settings(_env_file=None, telegram_api_id="", telegram_api_hash="")
    with pytest.raises(RuntimeError, match="TELEGRAM_API_ID"):
        extract_channel(settings, "shop", since=None, limit=None)
