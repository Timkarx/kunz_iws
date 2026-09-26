import os
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

import asyncpg
from fastapi import Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ItemType(ApiModel):
    id: UUID
    slug: str
    name: str
    parent_id: UUID | None
    attributes: list[dict[str, Any]]
    aliases: list[str]


class StockLot(ApiModel):
    id: UUID
    item_type_id: UUID
    item_type_name: str
    label: str
    sku: str | None
    quantity: int
    attributes: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class CreateStockLotRequest(ApiModel):
    item_type_id: UUID
    label: str = Field(max_length=255)
    sku: str | None = Field(default=None, max_length=255)
    quantity: int = Field(default=1, ge=1)
    attributes: dict[str, Any] = Field(default_factory=dict)

    @field_validator("label")
    @classmethod
    def require_label(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("sku")
    @classmethod
    def normalize_sku(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class AdjustStockLotRequest(ApiModel):
    delta: int
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("delta")
    @classmethod
    def require_nonzero_delta(cls, value: int) -> int:
        if value == 0:
            raise ValueError("must not be zero")
        return value


async def init_connection(connection: asyncpg.Connection) -> None:
    await connection.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is required")
    app.state.pool = await asyncpg.create_pool(database_url, min_size=1, max_size=5, init=init_connection)
    try:
        yield
    finally:
        await app.state.pool.close()


def stock_lot_from_row(row: asyncpg.Record | dict[str, Any]) -> StockLot:
    return StockLot.model_validate(dict(row))


def create_app(lifespan_context=lifespan) -> FastAPI:
    app = FastAPI(title="Donation Inventory API", lifespan=lifespan_context)

    async def app_pool() -> asyncpg.Pool:
        return app.state.pool

    @app.get("/api/healthz")
    async def healthcheck() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/item-types", response_model=list[ItemType])
    async def list_item_types(pool: Annotated[Any, Depends(app_pool)]) -> list[ItemType]:
        async with pool.acquire() as connection:
            rows = await connection.fetch(
                """
                SELECT item_types.id, item_types.slug, item_types.name, item_types.parent_id, item_types.attributes,
                    COALESCE(array_agg(item_type_aliases.alias ORDER BY item_type_aliases.alias)
                        FILTER (WHERE item_type_aliases.alias IS NOT NULL), '{}') AS aliases
                FROM item_types
                LEFT JOIN item_type_aliases ON item_type_aliases.item_type_id = item_types.id
                GROUP BY item_types.id
                ORDER BY item_types.parent_id NULLS FIRST, item_types.name
                """
            )
        return [ItemType.model_validate(dict(row)) for row in rows]

    @app.get("/api/stock-lots", response_model=list[StockLot])
    async def list_stock_lots(pool: Annotated[Any, Depends(app_pool)]) -> list[StockLot]:
        async with pool.acquire() as connection:
            rows = await connection.fetch(
                """
                SELECT stock_lots.id, stock_lots.item_type_id, item_types.name AS item_type_name,
                    stock_lots.label, stock_lots.sku, stock_lots.quantity, stock_lots.attributes,
                    stock_lots.created_at, stock_lots.updated_at
                FROM stock_lots
                JOIN item_types ON item_types.id = stock_lots.item_type_id
                ORDER BY item_types.name, stock_lots.label
                """
            )
        return [stock_lot_from_row(row) for row in rows]

    @app.post("/api/stock-lots", response_model=StockLot, status_code=status.HTTP_201_CREATED)
    async def create_stock_lot(
        request: CreateStockLotRequest,
        pool: Annotated[Any, Depends(app_pool)],
    ) -> StockLot:
        async with pool.acquire() as connection:
            async with connection.transaction():
                type_name = await connection.fetchval("SELECT name FROM item_types WHERE id = $1", request.item_type_id)
                if type_name is None:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item type not found")
                row = await connection.fetchrow(
                    """
                    INSERT INTO stock_lots (item_type_id, label, sku, quantity, attributes)
                    VALUES ($1, $2, $3, $4, $5)
                    RETURNING id, item_type_id, label, sku, quantity, attributes, created_at, updated_at
                    """,
                    request.item_type_id,
                    request.label,
                    request.sku,
                    request.quantity,
                    request.attributes,
                )
                await connection.execute(
                    "INSERT INTO stock_adjustments (stock_lot_id, delta, reason) VALUES ($1, $2, $3)",
                    row["id"], request.quantity, "Initial intake",
                )
        return stock_lot_from_row({**dict(row), "item_type_name": type_name})

    @app.post("/api/stock-lots/{stock_lot_id}/adjustments", response_model=StockLot)
    async def adjust_stock_lot(
        stock_lot_id: UUID,
        request: AdjustStockLotRequest,
        pool: Annotated[Any, Depends(app_pool)],
    ) -> StockLot:
        async with pool.acquire() as connection:
            async with connection.transaction():
                row = await connection.fetchrow(
                    """
                    UPDATE stock_lots
                    SET quantity = quantity + $2, updated_at = now()
                    WHERE id = $1 AND quantity + $2 >= 0
                    RETURNING id, item_type_id, label, sku, quantity, attributes, created_at, updated_at
                    """,
                    stock_lot_id, request.delta,
                )
                if row is None:
                    exists = await connection.fetchval("SELECT 1 FROM stock_lots WHERE id = $1", stock_lot_id)
                    if exists is None:
                        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stock lot not found")
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Insufficient quantity")
                await connection.execute(
                    "INSERT INTO stock_adjustments (stock_lot_id, delta, reason) VALUES ($1, $2, $3)",
                    stock_lot_id, request.delta, request.reason,
                )
                type_name = await connection.fetchval("SELECT name FROM item_types WHERE id = $1", row["item_type_id"])
        return stock_lot_from_row({**dict(row), "item_type_name": type_name})

    return app


app = create_app()
