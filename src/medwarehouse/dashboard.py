"""Streamlit dashboard. Run with `medwarehouse dashboard`."""

import altair as alt
import pandas as pd
import psycopg
import streamlit as st

from medwarehouse import warehouse
from medwarehouse.analysis import comparable, price_change
from medwarehouse.config import get_settings

LIGHT_BLUE, BLUE = "#84b9f3", "#257de0"

st.set_page_config(page_title="Ethiopian medical business posts", layout="wide")
st.title("What Ethiopian medical businesses post on Telegram")

try:
    connection = psycopg.connect(**get_settings().connection_args())  # type: ignore[arg-type]
except psycopg.OperationalError:
    st.error("Cannot reach PostgreSQL. Start it with `make db`.")
    st.stop()

with connection:
    try:
        channels = pd.DataFrame(warehouse.channels(connection))
    except psycopg.errors.UndefinedTable:
        st.error("The warehouse is empty. Run `make pipeline` first.")
        st.stop()
    changes = pd.DataFrame(warehouse.price_changes(connection, same_pack_only=False))
    products = pd.DataFrame(warehouse.products(connection, limit=2000))

    same_pack = comparable(changes)
    change = price_change(same_pack)
    left, middle, right = st.columns(3)
    left.metric("Posts", f"{channels['posts'].sum():,}")
    middle.metric("Products named", f"{len(products):,}")
    right.metric(
        "Price change, 2022 to 2024",
        f"{change.ratio - 1:+.0%}",
        help=(
            f"95% interval {change.low - 1:+.0%} to {change.high - 1:+.0%}, from "
            f"{change.products} products of the same pack size at one retailer."
        ),
    )

    prices_tab, product_tab, channel_tab = st.tabs(["Price changes", "Product prices", "Channels"])

    with prices_tab:
        st.subheader("Advertised price of the same pack in 2022 and 2024")
        # A fixed order, because Vega drops a sort by value when layers are combined.
        order = same_pack["product_name"].tolist()  # largest increase first
        base = alt.Chart(same_pack).encode(
            y=alt.Y("product_name:N", sort=order, title=None, axis=alt.Axis(labelLimit=260)),
            tooltip=[
                alt.Tooltip("product_name", title="Product"),
                alt.Tooltip("base_price_etb", title="2022 (birr)", format=","),
                alt.Tooltip("comparison_price_etb", title="2024 (birr)", format=","),
                alt.Tooltip("price_ratio", title="Ratio", format=".2f"),
            ],
        )
        points = same_pack.melt(
            ["product_name"], ["base_price_etb", "comparison_price_etb"], "year", "price"
        ).replace({"base_price_etb": "2022", "comparison_price_etb": "2024"})
        lines = base.mark_rule(strokeWidth=2, color="#c2c2c2").encode(
            x="base_price_etb:Q", x2="comparison_price_etb:Q"
        )
        dots = (
            alt.Chart(points)
            .mark_circle(size=110, opacity=1)
            .encode(
                x=alt.X("price:Q", title="Median advertised price (birr)"),
                y=alt.Y("product_name:N", sort=order, title=None),
                color=alt.Color(
                    "year:N",
                    title=None,
                    scale=alt.Scale(domain=["2022", "2024"], range=[LIGHT_BLUE, BLUE]),
                    legend=alt.Legend(orient="top"),
                ),
                tooltip=["product_name", "year", alt.Tooltip("price", format=",")],
            )
        )
        st.altair_chart(lines + dots, width="stretch")
        st.caption(
            "Prices come from one Addis Ababa retailer of imported goods. They do not measure "
            "national medicine prices."
        )

    with product_tab:
        name: str = st.selectbox("Product", products["product_name"])
        key = products.loc[products["product_name"] == name, "product_key"].iloc[0]
        history = pd.DataFrame(warehouse.price_history(connection, key))
        st.altair_chart(
            alt.Chart(history)
            .mark_circle(size=80, color=BLUE, opacity=1)
            .encode(
                x=alt.X("posted_date:T", title=None, axis=alt.Axis(format="%b %Y")),
                y=alt.Y("highest_price_etb:Q", title="Advertised price (birr)"),
                tooltip=[
                    alt.Tooltip("posted_date:T", title="Date"),
                    alt.Tooltip("lowest_price_etb", title="Lowest (birr)", format=","),
                    alt.Tooltip("highest_price_etb", title="Highest (birr)", format=","),
                ],
            ),
            width="stretch",
        )
        if (history["lowest_price_etb"] != history["highest_price_etb"]).any():
            st.info("Some days have two prices, probably for two pack sizes under one name.")

    with channel_tab:
        selected: str = st.selectbox("Channel", channels["display_name"])
        channel_name = channels.loc[channels["display_name"] == selected, "channel_name"].iloc[0]
        activity = pd.DataFrame(warehouse.channel_activity(connection, channel_name))
        st.altair_chart(
            alt.Chart(activity)
            .mark_bar(color=BLUE)
            .encode(
                x=alt.X("yearmonth(month_start):T", title=None),
                y=alt.Y("posts:Q", title="Posts per month"),
                tooltip=[
                    alt.Tooltip("yearmonth(month_start):T", title="Month"),
                    alt.Tooltip("posts", title="Posts"),
                ],
            ),
            width="stretch",
        )
        st.dataframe(channels, hide_index=True, width="stretch")
