"""Read-only HTTP API over the marts. It never returns raw post text."""

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated, Any

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool, PoolTimeout
from pydantic import BaseModel

from medwarehouse import warehouse
from medwarehouse.config import get_settings


class Channel(BaseModel):
    channel_name: str
    display_name: str
    category: str
    description: str | None
    first_post_date: date
    last_post_date: date
    posts: int
    median_views: float


class MonthlyActivity(BaseModel):
    month_start: date
    posts: int
    photo_posts: int
    median_views: float


class Product(BaseModel):
    product_key: str
    product_name: str
    category: str
    offers: int
    last_offered: date
    latest_price_etb: int


class DailyPrice(BaseModel):
    posted_date: date
    lowest_price_etb: int
    highest_price_etb: int


class PriceHistory(BaseModel):
    product_name: str
    prices: list[DailyPrice]


class PriceChange(BaseModel):
    product_key: str
    product_name: str
    category: str
    base_price_etb: float
    comparison_price_etb: float
    price_ratio: float
    states_pack_size: bool
    has_conflicting_prices: bool


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    with ConnectionPool(
        kwargs=get_settings().connection_args(), min_size=1, max_size=5, timeout=5, open=False
    ) as pool:
        app.state.pool = pool
        yield


app = FastAPI(
    title="Ethiopian Medical Business Data Warehouse",
    description="Channels, advertised products and prices from public Telegram posts.",
    lifespan=_lifespan,
)


def _connection(request: Request) -> Iterator[psycopg.Connection[Any]]:
    with request.app.state.pool.connection() as connection:
        yield connection


Connection = Annotated[psycopg.Connection[Any], Depends(_connection)]


@app.exception_handler(PoolTimeout)
@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(psycopg.errors.UndefinedTable)
def _unavailable(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        {"detail": "The warehouse is not available. Has the pipeline run?"}, status_code=503
    )


@app.get("/health")
def health(connection: Connection) -> dict[str, str]:
    """Succeeds only when the database is reachable and the marts are built."""
    connection.execute("select 1 from marts.fct_posts limit 1")
    return {"status": "ok"}


@app.get("/channels", response_model=list[Channel])
def list_channels(connection: Connection) -> Any:
    return warehouse.channels(connection)


@app.get("/channels/{channel_name}/activity", response_model=list[MonthlyActivity])
def channel_activity(channel_name: str, connection: Connection) -> Any:
    rows = warehouse.channel_activity(connection, channel_name)
    if not rows:
        raise HTTPException(404, "Unknown channel")
    return rows


@app.get("/products", response_model=list[Product])
def list_products(
    connection: Connection,
    search: Annotated[str, Query(max_length=100, description="Part of the product name")] = "",
    category: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> Any:
    return warehouse.products(connection, search=search, category=category, limit=limit)


@app.get("/products/{product_key}/prices", response_model=PriceHistory)
def price_history(product_key: str, connection: Connection) -> Any:
    rows = warehouse.price_history(connection, product_key)
    if not rows:
        raise HTTPException(404, "Unknown product")
    return {"product_name": rows[0]["product_name"], "prices": rows}


@app.get("/price-changes", response_model=list[PriceChange])
def price_changes(
    connection: Connection,
    same_pack_only: Annotated[
        bool, Query(description="Leave out products whose pack size is unclear")
    ] = True,
) -> Any:
    """Median advertised price in 2022 and 2024 for products offered in both years."""
    return warehouse.price_changes(connection, same_pack_only=same_pack_only)
