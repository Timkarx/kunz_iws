import { type FormEvent, useEffect, useState } from "react";
import { Minus, PackagePlus, Plus, RefreshCw } from "lucide-react";
import { adjustStockLot, createStockLot, listItemTypes, listStockLots, type ItemType, type StockLot } from "./api";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

export const App = () => {
  const [itemTypes, setItemTypes] = useState<ItemType[]>([]);
  const [lots, setLots] = useState<StockLot[]>([]);
  const [itemTypeId, setItemTypeId] = useState("");
  const [label, setLabel] = useState("");
  const [sku, setSku] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [adjustingId, setAdjustingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = async (signal?: AbortSignal) => {
    setLoading(true); setError(null);
    try {
      const [types, stockLots] = await Promise.all([listItemTypes(), listStockLots(signal)]);
      setItemTypes(types); setLots(stockLots);
      setItemTypeId((current) => current || types.find((type) => type.parent_id !== null)?.id || "");
    } catch (cause) { if (!signal?.aborted) setError(cause instanceof Error ? cause.message : "Unable to load inventory."); }
    finally { if (!signal?.aborted) setLoading(false); }
  };

  useEffect(() => { const controller = new AbortController(); void loadData(controller.signal); return () => controller.abort(); }, []);

  const createLot = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const parsedQuantity = Number(quantity);
    if (!itemTypeId || !label.trim() || !Number.isInteger(parsedQuantity) || parsedQuantity < 1) { setError("Select a type, enter a label, and use a whole quantity of at least 1."); return; }
    setSaving(true); setError(null);
    try { const lot = await createStockLot({ itemTypeId, label: label.trim(), sku: sku.trim() || undefined, quantity: parsedQuantity }); setLots((current) => [...current, lot].sort((a, b) => a.item_type_name.localeCompare(b.item_type_name) || a.label.localeCompare(b.label))); setLabel(""); setSku(""); setQuantity("1"); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to add inventory."); }
    finally { setSaving(false); }
  };

  const adjustLot = async (lot: StockLot, delta: 1 | -1) => {
    setAdjustingId(lot.id); setError(null);
    try { const updated = await adjustStockLot(lot.id, delta); setLots((current) => current.map((currentLot) => currentLot.id === updated.id ? updated : currentLot)); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to adjust quantity."); }
    finally { setAdjustingId(null); }
  };

  const childTypes = itemTypes.filter((type) => type.parent_id !== null);
  return <main className="mx-auto max-w-7xl px-4 py-5 sm:px-6 sm:py-8 lg:px-8">
    <section className="rounded-xl bg-primary px-6 py-10 text-primary-foreground shadow-lg sm:px-10"><div className="flex flex-col gap-8 sm:flex-row sm:items-end sm:justify-between"><div className="max-w-2xl"><p className="mb-2 text-xs font-bold uppercase tracking-[.16em] text-primary-foreground/70">Donation Operations</p><h1 className="font-serif text-4xl tracking-tight sm:text-5xl">Inventory catalog</h1><p className="mt-3 text-primary-foreground/75">Track donated stock by useful generic type, even when the exact product is unknown.</p></div><div className="w-fit border border-primary-foreground/30 px-5 py-3 text-center"><strong className="block text-3xl font-semibold">{lots.reduce((total, lot) => total + lot.quantity, 0)}</strong><span className="text-xs uppercase tracking-wider text-primary-foreground/70">items in stock</span></div></div></section>
    <section className="mt-6 grid gap-6 lg:grid-cols-[360px_minmax(0,1fr)]">
      <Card className="h-fit"><CardHeader><p className="text-xs font-bold uppercase tracking-[.16em] text-muted-foreground">Intake</p><CardTitle>Add stock lot</CardTitle></CardHeader><CardContent><form className="space-y-5" onSubmit={createLot}><label className="grid gap-2 text-sm font-medium">Item type<Select value={itemTypeId} onValueChange={setItemTypeId} disabled={saving || loading}><SelectTrigger><SelectValue placeholder="Choose a type" /></SelectTrigger><SelectContent>{childTypes.map((type) => <SelectItem key={type.id} value={type.id}>{type.name}</SelectItem>)}</SelectContent></Select></label><label className="grid gap-2 text-sm font-medium">Label<Input value={label} onChange={(event) => setLabel(event.target.value)} placeholder="Unknown USB-A to USB-B cable" disabled={saving} /></label><label className="grid gap-2 text-sm font-medium">SKU <span className="font-normal text-muted-foreground">optional</span><Input value={sku} onChange={(event) => setSku(event.target.value)} placeholder="Optional local or manufacturer SKU" disabled={saving} /></label><label className="grid gap-2 text-sm font-medium">Starting quantity<Input type="number" min="1" step="1" value={quantity} onChange={(event) => setQuantity(event.target.value)} disabled={saving} /></label><Button className="w-full" type="submit" disabled={saving || loading}><PackagePlus className="mr-2 h-4 w-4" />{saving ? "Adding stock..." : "Add stock"}</Button></form></CardContent></Card>
      <Card><CardHeader className="flex-row items-end justify-between space-y-0"><div><p className="mb-2 text-xs font-bold uppercase tracking-[.16em] text-muted-foreground">Current inventory</p><CardTitle>Stock lots</CardTitle></div><Button variant="outline" size="sm" type="button" onClick={() => void loadData()} disabled={loading}><RefreshCw className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`} />Refresh</Button></CardHeader><CardContent>{error ? <Alert variant="destructive" className="mb-4">{error}</Alert> : null}{loading ? <p className="py-8 text-sm text-muted-foreground">Loading inventory...</p> : null}{!loading && !error && lots.length === 0 ? <p className="py-8 text-sm text-muted-foreground">No stock lots have been added yet.</p> : null}{!loading && lots.length > 0 ? <Table><TableHeader><TableRow><TableHead className="pl-0">Item</TableHead><TableHead>Type</TableHead><TableHead>SKU</TableHead><TableHead>Quantity</TableHead><TableHead className="pr-0 text-right">Adjust</TableHead></TableRow></TableHeader><TableBody>{lots.map((lot) => <TableRow key={lot.id}><TableCell className="pl-0 font-semibold">{lot.label}</TableCell><TableCell className="text-muted-foreground">{lot.item_type_name}</TableCell><TableCell className="font-mono text-xs text-muted-foreground">{lot.sku || "-"}</TableCell><TableCell className="font-medium">{lot.quantity}</TableCell><TableCell className="pr-0"><div className="ml-auto flex w-fit gap-2"><Button aria-label={`Increase ${lot.label}`} size="sm" type="button" onClick={() => void adjustLot(lot, 1)} disabled={adjustingId === lot.id}><Plus className="h-4 w-4" /></Button><Button aria-label={`Decrease ${lot.label}`} variant="destructive" size="sm" type="button" onClick={() => void adjustLot(lot, -1)} disabled={adjustingId === lot.id || lot.quantity === 0}><Minus className="h-4 w-4" /></Button></div></TableCell></TableRow>)}</TableBody></Table> : null}</CardContent></Card>
    </section>
  </main>;
};
