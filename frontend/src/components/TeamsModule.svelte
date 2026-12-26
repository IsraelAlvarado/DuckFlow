<script lang="ts">
  import './styles/TeamsModule.css';
  import './styles/TeamsSchedule.css';
  import { onMount } from 'svelte';
  import SettingsMenu from './SettingsMenu.svelte';
  import TeamView from './TeamView.svelte';
  import BoardView from './BoardView.svelte';
  import { API, session } from '../state/auth';
  import { teamsApi, type TeamConfig } from '../state/teams';
  import { t } from '../state/i18n';

  export let ui: any = null;
  export let onHome: () => void;

  const NAV_KEY = 'duckflow.teams.nav';
  const saved = JSON.parse(sessionStorage.getItem(NAV_KEY) ?? '{}');

  let teamId: string = saved.teamId ?? '';
  let boardId: string = saved.boardId ?? '';
  let teams: any[] = [];
  let config: TeamConfig | null = null;
  let name = '';
  let description = '';
  let error = '';
  let loading = false;

  $: sessionStorage.setItem(NAV_KEY, JSON.stringify({ teamId, boardId }));
  $: canCreate = config ? config.creators !== 'admin' || $session?.user.role === 'admin' : false;

  async function load(): Promise<void> {
    try {
      teams = (await teamsApi('')).teams;
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  }

  async function create(): Promise<void> {
    loading = true; error = '';
    try {
      const data = await teamsApi('', 'POST', { name, description });
      name = ''; description = '';
      await load();
      teamId = data.id;
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      loading = false;
    }
  }

  const openTeam = (id: string): void => { teamId = id; boardId = ''; };
  const backToTeams = (): void => { teamId = ''; boardId = ''; load(); };

  onMount(async () => {
    try { config = await teamsApi('/config'); } catch (e) { error = e instanceof Error ? e.message : String(e); }
    await load();
  });
</script>

<div class="tm-root">
  <header class="tm-topbar">
    <button class="tm-btn" on:click={onHome}>{$t('app.home')}</button>
    <h1 class="tm-heading">{$t('hub.teams.title')}</h1>
    <SettingsMenu {ui} apiBase={API} />
  </header>

  <main class="tm-main">
    {#if boardId && config}
      <BoardView {boardId} {config} on:back={() => (boardId = '')} on:deleted={() => (boardId = '')} />
    {:else if teamId}
      <TeamView {teamId} on:back={backToTeams} on:open-board={(e) => (boardId = e.detail)} />
    {:else}
      {#if error}<div class="tm-alert" role="alert">{error}</div>{/if}

      {#if canCreate}
        <form class="tm-card tm-form" on:submit|preventDefault={create}>
          <h2 class="tm-subtitle">{$t('teams.newTeam')}</h2>
          <input class="tm-input" placeholder={$t('teams.name')} aria-label={$t('teams.name')} maxlength={config?.limits.name} bind:value={name} required />
          <input class="tm-input" placeholder={$t('teams.description')} aria-label={$t('teams.description')} maxlength={config?.limits.description} bind:value={description} />
          <button class="tm-btn tm-primary" disabled={loading || !name.trim()}>{$t('teams.create')}</button>
        </form>
      {/if}

      <h2 class="tm-subtitle">{$t('teams.yourTeams')}</h2>
      {#if teams.length === 0}
        <p class="tm-muted">{$t('teams.empty')}</p>
      {:else}
        <div class="tm-grid">
          {#each teams as team (team.id)}
            <button class="tm-card tm-team" on:click={() => openTeam(team.id)}>
              <strong>{team.name}</strong>
              {#if team.description}<span class="tm-muted">{team.description}</span>{/if}
              <span class="tm-meta">{$t('teams.counts', { members: team.member_count, boards: team.board_count })}</span>
            </button>
          {/each}
        </div>
      {/if}
    {/if}
  </main>
</div>
