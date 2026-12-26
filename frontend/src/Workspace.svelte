<script lang="ts">
  import './components/styles/Workspace.css';
  import { onMount } from 'svelte';
  import App from './App.svelte';
  import TeamsModule from './components/TeamsModule.svelte';
  import SettingsMenu from './components/SettingsMenu.svelte';
  import { API, authRequired, MODULE_KEY } from './state/auth';
  import { t } from './state/i18n';

  let ui: any = null;
  let modules: { id: string }[] = [];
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
{:else}
  <main class="hub">
    <header class="hub-header">
      <h1 class="hub-title">DuckFlow</h1>
      <SettingsMenu {ui} apiBase={API} />
    </header>
    <p class="hub-subtitle">{$t('hub.subtitle')}</p>
    <section class="hub-grid">
      {#each modules as module (module.id)}
        <button class="hub-card" on:click={() => open(module.id)} disabled={!available(module.id)}>
          <svg class="hub-icon" viewBox="0 0 48 48" aria-hidden="true">
            {#if module.id === 'teams'}
              <rect x="5" y="8" width="11" height="32" rx="2" /><rect x="19" y="8" width="11" height="22" rx="2" /><rect x="33" y="8" width="11" height="27" rx="2" />
            {:else}
              <rect x="6" y="26" width="8" height="16" rx="1.5" /><rect x="20" y="16" width="8" height="26" rx="1.5" /><rect x="34" y="6" width="8" height="36" rx="1.5" />
            {/if}
          </svg>
          <span class="hub-card-title">{$t(`hub.${module.id}.title`)}</span>
          <span class="hub-card-text">{$t(`hub.${module.id}.text`)}</span>
          {#if !available(module.id)}<span class="hub-card-note">{$t('hub.needsLogin')}</span>{/if}
        </button>
      {/each}
    </section>
  </main>
{/if}
