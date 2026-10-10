# Donation Inventory

A hackerspace inventory system for counted items and individually identified assets. Both use globally unique system SKUs, generic item types, and locations; assets may optionally have RFID tags.

## Run locally

Start the production-like stack:

```bash
docker compose up --build
```

Open [http://localhost:8050](http://localhost:8050). Postgres is available on `localhost:5444` with database, user, and password all set to `inventory`.

For Vite hot reload through nginx:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build --watch
```

## API

- `GET /api/item-types` lists the seeded generic item taxonomy.
- `GET /api/locations` lists selectable grid cells as `Grid name / A4` addresses.
- `GET` and `POST /api/location-grids` list and create named storage grids.
- `GET /api/location-grids/{id}/cells`, `PATCH /api/location-grids/{id}`, and `DELETE /api/location-grids/{id}` inspect and manage grid cells and dimensions.
- `GET` and `POST /api/items` manage counted stock; `POST /api/items/{id}/adjustments` changes quantity.
- `PATCH /api/items/{id}/location` and `PATCH /api/assets/{id}/location` move inventory to another storage cell.
- `GET` and `POST /api/assets` manage individually identified assets.
- `GET /api/assets/by-rfid/{rfid_tag}` retrieves an asset by RFID tag.
- `GET /api/healthz` reports backend health.

## Database migrations

Manual SQL migrations live in `backend/db/migrations`. On fresh Postgres initialization, `backend/db/init-migrations.sh` applies each ordered migration and records its checksum in `schema_migrations`. Do not modify a migration after it has been applied; add a new migration instead.

## Verification

```bash
python -m pip install -e "backend[test]"
python -m pytest backend/tests
npm --prefix frontend ci
npm --prefix frontend run build
docker compose config
```
