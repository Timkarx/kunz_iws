CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE inventory_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sku TEXT NOT NULL,
    condition TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT inventory_items_sku_not_blank CHECK (btrim(sku) <> ''),
    CONSTRAINT inventory_items_condition_not_blank CHECK (btrim(condition) <> '')
);

CREATE INDEX idx_inventory_items_sku ON inventory_items (sku);
CREATE INDEX idx_inventory_items_created_at ON inventory_items (created_at DESC);
