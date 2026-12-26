import type { Card } from './teams';

const DAY_MS = 86400000;

export const toDay = (iso: string): number => Math.floor(Date.parse(`${iso}T00:00:00Z`) / DAY_MS);
export const fromDay = (day: number): string => new Date(day * DAY_MS).toISOString().slice(0, 10);
export const todayDay = (): number => toDay(new Date().toISOString().slice(0, 10));

export interface Span { start: number; end: number; }
export type Status = 'done' | 'late' | 'active' | 'upcoming' | 'unscheduled';

export function spanOf(card: Card): Span | null {
  const start = card.start_date || card.due_date;
  const end = card.due_date || card.start_date;
  return start && end ? { start: toDay(start), end: toDay(end) } : null;
}

export function statusOf(card: Card, today: number = todayDay()): Status {
  const span = spanOf(card);
  if (card.progress >= 100) return 'done';
  if (!span) return 'unscheduled';
  if (span.end < today) return 'late';
  return span.start <= today ? 'active' : 'upcoming';
}
