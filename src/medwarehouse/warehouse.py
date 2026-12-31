"""Read access to the marts, shared by the API and the dashboard."""

from typing import Any, LiteralString

import psycopg
from psycopg.rows import dict_row

Row = dict[str, Any]

_CHANNELS: LiteralString = """
select
    channels.channel_name,
    channels.display_name,
    channels.category,
    channels.description,
    channels.first_post_date,
    channels.last_post_date,
    count(*) as posts,
    percentile_cont(0.5) within group (order by posts.views) as median_views
from marts.dim_channel as channels
join marts.fct_posts as posts using (channel_id)
group by 1, 2, 3, 4, 5, 6
order by posts desc
"""

_ACTIVITY: LiteralString = """
select monthly.month_start, monthly.posts, monthly.photo_posts, monthly.median_views
from marts.mart_channel_monthly as monthly
join marts.dim_channel as channels using (channel_id)
where channels.channel_name = %(channel_name)s
order by 1
"""

_PRODUCTS: LiteralString = """
select
    products.product_key,
    products.product_name,
    products.category,
    count(*) as offers,
    max(offers.posted_date) as last_offered,
    (array_agg(offers.price_etb order by offers.posted_date desc, offers.post_key))[1]
        as latest_price_etb
from marts.dim_product as products
join marts.fct_product_offers as offers using (product_key)
where products.product_key <> 'unnamed'
    and (%(category)s::text is null or products.category = %(category)s)
    and strpos(products.product_name, upper(%(search)s)) > 0
group by 1, 2, 3
order by offers desc, products.product_name
limit %(limit)s
"""

_PRICE_HISTORY: LiteralString = """
select
    products.product_name,
    offers.posted_date,
    min(offers.price_etb) as lowest_price_etb,
    max(offers.price_etb) as highest_price_etb
from marts.fct_product_offers as offers
join marts.dim_product as products using (product_key)
where products.product_key = %(product_key)s and products.product_key <> 'unnamed'
group by 1, 2
order by 2
"""

_PRICE_CHANGES: LiteralString = """
select
    product_key,
    product_name,
    category,
    base_price_etb,
    comparison_price_etb,
    price_ratio,
    states_pack_size,
    has_conflicting_prices
from marts.mart_product_price_change
where not %(same_pack_only)s or (states_pack_size and not has_conflicting_prices)
order by price_ratio desc, product_name
"""


def _fetch(connection: psycopg.Connection[Any], sql: LiteralString, **parameters: Any) -> list[Row]:
    with connection.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(sql, parameters).fetchall()


def channels(connection: psycopg.Connection[Any]) -> list[Row]:
    return _fetch(connection, _CHANNELS)


def channel_activity(connection: psycopg.Connection[Any], channel_name: str) -> list[Row]:
    return _fetch(connection, _ACTIVITY, channel_name=channel_name)


def products(
    connection: psycopg.Connection[Any],
    *,
    search: str = "",
    category: str | None = None,
    limit: int = 50,
) -> list[Row]:
    return _fetch(connection, _PRODUCTS, search=search, category=category, limit=limit)


def price_history(connection: psycopg.Connection[Any], product_key: str) -> list[Row]:
    return _fetch(connection, _PRICE_HISTORY, product_key=product_key)


def price_changes(connection: psycopg.Connection[Any], *, same_pack_only: bool) -> list[Row]:
    return _fetch(connection, _PRICE_CHANGES, same_pack_only=same_pack_only)
