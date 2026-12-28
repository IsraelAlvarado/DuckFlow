import { API } from './auth';

export async function primaryApi<T = any>(path = '', method = 'GET', body?: object): Promise<T> {
  const res = await fetch(`${API}/api/v1/primary${path}`, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : String(res.status));
  return data as T;
}

export interface DefectSpec { id: string; max: number; }
export interface PrimaryConfig {
  delete_roles: string[]; list_limit: number; required: string[]; shifts: string[];
  rooms: { id: string; modules: number }[]; product_types: { id: string; group: string }[];
  uniformity_max: Record<string, number>; temperature: { min: number; max: number; controlled: string[] };
  defects: Record<string, DefectSpec[]>; sizes: string[]; flags: Record<string, string[]>;
}
export interface PrimaryRecord {
  id: string; recorded_at: string; lot: string; production_order: string; shift: string; room: string; module: string;
  thermometer: string; analyst: string; product_type: string; size: string; uniformity: number | null;
  temp_whole: number | null; temp_tail: number | null; temp_peeled: number | null; temp_hopper: number | null;
  temp_ambient: number | null; chlorine_ppm: number | null; sample_units: number | null; defects_units: number | null;
  defects_pct: number | null; cert_asc: string; cert_bap: string; sulfite: string; contamination_free: string;
  corrective_action: string; observations: string; conclusion: string; defects?: Record<string, number>;
}
export interface Check { status: 'ok' | 'fail'; min?: number; max?: number; }
export interface PrimaryEvaluation {
  computed: { defects_units: number; defects_pct?: number }; checks: Record<string, Check>;
  defects: Record<string, { units: number; pct: number; max: number; status: 'ok' | 'fail' }>;
  missing: string[]; conclusion: string;
}

export const NUMBER_FIELDS = ['uniformity', 'temp_whole', 'temp_tail', 'temp_peeled', 'temp_hopper', 'temp_ambient', 'chlorine_ppm', 'sample_units'];
