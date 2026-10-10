CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE item_types (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    parent_id UUID REFERENCES item_types(id) ON DELETE RESTRICT,
    attributes JSONB NOT NULL DEFAULT '[]'::jsonb,
    CONSTRAINT item_types_slug_not_blank CHECK (btrim(slug) <> ''),
    CONSTRAINT item_types_name_not_blank CHECK (btrim(name) <> ''),
    CONSTRAINT item_types_attributes_array CHECK (jsonb_typeof(attributes) = 'array')
);

CREATE TABLE item_type_aliases (
    item_type_id UUID NOT NULL REFERENCES item_types(id) ON DELETE CASCADE,
    alias TEXT NOT NULL,
    PRIMARY KEY (item_type_id, alias),
    CONSTRAINT item_type_aliases_alias_not_blank CHECK (btrim(alias) <> '')
);

CREATE TABLE locations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    parent_id UUID REFERENCES locations(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT locations_code_not_blank CHECK (btrim(code) <> ''),
    CONSTRAINT locations_name_not_blank CHECK (btrim(name) <> '')
);

CREATE TABLE location_grids (
    location_id UUID PRIMARY KEY REFERENCES locations(id) ON DELETE RESTRICT,
    columns INTEGER NOT NULL,
    rows INTEGER NOT NULL,
    CONSTRAINT location_grids_columns_positive CHECK (columns > 0),
    CONSTRAINT location_grids_rows_positive CHECK (rows > 0)
);

CREATE TABLE location_cells (
    location_id UUID PRIMARY KEY REFERENCES locations(id) ON DELETE RESTRICT,
    grid_location_id UUID NOT NULL REFERENCES location_grids(location_id) ON DELETE RESTRICT,
    x INTEGER NOT NULL,
    y INTEGER NOT NULL,
    CONSTRAINT location_cells_x_positive CHECK (x > 0),
    CONSTRAINT location_cells_y_positive CHECK (y > 0),
    CONSTRAINT location_cells_grid_coordinate_unique UNIQUE (grid_location_id, x, y)
);

CREATE SEQUENCE inventory_sku_sequence START WITH 1;

CREATE TABLE inventory_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sku TEXT NOT NULL UNIQUE,
    record_kind TEXT NOT NULL,
    item_type_id UUID NOT NULL REFERENCES item_types(id) ON DELETE RESTRICT,
    label TEXT NOT NULL,
    location_id UUID NOT NULL REFERENCES locations(id) ON DELETE RESTRICT,
    attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT inventory_records_kind CHECK (record_kind IN ('ITEM', 'ASSET')),
    CONSTRAINT inventory_records_sku_not_blank CHECK (btrim(sku) <> ''),
    CONSTRAINT inventory_records_label_not_blank CHECK (btrim(label) <> ''),
    CONSTRAINT inventory_records_attributes_object CHECK (jsonb_typeof(attributes) = 'object')
);

CREATE TABLE items (
    inventory_record_id UUID PRIMARY KEY REFERENCES inventory_records(id) ON DELETE RESTRICT,
    quantity INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT items_quantity_non_negative CHECK (quantity >= 0)
);

CREATE TABLE assets (
    inventory_record_id UUID PRIMARY KEY REFERENCES inventory_records(id) ON DELETE RESTRICT,
    rfid_tag TEXT UNIQUE,
    serial_number TEXT,
    status TEXT NOT NULL DEFAULT 'AVAILABLE',
    CONSTRAINT assets_rfid_tag_not_blank CHECK (rfid_tag IS NULL OR btrim(rfid_tag) <> ''),
    CONSTRAINT assets_status CHECK (status IN ('AVAILABLE', 'CHECKED_OUT', 'REPAIR', 'RETIRED'))
);

CREATE TABLE item_adjustments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    item_record_id UUID NOT NULL REFERENCES items(inventory_record_id) ON DELETE RESTRICT,
    delta INTEGER NOT NULL,
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT item_adjustments_delta_not_zero CHECK (delta <> 0)
);

CREATE INDEX idx_item_types_parent_id ON item_types(parent_id);
CREATE INDEX idx_locations_parent_id ON locations(parent_id);
CREATE INDEX idx_location_cells_grid_location_id ON location_cells(grid_location_id);
CREATE INDEX idx_inventory_records_item_type_id ON inventory_records(item_type_id);
CREATE INDEX idx_inventory_records_location_id ON inventory_records(location_id);
CREATE INDEX idx_inventory_records_label ON inventory_records(label);
CREATE INDEX idx_item_adjustments_item_created_at ON item_adjustments(item_record_id, created_at DESC);

INSERT INTO item_types (slug, name, parent_id, attributes)
VALUES
    ('electronic-components', 'Electronic components', NULL, '[]'),
    ('boards-computers', 'Boards and computers', NULL, '[]'),
    ('motors-motion', 'Motors and motion', NULL, '[]'),
    ('cables-connectors', 'Cables and connectors', NULL, '[]'),
    ('power', 'Power', NULL, '[]'),
    ('tools', 'Tools', NULL, '[]'),
    ('mechanical', 'Mechanical', NULL, '[]');

