<script lang="ts">
  import { createEventDispatcher, onMount } from 'svelte';
  import { session } from '../state/auth';
  import { teamsApi } from '../state/teams';
  import { t } from '../state/i18n';

  export let teamId: string;

  const dispatch = createEventDispatcher<{ back: void; 'open-board': string }>();

  let team: any = null;
  let boardName = '';
  let memberName = '';
  let suggestions: string[] = [];
  let editing = false;
  let draftName = '';
  let draftDescription = '';
  let error = '';

  const fail = (e: unknown): void => { error = e instanceof Error ? e.message : String(e); };

  async function load(): Promise<void> {
    try { team = await teamsApi(`/${teamId}`); error = ''; } catch (e) { fail(e); }
  }

  async function act(task: () => Promise<unknown>, after: () => void = () => {}): Promise<void> {
    try { await task(); error = ''; after(); await load(); } catch (e) { fail(e); }
  }

  const addBoard = () => act(async () => {
    const data = await teamsApi(`/${teamId}/boards`, 'POST', { name: boardName });
    boardName = '';
    dispatch('open-board', data.id);
  });

  const addMember = () => act(() => teamsApi(`/${teamId}/members`, 'POST', { username: memberName }), () => { memberName = ''; suggestions = []; });

  const removeMember = (username: string) => {
    const self = username === $session?.user.username;
    if (window.confirm($t(self ? 'teams.confirmLeave' : 'teams.confirmRemove', { user: username }))) {
      act(() => teamsApi(`/${teamId}/members/${encodeURIComponent(username)}`, 'DELETE'), () => { if (self) dispatch('back'); });
    }
  };

  const saveTeam = () => act(() => teamsApi(`/${teamId}`, 'PATCH', { name: draftName, description: draftDescription }), () => { editing = false; });

  const removeTeam = () => {
    if (window.confirm($t('teams.confirmDeleteTeam', { name: team.name }))) {
      act(() => teamsApi(`/${teamId}`, 'DELETE'), () => dispatch('back'));
    }
  };

  async function suggest(): Promise<void> {
    try { suggestions = (await teamsApi(`/users?q=${encodeURIComponent(memberName)}`)).users.filter((u: string) => !team.members.includes(u)); } catch { suggestions = []; }
  }

  onMount(load);
</script>

<button class="tm-btn tm-back" on:click={() => dispatch('back')}>{$t('teams.back')}</button>
{#if error}<div class="tm-alert" role="alert">{error}</div>{/if}

{#if team}
  <section class="tm-card">
    {#if editing}
      <form class="tm-form" on:submit|preventDefault={saveTeam}>
        <input class="tm-input" aria-label={$t('teams.name')} bind:value={draftName} required />
        <input class="tm-input" aria-label={$t('teams.description')} bind:value={draftDescription} />
        <div class="tm-row">
          <button class="tm-btn tm-primary">{$t('teams.save')}</button>
          <button type="button" class="tm-btn" on:click={() => (editing = false)}>{$t('teams.cancel')}</button>
        </div>
      </form>
    {:else}
      <h2 class="tm-subtitle">{team.name}</h2>
      {#if team.description}<p class="tm-muted">{team.description}</p>{/if}
      {#if team.can_manage}
        <div class="tm-row">
          <button class="tm-btn" on:click={() => { draftName = team.name; draftDescription = team.description; editing = true; }}>{$t('teams.edit')}</button>
          <button class="tm-btn tm-danger" on:click={removeTeam}>{$t('teams.deleteTeam')}</button>
        </div>
      {/if}
    {/if}
  </section>

  <section class="tm-card">
    <h3 class="tm-subtitle">{$t('teams.boards')}</h3>
    <div class="tm-grid">
      {#each team.boards as board (board.id)}
        <button class="tm-card tm-team" on:click={() => dispatch('open-board', board.id)}>
          <strong>{board.name}</strong>
          <span class="tm-meta">{$t('teams.cardCount', { count: board.card_count })}</span>
        </button>
      {/each}
    </div>
    <form class="tm-row" on:submit|preventDefault={addBoard}>
      <input class="tm-input tm-grow" placeholder={$t('teams.boardName')} aria-label={$t('teams.boardName')} bind:value={boardName} required />
      <button class="tm-btn tm-primary" disabled={!boardName.trim()}>{$t('teams.addBoard')}</button>
    </form>
  </section>

  <section class="tm-card">
    <h3 class="tm-subtitle">{$t('teams.members')}</h3>
    <ul class="tm-members">
      {#each team.members as member (member)}
        <li>
          <span>{member}{member === team.owner ? ` · ${$t('teams.owner')}` : ''}</span>
          {#if member !== team.owner && (team.can_manage || member === $session?.user.username)}
            <button class="tm-link" on:click={() => removeMember(member)}>{member === $session?.user.username ? $t('teams.leave') : $t('teams.remove')}</button>
          {/if}
        </li>
      {/each}
    </ul>
    {#if team.can_manage}
      <form class="tm-row" on:submit|preventDefault={addMember}>
        <input class="tm-input tm-grow" list="tm-users" placeholder={$t('teams.username')} aria-label={$t('teams.username')}
          autocapitalize="none" autocomplete="off" bind:value={memberName} on:input={suggest} required />
        <datalist id="tm-users">{#each suggestions as user}<option value={user}></option>{/each}</datalist>
        <button class="tm-btn tm-primary" disabled={!memberName.trim()}>{$t('teams.addMember')}</button>
      </form>
    {/if}
  </section>
{/if}
