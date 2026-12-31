import pandas as pd
import pytest

from medwarehouse.analysis import comparable, price_change


def make_prices(ratios: dict[str, float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "product_name": list(ratios),
            "price_ratio": list(ratios.values()),
            "states_pack_size": True,
            "has_conflicting_prices": False,
        }
    )


def test_ratio_is_a_geometric_mean():
    change = price_change(make_prices({"A 1KG": 2.0, "B 1KG": 0.5}), draws=200)
    assert change.ratio == pytest.approx(1.0)
    assert change.low <= 1.0 <= change.high


def test_interval_resamples_brands_not_products():
    """Five products repriced together are one observation, so they must not narrow the interval."""
    one_brand = make_prices({f"S26 {size}KG": 1.4 for size in range(5)} | {"NIDO 1KG": 1.0})
    change = price_change(one_brand, draws=2000)
    assert change.brands == 2
    assert change.low == pytest.approx(1.0)
    assert change.high == pytest.approx(1.4)


def test_comparable_drops_unclear_packs():
    prices = make_prices({"A 1KG": 1.1, "B": 8.0, "C 1KG": 1.2})
    prices.loc[1, "states_pack_size"] = False
    prices.loc[2, "has_conflicting_prices"] = True
    assert comparable(prices)["product_name"].tolist() == ["A 1KG"]


def test_no_products_is_an_error():
    with pytest.raises(ValueError, match="no products"):
        price_change(make_prices({}))
