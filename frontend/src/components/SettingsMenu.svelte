<script lang="ts">
  import './styles/SettingsMenu.css';
  import { settings } from '../state/settings';
  import { t } from '../state/i18n';
  import InfoDialog from './InfoDialog.svelte';
  import AccountDialog from './AccountDialog.svelte';
  import { session } from '../state/auth';

  export let ui: any = null;
  export let apiBase = '';

  let open = false;
  let infoOpen = false;
  let accountOpen = false;
  let root: HTMLElement;
  let models: string[] = [];
  let defaultModel = '';
  let state: 'idle' | 'loading' | 'ready' | 'error' = 'idle';

  $: themes = ui?.themes ?? [];
  $: languages = ui?.languages ?? [];

  async function loadModels(): Promise<void> {
    state = 'loading';
    try {
      const res = await fetch(`${apiBase}/api/v1/assistant/models`);
      if (!res.ok) throw new Error(String(res.status));
      const data = await res.json();
      models = data.models;
      defaultModel = data.default;
      state = 'ready';
    } catch {
      state = 'error';
    }
  }

  function toggle(): void {
    open = !open;
    if (open && state !== 'ready') loadModels();
  }

  function set(key: string, value: string): void {
    settings.update((s) => ({ ...s, [key]: value }));
  }

  function onWindowClick(e: MouseEvent): void {
    if (open && root && !root.contains(e.target as Node)) open = false;
  }

  function onKey(e: KeyboardEvent): void {
    if (e.key === 'Escape') open = false;
  }
</script>

<svelte:window on:click={onWindowClick} on:keydown={onKey} />

<div class="st-root" bind:this={root}>
  <button class="st-btn" on:click={toggle} aria-label={$t('settings.title')} aria-expanded={open} title={$t('settings.title')}>
    <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" />
    </svg>
  </button>

  {#if open}
    <div class="st-panel" role="dialog" aria-label={$t('settings.title')}>
      <h3 class="st-title">{$t('settings.title')}</h3>

      <label class="st-field">
        <span>{$t('settings.theme')}</span>
        <select value={$settings.theme} on:change={(e) => set('theme', e.currentTarget.value)}>
          {#each themes as o}<option value={o.id}>{$t(`theme.${o.id}`)}</option>{/each}
        </select>
      </label>

      <label class="st-field">
        <span>{$t('settings.language')}</span>
        <select value={$settings.language} on:change={(e) => set('language', e.currentTarget.value)}>
          {#each languages as o}<option value={o.id}>{o.label}</option>{/each}
        </select>
      </label>

      <label class="st-field">
        <span>{$t('settings.model')}</span>
        <select value={$settings.model} on:change={(e) => set('model', e.currentTarget.value)} disabled={state !== 'ready'}>
          <option value="">{$t('settings.modelDefault')}{defaultModel ? ` (${defaultModel})` : ''}</option>
          {#each models as m}<option value={m}>{m}</option>{/each}
        </select>
        <small>
          {#if state === 'loading'}{$t('settings.modelLoading')}
          {:else if state === 'error'}{$t('settings.modelUnavailable')}
          {:else}{$t('settings.modelHint')}{/if}
        </small>
      </label>

      <button class="st-info" on:click={() => { infoOpen = true; open = false; }}>{$t('settings.info')}</button>
      {#if $session}
        <button class="st-info" on:click={() => { accountOpen = true; open = false; }}>{$t('account.open')}</button>
      {/if}
    </div>
  {/if}
</div>

{#if accountOpen}
  <AccountDialog on:close={() => (accountOpen = false)} />
{/if}

{#if infoOpen}
  <InfoDialog manual={ui?.manual} on:close={() => (infoOpen = false)} />
{/if}