INSERT INTO item_types (slug, name, parent_id, attributes)
SELECT child.slug, child.name, parent.id, child.attributes::jsonb
FROM (
    VALUES
        ('resistor', 'Resistor', 'electronic-components', '[{"key":"resistance","type":"number","unit":"ohm"},{"key":"power_rating","type":"number","unit":"W"}]'),
        ('capacitor', 'Capacitor', 'electronic-components', '[{"key":"capacitance","type":"number","unit":"F"},{"key":"voltage_rating","type":"number","unit":"V"}]'),
        ('diode', 'Diode', 'electronic-components', '[{"key":"forward_voltage","type":"number","unit":"V"}]'),
        ('led', 'LED', 'electronic-components', '[{"key":"color","type":"text"},{"key":"forward_voltage","type":"number","unit":"V"}]'),
        ('switch', 'Switch', 'electronic-components', '[{"key":"switch_type","type":"text"}]'),
        ('sensor', 'Sensor', 'electronic-components', '[{"key":"sensor_type","type":"text"}]'),
        ('microcontroller-board', 'Microcontroller board', 'boards-computers', '[{"key":"processor","type":"text"},{"key":"voltage","type":"number","unit":"V"}]'),
        ('single-board-computer', 'Single-board computer', 'boards-computers', '[{"key":"processor","type":"text"},{"key":"memory","type":"number","unit":"GB"}]'),
        ('breadboard', 'Breadboard', 'boards-computers', '[{"key":"tie_points","type":"number"}]'),
        ('dc-motor', 'DC motor', 'motors-motion', '[{"key":"voltage","type":"number","unit":"V"},{"key":"speed","type":"number","unit":"rpm"}]'),
        ('stepper-motor', 'Stepper motor', 'motors-motion', '[{"key":"step_angle","type":"number","unit":"degree"}]'),
        ('servo-motor', 'Servo motor', 'motors-motion', '[{"key":"voltage","type":"number","unit":"V"},{"key":"torque","type":"number","unit":"kg-cm"}]'),
        ('usb-cable', 'USB cable', 'cables-connectors', '[{"key":"connector_a","type":"text"},{"key":"connector_b","type":"text"},{"key":"length","type":"number","unit":"m"}]'),
        ('ethernet-cable', 'Ethernet cable', 'cables-connectors', '[{"key":"length","type":"number","unit":"m"},{"key":"category","type":"text"}]'),
        ('jumper-wire', 'Jumper wire', 'cables-connectors', '[{"key":"connector_type","type":"text"},{"key":"length","type":"number","unit":"m"}]'),
        ('ac-dc-adapter', 'AC/DC adapter', 'power', '[{"key":"output_voltage","type":"number","unit":"V"},{"key":"output_current","type":"number","unit":"A"}]'),
        ('battery', 'Battery', 'power', '[{"key":"chemistry","type":"text"},{"key":"voltage","type":"number","unit":"V"}]'),
        ('bench-power-supply', 'Bench power supply', 'power', '[{"key":"max_voltage","type":"number","unit":"V"},{"key":"max_current","type":"number","unit":"A"}]'),
        ('pliers', 'Pliers', 'tools', '[{"key":"plier_type","type":"text"}]'),
        ('side-cutters', 'Side cutters', 'tools', '[]'),
        ('screwdriver', 'Screwdriver', 'tools', '[{"key":"drive_type","type":"text"},{"key":"size","type":"text"}]'),
        ('soldering-iron', 'Soldering iron', 'tools', '[{"key":"power","type":"number","unit":"W"}]'),
        ('multimeter', 'Multimeter', 'tools', '[]'),
        ('screw', 'Screw', 'mechanical', '[{"key":"thread","type":"text"},{"key":"length","type":"number","unit":"mm"}]'),
        ('nut', 'Nut', 'mechanical', '[{"key":"thread","type":"text"}]'),
        ('washer', 'Washer', 'mechanical', '[{"key":"inner_diameter","type":"number","unit":"mm"}]'),
        ('bearing', 'Bearing', 'mechanical', '[{"key":"inner_diameter","type":"number","unit":"mm"}]')
) AS child(slug, name, parent_slug, attributes)
JOIN item_types parent ON parent.slug = child.parent_slug;

INSERT INTO item_type_aliases (item_type_id, alias)
SELECT id, alias
FROM item_types
JOIN (VALUES ('microcontroller-board', 'Arduino board'), ('microcontroller-board', 'development board'), ('usb-cable', 'USB lead'), ('pliers', 'needle-nose pliers')) AS aliases(slug, alias)
USING (slug);

INSERT INTO locations (code, name)
VALUES ('HACKERSPACE', 'Hackerspace');
