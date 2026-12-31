import psycopg
import pytest

from medwarehouse.contract import ContractError
from medwarehouse.load import load_file
from tests.conftest import make_frame, make_row

pytestmark = pytest.mark.integration


@pytest.fixture
def connection(settings):
    with psycopg.connect(**settings.connection_args()) as connection:
        # Open a transaction first, so that load_file only creates a savepoint inside it and the
        # rollback below undoes everything.
        connection.execute("select 1")
        yield connection
        connection.rollback()


def load(connection, tmp_path, *rows, max_reject_rate=0.5, name="posts.csv"):
    path = tmp_path / name
    make_frame(*rows).to_csv(path, index=False)
    return load_file(connection, path, max_reject_rate=max_reject_rate)


def one(connection, sql):
    return connection.execute(sql).fetchone()[0]


def test_loading_twice_does_not_duplicate_posts(connection, tmp_path):
    rows = [make_row(), make_row(msg_id="2", message=None)]
    load(connection, tmp_path, *rows)
    load(connection, tmp_path, *rows)
    assert one(connection, "select count(*) from raw.telegram_posts") == 2
    assert one(connection, "select count(*) from raw.load_audit") == 2
    assert one(connection, "select count(*) from raw.telegram_posts where message is null") == 1


def test_latest_extract_wins_in_any_load_order(connection, tmp_path):
    new = make_row(views="500", extracted_on="2024-07-01")
    load(connection, tmp_path, new)
    load(connection, tmp_path, make_row(views="100"))
    assert one(connection, "select views from raw.telegram_posts") == 500


def test_rejected_rows_are_kept_with_their_reason(connection, tmp_path):
    result = load(connection, tmp_path, make_row(), make_row(msg_id="2", views="-5"))
    assert (result.rows_loaded, result.rows_rejected) == (1, 1)
    assert "views" in one(connection, "select reason from raw.rejected_posts")
    assert one(connection, "select record ->> 'views' from raw.rejected_posts") == "-5"


def test_file_with_too_many_bad_rows_loads_nothing(connection, tmp_path):
    load(connection, tmp_path, make_row())
    bad = [make_row(msg_id=str(number), views="-5") for number in range(2, 5)]
    with pytest.raises(ContractError, match="3 of 4 rows are invalid"):
        load(connection, tmp_path, make_row(msg_id="9"), *bad)
    assert one(connection, "select count(*) from raw.telegram_posts") == 1


def test_amharic_text_survives_the_round_trip(connection, tmp_path):
    text = 'የጤና ወግ, "quoted"\nnew line\ttab \\ backslash'
    load(connection, tmp_path, make_row(message=text))
    assert one(connection, "select message from raw.telegram_posts") == text
