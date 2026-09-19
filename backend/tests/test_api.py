from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID

from fastapi.testclient import TestClient

from app.main import create_app


class FakeConnection:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    async def fetch(self, query: str):
        return self.rows

    async def fetchrow(self, query: str, sku: str, condition: str):
        row = {
            "id": UUID("123e4567-e89b-12d3-a456-426614174000"),
            "sku": sku,
            "condition": condition,
            "created_at": datetime(2026, 1, 1, tzinfo=UTC),
        }
        self.rows.append(row)
        return row

    async def execute(self, query: str, item_id: UUID):
        for row in self.rows:
            if row["id"] == item_id:
                self.rows.remove(row)
                return "DELETE 1"
        return "DELETE 0"


class FakePool:
    def __init__(self) -> None:
        self.connection = FakeConnection()

    @asynccontextmanager
    async def acquire(self):
        yield self.connection


def client() -> TestClient:
    app = create_app(lifespan_context=lambda _: _no_lifespan())
    app.state.pool = FakePool()
    return TestClient(app)


@asynccontextmanager
async def _no_lifespan():
    yield


def test_create_list_and_delete_item() -> None:
    with client() as test_client:
        created = test_client.post("/api/items", json={"sku": "DON-001", "condition": "Good"})
        assert created.status_code == 201
        assert created.json()["sku"] == "DON-001"

        listed = test_client.get("/api/items")
        assert listed.status_code == 200
        assert len(listed.json()) == 1

        deleted = test_client.delete(f"/api/items/{created.json()['id']}")
        assert deleted.status_code == 204
        assert test_client.get("/api/items").json() == []


def test_rejects_blank_fields_and_missing_item() -> None:
    with client() as test_client:
        invalid = test_client.post("/api/items", json={"sku": "  ", "condition": ""})
        assert invalid.status_code == 422

        missing = test_client.delete("/api/items/123e4567-e89b-12d3-a456-426614174001")
        assert missing.status_code == 404
