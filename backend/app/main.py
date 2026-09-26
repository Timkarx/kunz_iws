import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

import asyncpg
from fastapi import Depends, FastAPI, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateItemRequest(ApiModel):
    sku: str = Field(max_length=255)
    quantity: int = Field(default=1, ge=1)

    @field_validator("sku")
    @classmethod
    def require_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class InventoryItem(ApiModel):
    sku: str
    quantity: int


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is required")
    app.state.pool = await asyncpg.create_pool(database_url, min_size=1, max_size=5)
    try:
        yield
    finally:
        await app.state.pool.close()


def create_app(lifespan_context=lifespan) -> FastAPI:
    app = FastAPI(title="Donation Inventory API", lifespan=lifespan_context)

    async def app_pool() -> asyncpg.Pool:
        return app.state.pool

    @app.get("/api/healthz")
    async def healthcheck() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/items", response_model=list[InventoryItem])
    async def list_items(pool: Annotated[Any, Depends(app_pool)]) -> list[InventoryItem]:
        async with pool.acquire() as connection:
            rows = await connection.fetch("SELECT sku, quantity FROM inventory_items ORDER BY sku")
        return [InventoryItem.model_validate(dict(row)) for row in rows]

    @app.post("/api/items", response_model=InventoryItem, status_code=status.HTTP_201_CREATED)
    async def create_item(request: CreateItemRequest, pool: Annotated[Any, Depends(app_pool)]) -> InventoryItem:
        async with pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                INSERT INTO inventory_items (sku, quantity)
                VALUES ($1, $2)
                ON CONFLICT (sku) DO UPDATE
                SET quantity = inventory_items.quantity + EXCLUDED.quantity
                RETURNING sku, quantity
                """,
                request.sku,
                request.quantity,
            )
        return InventoryItem.model_validate(dict(row))

    @app.delete("/api/items/{sku}", response_model=InventoryItem)
    async def decrease_item_quantity(
        sku: str,
        pool: Annotated[Any, Depends(app_pool)],
        quantity: Annotated[int, Query(ge=1)] = 1,
    ) -> InventoryItem:
        async with pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                UPDATE inventory_items
                SET quantity = quantity - $2
                WHERE sku = $1 AND quantity >= $2
                RETURNING sku, quantity
                """,
                sku,
                quantity,
            )
            if row is None:
                exists = await connection.fetchval("SELECT 1 FROM inventory_items WHERE sku = $1", sku)
                if exists is None:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory SKU not found")
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Insufficient quantity")
        return InventoryItem.model_validate(dict(row))

    return app


app = create_app()
