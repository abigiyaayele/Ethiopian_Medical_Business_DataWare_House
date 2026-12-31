"""Write the findings report and its figures. Every number comes from the marts."""

from pathlib import Path
from typing import Any

import matplotlib as mpl
import matplotlib.pyplot as plt
import pandas as pd
import psycopg
from matplotlib.axes import Axes
from matplotlib.ticker import StrMethodFormatter

from medwarehouse.analysis import PriceChange, comparable, price_change
from medwarehouse.config import Settings
from medwarehouse.detect import Agreement, compare_with_labels

INK, MUTED, GRID, SURFACE = "#191919", "#666666", "#e7e7e7", "#ffffff"
LIGHT_BLUE, BLUE = "#84b9f3", "#257de0"

COVERAGE = """
select
    channels.display_name as channel,
    channels.category,
    count(*) as posts,
    min(posts.posted_date) as first_post,
    max(posts.posted_date) as last_post,
    percentile_cont(0.5) within group (order by posts.views)::integer as median_views,
    round(100 * avg((posts.media_type = 'photo')::integer))::integer as photo_pct
from marts.fct_posts as posts
join marts.dim_channel as channels using (channel_id)
group by 1, 2
order by 3 desc
"""

PRICES = "select * from marts.mart_product_price_change order by price_ratio, product_name"

OFFERS = """
select
    dates.year,
    count(*) as offers,
    count(*) filter (where offers.product_key <> 'unnamed') as named_offers,
    count(distinct offers.product_key) filter (where offers.product_key <> 'unnamed') as products
from marts.fct_product_offers as offers
join marts.dim_date as dates on offers.posted_date = dates.date_day
group by 1
order by 1
"""

PROMOTED = """
select
    products.category,
    count(distinct (offers.product_key, offers.posted_date)) as offer_days,
    count(distinct offers.product_key) as products,
    percentile_cont(0.5) within group (order by offers.price_etb)::integer as median_price_etb
from marts.fct_product_offers as offers
join marts.dim_product as products using (product_key)
join marts.dim_date as dates on offers.posted_date = dates.date_day
where offers.product_key <> 'unnamed' and dates.year = 2024
group by 1
order by 2 desc
"""

MONTHLY = """
select display_name, month_start, posts from marts.mart_channel_monthly order by 1, 2
"""


def query(connection: psycopg.Connection[Any], sql: str) -> pd.DataFrame:
    # The SQL is always one of the constants above, never user input.
    cursor = connection.execute(sql)
    assert cursor.description is not None
    return pd.DataFrame(cursor.fetchall(), columns=[column.name for column in cursor.description])


def markdown_table(frame: pd.DataFrame) -> str:
    def cell(value: object) -> str:
        return f"{value:,}" if isinstance(value, int) and value > 9999 else str(value)

    header = "| " + " | ".join(str(name).replace("_", " ") for name in frame.columns) + " |"
    rule = "|" + " --- |" * len(frame.columns)
    rows = [
        "| " + " | ".join(map(cell, row)) + " |" for row in frame.itertuples(index=False, name=None)
    ]
    return "\n".join([header, rule, *rows])


def _clean(axis: Axes) -> None:
    axis.set_facecolor(SURFACE)
    for side in ("top", "right", "left"):
        axis.spines[side].set_visible(False)
    axis.spines["bottom"].set_color(GRID)
    axis.tick_params(colors=MUTED, length=0)
    axis.set_axisbelow(True)


def plot_prices(prices: pd.DataFrame, path: Path) -> None:
    """Each product's price in both years, joined by a line."""
    figure, axis = plt.subplots(figsize=(9, 0.36 * len(prices) + 1.6), facecolor=SURFACE)
    rows = range(len(prices))
    base = prices["base_price_etb"].astype(float)
    later = prices["comparison_price_etb"].astype(float)
    axis.hlines(rows, base, later, color=GRID, linewidth=2)
    axis.scatter(base, rows, s=60, color=LIGHT_BLUE, label="2022", zorder=3)
    axis.scatter(later, rows, s=60, color=BLUE, label="2024", zorder=3)
    for row, price, ratio in zip(rows, later, prices["price_ratio"].astype(float), strict=True):
        axis.annotate(
            f"{ratio - 1:+.0%}",
            (price, row),
            (9, 0),
            textcoords="offset points",
            va="center",
            color=MUTED,
            fontsize=9,
        )
    axis.set_yticks(list(rows), prices["product_name"], color=INK)
    axis.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    axis.set_xlabel("Median advertised price (birr)", color=MUTED)
    axis.set_xlim(left=0, right=float(max(base.max(), later.max())) * 1.12)
    axis.grid(axis="x", color=GRID, linewidth=0.8)
    axis.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, 1.08), ncols=2)
    _clean(axis)
    figure.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(figure)


