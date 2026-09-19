import { type FormEvent, useEffect, useState } from "react";
import { PackagePlus, RefreshCw, Trash2 } from "lucide-react";
import { createItem, deleteItem, listItems, type InventoryItem } from "./api";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const formatDate = (value: string) => new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));

export const App = () => {
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [sku, setSku] = useState("");
  const [condition, setCondition] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [removingId, setRemovingId] = useState<string | null>(null);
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
    const cleanSku = sku.trim(); const cleanCondition = condition.trim();
    if (!cleanSku || !cleanCondition) { setError("SKU and condition are required."); return; }
    setSaving(true); setError(null);
    try { const item = await createItem(cleanSku, cleanCondition); setItems((current) => [item, ...current]); setSku(""); setCondition(""); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to add inventory item."); }
    finally { setSaving(false); }
  };

  const removeItem = async (item: InventoryItem) => {
    if (!window.confirm(`Remove ${item.sku} (${item.condition}) from inventory?`)) return;
    setRemovingId(item.id); setError(null);
    try { await deleteItem(item.id); setItems((current) => current.filter((currentItem) => currentItem.id !== item.id)); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to remove inventory item."); }
    finally { setRemovingId(null); }
  };

  return (
    <main className="mx-auto max-w-7xl px-4 py-5 sm:px-6 sm:py-8 lg:px-8">
      <section className="rounded-xl bg-primary px-6 py-10 text-primary-foreground shadow-lg sm:px-10">
        <div className="flex flex-col gap-8 sm:flex-row sm:items-end sm:justify-between">
          <div className="max-w-2xl"><p className="mb-2 text-xs font-bold uppercase tracking-[.16em] text-primary-foreground/70">Donation Operations</p><h1 className="font-serif text-4xl tracking-tight sm:text-5xl">Inventory intake</h1><p className="mt-3 text-primary-foreground/75">Record each donated item independently, including its current condition.</p></div>
          <div className="w-fit border border-primary-foreground/30 px-5 py-3 text-center"><strong className="block text-3xl font-semibold">{items.length}</strong><span className="text-xs uppercase tracking-wider text-primary-foreground/70">items tracked</span></div>
        </div>
      </section>

      <section className="mt-6 grid gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
        <Card className="h-fit">
          <CardHeader><p className="text-xs font-bold uppercase tracking-[.16em] text-muted-foreground">New record</p><CardTitle>Receive donation</CardTitle></CardHeader>
          <CardContent><form className="space-y-5" onSubmit={addItem}>
            <label className="grid gap-2 text-sm font-medium">SKU<Input value={sku} onChange={(event) => setSku(event.target.value)} maxLength={255} placeholder="DON-0042" disabled={saving} /></label>
            <label className="grid gap-2 text-sm font-medium">Condition<Input value={condition} onChange={(event) => setCondition(event.target.value)} maxLength={255} placeholder="Lightly used" disabled={saving} /></label>
            <Button className="w-full" type="submit" disabled={saving}><PackagePlus className="mr-2 h-4 w-4" />{saving ? "Adding record..." : "Add item"}</Button>
          </form></CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-end justify-between space-y-0"><div><p className="mb-2 text-xs font-bold uppercase tracking-[.16em] text-muted-foreground">Current stock</p><CardTitle>Individual records</CardTitle></div><Button variant="outline" size="sm" type="button" onClick={() => void loadItems()} disabled={loading}><RefreshCw className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`} />Refresh</Button></CardHeader>
          <CardContent>
            {error ? <Alert variant="destructive" className="mb-4">{error}</Alert> : null}
            {loading ? <p className="py-8 text-sm text-muted-foreground">Loading inventory...</p> : null}
            {!loading && !error && items.length === 0 ? <p className="py-8 text-sm text-muted-foreground">No donated items have been received yet.</p> : null}
            {!loading && items.length > 0 ? <Table><TableHeader><TableRow><TableHead className="pl-0">SKU</TableHead><TableHead>Condition</TableHead><TableHead>Received</TableHead><TableHead>Record ID</TableHead><TableHead className="pr-0 text-right">Actions</TableHead></TableRow></TableHeader><TableBody>{items.map((item) => <TableRow key={item.id}><TableCell className="pl-0 font-semibold">{item.sku}</TableCell><TableCell><Badge variant="secondary">{item.condition}</Badge></TableCell><TableCell className="whitespace-nowrap text-muted-foreground">{formatDate(item.created_at)}</TableCell><TableCell><code className="text-xs text-muted-foreground">{item.id}</code></TableCell><TableCell className="pr-0 text-right"><Button variant="destructive" size="sm" type="button" onClick={() => void removeItem(item)} disabled={removingId === item.id}><Trash2 className="mr-2 h-3.5 w-3.5" />{removingId === item.id ? "Removing..." : "Remove"}</Button></TableCell></TableRow>)}</TableBody></Table> : null}
          </CardContent>
        </Card>
      </section>
    </main>
  );
};
