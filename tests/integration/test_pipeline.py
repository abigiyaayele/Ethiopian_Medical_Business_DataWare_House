"""End to end: the committed snapshot goes through the CLI into a fresh database."""

import shutil

import psycopg
import pytest
from typer.testing import CliRunner

from medwarehouse import cli
from tests.conftest import PROJECT_DIR

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def warehouse(settings):
    shutil.copytree(PROJECT_DIR / "data", settings.project_dir / "data")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(cli, "get_settings", lambda: settings)
        result = CliRunner().invoke(cli.app, ["run"])
    assert result.exit_code == 0, result.output
    with psycopg.connect(**settings.connection_args()) as connection:
        yield connection


def rows(connection, sql):
    return connection.execute(sql).fetchall()


def test_every_post_reaches_the_fact_table(warehouse):
    assert rows(warehouse, "select count(*) from marts.fct_posts") == [(6722,)]


def test_real_prices_are_extracted(warehouse):
    """Checked against the original post https://t.me/lobelia4cosmetics/9437."""
    found = rows(
        warehouse,
        """
        select products.product_name, offers.price_etb
        from marts.fct_product_offers as offers
        join marts.fct_posts as posts using (post_key)
        join marts.dim_product as products using (product_key)
        where posts.msg_id = 9437
        """,
    )
    assert found == [("CENTRUM ADULT 50+ 200 GUMMIES", 5700)]


def test_no_contact_details_are_stored(warehouse):
    pattern = r"(^|[^0-9])(\+?251|0)[ -]?9[0-9 -]{8,}[0-9]"
    assert rows(
        warehouse, f"select count(*) from raw.telegram_posts where message ~ '{pattern}'"
    ) == [(0,)]


def test_report_and_figures_are_written(warehouse, settings):
    text = (settings.reports_dir / "findings.md").read_text(encoding="utf-8")
    assert "Lobelia Pharmacy and Cosmetics" in text
    for name in ("price_change.png", "channel_activity.png"):
        assert f"figures/{name}" in text
        assert (settings.reports_dir / "figures" / name).stat().st_size > 10_000


def test_committed_report_is_current(warehouse, settings):
    """The findings in the repository must be the ones this code produces."""
    generated = (settings.reports_dir / "findings.md").read_text(encoding="utf-8")
    assert generated == (PROJECT_DIR / "reports/findings.md").read_text(encoding="utf-8")


def test_load_without_files_fails_clearly(settings, tmp_path):
    empty = settings.model_copy(update={"project_dir": tmp_path})
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(cli, "get_settings", lambda: empty)
        assert CliRunner().invoke(cli.app, ["load"]).exit_code == 1
