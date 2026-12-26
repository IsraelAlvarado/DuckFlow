<script lang="ts">
  import { createEventDispatcher, onDestroy, onMount } from 'svelte';
  import CardDialog from './CardDialog.svelte';
  import ScheduleView from './ScheduleView.svelte';
  import GanttView from './GanttView.svelte';
  import { teamsApi, type Board, type TeamConfig } from '../state/teams';
  import { t } from '../state/i18n';

  export let boardId: string;
  export let config: TeamConfig;

  const dispatch = createEventDispatcher<{ back: void; deleted: void }>();

  let board: Board | null = null;
  let error = '';
  let newList = '';
  let drafts: Record<string, string> = {};
  let openCard = '';
  let view = config.schedule.default_view;
  let dragCard = '';
  let target: { listId: string; index: number } | null = null;
  let timer: ReturnType<typeof setInterval>;

  const today = new Date().toISOString().slice(0, 10);
  const fail = (e: unknown): void => { error = e instanceof Error ? e.message : String(e); };

  async function load(): Promise<void> {
    try { board = await teamsApi(`/boards/${boardId}`); error = ''; } catch (e) { fail(e); }
  }

  async function act(task: () => Promise<unknown>): Promise<void> {
    try { await task(); error = ''; await load(); } catch (e) { fail(e); }
  }

  const addList = () => act(async () => { await teamsApi(`/boards/${boardId}/lists`, 'POST', { name: newList }); newList = ''; });
  const addCard = (listId: string) => act(async () => { await teamsApi(`/lists/${listId}/cards`, 'POST', { title: drafts[listId] }); drafts[listId] = ''; });
  const moveList = (listId: string, index: number) => act(() => teamsApi(`/lists/${listId}/move`, 'POST', { index }));

  function renameList(listId: string, current: string): void {
    const name = window.prompt($t('teams.renameList'), current);
    if (name && name.trim() && name !== current) act(() => teamsApi(`/lists/${listId}`, 'PATCH', { name }));
  }

  function removeList(listId: string, name: string): void {
    if (window.confirm($t('teams.confirmDeleteList', { name }))) act(() => teamsApi(`/lists/${listId}`, 'DELETE'));
  }

  function renameBoard(): void {
    const name = window.prompt($t('teams.renameBoard'), board?.name);
    if (name && name.trim() && name !== board?.name) act(() => teamsApi(`/boards/${boardId}`, 'PATCH', { name }));
  }

  async function removeBoard(): Promise<void> {
    if (!window.confirm($t('teams.confirmDeleteBoard', { name: board?.name ?? '' }))) return;
    try { await teamsApi(`/boards/${boardId}`, 'DELETE'); dispatch('deleted'); } catch (e) { fail(e); }
  }

  function onCardOver(e: DragEvent, listId: string, index: number): void {
    if (!dragCard) return;
    e.preventDefault(); e.stopPropagation();
    const box = (e.currentTarget as HTMLElement).getBoundingClientRect();
    target = { listId, index: index + (e.clientY > box.top + box.height / 2 ? 1 : 0) };
  }

  function onListOver(e: DragEvent, listId: string, count: number): void {
    if (!dragCard) return;
    e.preventDefault();
    target = { listId, index: count };
  }

  async function drop(): Promise<void> {
    const moving = dragCard, destination = target;
    dragCard = ''; target = null;
    if (moving && destination) await act(() => teamsApi(`/cards/${moving}/move`, 'POST', { list_id: destination.listId, index: destination.index }));
  }

  onMount(() => {
    load();
    timer = setInterval(() => { if (!document.hidden && !openCard && !dragCard) load(); }, config.poll_seconds * 1000);
  });
  onDestroy(() => clearInterval(timer));
</script>

<div class="tm-board-head">
  <button class="tm-btn" on:click={() => dispatch('back')}>{$t('teams.back')}</button>
  <h2 class="tm-subtitle tm-grow">{board?.name ?? ''}</h2>
  <button class="tm-btn" on:click={renameBoard} disabled={!board}>{$t('teams.rename')}</button>
  <button class="tm-btn tm-danger" on:click={removeBoard} disabled={!board}>{$t('teams.deleteBoard')}</button>
