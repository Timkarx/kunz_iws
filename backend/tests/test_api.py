from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.main import cell_address, create_app


TYPE_ID = UUID("123e4567-e89b-12d3-a456-426614174000")
LOCATION_ID = UUID("123e4567-e89b-12d3-a456-426614174001")
SECOND_LOCATION_ID = UUID("123e4567-e89b-12d3-a456-426614174002")


class FakeConnection:
    def __init__(self) -> None:
        self.item_type = {"id": TYPE_ID, "slug": "usb-cable", "name": "USB cable", "parent_id": None, "attributes": [], "aliases": []}
        self.location = {"id": LOCATION_ID, "code": "HACKERSPACE", "name": "Hackerspace", "parent_id": None}
        self.records: dict[UUID, dict] = {}
        self.pending_record: dict | None = None

    @asynccontextmanager
    async def transaction(self):
        yield

    def detail(self, record: dict) -> dict:
        return {key: value for key, value in record.items() if key != "kind"} | {"item_type_name": self.item_type["name"], "location_name": self.location["name"]}

    async def fetch(self, query: str):
        if "FROM item_types" in query:
            return [self.item_type]
        if "FROM locations" in query:
            return [self.location]
        kind = "ASSET" if "record_kind = 'ASSET'" in query else "ITEM"
        return [self.detail(record) for record in self.records.values() if record["kind"] == kind]

    async def fetchval(self, query: str, value):
        if "FROM item_types" in query:
            return 1 if value == TYPE_ID else None
        if "FROM location_cells" in query:
            return 1 if value in {LOCATION_ID, SECOND_LOCATION_ID} else None
        if "FROM locations" in query:
            return 1 if value == LOCATION_ID else None
        return 1 if value in self.records and self.records[value]["kind"] == "ITEM" else None

    async def fetchrow(self, query: str, *params):
        if "INSERT INTO inventory_records" in query:
            item_type_id, label, location_id, attributes = params
            record_id = uuid4()
            self.pending_record = {"id": record_id, "sku": "ITM-000001" if "'ITEM'" in query else "AST-000002", "kind": "ITEM" if "'ITEM'" in query else "ASSET", "item_type_id": item_type_id, "label": label, "location_id": location_id, "attributes": attributes, "created_at": datetime.now(UTC), "updated_at": datetime.now(UTC)}
            self.records[record_id] = self.pending_record
            return {"id": record_id}
        if "UPDATE items" in query:
            record_id, delta = params
            record = self.records.get(record_id)
            if record is None or record["kind"] != "ITEM" or record["quantity"] + delta < 0:
                return None
            record["quantity"] += delta
            return {"inventory_record_id": record_id}
        if "UPDATE inventory_records SET location_id" in query:
            record_id, location_id = params
            record = self.records.get(record_id)
            kind = "ITEM" if "record_kind = 'ITEM'" in query else "ASSET"
            if record is None or record["kind"] != kind:
                return None
            record["location_id"] = location_id
            return {"id": record_id}
        if "WHERE assets.rfid_tag" in query:
            record = next((record for record in self.records.values() if record.get("rfid_tag") == params[0]), None)
            return self.detail(record) if record else None
        record = self.records.get(params[0])
        return self.detail(record) if record else None

    async def execute(self, query: str, *params):
        if "INSERT INTO items" in query:
            self.records[params[0]]["quantity"] = params[1]
        elif "INSERT INTO assets" in query:
            record = self.records[params[0]]
            record["rfid_tag"] = params[1]
            record["serial_number"] = params[2]
            record["status"] = "AVAILABLE"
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


def test_items_have_global_skus_and_adjustments() -> None:
    with client() as test_client:
        created = test_client.post("/api/items", json={"item_type_id": str(TYPE_ID), "location_id": str(LOCATION_ID), "label": "USB cable", "quantity": 3})
        assert created.status_code == 201
        assert created.json()["sku"] == "ITM-000001"
        adjusted = test_client.post(f"/api/items/{created.json()['id']}/adjustments", json={"delta": -2})
        assert adjusted.json()["quantity"] == 1
        assert test_client.post(f"/api/items/{created.json()['id']}/adjustments", json={"delta": -2}).status_code == 409


def test_assets_allow_missing_rfid_and_support_rfid_lookup() -> None:
    with client() as test_client:
        asset = test_client.post("/api/assets", json={"item_type_id": str(TYPE_ID), "location_id": str(LOCATION_ID), "label": "USB tester"})
        assert asset.status_code == 201
        assert asset.json()["sku"] == "AST-000002"
        assert asset.json()["rfid_tag"] is None

        tagged = test_client.post("/api/assets", json={"item_type_id": str(TYPE_ID), "location_id": str(LOCATION_ID), "label": "Tagged tester", "rfid_tag": "E200001"})
        assert test_client.get("/api/assets/by-rfid/E200001").json()["id"] == tagged.json()["id"]


def test_grid_addresses_use_excel_style_columns() -> None:
    assert cell_address(1, 4) == "A4"
    assert cell_address(26, 7) == "Z7"
    assert cell_address(27, 4) == "AA4"
    assert cell_address(28, 7) == "AB7"


def test_items_and_assets_can_move_between_storage_cells() -> None:
    with client() as test_client:
        item = test_client.post("/api/items", json={"item_type_id": str(TYPE_ID), "location_id": str(LOCATION_ID), "label": "USB cable", "quantity": 1}).json()
        moved_item = test_client.patch(f"/api/items/{item['id']}/location", json={"location_id": str(SECOND_LOCATION_ID)})
        assert moved_item.status_code == 200
        assert moved_item.json()["location_id"] == str(SECOND_LOCATION_ID)

        asset = test_client.post("/api/assets", json={"item_type_id": str(TYPE_ID), "location_id": str(LOCATION_ID), "label": "USB tester"}).json()
        moved_asset = test_client.patch(f"/api/assets/{asset['id']}/location", json={"location_id": str(SECOND_LOCATION_ID)})
        assert moved_asset.status_code == 200
        assert moved_asset.json()["location_id"] == str(SECOND_LOCATION_ID)
