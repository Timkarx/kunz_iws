# Donation Inventory

A small inventory system for tracking individual donated items. Records have a generated UUID, a SKU that may be shared by multiple items, and a free-form condition.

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

- `GET /api/items` lists individual inventory records.
- `POST /api/items` creates a record from `{ "sku": "DON-001", "condition": "Good" }`.
- `DELETE /api/items/{id}` removes a record.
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
