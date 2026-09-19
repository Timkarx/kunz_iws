export type InventoryItem = {
  id: string;
  sku: string;
  condition: string;
  created_at: string;
};

const apiBase = (import.meta.env.VITE_API_URL || "/api").replace(/\/$/, "");

const readError = async (response: Response) => {
  try {
    const payload = (await response.json()) as { detail?: string };
    return payload.detail || response.statusText;
  } catch {
    return response.statusText;
  }
};

export const listItems = async (signal?: AbortSignal): Promise<InventoryItem[]> => {
  const response = await fetch(`${apiBase}/items`, { headers: { Accept: "application/json" }, signal });
  if (!response.ok) throw new Error(await readError(response));
  return response.json() as Promise<InventoryItem[]>;
};

export const createItem = async (sku: string, condition: string): Promise<InventoryItem> => {
  const response = await fetch(`${apiBase}/items`, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify({ sku, condition }),
  });
  if (!response.ok) throw new Error(await readError(response));
  return response.json() as Promise<InventoryItem>;
};

export const deleteItem = async (id: string): Promise<void> => {
  const response = await fetch(`${apiBase}/items/${encodeURIComponent(id)}`, { method: "DELETE" });
  if (!response.ok) throw new Error(await readError(response));
};