def plot_activity(monthly: pd.DataFrame, path: Path) -> None:
    """Posts per month, one panel per channel on a shared scale."""
    names = sorted(monthly["display_name"].unique())
    figure, axes = plt.subplots(
        len(names),
        1,
        figsize=(9, 1.35 * len(names)),
        sharex=True,
        sharey=True,
        facecolor=SURFACE,
        squeeze=False,
    )
    for axis, name in zip(axes[:, 0], names, strict=True):
        rows = monthly[monthly["display_name"] == name]
        axis.bar(pd.to_datetime(rows["month_start"]), rows["posts"], width=25, color=BLUE)
        axis.set_title(name, loc="left", fontsize=10, color=INK)
        axis.grid(axis="y", color=GRID, linewidth=0.8)
        _clean(axis)
    figure.supylabel("Posts per month", color=MUTED, fontsize=10)
    figure.tight_layout()
    figure.savefig(path, dpi=160)
    plt.close(figure)


def _summary(change: PriceChange) -> str:
    return (
        f"{change.ratio - 1:+.0%} (95% interval {change.low - 1:+.0%} to {change.high - 1:+.0%}, "
        f"{change.products} products from {change.brands} brands)"
    )


def _photo_section(agreement: Agreement, photos: int) -> str:
    return f"""## Can object detection read the product photos?

Not well enough. YOLOv8s scanned {photos} pharmacy photos. On the {agreement.photos} distinct
images, its bottle detections were compared with labels made by eye (one annotator, no second
check):

- **Precision:** {agreement.precision:.0%}. When it reports a bottle, there almost always is one.
- **Recall:** {agreement.recall:.0%}. It misses about half of the bottles and jars.

The model was trained on everyday objects, so it has no class for a tin, a carton or a medicine,
and it calls some packs a suitcase or a parking meter. The post text identifies the product better.
Detections are stored for exploration and no other finding uses them. A useful model would need
labelled product photos or text recognition on the packs."""


def write(settings: Settings) -> Path:
    mpl.use("Agg")
    figures = settings.reports_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    with psycopg.connect(**settings.connection_args()) as connection:  # type: ignore[arg-type]
        coverage = query(connection, COVERAGE)
        prices = query(connection, PRICES)
        offers = query(connection, OFFERS)
        promoted = query(connection, PROMOTED)
        monthly = query(connection, MONTHLY)

    detections = pd.read_csv(settings.detections_file)
    agreement = compare_with_labels(detections, pd.read_csv(settings.photo_labels_file))
    photos = detections[["channel_name", "msg_id"]].drop_duplicates()

    same_pack = comparable(prices)
    strict = price_change(same_pack)
    every = price_change(prices)
    plot_prices(same_pack, figures / "price_change.png")
    plot_activity(monthly, figures / "channel_activity.png")

    path = settings.reports_dir / "findings.md"
    path.write_text(
        f"""# Findings

Generated by `medwarehouse report` from the marts. Do not edit by hand.

## How did pharmacy prices change between 2022 and 2024?

Advertised prices of the same packs changed by {_summary(strict)} from 2022 to 2024.
A Wilcoxon signed-rank test on brand averages gives p = {strict.p_value:.3g}.

![Price of each matched product in 2022 and 2024](figures/price_change.png)

This compares only products whose name states a size or count and that had one price per day.
Including all {every.products} products named in both years gives {_summary(every)}. That figure
is less reliable, because some names cover different pack sizes.

These are prices advertised by one Addis Ababa retailer of imported goods. They are not a
measure of national medicine prices, and the data does not say why prices rose.

### Offers behind the comparison

{markdown_table(offers)}

All stated prices come from Lobelia Pharmacy. The source has none of its posts from 2023, and until
mid-2022 most of them name the product only in the photo.

## What does the pharmacy advertise most?

Offer days in 2024 (a product counts once per day, however often it is posted).

{markdown_table(promoted)}

## What does each channel cover?

{markdown_table(coverage)}

Views are totals on the day of extraction, so older posts had longer to collect them. The source
has no subscriber counts. Median views therefore describe each channel and do not rank them.

![Posts per month in each channel](figures/channel_activity.png)

{_photo_section(agreement, len(photos))}
""",
        encoding="utf-8",
    )
    return path