</div>
{#if error}<div class="tm-alert" role="alert">{error}</div>{/if}

{#if board}
  <div class="tm-seg tm-views" role="tablist" aria-label={$t('teams.views')}>
    {#each config.schedule.views as key}
      <button class="tm-btn" class:tm-primary={view === key} role="tab" aria-selected={view === key} on:click={() => (view = key)}>{$t(`teams.view.${key}`)}</button>
    {/each}
  </div>
{/if}

{#if board && view === 'schedule'}
  <ScheduleView {board} on:open={(e) => (openCard = e.detail)} />
{:else if board && view === 'gantt'}
  <GanttView {board} {config} on:open={(e) => (openCard = e.detail)} on:changed={load} on:error={(e) => (error = e.detail)} />
{:else if board}
  <div class="tm-lists">
    {#each board.lists as list, listIndex (list.id)}
      <section class="tm-list" class:tm-over={target?.listId === list.id} on:dragover={(e) => onListOver(e, list.id, list.cards.length)} on:drop|preventDefault={drop} aria-label={list.name}>
        <header class="tm-list-head">
          <strong class="tm-grow">{list.name}</strong>
          <span class="tm-meta">{list.cards.length}</span>
          <button class="tm-icon" title={$t('teams.moveLeft')} aria-label={$t('teams.moveLeft')} disabled={listIndex === 0} on:click={() => moveList(list.id, listIndex - 1)}>&lsaquo;</button>
          <button class="tm-icon" title={$t('teams.moveRight')} aria-label={$t('teams.moveRight')} disabled={listIndex === board.lists.length - 1} on:click={() => moveList(list.id, listIndex + 1)}>&rsaquo;</button>
          <button class="tm-icon" title={$t('teams.rename')} aria-label={$t('teams.rename')} on:click={() => renameList(list.id, list.name)}>&#9998;</button>
          <button class="tm-icon" title={$t('teams.delete')} aria-label={$t('teams.delete')} on:click={() => removeList(list.id, list.name)}>&times;</button>
        </header>

        <div class="tm-cards">
          {#each list.cards as card, cardIndex (card.id)}
            <div class="tm-item" class:tm-before={target?.listId === list.id && target.index === cardIndex && dragCard !== card.id}
              class:tm-after={target?.listId === list.id && target.index === list.cards.length && cardIndex === list.cards.length - 1}
              draggable="true" role="button" tabindex="0"
              on:dragstart={(e) => { dragCard = card.id; e.dataTransfer?.setData('text/plain', card.id); }}
              on:dragend={() => { dragCard = ''; target = null; }}
              on:dragover={(e) => onCardOver(e, list.id, cardIndex)}
              on:click={() => (openCard = card.id)}
              on:keydown={(e) => e.key === 'Enter' && (openCard = card.id)}>
              {#if card.labels.length}
                <div class="tm-labels">{#each card.labels as label}<span class="tm-label" style="background: {board.labels[label]}"></span>{/each}</div>
              {/if}
              <span class="tm-card-title">{card.title}</span>
              <div class="tm-card-meta">
                {#if card.due_date}<span class="tm-due" class:tm-late={card.due_date < today}>{card.due_date}</span>{/if}
                {#if card.comment_count}<span>{$t('teams.commentsShort', { count: card.comment_count })}</span>{/if}
                {#if card.assignee}<span class="tm-avatar" title={card.assignee}>{card.assignee.slice(0, 2).toUpperCase()}</span>{/if}
              </div>
            </div>
          {/each}
        </div>

        <form class="tm-add" on:submit|preventDefault={() => addCard(list.id)}>
          <input class="tm-input" placeholder={$t('teams.addCard')} aria-label={$t('teams.addCard')} maxlength={config.limits.title} bind:value={drafts[list.id]} />
        </form>
      </section>
    {/each}

    <form class="tm-list tm-new-list" on:submit|preventDefault={addList}>
      <input class="tm-input" placeholder={$t('teams.addList')} aria-label={$t('teams.addList')} maxlength={config.limits.name} bind:value={newList} />
    </form>
  </div>
{/if}

{#if openCard && board}
  <CardDialog cardId={openCard} {board} {config} on:close={() => { openCard = ''; load(); }} on:changed={load} />
{/if}
