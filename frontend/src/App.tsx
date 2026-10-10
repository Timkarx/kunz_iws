import { type FormEvent, useEffect, useState } from "react";
import { Box, Grid3X3, MapPin, Minus, PackagePlus, Plus, Radio, RefreshCw, Trash2 } from "lucide-react";
import { adjustItem, createAsset, createItem, createLocationGrid, deleteLocationGrid, listAssets, listGridCells, listItemTypes, listItems, listLocationGrids, listLocations, moveAsset, moveItem, updateLocationGrid, type Asset, type GridCell, type Item, type ItemType, type Location, type LocationGrid } from "./api";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const StorageCellPicker = ({ grids, locations, gridId, locationId, onGridChange, onLocationChange }: { grids: LocationGrid[]; locations: Location[]; gridId: string; locationId: string; onGridChange: (id: string) => void; onLocationChange: (id: string) => void }) => {
  const grid = grids.find((value) => value.id === gridId) || grids[0];
  const cells = grid ? locations.filter((location) => location.grid_id === grid.id) : [];
  return <div className="space-y-2"><div className="flex gap-1 overflow-x-auto pb-1">{grids.map((value) => <Button type="button" key={value.id} size="sm" variant={value.id === grid?.id ? "default" : "outline"} onClick={() => { onGridChange(value.id); onLocationChange(""); }}>{value.name}</Button>)}</div>{grid ? <div className="max-w-full overflow-x-auto rounded-md border bg-muted/20 p-2"><div className="grid w-max gap-1" style={{ gridTemplateColumns: `repeat(${grid.columns}, 44px)` }}>{cells.map((cell) => <button type="button" key={cell.id} className={`h-11 rounded border text-xs font-mono font-semibold ${cell.id === locationId ? "border-primary bg-primary text-primary-foreground" : "bg-background hover:bg-accent"}`} onClick={() => onLocationChange(cell.id)}>{cell.address}</button>)}</div></div> : <p className="text-sm text-muted-foreground">Create a storage grid first.</p>}</div>;
};

