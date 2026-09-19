import { FormEvent, useEffect, useState } from "react";
import { createItem, deleteItem, listItems, type InventoryItem } from "./api";

const formatDate = (value: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));

export const App = () => {
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [sku, setSku] = useState("");
  const [condition, setCondition] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [removingId, setRemovingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadItems = async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      setItems(await listItems(signal));
    } catch (cause) {
      if (!signal?.aborted) setError(cause instanceof Error ? cause.message : "Unable to load inventory.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  };

  useEffect(() => {
    const controller = new AbortController();
    void loadItems(controller.signal);
    return () => controller.abort();
  }, []);

  const addItem = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cleanSku = sku.trim();
    const cleanCondition = condition.trim();
    if (!cleanSku || !cleanCondition) {
      setError("SKU and condition are required.");
      return;
    }

    setSaving(true);
    setError(null);
    try {
      const item = await createItem(cleanSku, cleanCondition);
      setItems((current) => [item, ...current]);
      setSku("");
      setCondition("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to add inventory item.");
    } finally {
      setSaving(false);
    }
  };

  const removeItem = async (item: InventoryItem) => {
    if (!window.confirm(`Remove ${item.sku} (${item.condition}) from inventory?`)) return;
    setRemovingId(item.id);
    setError(null);
    try {
      await deleteItem(item.id);
      setItems((current) => current.filter((currentItem) => currentItem.id !== item.id));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to remove inventory item.");
    } finally {
      setRemovingId(null);
    }
  };

  return (
    <main>
      <section className="masthead">
        <div>
          <p className="eyebrow">Donation Operations</p>
          <h1>Inventory intake</h1>
          <p className="lede">Record each donated item independently, including its current condition.</p>
        </div>
        <div className="count" aria-label={`${items.length} items tracked`}>
          <strong>{items.length}</strong>
          <span>items tracked</span>
        </div>
      </section>

      <section className="workspace" aria-label="Inventory management">
        <form className="intake-form" onSubmit={addItem}>
          <div className="form-heading">
            <p className="eyebrow">New record</p>
            <h2>Receive donation</h2>
          </div>
          <label>
            SKU
            <input value={sku} onChange={(event) => setSku(event.target.value)} maxLength={255} placeholder="DON-0042" disabled={saving} />
          </label>
          <label>
            Condition
            <input value={condition} onChange={(event) => setCondition(event.target.value)} maxLength={255} placeholder="Lightly used" disabled={saving} />
          </label>
          <button type="submit" disabled={saving}>{saving ? "Adding record..." : "Add item"}</button>
        </form>

        <section className="inventory-list">
          <div className="list-heading">
            <div>
              <p className="eyebrow">Current stock</p>
              <h2>Individual records</h2>
            </div>
            <button className="refresh" type="button" onClick={() => void loadItems()} disabled={loading}>Refresh</button>
          </div>

          {error ? <div className="message error" role="alert">{error}</div> : null}
          {loading ? <p className="message">Loading inventory...</p> : null}
          {!loading && !error && items.length === 0 ? <p className="message">No donated items have been received yet.</p> : null}
          {!loading && items.length > 0 ? (
            <div className="table-wrap">
              <table>
                <thead><tr><th>SKU</th><th>Condition</th><th>Received</th><th>Record ID</th><th><span className="sr-only">Actions</span></th></tr></thead>
                <tbody>
                  {items.map((item) => (
                    <tr key={item.id}>
                      <td data-label="SKU"><strong>{item.sku}</strong></td>
                      <td data-label="Condition"><span className="condition">{item.condition}</span></td>
                      <td data-label="Received">{formatDate(item.created_at)}</td>
                      <td data-label="Record ID"><code>{item.id}</code></td>
                      <td className="action"><button type="button" className="remove" onClick={() => void removeItem(item)} disabled={removingId === item.id}>{removingId === item.id ? "Removing..." : "Remove"}</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </section>
      </section>
    </main>
  );
};
