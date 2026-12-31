import pandas as pd
import pytest

from medwarehouse.detect import compare_with_labels


def make_detections(*rows):
    return pd.DataFrame(rows, columns=["msg_id", "object_class"])


def test_agreement_counts_photos_not_boxes():
    detections = make_detections(
        (1, "bottle"), (1, "bottle"), (2, "bottle"), (3, "cup"), (4, None), (5, "bottle")
    )
    labels = pd.DataFrame({"msg_id": [1, 2, 3, 4], "shows_bottle": [1, 0, 1, 0]})
    result = compare_with_labels(detections, labels)
    assert (result.photos, result.true_positives) == (4, 1)
    assert (result.false_positives, result.false_negatives) == (1, 1)
    assert (result.precision, result.recall) == (0.5, 0.5)


def test_labelled_photo_that_was_never_scanned_is_an_error():
    labels = pd.DataFrame({"msg_id": [1, 2], "shows_bottle": [1, 0]})
    with pytest.raises(ValueError, match=r"\[2\]"):
        compare_with_labels(make_detections((1, "bottle")), labels)
