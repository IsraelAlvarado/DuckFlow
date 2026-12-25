import { writable } from 'svelte/store';

export interface Settings {
  theme: string;
  language: string;
  model: string;
  sidebarCollapsed: boolean;
}

const KEY = 'duckflow.settings';
const defaults: Settings = { theme: 'system', language: 'es', model: '', sidebarCollapsed: false };

function read(): Settings {
  try {
    return { ...defaults, ...JSON.parse(localStorage.getItem(KEY) ?? '{}') };
  } catch {
    return { ...defaults };
  }
}

export const settings = writable<Settings>(read());

settings.subscribe((value) => {
  try {
    localStorage.setItem(KEY, JSON.stringify(value));
  } catch {
    /* almacenamiento no disponible */
  }
  const dark = value.theme === 'dark' || (value.theme === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.documentElement.lang = value.language;
});

matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => settings.update((s) => ({ ...s })));
