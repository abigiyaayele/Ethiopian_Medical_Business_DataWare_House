import pytest
from fastapi.testclient import TestClient

from medwarehouse import api

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def client(warehouse_settings):
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(api, "get_settings", lambda: warehouse_settings)
        with TestClient(api.app) as client:
            yield client


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_channels_cover_every_post(client):
    channels = client.get("/channels").json()
    assert len(channels) == 5
    assert sum(channel["posts"] for channel in channels) == 6722


def test_channel_activity_adds_up(client):
    months = client.get("/channels/CheMed123/activity").json()
    assert sum(month["posts"] for month in months) == 72


def test_product_search_then_price_history(client):
    found = client.get("/products", params={"search": "nido usa 2.2kg"}).json()
    assert [product["product_name"] for product in found] == ["NIDO USA 2.2KG"]
    history = client.get(f"/products/{found[0]['product_key']}/prices").json()
    assert history["product_name"] == "NIDO USA 2.2KG"
    dates = [price["posted_date"] for price in history["prices"]]
    assert dates == sorted(dates)
    assert history["prices"][-1]["highest_price_etb"] == found[0]["latest_price_etb"]


def test_search_text_is_not_sql_or_a_wildcard(client):
    for text in ("%", "'; drop table marts.fct_posts; --"):
        assert client.get("/products", params={"search": text}).json() == []
    assert client.get("/health").status_code == 200


def test_products_filter_by_category(client):
    found = client.get("/products", params={"category": "medicine"}).json()
    assert found
    assert {product["category"] for product in found} == {"medicine"}


def test_price_changes_leave_out_unclear_packs_by_default(client):
    strict = client.get("/price-changes").json()
    every = client.get("/price-changes", params={"same_pack_only": False}).json()
    assert 0 < len(strict) < len(every)
    assert "GLUCERNA" not in {row["product_name"] for row in strict}


@pytest.mark.parametrize("path", ["/products/nope/prices", "/channels/nope/activity"])
def test_unknown_ids_are_404(client, path):
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("limit", [0, 501, "many"])
def test_invalid_limit_is_422(client, limit):
    assert client.get("/products", params={"limit": limit}).status_code == 422


def test_empty_database_is_503(settings, monkeypatch):
    monkeypatch.setattr(api, "get_settings", lambda: settings)
    with TestClient(api.app) as client:
        assert client.get("/health").status_code == 503
