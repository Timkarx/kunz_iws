export type ItemType = { id: string; name: string; parent_id: string | null };
export type Location = { id: string; grid_id: string; grid_name: string; x: number; y: number; address: string };
export type LocationGrid = { id: string; code: string; name: string; parent_id: string | null; columns: number; rows: number; cell_count: number };
export type GridCell = Location & { inventory_count: number };
export type Item = { id: string; sku: string; item_type_name: string; label: string; location_id: string; location_name: string; quantity: number };
export type Asset = { id: string; sku: string; item_type_name: string; label: string; location_id: string; location_name: string; rfid_tag: string | null };

const apiBase = (import.meta.env.VITE_API_URL || "/api").replace(/\/$/, "");
const request = async <T>(path: string, init?: RequestInit) => {
  const response = await fetch(`${apiBase}${path}`, init);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || response.statusText);
  }
  return response.status === 204 ? undefined as T : response.json() as Promise<T>;
};
const json = (method: "POST" | "PATCH", body: object): RequestInit => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const listItemTypes = () => request<ItemType[]>("/item-types");
export const listLocations = () => request<Location[]>("/locations");
export const listLocationGrids = () => request<LocationGrid[]>("/location-grids");
export const listGridCells = (id: string) => request<GridCell[]>(`/location-grids/${id}/cells`);
export const createLocationGrid = (input: { code: string; name: string; columns: number; rows: number }) => request<LocationGrid>("/location-grids", json("POST", input));
export const updateLocationGrid = (id: string, input: { name: string; columns: number; rows: number }) => request<LocationGrid>(`/location-grids/${id}`, json("PATCH", input));
export const deleteLocationGrid = (id: string) => request<void>(`/location-grids/${id}`, { method: "DELETE" });
export const listItems = () => request<Item[]>("/items");
export const listAssets = () => request<Asset[]>("/assets");
export const createItem = (input: { itemTypeId: string; locationId: string; label: string; quantity: number }) => request<Item>("/items", json("POST", { item_type_id: input.itemTypeId, location_id: input.locationId, label: input.label, quantity: input.quantity }));
export const adjustItem = (id: string, delta: number) => request<Item>(`/items/${id}/adjustments`, json("POST", { delta }));
export const moveItem = (id: string, locationId: string) => request<Item>(`/items/${id}/location`, json("PATCH", { location_id: locationId }));
export const moveAsset = (id: string, locationId: string) => request<Asset>(`/assets/${id}/location`, json("PATCH", { location_id: locationId }));
export const createAsset = (input: { itemTypeId: string; locationId: string; label: string; rfid?: string }) => request<Asset>("/assets", json("POST", { item_type_id: input.itemTypeId, location_id: input.locationId, label: input.label, rfid_tag: input.rfid || null }));
