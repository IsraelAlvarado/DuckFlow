import { get, writable } from 'svelte/store';

export const API: string = import.meta.env.VITE_API_URL || '/api';

export interface SessionUser { username: string; role: string; }
export interface Session { token: string; user: SessionUser; }

const KEY = 'duckflow.auth';

function read(): Session | null {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? 'null');
  } catch {
    return null;
  }
}

export const session = writable<Session | null>(read());

session.subscribe((value) => {
  try {
    if (value) localStorage.setItem(KEY, JSON.stringify(value));
    else localStorage.removeItem(KEY);
  } catch {
    /* almacenamiento no disponible */
  }
});

export const MODULE_KEY = 'duckflow.module';
export const authRequired = writable<boolean>(true);

export const logout = (): void => {
  sessionStorage.removeItem(MODULE_KEY);
  session.set(null);
};

export const authUrl = (path: string): string => `${API}/api/v1/auth/${path}`;

function filenameFrom(disposition: string | null, fallback: string): string {
  if (!disposition) return fallback;
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  if (encoded) return decodeURIComponent(encoded[1]);
  const plain = /filename="?([^";]+)"?/i.exec(disposition);
  return plain ? plain[1] : fallback;
}

let installed = false;

export function installNetwork(): void {
  if (installed) return;
  installed = true;
  const nativeFetch = window.fetch.bind(window);

  window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : '';
    const current = get(session);
    if (!url.startsWith(API) || !current) return nativeFetch(input, init);
    const headers = new Headers(init?.headers);
    headers.set('Authorization', `Bearer ${current.token}`);
    const response = await nativeFetch(input, { ...init, headers });
    if (response.status === 401 && !url.includes('/auth/login')) session.set(null);
    return response;
  };

  const nativeOpen = window.open.bind(window);
  window.open = ((url?: string | URL, target?: string, features?: string) => {
    const href = typeof url === 'string' ? url : url?.href ?? '';
    if (!href.startsWith(API)) return nativeOpen(url, target, features);
    window.fetch(href).then(async (response) => {
      if (!response.ok) return;
      const blob = await response.blob();
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = filenameFrom(response.headers.get('content-disposition'), 'download');
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 10000);
    });
    return null;
  }) as typeof window.open;
}
