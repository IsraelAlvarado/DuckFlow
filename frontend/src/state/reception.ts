import { API } from './auth';

export async function receptionApi<T = any>(path = '', method = 'GET', body?: object): Promise<T> {
  const res = await fetch(`${API}/api/v1/reception${path}`, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : String(res.status));
  return data as T;
}

export interface Reception {
  id: string; lot: string; material: string; origin_type: string; origin_name: string; station: string; pond: string;
  weight: number; unit: string; weight_kg: number; containers: number; container_type: string;
  received_at: string; notes: string; created_by: string;
  cert_asc: string; cert_bap: string; sulfite: string; contamination_free: string;
}

export interface LabelConfig { width_mm: number; height_mm: number; margin_mm: number; qr: boolean; per_container: boolean; }

export interface ReceptionConfig {
  materials: string[]; origin_types: string[]; units: string[]; default_unit: string;
  container_types: string[]; default_container: string; max_weight: number; max_containers: number;
  list_limit: number; label: LabelConfig; delete_roles: string[]; flags: Record<string, string[]>;
}

export interface Totals { count: number; weight_kg: number; containers: number; }

export const nowLocal = (): string => {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

export const KG_PER_LB = 0.45359237;
