import { API } from './auth';

export async function labApi<T = any>(path: string, method = 'GET', body?: object): Promise<T> {
  const res = await fetch(`${API}/api/v1/lab${path}`, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : String(res.status));
  return data as T;
}

export interface LabField {
  key: string; type: 'select' | 'number' | 'bool' | 'text' | 'defects'; unit?: string; required?: boolean;
  options?: string[]; default?: number; integer?: boolean;
  limit?: { min?: number; max?: number; by?: { field: string; rules: Record<string, { min?: number; max?: number }> } };
  when?: { field: string; not_in?: string[]; in?: string[] };
}
export interface LabMethod { prefix: string; fields: LabField[]; calc?: string[]; min_filled?: number; }
export interface LabConfig {
  source_areas: string[]; delete_roles: string[]; list_limit: number; defect_types: string[];
  methods: Record<string, LabMethod>;
}
export interface Sample {
  id: string; code: string; method: string; source_area: string; reception_id: string | null; lot: string; material: string;
  sampled_at: string; delivered_by: string; notes: string; status: string; conclusion: string; created_by: string;
}
export interface Check { status: 'ok' | 'fail' | 'info'; min?: number | null; max?: number | null; }
export interface Evaluation { computed: Record<string, any>; checks: Record<string, Check>; missing: string[]; conclusion: string; }
export interface SampleDetail {
  sample: Sample;
  result: { data: Record<string, any>; computed: Record<string, any>; checks: Record<string, Check>; analyst: string; analyzed_at: string } | null;
  events: { username: string; action: string; detail: string; created_at: string }[];
  reception: any | null;
}

export const applies = (field: LabField, data: Record<string, any>): boolean => {
  const rule = field.when;
  if (!rule) return true;
  const current = data[rule.field];
  return rule.not_in ? !rule.not_in.includes(current ?? '') : (rule.in ?? []).includes(current);
};

export const limitFor = (field: LabField, data: Record<string, any>): { min?: number; max?: number } => {
  const limit = field.limit;
  if (!limit) return {};
  if (limit.by) return limit.by.rules[data[limit.by.field]] ?? {};
  return limit;
};
