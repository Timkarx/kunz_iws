CREATE TABLE inventory_items (
    sku TEXT PRIMARY KEY,
    quantity INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT inventory_items_quantity_non_negative CHECK (quantity >= 0),
    CONSTRAINT inventory_items_sku_not_blank CHECK (btrim(sku) <> '')
);
