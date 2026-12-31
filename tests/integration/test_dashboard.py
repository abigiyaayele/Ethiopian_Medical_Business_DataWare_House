from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from medwarehouse import config

pytestmark = pytest.mark.integration
SCRIPT = Path(config.__file__).with_name("dashboard.py")


def test_dashboard_shows_the_warehouse(warehouse_settings, monkeypatch):
    monkeypatch.setattr(config, "get_settings", lambda: warehouse_settings)
    app = AppTest.from_file(str(SCRIPT), default_timeout=30).run()
    assert not app.exception
    assert app.metric[0].value == "6,722"

    app.selectbox[0].select("NIDO USA 2.2KG").run()
    assert not app.exception


def test_empty_database_explains_what_to_run(settings, monkeypatch):
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    app = AppTest.from_file(str(SCRIPT), default_timeout=30).run()
    assert not app.exception
    assert "make pipeline" in app.error[0].value
