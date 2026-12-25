import { derived } from 'svelte/store';
import { settings } from './settings';

type Dictionary = Record<string, string>;

function merge(files: Record<string, unknown>): Dictionary {
  return Object.assign({}, ...Object.values(files)) as Dictionary;
}

const dictionaries: Record<string, Dictionary> = {
  es: merge(import.meta.glob('../i18n/es/*.json', { eager: true, import: 'default' })),
  en: merge(import.meta.glob('../i18n/en/*.json', { eager: true, import: 'default' })),
};
const FALLBACK = 'es';

export const t = derived(settings, ($s) => {
  const dict = dictionaries[$s.language] ?? dictionaries[FALLBACK];
  return (key: string, params: Record<string, string | number> = {}): string => {
    const text = dict[key] ?? dictionaries[FALLBACK][key] ?? key;
    return text.replace(/\{(\w+)\}/g, (_, name) => String(params[name] ?? ''));
  };
});
