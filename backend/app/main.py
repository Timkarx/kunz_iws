import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

import asyncpg
from fastapi import Depends, FastAPI, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateItemRequest(ApiModel):
    sku: str = Field(max_length=255)
    condition: str = Field(max_length=255)

    @field_validator("sku", "condition")
    @classmethod
    def require_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class InventoryItem(ApiModel):
    id: UUID
    sku: str
    condition: str
    created_at: datetime


async def get_pool() -> asyncpg.Pool:
    raise RuntimeError("Database pool dependency was not configured")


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
            rows = await connection.fetch(
                """
                SELECT id, sku, condition, created_at
                FROM inventory_items
                ORDER BY created_at DESC, id DESC
                """
            )
        return [InventoryItem.model_validate(dict(row)) for row in rows]

    @app.post("/api/items", response_model=InventoryItem, status_code=status.HTTP_201_CREATED)
    async def create_item(
        request: CreateItemRequest,
        pool: Annotated[Any, Depends(app_pool)],
    ) -> InventoryItem:
        async with pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                INSERT INTO inventory_items (sku, condition)
                VALUES ($1, $2)
                RETURNING id, sku, condition, created_at
                """,
                request.sku,
                request.condition,
            )
        return InventoryItem.model_validate(dict(row))

    @app.delete("/api/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_item(
        item_id: UUID,
        pool: Annotated[Any, Depends(app_pool)],
    ) -> Response:
        async with pool.acquire() as connection:
            result = await connection.execute("DELETE FROM inventory_items WHERE id = $1", item_id)
        if result != "DELETE 1":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return app


app = create_app()
