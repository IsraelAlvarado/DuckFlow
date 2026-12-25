<script lang="ts">
  import './styles/InfoDialog.css';
  import { createEventDispatcher, onMount } from 'svelte';
  import { marked } from 'marked';
  import { settings } from '../state/settings';
  import { t } from '../state/i18n';

  export let manual: { path: string; fallback_language: string } | null = null;

  const dispatch = createEventDispatcher();
  let html = '';
  let state: 'loading' | 'ready' | 'error' = 'loading';

  const urlFor = (lang: string): string => (manual?.path ?? '').replace('{lang}', lang);

  async function fetchManual(lang: string): Promise<string | null> {
    const res = await fetch(urlFor(lang));
    const type = res.headers.get('content-type') ?? '';
    return res.ok && !type.includes('text/html') ? res.text() : null;
  }

  async function load(): Promise<void> {
    try {
      const text = (await fetchManual($settings.language)) ?? (await fetchManual(manual?.fallback_language ?? ''));
      if (text === null) throw new Error('missing');
      html = await marked.parse(text);
      state = 'ready';
    } catch {
      state = 'error';
    }
  }

  function onKey(e: KeyboardEvent): void {
    if (e.key === 'Escape') dispatch('close');
  }

  onMount(load);
</script>

<svelte:window on:keydown={onKey} />

<div class="info-overlay" role="presentation" on:click|self={() => dispatch('close')}>
  <div class="info-dialog" role="dialog" aria-modal="true" aria-label={$t('settings.infoTitle')}>
    <header class="info-header">
      <h2>{$t('settings.infoTitle')}</h2>
      <button class="info-close" on:click={() => dispatch('close')}>{$t('settings.infoClose')}</button>
    </header>
    <div class="info-body">
      {#if state === 'loading'}
        <p>{$t('settings.infoLoading')}</p>
      {:else if state === 'error'}
        <p>{$t('settings.infoError')}</p>
      {:else}
        <article class="info-doc">{@html html}</article>
      {/if}
    </div>
  </div>
</div>
