<script lang="ts">
  import './styles/ModulePlaceholder.css';
  import SettingsMenu from './SettingsMenu.svelte';
  import { API } from '../state/auth';
  import { t } from '../state/i18n';

  export let id: string;
  export let ui: any = null;
  export let onHome: () => void;
</script>

<div class="mp-page">
  <header class="mp-topbar">
    <button class="mp-btn" on:click={onHome}>{$t('app.home')}</button>
    <h1 class="mp-heading">{$t(`hub.${id}.title`)}</h1>
    <SettingsMenu {ui} apiBase={API} />
  </header>
  <main class="mp-main">
    <h2 class="mp-title">{$t('hub.empty.title')}</h2>
    <p class="mp-text">{$t('hub.empty.text')}</p>
  </main>
</div>
