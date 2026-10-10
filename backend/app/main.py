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
    grid_id: UUID
    grid_name: str
    x: int
    y: int
    address: str


class LocationGrid(ApiModel):
    id: UUID
    code: str
    name: str
    parent_id: UUID | None
    columns: int
    rows: int
    cell_count: int


class GridCell(Location):
    inventory_count: int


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
        return value.strip() or None if value is not None else None


class CreateGridRequest(ApiModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    parent_id: UUID | None = None
    columns: int = Field(ge=1, le=100)
    rows: int = Field(ge=1, le=100)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        value = value.strip().upper()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class UpdateGridRequest(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    columns: int | None = Field(default=None, ge=1, le=100)
    rows: int | None = Field(default=None, ge=1, le=100)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class AdjustItemRequest(ApiModel):
    delta: int
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("delta")
    @classmethod
    def require_nonzero_delta(cls, value: int) -> int:
        if value == 0:
            raise ValueError("must not be zero")
        return value


class MoveRecordRequest(ApiModel):
    location_id: UUID


def excel_column(x: int) -> str:
    label = ""
    while x:
        x, remainder = divmod(x - 1, 26)
        label = chr(65 + remainder) + label
    return label


def cell_address(x: int, y: int) -> str:
    return f"{excel_column(x)}{y}"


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
GRID_COLUMNS = """
    locations.id, locations.code, locations.name, locations.parent_id,
    location_grids.columns, location_grids.rows, COUNT(location_cells.location_id)::integer AS cell_count
"""


def grid_model(row: Any) -> LocationGrid:
    return LocationGrid.model_validate(dict(row))


async def grid_for_id(connection: Any, grid_id: UUID) -> LocationGrid | None:
    row = await connection.fetchrow(f"""
        SELECT {GRID_COLUMNS}
        FROM locations JOIN location_grids ON location_grids.location_id = locations.id
        LEFT JOIN location_cells ON location_cells.grid_location_id = locations.id
        WHERE locations.id = $1
        GROUP BY locations.id, location_grids.columns, location_grids.rows
    """, grid_id)
    return grid_model(row) if row else None


def cells_for_grid(grid: LocationGrid) -> list[tuple[str, str, UUID, int, int]]:
    cells = []
    for y in range(1, grid.rows + 1):
        for x in range(1, grid.columns + 1):
            address = cell_address(x, y)
            cells.append((f"{grid.code}-{address}", address, grid.id, x, y))
    return cells


def create_app(lifespan_context=lifespan) -> FastAPI:
    app = FastAPI(title="Hackerspace Inventory API", lifespan=lifespan_context)

    async def app_pool() -> asyncpg.Pool:
        return app.state.pool

    async def validate_references(connection: Any, request: CreateRecordRequest) -> None:
        if await connection.fetchval("SELECT 1 FROM item_types WHERE id = $1", request.item_type_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item type not found")
        if await connection.fetchval("SELECT 1 FROM location_cells WHERE location_id = $1", request.location_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Storage cell not found")

    async def validate_storage_cell(connection: Any, location_id: UUID) -> None:
        if await connection.fetchval("SELECT 1 FROM location_cells WHERE location_id = $1", location_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Storage cell not found")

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
            rows = await connection.fetch("""
                SELECT location_cells.location_id AS id, location_cells.grid_location_id AS grid_id,
                    locations.name AS grid_name, location_cells.x, location_cells.y
                FROM location_cells JOIN locations ON locations.id = location_cells.grid_location_id
                ORDER BY locations.name, location_cells.y, location_cells.x
            """)
        return [Location.model_validate(dict(row) | {"address": cell_address(row["x"], row["y"])}) for row in rows]

    @app.get("/api/location-grids", response_model=list[LocationGrid])
    async def list_grids(pool: Annotated[Any, Depends(app_pool)]) -> list[LocationGrid]:
        async with pool.acquire() as connection:
            rows = await connection.fetch(f"""
                SELECT {GRID_COLUMNS}
                FROM locations JOIN location_grids ON location_grids.location_id = locations.id
                LEFT JOIN location_cells ON location_cells.grid_location_id = locations.id
                GROUP BY locations.id, location_grids.columns, location_grids.rows
                ORDER BY locations.name
            """)
        return [grid_model(row) for row in rows]

    @app.get("/api/location-grids/{grid_id}/cells", response_model=list[GridCell])
    async def list_grid_cells(grid_id: UUID, pool: Annotated[Any, Depends(app_pool)]) -> list[GridCell]:
        async with pool.acquire() as connection:
            grid = await grid_for_id(connection, grid_id)
            if grid is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location grid not found")
            rows = await connection.fetch("""
                SELECT location_cells.location_id AS id, location_cells.grid_location_id AS grid_id,
                    locations.name AS grid_name, location_cells.x, location_cells.y,
                    COUNT(inventory_records.id)::integer AS inventory_count
                FROM location_cells
                JOIN locations ON locations.id = location_cells.grid_location_id
                LEFT JOIN inventory_records ON inventory_records.location_id = location_cells.location_id
                WHERE location_cells.grid_location_id = $1
                GROUP BY location_cells.location_id, location_cells.grid_location_id, locations.name, location_cells.x, location_cells.y
                ORDER BY location_cells.y, location_cells.x
            """, grid_id)
        return [GridCell.model_validate(dict(row) | {"address": cell_address(row["x"], row["y"])}) for row in rows]

    @app.post("/api/location-grids", response_model=LocationGrid, status_code=status.HTTP_201_CREATED)
    async def create_grid(request: CreateGridRequest, pool: Annotated[Any, Depends(app_pool)]) -> LocationGrid:
        async with pool.acquire() as connection:
            try:
                async with connection.transaction():
                    if request.parent_id is not None:
                        parent = await connection.fetchval("SELECT 1 FROM locations WHERE id = $1", request.parent_id)
                        if parent is None:
                            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent location not found")
                        if await connection.fetchval("SELECT 1 FROM location_cells WHERE location_id = $1", request.parent_id):
                            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A grid cannot be placed inside a storage cell")
                    row = await connection.fetchrow("""
                        INSERT INTO locations (code, name, parent_id) VALUES ($1, $2, $3) RETURNING id
                    """, request.code, request.name, request.parent_id)
                    await connection.execute("INSERT INTO location_grids (location_id, columns, rows) VALUES ($1, $2, $3)", row["id"], request.columns, request.rows)
                    grid = LocationGrid(id=row["id"], code=request.code, name=request.name, parent_id=request.parent_id, columns=request.columns, rows=request.rows, cell_count=request.columns * request.rows)
                    await connection.executemany("""
                        WITH cell_location AS (
                            INSERT INTO locations (code, name, parent_id) VALUES ($1, $2, $3) RETURNING id
                        )
                        INSERT INTO location_cells (location_id, grid_location_id, x, y)
                        SELECT id, $3, $4, $5 FROM cell_location
                    """, cells_for_grid(grid))
            except asyncpg.UniqueViolationError as exc:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Location code is already assigned") from exc
        return grid

    @app.patch("/api/location-grids/{grid_id}", response_model=LocationGrid)
    async def update_grid(grid_id: UUID, request: UpdateGridRequest, pool: Annotated[Any, Depends(app_pool)]) -> LocationGrid:
        if not request.model_fields_set:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="At least one grid field is required")
        async with pool.acquire() as connection:
            async with connection.transaction():
                grid = await grid_for_id(connection, grid_id)
                if grid is None:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location grid not found")
                columns = request.columns if request.columns is not None else grid.columns
                rows = request.rows if request.rows is not None else grid.rows
                removed = await connection.fetch("""
                    SELECT location_cells.location_id
                    FROM location_cells JOIN inventory_records ON inventory_records.location_id = location_cells.location_id
                    WHERE location_cells.grid_location_id = $1 AND (location_cells.x > $2 OR location_cells.y > $3)
                    LIMIT 1
                """, grid_id, columns, rows)
                if removed:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Move inventory out of cells before shrinking this grid")
                if columns < grid.columns or rows < grid.rows:
                    cell_rows = await connection.fetch("""
                        DELETE FROM location_cells WHERE grid_location_id = $1 AND (x > $2 OR y > $3) RETURNING location_id
                    """, grid_id, columns, rows)
                    if cell_rows:
                        await connection.execute("DELETE FROM locations WHERE id = ANY($1::uuid[])", [row["location_id"] for row in cell_rows])
                updated = LocationGrid(id=grid.id, code=grid.code, name=request.name or grid.name, parent_id=grid.parent_id, columns=columns, rows=rows, cell_count=columns * rows)
                if columns > grid.columns or rows > grid.rows:
                    existing = {(row["x"], row["y"]) for row in await connection.fetch("SELECT x, y FROM location_cells WHERE grid_location_id = $1", grid_id)}
                    cells = [cell for cell in cells_for_grid(updated) if (cell[3], cell[4]) not in existing]
                    if cells:
                        await connection.executemany("""
                            WITH cell_location AS (
                                INSERT INTO locations (code, name, parent_id) VALUES ($1, $2, $3) RETURNING id
                            )
                            INSERT INTO location_cells (location_id, grid_location_id, x, y)
                            SELECT id, $3, $4, $5 FROM cell_location
                        """, cells)
                await connection.execute("UPDATE locations SET name = $2 WHERE id = $1", grid_id, updated.name)
                await connection.execute("UPDATE location_grids SET columns = $2, rows = $3 WHERE location_id = $1", grid_id, columns, rows)
        return updated

    @app.delete("/api/location-grids/{grid_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_grid(grid_id: UUID, pool: Annotated[Any, Depends(app_pool)]) -> None:
        async with pool.acquire() as connection:
            async with connection.transaction():
                if await grid_for_id(connection, grid_id) is None:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location grid not found")
                occupied = await connection.fetchval("""
                    SELECT 1 FROM location_cells JOIN inventory_records ON inventory_records.location_id = location_cells.location_id
                    WHERE location_cells.grid_location_id = $1 LIMIT 1
                """, grid_id)
                if occupied:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Move inventory out of this grid before deleting it")
                cells = await connection.fetch("DELETE FROM location_cells WHERE grid_location_id = $1 RETURNING location_id", grid_id)
                if cells:
                    await connection.execute("DELETE FROM locations WHERE id = ANY($1::uuid[])", [row["location_id"] for row in cells])
                await connection.execute("DELETE FROM location_grids WHERE location_id = $1", grid_id)
                await connection.execute("DELETE FROM locations WHERE id = $1", grid_id)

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
                    VALUES ('ITM-' || lpad(nextval('inventory_sku_sequence')::text, 6, '0'), 'ITEM', $1, $2, $3, $4) RETURNING id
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
                        VALUES ('AST-' || lpad(nextval('inventory_sku_sequence')::text, 6, '0'), 'ASSET', $1, $2, $3, $4) RETURNING id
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
                row = await connection.fetchrow("UPDATE items SET quantity = quantity + $2 WHERE inventory_record_id = $1 AND quantity + $2 >= 0 RETURNING inventory_record_id", item_id, request.delta)
                if row is None:
                    exists = await connection.fetchval("SELECT 1 FROM items WHERE inventory_record_id = $1", item_id)
                    if exists is None:
                        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Insufficient quantity")
                await connection.execute("INSERT INTO item_adjustments (item_record_id, delta, reason) VALUES ($1, $2, $3)", item_id, request.delta, request.reason)
                await connection.execute("UPDATE inventory_records SET updated_at = now() WHERE id = $1", item_id)
                updated = await connection.fetchrow(f"SELECT {ITEM_COLUMNS} FROM inventory_records JOIN items ON items.inventory_record_id = inventory_records.id JOIN item_types ON item_types.id = inventory_records.item_type_id JOIN locations ON locations.id = inventory_records.location_id WHERE inventory_records.id = $1", item_id)
        return Item.model_validate(dict(updated))

    @app.patch("/api/items/{item_id}/location", response_model=Item)
    async def move_item(item_id: UUID, request: MoveRecordRequest, pool: Annotated[Any, Depends(app_pool)]) -> Item:
        async with pool.acquire() as connection:
            async with connection.transaction():
                await validate_storage_cell(connection, request.location_id)
                moved = await connection.fetchrow("""
                    UPDATE inventory_records SET location_id = $2, updated_at = now()
                    WHERE id = $1 AND record_kind = 'ITEM' RETURNING id
                """, item_id, request.location_id)
                if moved is None:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
                row = await connection.fetchrow(f"SELECT {ITEM_COLUMNS} FROM inventory_records JOIN items ON items.inventory_record_id = inventory_records.id JOIN item_types ON item_types.id = inventory_records.item_type_id JOIN locations ON locations.id = inventory_records.location_id WHERE inventory_records.id = $1", item_id)
        return Item.model_validate(dict(row))

    @app.patch("/api/assets/{asset_id}/location", response_model=Asset)
    async def move_asset(asset_id: UUID, request: MoveRecordRequest, pool: Annotated[Any, Depends(app_pool)]) -> Asset:
        async with pool.acquire() as connection:
            async with connection.transaction():
                await validate_storage_cell(connection, request.location_id)
                moved = await connection.fetchrow("""
                    UPDATE inventory_records SET location_id = $2, updated_at = now()
                    WHERE id = $1 AND record_kind = 'ASSET' RETURNING id
                """, asset_id, request.location_id)
                if moved is None:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
                row = await connection.fetchrow(f"SELECT {ASSET_COLUMNS} FROM inventory_records JOIN assets ON assets.inventory_record_id = inventory_records.id JOIN item_types ON item_types.id = inventory_records.item_type_id JOIN locations ON locations.id = inventory_records.location_id WHERE inventory_records.id = $1", asset_id)
        return Asset.model_validate(dict(row))

    @app.get("/api/assets/by-rfid/{rfid_tag}", response_model=Asset)
    async def get_asset_by_rfid(rfid_tag: str, pool: Annotated[Any, Depends(app_pool)]) -> Asset:
        async with pool.acquire() as connection:
            row = await connection.fetchrow(f"SELECT {ASSET_COLUMNS} FROM inventory_records JOIN assets ON assets.inventory_record_id = inventory_records.id JOIN item_types ON item_types.id = inventory_records.item_type_id JOIN locations ON locations.id = inventory_records.location_id WHERE assets.rfid_tag = $1", rfid_tag)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
        return Asset.model_validate(dict(row))

    return app


app = create_app()
