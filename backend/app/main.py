import json
import os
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


class Location(ApiModel):
    id: UUID
    code: str
    name: str
    parent_id: UUID | None


class InventoryRecord(ApiModel):
    id: UUID
    sku: str
    item_type_id: UUID
    item_type_name: str
    label: str
    location_id: UUID
    location_name: str
    attributes: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class Item(InventoryRecord):
    quantity: int


class Asset(InventoryRecord):
    rfid_tag: str | None
    serial_number: str | None
    status: str


class CreateRecordRequest(ApiModel):
    item_type_id: UUID
    location_id: UUID
    label: str = Field(max_length=255)
    attributes: dict[str, Any] = Field(default_factory=dict)

    @field_validator("label")
    @classmethod
    def require_label(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class CreateItemRequest(CreateRecordRequest):
    quantity: int = Field(default=1, ge=1)


class CreateAssetRequest(CreateRecordRequest):
    rfid_tag: str | None = Field(default=None, max_length=255)
    serial_number: str | None = Field(default=None, max_length=255)

    @field_validator("rfid_tag", "serial_number")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class AdjustItemRequest(ApiModel):
    delta: int
    reason: str | None = Field(default=None, max_length=255)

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


ITEM_COLUMNS = """
    inventory_records.id, inventory_records.sku, inventory_records.item_type_id,
    item_types.name AS item_type_name, inventory_records.label,
    inventory_records.location_id, locations.name AS location_name,
    inventory_records.attributes, inventory_records.created_at, inventory_records.updated_at,
    items.quantity
"""
ASSET_COLUMNS = """
    inventory_records.id, inventory_records.sku, inventory_records.item_type_id,
    item_types.name AS item_type_name, inventory_records.label,
    inventory_records.location_id, locations.name AS location_name,
    inventory_records.attributes, inventory_records.created_at, inventory_records.updated_at,
    assets.rfid_tag, assets.serial_number, assets.status
"""


def create_app(lifespan_context=lifespan) -> FastAPI:
    app = FastAPI(title="Donation Inventory API", lifespan=lifespan_context)

    async def app_pool() -> asyncpg.Pool:
        return app.state.pool

    async def validate_references(connection: Any, request: CreateRecordRequest) -> None:
        if await connection.fetchval("SELECT 1 FROM item_types WHERE id = $1", request.item_type_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item type not found")
        if await connection.fetchval("SELECT 1 FROM locations WHERE id = $1", request.location_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found")

    @app.get("/api/healthz")
    async def healthcheck() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/item-types", response_model=list[ItemType])
    async def list_item_types(pool: Annotated[Any, Depends(app_pool)]) -> list[ItemType]:
        async with pool.acquire() as connection:
            rows = await connection.fetch("""
                SELECT item_types.id, item_types.slug, item_types.name, item_types.parent_id, item_types.attributes,
                    COALESCE(array_agg(item_type_aliases.alias ORDER BY item_type_aliases.alias)
                        FILTER (WHERE item_type_aliases.alias IS NOT NULL), '{}') AS aliases
                FROM item_types LEFT JOIN item_type_aliases ON item_type_aliases.item_type_id = item_types.id
                GROUP BY item_types.id ORDER BY item_types.parent_id NULLS FIRST, item_types.name
            """)
        return [ItemType.model_validate(dict(row)) for row in rows]

    @app.get("/api/locations", response_model=list[Location])
    async def list_locations(pool: Annotated[Any, Depends(app_pool)]) -> list[Location]:
        async with pool.acquire() as connection:
            rows = await connection.fetch("SELECT id, code, name, parent_id FROM locations ORDER BY name")
        return [Location.model_validate(dict(row)) for row in rows]

    @app.get("/api/items", response_model=list[Item])
    async def list_items(pool: Annotated[Any, Depends(app_pool)]) -> list[Item]:
        async with pool.acquire() as connection:
            rows = await connection.fetch(f"SELECT {ITEM_COLUMNS} FROM inventory_records JOIN items ON items.inventory_record_id = inventory_records.id JOIN item_types ON item_types.id = inventory_records.item_type_id JOIN locations ON locations.id = inventory_records.location_id WHERE inventory_records.record_kind = 'ITEM' ORDER BY item_types.name, inventory_records.label")
        return [Item.model_validate(dict(row)) for row in rows]

    @app.get("/api/assets", response_model=list[Asset])
    async def list_assets(pool: Annotated[Any, Depends(app_pool)]) -> list[Asset]:
        async with pool.acquire() as connection:
            rows = await connection.fetch(f"SELECT {ASSET_COLUMNS} FROM inventory_records JOIN assets ON assets.inventory_record_id = inventory_records.id JOIN item_types ON item_types.id = inventory_records.item_type_id JOIN locations ON locations.id = inventory_records.location_id WHERE inventory_records.record_kind = 'ASSET' ORDER BY item_types.name, inventory_records.label")
        return [Asset.model_validate(dict(row)) for row in rows]

    @app.post("/api/items", response_model=Item, status_code=status.HTTP_201_CREATED)
    async def create_item(request: CreateItemRequest, pool: Annotated[Any, Depends(app_pool)]) -> Item:
        async with pool.acquire() as connection:
            async with connection.transaction():
                await validate_references(connection, request)
                record = await connection.fetchrow("""
                    INSERT INTO inventory_records (sku, record_kind, item_type_id, label, location_id, attributes)
                    VALUES ('ITM-' || lpad(nextval('inventory_sku_sequence')::text, 6, '0'), 'ITEM', $1, $2, $3, $4)
                    RETURNING id
                """, request.item_type_id, request.label, request.location_id, request.attributes)
                await connection.execute("INSERT INTO items (inventory_record_id, quantity) VALUES ($1, $2)", record["id"], request.quantity)
                await connection.execute("INSERT INTO item_adjustments (item_record_id, delta, reason) VALUES ($1, $2, 'Initial intake')", record["id"], request.quantity)
                row = await connection.fetchrow(f"SELECT {ITEM_COLUMNS} FROM inventory_records JOIN items ON items.inventory_record_id = inventory_records.id JOIN item_types ON item_types.id = inventory_records.item_type_id JOIN locations ON locations.id = inventory_records.location_id WHERE inventory_records.id = $1", record["id"])
        return Item.model_validate(dict(row))

    @app.post("/api/assets", response_model=Asset, status_code=status.HTTP_201_CREATED)
    async def create_asset(request: CreateAssetRequest, pool: Annotated[Any, Depends(app_pool)]) -> Asset:
        async with pool.acquire() as connection:
            try:
                async with connection.transaction():
                    await validate_references(connection, request)
                    record = await connection.fetchrow("""
                        INSERT INTO inventory_records (sku, record_kind, item_type_id, label, location_id, attributes)
                        VALUES ('AST-' || lpad(nextval('inventory_sku_sequence')::text, 6, '0'), 'ASSET', $1, $2, $3, $4)
                        RETURNING id
                    """, request.item_type_id, request.label, request.location_id, request.attributes)
                    await connection.execute("INSERT INTO assets (inventory_record_id, rfid_tag, serial_number) VALUES ($1, $2, $3)", record["id"], request.rfid_tag, request.serial_number)
                    row = await connection.fetchrow(f"SELECT {ASSET_COLUMNS} FROM inventory_records JOIN assets ON assets.inventory_record_id = inventory_records.id JOIN item_types ON item_types.id = inventory_records.item_type_id JOIN locations ON locations.id = inventory_records.location_id WHERE inventory_records.id = $1", record["id"])
            except asyncpg.UniqueViolationError as exc:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="RFID tag is already assigned") from exc
        return Asset.model_validate(dict(row))

    @app.post("/api/items/{item_id}/adjustments", response_model=Item)
    async def adjust_item(item_id: UUID, request: AdjustItemRequest, pool: Annotated[Any, Depends(app_pool)]) -> Item:
        async with pool.acquire() as connection:
            async with connection.transaction():
                row = await connection.fetchrow("""
                    UPDATE items SET quantity = quantity + $2
                    WHERE inventory_record_id = $1 AND quantity + $2 >= 0
                    RETURNING inventory_record_id
                """, item_id, request.delta)
                if row is None:
                    exists = await connection.fetchval("SELECT 1 FROM items WHERE inventory_record_id = $1", item_id)
                    if exists is None:
                        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Insufficient quantity")
                await connection.execute("INSERT INTO item_adjustments (item_record_id, delta, reason) VALUES ($1, $2, $3)", item_id, request.delta, request.reason)
                await connection.execute("UPDATE inventory_records SET updated_at = now() WHERE id = $1", item_id)
                updated = await connection.fetchrow(f"SELECT {ITEM_COLUMNS} FROM inventory_records JOIN items ON items.inventory_record_id = inventory_records.id JOIN item_types ON item_types.id = inventory_records.item_type_id JOIN locations ON locations.id = inventory_records.location_id WHERE inventory_records.id = $1", item_id)
        return Item.model_validate(dict(updated))

    @app.get("/api/assets/by-rfid/{rfid_tag}", response_model=Asset)
    async def get_asset_by_rfid(rfid_tag: str, pool: Annotated[Any, Depends(app_pool)]) -> Asset:
        async with pool.acquire() as connection:
            row = await connection.fetchrow(f"SELECT {ASSET_COLUMNS} FROM inventory_records JOIN assets ON assets.inventory_record_id = inventory_records.id JOIN item_types ON item_types.id = inventory_records.item_type_id JOIN locations ON locations.id = inventory_records.location_id WHERE assets.rfid_tag = $1", rfid_tag)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
        return Asset.model_validate(dict(row))

    return app


app = create_app()
