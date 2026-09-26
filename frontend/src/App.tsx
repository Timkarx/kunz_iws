import { type FormEvent, useEffect, useState } from "react";
import { Minus, PackagePlus, Plus, RefreshCw } from "lucide-react";
import { createItem, decreaseItem, listItems, type InventoryItem } from "./api";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

export const App = () => {
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [sku, setSku] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [adjustingSku, setAdjustingSku] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadItems = async (signal?: AbortSignal) => {
    setLoading(true); setError(null);
    try { setItems(await listItems(signal)); }
    catch (cause) { if (!signal?.aborted) setError(cause instanceof Error ? cause.message : "Unable to load inventory."); }
    finally { if (!signal?.aborted) setLoading(false); }
  };

  useEffect(() => { const controller = new AbortController(); void loadItems(controller.signal); return () => controller.abort(); }, []);

  const addItem = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cleanSku = sku.trim();
    if (!cleanSku) { setError("Enter a SKU."); return; }
    setSaving(true); setError(null);
    try { const item = await createItem(cleanSku, 1); setItems((current) => [...current.filter((currentItem) => currentItem.sku !== item.sku), item].sort((a, b) => a.sku.localeCompare(b.sku))); setSku(""); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to add inventory."); }
    finally { setSaving(false); }
  };

  const adjustQuantity = async (item: InventoryItem, adjustment: 1 | -1) => {
    setAdjustingSku(item.sku); setError(null);
    try {
      const updated = adjustment === 1
        ? await createItem(item.sku, 1)
        : await decreaseItem(item.sku, 1);
      setItems((current) => current.map((currentItem) => currentItem.sku === updated.sku ? updated : currentItem));
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to adjust quantity."); }
    finally { setAdjustingSku(null); }
  };

  return (
    <main className="mx-auto max-w-7xl px-4 py-5 sm:px-6 sm:py-8 lg:px-8">
      <section className="rounded-xl bg-primary px-6 py-10 text-primary-foreground shadow-lg sm:px-10"><div className="flex flex-col gap-8 sm:flex-row sm:items-end sm:justify-between"><div className="max-w-2xl"><p className="mb-2 text-xs font-bold uppercase tracking-[.16em] text-primary-foreground/70">Donation Operations</p><h1 className="font-serif text-4xl tracking-tight sm:text-5xl">Inventory catalog</h1><p className="mt-3 text-primary-foreground/75">Track each unique SKU and its current quantity.</p></div><div className="w-fit border border-primary-foreground/30 px-5 py-3 text-center"><strong className="block text-3xl font-semibold">{items.reduce((total, item) => total + item.quantity, 0)}</strong><span className="text-xs uppercase tracking-wider text-primary-foreground/70">items in stock</span></div></div></section>

      <section className="mt-6 grid gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
        <Card className="h-fit"><CardHeader><p className="text-xs font-bold uppercase tracking-[.16em] text-muted-foreground">Intake</p><CardTitle>Add inventory</CardTitle></CardHeader><CardContent><form className="space-y-5" onSubmit={addItem}><label className="grid gap-2 text-sm font-medium">SKU<Input value={sku} onChange={(event) => setSku(event.target.value)} maxLength={255} placeholder="DON-0042" disabled={saving} /></label><Button className="w-full" type="submit" disabled={saving}><PackagePlus className="mr-2 h-4 w-4" />{saving ? "Adding item..." : "Add item"}</Button></form></CardContent></Card>

        <Card><CardHeader className="flex-row items-end justify-between space-y-0"><div><p className="mb-2 text-xs font-bold uppercase tracking-[.16em] text-muted-foreground">Current inventory</p><CardTitle>SKU quantities</CardTitle></div><Button variant="outline" size="sm" type="button" onClick={() => void loadItems()} disabled={loading}><RefreshCw className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`} />Refresh</Button></CardHeader><CardContent>
          {error ? <Alert variant="destructive" className="mb-4">{error}</Alert> : null}
          {loading ? <p className="py-8 text-sm text-muted-foreground">Loading inventory...</p> : null}
          {!loading && !error && items.length === 0 ? <p className="py-8 text-sm text-muted-foreground">No SKUs have been added yet.</p> : null}
          {!loading && items.length > 0 ? <Table><TableHeader><TableRow><TableHead className="pl-0">SKU</TableHead><TableHead>Quantity</TableHead><TableHead className="pr-0 text-right">Adjust stock</TableHead></TableRow></TableHeader><TableBody>{items.map((item) => <TableRow key={item.sku}><TableCell className="pl-0 font-semibold">{item.sku}</TableCell><TableCell className="font-medium">{item.quantity}</TableCell><TableCell className="pr-0"><div className="ml-auto flex w-fit gap-2"><Button aria-label={`Increase ${item.sku} quantity`} size="sm" type="button" onClick={() => void adjustQuantity(item, 1)} disabled={adjustingSku === item.sku}><Plus className="h-4 w-4" /></Button><Button aria-label={`Decrease ${item.sku} quantity`} variant="destructive" size="sm" type="button" onClick={() => void adjustQuantity(item, -1)} disabled={adjustingSku === item.sku || item.quantity === 0}><Minus className="h-4 w-4" /></Button></div></TableCell></TableRow>)}</TableBody></Table> : null}
        </CardContent></Card>
      </section>
    </main>
  );
};
