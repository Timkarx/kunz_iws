from contextlib import asynccontextmanager

from fastapi.testclient import TestClient

from app.main import create_app


class FakeConnection:
    def __init__(self) -> None:
        self.rows: list[dict[str, int | str]] = []

    async def fetch(self, query: str) -> list[dict[str, int | str]]:
        return self.rows

    async def fetchrow(self, query: str, sku: str, quantity: int) -> dict[str, int | str] | None:
        row = next((row for row in self.rows if row["sku"] == sku), None)
        if "INSERT" in query:
            if row is None:
                row = {"sku": sku, "quantity": quantity}
                self.rows.append(row)
            else:
                row["quantity"] = int(row["quantity"]) + quantity
            return row
        if row is None or int(row["quantity"]) < quantity:
            return None
        row["quantity"] = int(row["quantity"]) - quantity
        return row

    async def fetchval(self, query: str, sku: str) -> int | None:
        return 1 if any(row["sku"] == sku for row in self.rows) else None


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


def test_adds_and_decreases_sku_quantity() -> None:
    with client() as test_client:
        assert test_client.post("/api/items", json={"sku": "DON-001", "quantity": 3}).json() == {"sku": "DON-001", "quantity": 3}
        assert test_client.post("/api/items", json={"sku": "DON-001", "quantity": 2}).json() == {"sku": "DON-001", "quantity": 5}

        decreased = test_client.delete("/api/items/DON-001?quantity=4")
        assert decreased.status_code == 200
        assert decreased.json() == {"sku": "DON-001", "quantity": 1}

        assert test_client.delete("/api/items/DON-001").json() == {"sku": "DON-001", "quantity": 0}
        assert test_client.get("/api/items").json() == [{"sku": "DON-001", "quantity": 0}]


def test_rejects_invalid_and_insufficient_quantities() -> None:
    with client() as test_client:
        assert test_client.post("/api/items", json={"sku": "  "}).status_code == 422
        assert test_client.post("/api/items", json={"sku": "DON-001", "quantity": 0}).status_code == 422
        assert test_client.delete("/api/items/DON-404").status_code == 404

        test_client.post("/api/items", json={"sku": "DON-001"})
        assert test_client.delete("/api/items/DON-001?quantity=2").status_code == 409
