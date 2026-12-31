"""Statistics behind the price comparison."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats


@dataclass(frozen=True)
class PriceChange:
    products: int
    brands: int
    ratio: float  # geometric mean of comparison price / base price
    low: float
    high: float
    p_value: float


def comparable(prices: pd.DataFrame) -> pd.DataFrame:
    """Products known to be the same pack in both years."""
    return prices[prices["states_pack_size"] & ~prices["has_conflicting_prices"]]


def price_change(prices: pd.DataFrame, *, draws: int = 10_000, seed: int = 42) -> PriceChange:
    """Average like-for-like price ratio with a 95% interval.

    The pharmacy reprices a brand's products together (every 1.8 kg S-26 tin moved from 3,500 to
    5,000 birr), so products are not independent. The bootstrap therefore resamples brands, and
    the signed-rank test uses one average per brand.
    """
    if prices.empty:
        raise ValueError("no products to compare")
    logs = np.log(prices["price_ratio"].astype(float))
    brand = prices["product_name"].str.split().str[0]
    groups = logs.groupby(brand).agg(["sum", "size", "mean"])

    generator = np.random.default_rng(seed)
    picks = generator.integers(0, len(groups), size=(draws, len(groups)))
    totals = groups["sum"].to_numpy()[picks].sum(axis=1)
    counts = groups["size"].to_numpy()[picks].sum(axis=1)
    low, high = np.quantile(totals / counts, [0.025, 0.975])
    return PriceChange(
        products=len(prices),
        brands=len(groups),
        ratio=float(np.exp(logs.mean())),
        low=float(np.exp(low)),
        high=float(np.exp(high)),
        p_value=float(stats.wilcoxon(groups["mean"]).pvalue),
    )
