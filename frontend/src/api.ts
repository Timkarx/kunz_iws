export type InventoryItem = {
  sku: string;
  quantity: number;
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

export const createItem = async (sku: string, quantity: number): Promise<InventoryItem> => {
  const response = await fetch(`${apiBase}/items`, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify({ sku, quantity }),
  });
  if (!response.ok) throw new Error(await readError(response));
  return response.json() as Promise<InventoryItem>;
};

export const decreaseItem = async (sku: string, quantity: number): Promise<InventoryItem> => {
  const response = await fetch(`${apiBase}/items/${encodeURIComponent(sku)}?quantity=${quantity}`, { method: "DELETE" });
  if (!response.ok) throw new Error(await readError(response));
  return response.json() as Promise<InventoryItem>;
};