export const App = () => {
  const [page, setPage] = useState<"inventory" | "locations">("inventory");
  const [mode, setMode] = useState<"items" | "assets">("items");
  const [types, setTypes] = useState<ItemType[]>([]); const [locations, setLocations] = useState<Location[]>([]); const [grids, setGrids] = useState<LocationGrid[]>([]); const [items, setItems] = useState<Item[]>([]); const [assets, setAssets] = useState<Asset[]>([]);
  const [typeId, setTypeId] = useState(""); const [locationId, setLocationId] = useState(""); const [label, setLabel] = useState(""); const [quantity, setQuantity] = useState("1"); const [rfid, setRfid] = useState("");
  const [gridCode, setGridCode] = useState(""); const [newGridName, setNewGridName] = useState(""); const [newGridColumns, setNewGridColumns] = useState("8"); const [newGridRows, setNewGridRows] = useState("6"); const [editGridName, setEditGridName] = useState(""); const [editGridColumns, setEditGridColumns] = useState(""); const [editGridRows, setEditGridRows] = useState(""); const [selectedGridId, setSelectedGridId] = useState(""); const [cells, setCells] = useState<GridCell[]>([]);
  const [movingRecord, setMovingRecord] = useState<Item | Asset | null>(null); const [movingKind, setMovingKind] = useState<"items" | "assets">("items"); const [moveLocationId, setMoveLocationId] = useState("");
  const [intakeGridId, setIntakeGridId] = useState(""); const [moveGridId, setMoveGridId] = useState("");
  const [error, setError] = useState<string | null>(null); const [loading, setLoading] = useState(true);
  const leafTypes = types.filter((type) => type.parent_id); const selectedGrid = grids.find((grid) => grid.id === selectedGridId); const rows = mode === "items" ? items : assets;

  const load = async () => {
    setLoading(true);
    try {
      const [nextTypes, nextLocations, nextItems, nextAssets, nextGrids] = await Promise.all([listItemTypes(), listLocations(), listItems(), listAssets(), listLocationGrids()]);
      setTypes(nextTypes); setLocations(nextLocations); setItems(nextItems); setAssets(nextAssets); setGrids(nextGrids);
      setTypeId((value) => value || nextTypes.find((type) => type.parent_id)?.id || ""); setLocationId((value) => value || nextLocations[0]?.id || ""); setIntakeGridId((value) => value || nextLocations[0]?.grid_id || ""); setSelectedGridId((value) => value || nextGrids[0]?.id || "");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to load inventory."); } finally { setLoading(false); }
  };
  const loadCells = async (gridId: string) => { if (!gridId) { setCells([]); return; } try { setCells(await listGridCells(gridId)); } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to load grid cells."); } };
  useEffect(() => { void load(); }, []);
  useEffect(() => { void loadCells(selectedGridId); }, [selectedGridId]);
  useEffect(() => { if (selectedGrid) { setEditGridName(selectedGrid.name); setEditGridColumns(String(selectedGrid.columns)); setEditGridRows(String(selectedGrid.rows)); } }, [selectedGridId, grids]);

  const submitInventory = async (event: FormEvent) => {
    event.preventDefault(); const qty = Number(quantity);
    if (!typeId || !locationId || !label.trim() || (mode === "items" && (!Number.isInteger(qty) || qty < 1))) { setError("Choose a type and storage cell, then enter a description."); return; }
    try {
      if (mode === "items") { const item = await createItem({ itemTypeId: typeId, locationId, label: label.trim(), quantity: qty }); setItems((current) => [...current, item]); }
      else { const asset = await createAsset({ itemTypeId: typeId, locationId, label: label.trim(), rfid: rfid.trim() || undefined }); setAssets((current) => [...current, asset]); }
      setLabel(""); setRfid(""); setQuantity("1"); void loadCells(selectedGridId);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to save."); }
  };
  const adjust = async (item: Item, delta: 1 | -1) => { try { const updated = await adjustItem(item.id, delta); setItems((current) => current.map((value) => value.id === updated.id ? updated : value)); } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to adjust."); } };
  const move = async () => {
    if (!movingRecord || !moveLocationId) { setError("Choose a destination storage cell."); return; }
    try {
      if (movingKind === "items") { const updated = await moveItem(movingRecord.id, moveLocationId); setItems((current) => current.map((value) => value.id === updated.id ? updated : value)); }
      else { const updated = await moveAsset(movingRecord.id, moveLocationId); setAssets((current) => current.map((value) => value.id === updated.id ? updated : value)); }
      setMovingRecord(null); setMoveLocationId(""); void loadCells(selectedGridId);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to move inventory."); }
  };
  const submitGrid = async (event: FormEvent) => {
    event.preventDefault(); const columns = Number(newGridColumns); const gridRowsNumber = Number(newGridRows);
    if (!gridCode.trim() || !newGridName.trim() || !Number.isInteger(columns) || !Number.isInteger(gridRowsNumber) || columns < 1 || gridRowsNumber < 1) { setError("Enter a grid code, name, and positive whole-number dimensions."); return; }
    try { const grid = await createLocationGrid({ code: gridCode, name: newGridName, columns, rows: gridRowsNumber }); setGridCode(""); setNewGridName(""); await load(); setSelectedGridId(grid.id); } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to create grid."); }
  };
  const saveGrid = async () => {
    if (!selectedGrid) return; const columns = Number(editGridColumns); const gridRowsNumber = Number(editGridRows);
    try { await updateLocationGrid(selectedGrid.id, { name: editGridName || selectedGrid.name, columns, rows: gridRowsNumber }); await load(); await loadCells(selectedGrid.id); } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to update grid."); }
  };
  const removeGrid = async () => {
    if (!selectedGrid || !window.confirm(`Delete ${selectedGrid.name}? This only works when all cells are empty.`)) return;
    try { await deleteLocationGrid(selectedGrid.id); setSelectedGridId(""); await load(); } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to delete grid."); }
  };
  const chooseGrid = (id: string) => { setSelectedGridId(id); };

  return <main className="mx-auto max-w-7xl p-5 sm:p-8">
    <section className="rounded-xl bg-primary p-8 text-primary-foreground"><p className="text-xs font-bold uppercase tracking-widest text-primary-foreground/70">Hackerspace Operations</p><h1 className="mt-2 font-serif text-4xl">Inventory catalog</h1><p className="mt-3 text-primary-foreground/75">Counted stock and tracked assets, assigned to addressable storage cells.</p></section>
    <nav className="mt-5 flex gap-2"><Button type="button" variant={page === "inventory" ? "default" : "outline"} onClick={() => setPage("inventory")}><Box className="mr-2 h-4 w-4" />Inventory</Button><Button type="button" variant={page === "locations" ? "default" : "outline"} onClick={() => setPage("locations")}><Grid3X3 className="mr-2 h-4 w-4" />Locations</Button><Button type="button" variant="outline" onClick={() => void load()}><RefreshCw className="mr-2 h-4 w-4" />Refresh</Button></nav>
    {error && <Alert className="mt-5" variant="destructive">{error}</Alert>}
    {page === "inventory" ? <section className="mt-6 grid gap-6 lg:grid-cols-[360px_1fr]">
      <Card><CardHeader><div className="flex gap-2"><Button type="button" size="sm" variant={mode === "items" ? "default" : "outline"} onClick={() => setMode("items")}><Box className="mr-2 h-4 w-4" />Items</Button><Button type="button" size="sm" variant={mode === "assets" ? "default" : "outline"} onClick={() => setMode("assets")}><Radio className="mr-2 h-4 w-4" />Assets</Button></div><CardTitle>Add {mode === "items" ? "item" : "asset"}</CardTitle></CardHeader><CardContent><form className="space-y-4" onSubmit={submitInventory}><Select value={typeId} onValueChange={setTypeId}><SelectTrigger><SelectValue placeholder="Type" /></SelectTrigger><SelectContent>{leafTypes.map((type) => <SelectItem key={type.id} value={type.id}>{type.name}</SelectItem>)}</SelectContent></Select><StorageCellPicker grids={grids} locations={locations} gridId={intakeGridId} locationId={locationId} onGridChange={setIntakeGridId} onLocationChange={setLocationId} /><Input value={label} onChange={(event) => setLabel(event.target.value)} placeholder="Description" />{mode === "items" ? <Input type="number" min="1" value={quantity} onChange={(event) => setQuantity(event.target.value)} /> : <Input value={rfid} onChange={(event) => setRfid(event.target.value)} placeholder="RFID tag (optional)" />}<Button className="w-full"><PackagePlus className="mr-2 h-4 w-4" />Add {mode === "items" ? "item" : "asset"}</Button></form></CardContent></Card>
      <Card><CardHeader className="flex-row items-center justify-between space-y-0"><div><CardTitle>{mode === "items" ? "Counted items" : "Tracked assets"}</CardTitle><p className="mt-1 text-sm text-muted-foreground">Every record is stored in a grid cell.</p></div><MapPin className="h-5 w-5 text-muted-foreground" /></CardHeader><CardContent>{movingRecord && <div className="mb-5 rounded-lg border bg-muted/40 p-4"><p className="mb-3 text-sm font-medium">Move {movingRecord.label} from {movingRecord.location_name}</p><StorageCellPicker grids={grids} locations={locations} gridId={moveGridId} locationId={moveLocationId} onGridChange={setMoveGridId} onLocationChange={setMoveLocationId} /><div className="mt-3 flex gap-3"><Button type="button" onClick={() => void move()}>Confirm move</Button><Button type="button" variant="outline" onClick={() => { setMovingRecord(null); setMoveLocationId(""); }}>Cancel</Button></div></div>}<Table><TableHeader><TableRow><TableHead>SKU</TableHead><TableHead>Description</TableHead><TableHead>Location</TableHead>{mode === "items" && <TableHead>Quantity</TableHead>}<TableHead /></TableRow></TableHeader><TableBody>{rows.map((record) => <TableRow key={record.id}><TableCell className="font-mono text-xs">{record.sku}</TableCell><TableCell><span className="block font-medium">{record.label}</span><span className="text-xs text-muted-foreground">{record.item_type_name}</span></TableCell><TableCell>{record.location_name}</TableCell>{mode === "items" && <TableCell>{(record as Item).quantity}</TableCell>}<TableCell><div className="flex justify-end gap-1">{mode === "items" && <><Button type="button" size="sm" variant="outline" onClick={() => void adjust(record as Item, -1)}><Minus className="h-3 w-3" /></Button><Button type="button" size="sm" variant="outline" onClick={() => void adjust(record as Item, 1)}><Plus className="h-3 w-3" /></Button></>}<Button type="button" size="sm" variant="outline" onClick={() => { setMovingRecord(record); setMovingKind(mode); setMoveGridId(locations.find((location) => location.id === record.location_id)?.grid_id || grids[0]?.id || ""); setMoveLocationId(""); }}>Move</Button></div></TableCell></TableRow>)}{!loading && rows.length === 0 && <TableRow><TableCell className="text-center text-muted-foreground">No {mode} yet.</TableCell></TableRow>}</TableBody></Table></CardContent></Card>
    </section> : <section className="mt-6 grid gap-6 lg:grid-cols-[340px_1fr]">
      <Card><CardHeader><CardTitle>Create storage grid</CardTitle></CardHeader><CardContent><form className="space-y-4" onSubmit={submitGrid}><Input value={gridCode} onChange={(event) => setGridCode(event.target.value)} placeholder="Code, e.g. PARTS-CAB" /><Input value={newGridName} onChange={(event) => setNewGridName(event.target.value)} placeholder="Name, e.g. Parts cabinet" /><div className="grid grid-cols-2 gap-3"><Input type="number" min="1" max="100" value={newGridColumns} onChange={(event) => setNewGridColumns(event.target.value)} placeholder="Columns" /><Input type="number" min="1" max="100" value={newGridRows} onChange={(event) => setNewGridRows(event.target.value)} placeholder="Rows" /></div><p className="text-xs text-muted-foreground">Columns use Excel-style addresses: A through Z, then AA.</p><Button className="w-full"><Grid3X3 className="mr-2 h-4 w-4" />Create grid</Button></form><div className="mt-8 border-t pt-5"><p className="mb-2 text-xs font-bold uppercase tracking-wider text-muted-foreground">Existing grids</p><div className="space-y-2">{grids.map((grid) => <Button type="button" key={grid.id} variant={grid.id === selectedGridId ? "default" : "outline"} className="w-full justify-between" onClick={() => chooseGrid(grid.id)}><span>{grid.name}</span><span className="font-mono text-xs">{grid.columns} x {grid.rows}</span></Button>)}</div></div></CardContent></Card>
      <Card className="min-w-0"><CardHeader className="flex-row items-center justify-between space-y-0"><div><CardTitle>{selectedGrid?.name || "Select a grid"}</CardTitle>{selectedGrid && <p className="mt-1 text-sm text-muted-foreground">{selectedGrid.code} · {selectedGrid.cell_count} cells</p>}</div>{selectedGrid && <Button type="button" variant="destructive" size="sm" onClick={() => void removeGrid()}><Trash2 className="mr-2 h-4 w-4" />Delete</Button>}</CardHeader><CardContent>{selectedGrid ? <><div className="mb-6 grid gap-3 sm:grid-cols-[1fr_120px_120px_auto]"><Input value={editGridName} onChange={(event) => setEditGridName(event.target.value)} aria-label="Grid name" /><Input type="number" min="1" max="100" value={editGridColumns} onChange={(event) => setEditGridColumns(event.target.value)} aria-label="Columns" /><Input type="number" min="1" max="100" value={editGridRows} onChange={(event) => setEditGridRows(event.target.value)} aria-label="Rows" /><Button type="button" onClick={() => void saveGrid()}>Save grid</Button></div><div className="max-w-full overflow-x-auto overscroll-x-contain rounded-lg border bg-muted/20 p-3"><div className="grid w-max gap-1" style={{ gridTemplateColumns: `repeat(${selectedGrid.columns}, 48px)` }}>{cells.map((cell) => <div key={cell.id} className={`min-h-14 rounded border px-2 py-3 text-center text-xs font-semibold ${cell.inventory_count ? "border-primary bg-primary/10 text-primary" : "bg-background text-muted-foreground"}`} title={`${cell.inventory_count} inventory records`}><span className="block font-mono">{cell.address}</span>{cell.inventory_count > 0 && <span className="mt-1 block text-[10px]">{cell.inventory_count} used</span>}</div>)}</div></div><p className="mt-3 text-xs text-muted-foreground">Scroll the grid horizontally to view additional columns. Shrinking or deleting a grid is blocked while removed cells contain inventory.</p></> : <p className="text-muted-foreground">Create a storage grid to start assigning inventory to cells.</p>}</CardContent></Card>
    </section>}
  </main>;
};
