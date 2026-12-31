from pathlib import Path

import pandas as pd

from medwarehouse.contract import COLUMNS

PROJECT_DIR = Path(__file__).parents[1]


def make_row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "channel_id": "10",
        "channel_name": "lobelia4cosmetics",
        "msg_id": "1",
        "posted_at": "2024-06-01T08:00:00+00:00",
        "message": "Ensure 850 GM\nPrice 3500 birr",
        "views": "100",
        "forwards": "0",
        "replies": "0",
        "is_forward": "False",
        "forwarded_from": None,
        "media_type": "MessageMediaPhoto",
        "url": None,
        "extracted_on": "2024-06-12",
    }
    assert set(changes) <= set(row)
    return row | changes


def make_frame(*rows: dict[str, object]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=COLUMNS, dtype=object)
