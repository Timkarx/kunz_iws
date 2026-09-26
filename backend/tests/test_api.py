from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.main import create_app


ITEM_TYPE_ID = UUID("123e4567-e89b-12d3-a456-426614174000")


class FakeConnection:
    def __init__(self) -> None:
        self.item_type = {
            "id": ITEM_TYPE_ID,
            "slug": "usb-cable",
            "name": "USB cable",
            "parent_id": None,
            "attributes": [],
            "aliases": [],
        }
        self.lots: list[dict] = []

    @asynccontextmanager
    async def transaction(self):
        yield

    async def fetch(self, query: str):
        if "FROM item_types" in query:
            return [self.item_type]
        return [{**lot, "item_type_name": self.item_type["name"]} for lot in self.lots]

    async def fetchrow(self, query: str, *params):
        if "INSERT INTO stock_lots" in query:
            item_type_id, label, sku, quantity, attributes = params
            if item_type_id != ITEM_TYPE_ID:
                return None
            now = datetime.now(UTC)
            row = {"id": uuid4(), "item_type_id": item_type_id, "label": label, "sku": sku, "quantity": quantity, "attributes": attributes, "created_at": now, "updated_at": now}
            self.lots.append(row)
            return row
        stock_lot_id, delta = params
        row = next((lot for lot in self.lots if lot["id"] == stock_lot_id), None)
        if row is None or row["quantity"] + delta < 0:
            return None
        row["quantity"] += delta
        row["updated_at"] = datetime.now(UTC)
        return row

    async def fetchval(self, query: str, value):
        if "SELECT name FROM item_types" in query:
            return self.item_type["name"] if value == ITEM_TYPE_ID else None
        return 1 if any(lot["id"] == value for lot in self.lots) else None

    async def execute(self, query: str, *params):
        return "INSERT 0 1"


class FakePool:
    def __init__(self) -> None:
        self.connection = FakeConnection()

    @asynccontextmanager
    async def acquire(self):
        yield self.connection


@asynccontextmanager
async def no_lifespan():
    yield


def client() -> TestClient:
    app = create_app(lifespan_context=lambda _: no_lifespan())
    app.state.pool = FakePool()
    return TestClient(app)


def test_creates_and_adjusts_stock_lot() -> None:
    with client() as test_client:
        item_types = test_client.get("/api/item-types")
        assert item_types.status_code == 200
        assert item_types.json()[0]["name"] == "USB cable"

        created = test_client.post("/api/stock-lots", json={"item_type_id": str(ITEM_TYPE_ID), "label": "Unknown USB-A to USB-B cable", "quantity": 3})
        assert created.status_code == 201
        assert created.json()["quantity"] == 3

        adjusted = test_client.post(f"/api/stock-lots/{created.json()['id']}/adjustments", json={"delta": -2, "reason": "Workshop use"})
        assert adjusted.status_code == 200
        assert adjusted.json()["quantity"] == 1
        assert test_client.get("/api/stock-lots").json()[0]["label"] == "Unknown USB-A to USB-B cable"


def test_rejects_invalid_and_insufficient_adjustments() -> None:
    with client() as test_client:
        assert test_client.post("/api/stock-lots", json={"item_type_id": str(ITEM_TYPE_ID), "label": "  "}).status_code == 422
        assert test_client.post("/api/stock-lots/123e4567-e89b-12d3-a456-426614174001/adjustments", json={"delta": 1}).status_code == 404

        created = test_client.post("/api/stock-lots", json={"item_type_id": str(ITEM_TYPE_ID), "label": "Cable", "quantity": 1})
        assert test_client.post(f"/api/stock-lots/{created.json()['id']}/adjustments", json={"delta": -2}).status_code == 409
