<script lang="ts">
  import './components/styles/Workspace.css';
  import { onMount } from 'svelte';
  import App from './App.svelte';
  import TeamsModule from './components/TeamsModule.svelte';
  import ReceptionModule from './components/ReceptionModule.svelte';
  import LaboratoryModule from './components/LaboratoryModule.svelte';
  import PrimaryModule from './components/PrimaryModule.svelte';
  import ModulePlaceholder from './components/ModulePlaceholder.svelte';
  import SettingsMenu from './components/SettingsMenu.svelte';
  import { API, authRequired, MODULE_KEY } from './state/auth';
  import { t } from './state/i18n';

  let ui: any = null;
  let modules: { id: string; ready?: boolean }[] = [];
  let current = sessionStorage.getItem(MODULE_KEY) ?? 'hub';

  const open = (id: string): void => {
    current = id;
    id === 'hub' ? sessionStorage.removeItem(MODULE_KEY) : sessionStorage.setItem(MODULE_KEY, id);
  };
  const home = (): void => open('hub');

  const available = (id: string): boolean => id !== 'teams' || $authRequired;

  onMount(async () => {
    try {
      const options = await (await fetch(`${API}/api/v1/options`)).json();
      ui = options.ui;
      modules = ui.modules;
    } catch {
      modules = [];
    }
  });
</script>

{#if current === 'analyzer'}
  <App onHome={home} />
{:else if current === 'teams'}
  <TeamsModule {ui} onHome={home} />
{:else if current === 'reception'}
  <ReceptionModule {ui} onHome={home} />
{:else if current === 'laboratory'}
  <LaboratoryModule {ui} onHome={home} />
{:else if current === 'primary_processes'}
  <PrimaryModule {ui} onHome={home} />
{:else if modules.some((m) => m.id === current)}
  <ModulePlaceholder id={current} {ui} onHome={home} />
{:else}
  <main class="hub">
    <header class="hub-header">
      <h1 class="hub-title">ADIAN</h1>
      <SettingsMenu {ui} apiBase={API} />
    </header>
    <p class="hub-subtitle">{$t('hub.subtitle')}</p>
    <section class="hub-grid">
      {#each modules as module (module.id)}
        <button class="hub-card" on:click={() => open(module.id)} disabled={!available(module.id)}>
          <svg class="hub-icon" viewBox="0 0 48 48" aria-hidden="true">
            {#if module.id === 'teams'}
              <rect x="5" y="8" width="11" height="32" rx="2" /><rect x="19" y="8" width="11" height="22" rx="2" /><rect x="33" y="8" width="11" height="27" rx="2" />
            {:else if module.id === 'reception'}
              <path d="M6 28h10l2 4h12l2-4h10v12a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2z" /><path d="M20 6h8v10h6L24 26 14 16h6z" />
            {:else if module.id === 'laboratory'}
              <path d="M18 6h12v4h-2v10l10 18a3 3 0 0 1-2.6 4.5H12.6A3 3 0 0 1 10 38l10-18V10h-2z" />
            {:else if module.id === 'primary_processes'}
              <rect x="6" y="12" width="10" height="12" rx="1.5" /><rect x="19" y="12" width="10" height="12" rx="1.5" /><rect x="32" y="12" width="10" height="12" rx="1.5" /><rect x="4" y="29" width="40" height="9" rx="4.5" />
            {:else if module.id === 'production_orders'}
              <rect x="10" y="6" width="28" height="36" rx="3" /><path d="M18 4h12v6H18z" /><path d="M16 20h16M16 27h16M16 34h10" />
            {:else if module.id === 'value_added'}
              <path d="M24 4l5.6 12 13 1.6-9.6 9 2.6 12.9L24 32.4 12.4 39.5 15 26.6 5.4 17.6l13-1.6z" />
            {:else}
              <rect x="6" y="26" width="8" height="16" rx="1.5" /><rect x="20" y="16" width="8" height="26" rx="1.5" /><rect x="34" y="6" width="8" height="36" rx="1.5" />
            {/if}
          </svg>
          <span class="hub-card-title">{$t(`hub.${module.id}.title`)}</span>
          <span class="hub-card-text">{$t(`hub.${module.id}.text`)}</span>
          {#if module.ready === false}<span class="hub-card-note">{$t('hub.soon')}</span>{/if}
          {#if !available(module.id)}<span class="hub-card-note">{$t('hub.needsLogin')}</span>{/if}
        </button>
      {/each}
    </section>
  </main>
{/if}
