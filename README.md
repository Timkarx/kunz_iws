# Donation Inventory

A small inventory system for tracking donated stock lots by generic item type, optional SKU, and quantity.

## Run locally

Start the production-like stack:

```bash
docker compose up --build
```

Open [http://localhost:8080](http://localhost:8080). Postgres is available on `localhost:5432` with database, user, and password all set to `inventory`.

For Vite hot reload through nginx:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build --watch
```

## API

- `GET /api/item-types` lists the seeded generic item taxonomy.
- `GET /api/stock-lots` lists stocked donations.
- `POST /api/stock-lots` creates a typed lot with an optional SKU.
- `POST /api/stock-lots/{id}/adjustments` records a positive or negative quantity adjustment.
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
