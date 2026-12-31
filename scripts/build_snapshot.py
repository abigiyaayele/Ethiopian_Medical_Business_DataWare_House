"""Rebuild data/raw/posts from the CSV files first committed to this repository in June 2024.

Kept for lineage: it documents exactly how the published snapshot differs from the original
scrape. It drops 36 columns, removes contact details, and leaves everything else unchanged.
Run from the repository root: python scripts/build_snapshot.py
"""

import io
import subprocess
from pathlib import Path

import pandas as pd

from medwarehouse.contract import COLUMNS
from medwarehouse.privacy import redact

SOURCE_COMMIT = "22b3bd40"
SOURCE_DIR = "telegram_data_scrapper/output/data"
# The files do not record when they were scraped. Their newest post and the commit that added
# them are both dated 12 June 2024.
EXTRACTED_ON = "2024-06-12"
FILES = ["cheMed", "Doctorset", "EAHCI", "lobelia4cosmetics", "yetenaweg"]
RENAME = {
    "date": "posted_at",
    "number_forwards": "forwards",
    "number_replies": "replies",
    "forward_msg_from_peer_name": "forwarded_from",
}


def convert(content: bytes) -> pd.DataFrame:
    frame = pd.read_csv(io.BytesIO(content), low_memory=False).rename(columns=RENAME)
    frame["message"] = frame["message"].map(redact, na_action="ignore")
    frame["posted_at"] = pd.to_datetime(frame["posted_at"], utc=True).map(pd.Timestamp.isoformat)
    frame["is_forward"] = frame["is_forward"].astype(bool)
    frame["extracted_on"] = EXTRACTED_ON
    return frame[COLUMNS]


def main() -> None:
    target = Path("data/raw/posts")
    target.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        content = subprocess.run(
            ["git", "show", f"{SOURCE_COMMIT}:{SOURCE_DIR}/{name}.csv"],
            capture_output=True,
            check=True,
        ).stdout
        frame = convert(content)
        path = target / f"{frame['channel_name'].iloc[0]}.csv"
        frame.to_csv(path, index=False, lineterminator="\n")
        print(f"{path}: {len(frame)} posts")


if __name__ == "__main__":
    main()
