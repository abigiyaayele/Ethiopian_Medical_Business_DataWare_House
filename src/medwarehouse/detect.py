"""Object detection on pharmacy photos, and a check of how far to trust it.

The detector is YOLOv8s trained on COCO, whose 80 everyday classes include "bottle" but nothing
like "medicine", "tin" or "carton".
"""

import logging
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

MODEL = "yolov8s"
MIN_CONFIDENCE = 0.25
COLUMNS = ["channel_name", "msg_id", "object_class", "confidence", "model"]


def detect(photos_dir: Path, weights: Path) -> pd.DataFrame:
    """Return one row per detected object, and one row without a class for a photo with none.

    Photos are stored as <channel>/<message id>.jpg, which links each one to its post.
    """
    try:
        from ultralytics import YOLO  # noqa: PLC0415  (optional dependency)
    except ImportError as error:
        raise RuntimeError("Detection is not installed: uv sync --extra vision") from error

    model = YOLO(str(weights))  # downloads the weights on first use
    rows: list[tuple[str, int, str | None, float | None, str]] = []
    for photo in sorted(photos_dir.glob("*/*.jpg")):
        channel, msg_id = photo.parent.name, int(photo.stem)
        boxes = model(str(photo), conf=MIN_CONFIDENCE, device="cpu", verbose=False)[0].boxes
        found: list[tuple[str | None, float | None]] = [
            (model.names[int(box.cls)], round(float(box.conf), 3)) for box in boxes
        ]
        rows.extend((channel, msg_id, *item, MODEL) for item in found or [(None, None)])
    logger.info("Scanned %d photos", len({row[:2] for row in rows}))
    return pd.DataFrame(rows, columns=COLUMNS)


@dataclass(frozen=True)
class Agreement:
    photos: int
    true_positives: int
    false_positives: int
    false_negatives: int

    @property
    def precision(self) -> float:
        return self.true_positives / (self.true_positives + self.false_positives)

    @property
    def recall(self) -> float:
        return self.true_positives / (self.true_positives + self.false_negatives)


def compare_with_labels(detections: pd.DataFrame, labels: pd.DataFrame) -> Agreement:
    """Compare "a bottle was detected" with labels made by eye, one row per distinct photo."""
    seen = detections.assign(found=detections["object_class"] == "bottle")
    found = seen.groupby("msg_id")["found"].any()
    actual = labels.set_index("msg_id")["shows_bottle"].astype(bool)
    if missing := sorted(set(actual.index) - set(found.index)):
        raise ValueError(f"labelled photos without detections: {missing}")
    predicted = found.loc[actual.index]
    return Agreement(
        photos=len(actual),
        true_positives=int((predicted & actual).sum()),
        false_positives=int((predicted & ~actual).sum()),
        false_negatives=int((~predicted & actual).sum()),
    )
