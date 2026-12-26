<script lang="ts">
  import './styles/InfoDialog.css';
  import { createEventDispatcher, onMount } from 'svelte';
  import { session } from '../state/auth';
  import { teamsApi, type Board, type Card, type TeamConfig } from '../state/teams';
  import { t } from '../state/i18n';

  export let cardId: string;
  export let board: Board;
  export let config: TeamConfig;

  const dispatch = createEventDispatcher<{ close: void; changed: void }>();

  let card: Card | null = null;
  let comments: { id: string; author: string; body: string; created_at: string }[] = [];
  let comment = '';
  let error = '';

  const fail = (e: unknown): void => { error = e instanceof Error ? e.message : String(e); };

  async function load(): Promise<void> {
    try {
      card = await teamsApi(`/cards/${cardId}`);
      comments = (await teamsApi(`/cards/${cardId}/comments`)).comments;
    } catch (e) { fail(e); }
  }

  async function save(fields: object): Promise<void> {
    try { await teamsApi(`/cards/${cardId}`, 'PATCH', fields); error = ''; dispatch('changed'); } catch (e) { fail(e); }
  }

  function toggleLabel(label: string): void {
    if (!card) return;
    card.labels = card.labels.includes(label) ? card.labels.filter((l) => l !== label) : [...card.labels, label];
    save({ labels: card.labels });
  }

  async function moveTo(listId: string): Promise<void> {
    if (!card || listId === card.list_id) return;
    try { await teamsApi(`/cards/${cardId}/move`, 'POST', { list_id: listId, index: 100000 }); await load(); dispatch('changed'); } catch (e) { fail(e); }
  }

  async function addComment(): Promise<void> {
    try { await teamsApi(`/cards/${cardId}/comments`, 'POST', { body: comment }); comment = ''; await load(); dispatch('changed'); } catch (e) { fail(e); }
  }

  async function removeComment(id: string): Promise<void> {
    try { await teamsApi(`/comments/${id}`, 'DELETE'); await load(); dispatch('changed'); } catch (e) { fail(e); }
  }

  async function removeCard(): Promise<void> {
    if (!window.confirm($t('teams.confirmDeleteCard'))) return;
    try { await teamsApi(`/cards/${cardId}`, 'DELETE'); dispatch('changed'); dispatch('close'); } catch (e) { fail(e); }
  }

  onMount(load);
</script>

<svelte:window on:keydown={(e) => e.key === 'Escape' && dispatch('close')} />

<div class="info-overlay" role="presentation" on:click|self={() => dispatch('close')}>
  <div class="info-dialog" role="dialog" aria-modal="true" aria-label={$t('teams.card')}>
    <header class="info-header">
      <h2>{$t('teams.card')}</h2>
      <button class="info-close" on:click={() => dispatch('close')}>{$t('account.close')}</button>
    </header>
    <div class="info-body tm-dialog-body">
      {#if error}<div class="tm-alert" role="alert">{error}</div>{/if}
      {#if card}
        <label class="tm-field"><span>{$t('teams.cardTitle')}</span>
          <input class="tm-input" maxlength={config.limits.title} bind:value={card.title} on:change={() => save({ title: card?.title })} /></label>

        <label class="tm-field"><span>{$t('teams.cardDescription')}</span>
          <textarea class="tm-input" rows="5" maxlength={config.limits.description} bind:value={card.description} on:change={() => save({ description: card?.description })}></textarea></label>

        <div class="tm-two">
          <label class="tm-field"><span>{$t('teams.assignee')}</span>
            <select class="tm-input" bind:value={card.assignee} on:change={() => save({ assignee: card?.assignee })}>
              <option value="">{$t('teams.unassigned')}</option>
              {#each board.members as member}<option value={member}>{member}</option>{/each}
            </select></label>
          <label class="tm-field"><span>{$t('teams.startDate')}</span>
            <input class="tm-input" type="date" max={card.due_date || undefined} bind:value={card.start_date} on:change={() => save({ start_date: card?.start_date })} /></label>
        </div>

        <div class="tm-two">
          <label class="tm-field"><span>{$t('teams.dueDate')}</span>
            <input class="tm-input" type="date" min={card.start_date || undefined} bind:value={card.due_date} on:change={() => save({ due_date: card?.due_date })} /></label>
          <label class="tm-field"><span>{$t('teams.progress')}: {card.progress}%</span>
            <input class="tm-range" type="range" min="0" max="100" step={config.schedule.progress_step} bind:value={card.progress} on:change={() => save({ progress: Number(card?.progress) })} /></label>
        </div>

        <label class="tm-field"><span>{$t('teams.list')}</span>
          <select class="tm-input" value={card.list_id} on:change={(e) => moveTo(e.currentTarget.value)}>
            {#each board.lists as list}<option value={list.id}>{list.name}</option>{/each}
          </select></label>

        <div class="tm-field"><span>{$t('teams.labels')}</span>
          <div class="tm-labels-pick">
            {#each Object.entries(board.labels) as [key, color]}
              <button type="button" class="tm-swatch" class:tm-on={card.labels.includes(key)} style="background: {color}" aria-pressed={card.labels.includes(key)} aria-label={$t(`teams.color.${key}`)} title={$t(`teams.color.${key}`)} on:click={() => toggleLabel(key)}></button>
            {/each}
          </div></div>

        <div class="tm-field"><span>{$t('teams.comments')}</span>
          <ul class="tm-comments">
            {#each comments as item (item.id)}
              <li><strong>{item.author}</strong> <span class="tm-meta">{item.created_at}</span>
                <p>{item.body}</p>
                {#if item.author === $session?.user.username}<button class="tm-link" on:click={() => removeComment(item.id)}>{$t('teams.delete')}</button>{/if}
              </li>
            {/each}
          </ul>
          <form class="tm-row" on:submit|preventDefault={addComment}>
            <input class="tm-input tm-grow" placeholder={$t('teams.writeComment')} aria-label={$t('teams.writeComment')} maxlength={config.limits.comment} bind:value={comment} />
            <button class="tm-btn tm-primary" disabled={!comment.trim()}>{$t('teams.send')}</button>
          </form></div>

        <button class="tm-btn tm-danger tm-self-start" on:click={removeCard}>{$t('teams.deleteCard')}</button>
      {/if}
    </div>
  </div>
</div>
