import { API } from './auth';

export async function teamsApi<T = any>(path: string, method = 'GET', body?: object): Promise<T> {
  const res = await fetch(`${API}/api/v1/teams${path}`, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : String(res.status));
  return data as T;
}

export interface Card {
  id: string; list_id: string; title: string; description: string; assignee: string;
  start_date: string; due_date: string; progress: number; labels: string[]; position: number; comment_count: number;
}
export interface BoardList { id: string; name: string; position: number; cards: Card[]; }
export interface Board {
  id: string; name: string; team_id: string; lists: BoardList[]; members: string[]; labels: Record<string, string>;
}
export interface TeamConfig {
  label_colors: Record<string, string>; poll_seconds: number; creators: string;
  limits: Record<string, number>; schedule: ScheduleConfig;
}
export interface ScheduleConfig {
  default_view: string; views: string[]; progress_step: number; default_scale: string;
  scales: Record<string, { px_per_day: number; tick_days: number }>;
  padding_days: number; row_height: number; label_width: number; min_bar_days: number;
}
