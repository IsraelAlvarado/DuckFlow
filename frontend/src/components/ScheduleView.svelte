<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import { settings } from '../state/settings';
  import { t } from '../state/i18n';
  import { fromDay, spanOf, statusOf, todayDay } from '../state/schedule';
  import type { Board, Card } from '../state/teams';

  export let board: Board;

  const dispatch = createEventDispatcher<{ open: string }>();

  interface Row { card: Card; list: string; start: number; end: number; status: string; }

  let assignee = '';
  let listId = '';
  let hideDone = false;

  $: today = todayDay();
  $: month = (day: number) => {
    const text = new Intl.DateTimeFormat($settings.language, { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(day * 86400000));
    return text.charAt(0).toUpperCase() + text.slice(1);
  };
  $: rows = board.lists.flatMap((list) => list.cards.map((card) => ({ card, list: list.name, span: spanOf(card), status: statusOf(card, today) })))
    .filter((r) => (!assignee || r.card.assignee === assignee) && (!listId || r.card.list_id === listId) && !(hideDone && r.status === 'done'));
  $: scheduled = rows.filter((r) => r.span).map((r) => ({ card: r.card, list: r.list, start: r.span!.start, end: r.span!.end, status: r.status } as Row))
    .sort((a, b) => a.start - b.start || a.end - b.end);
  $: unscheduled = rows.filter((r) => !r.span);
  $: groups = scheduled.reduce((acc: { key: string; label: string; rows: Row[] }[], row) => {
    const key = fromDay(row.start).slice(0, 7);
    const last = acc[acc.length - 1];
    if (last && last.key === key) last.rows.push(row);
    else acc.push({ key, label: month(row.start), rows: [row] });
    return acc;
  }, []);
  $: summary = ['late', 'active', 'upcoming', 'done'].map((key) => ({ key, count: rows.filter((r) => r.status === key).length }));
  const days = (row: Row): number => row.end - row.start + 1;
</script>

<div class="tm-filters">
  <label class="tm-field"><span>{$t('teams.assignee')}</span>
    <select class="tm-input" bind:value={assignee}>
      <option value="">{$t('teams.all')}</option>
      {#each board.members as member}<option value={member}>{member}</option>{/each}
    </select></label>
  <label class="tm-field"><span>{$t('teams.list')}</span>
    <select class="tm-input" bind:value={listId}>
      <option value="">{$t('teams.all')}</option>
      {#each board.lists as list}<option value={list.id}>{list.name}</option>{/each}
    </select></label>
  <label class="tm-check"><input type="checkbox" bind:checked={hideDone} /> {$t('teams.hideDone')}</label>
</div>

<div class="tm-summary">
  {#each summary as item}<span class="tm-chip tm-st-{item.key}">{$t(`teams.status.${item.key}`)}: {item.count}</span>{/each}
</div>

{#if !scheduled.length && !unscheduled.length}
  <p class="tm-muted">{$t('teams.scheduleEmpty')}</p>
{/if}

{#each groups as group (group.key)}
  <section class="tm-card">
    <h3 class="tm-subtitle">{group.label}</h3>
    <div class="tm-table" role="table">
      <div class="tm-tr tm-th" role="row">
        <span role="columnheader">{$t('teams.activity')}</span><span role="columnheader">{$t('teams.assignee')}</span>
        <span role="columnheader">{$t('teams.list')}</span><span role="columnheader">{$t('teams.startDate')}</span>
        <span role="columnheader">{$t('teams.dueDate')}</span><span role="columnheader">{$t('teams.duration')}</span>
        <span role="columnheader">{$t('teams.progress')}</span>
      </div>
      {#each group.rows as row (row.card.id)}
        <div class="tm-tr tm-clickable" role="row" tabindex="0" on:click={() => dispatch('open', row.card.id)} on:keydown={(e) => e.key === 'Enter' && dispatch('open', row.card.id)}>
          <span class="tm-cell-title" role="cell"><i class="tm-dot tm-st-{row.status}"></i>{row.card.title}</span>
          <span role="cell" data-label={$t('teams.assignee')}>{row.card.assignee || '-'}</span>
          <span role="cell" data-label={$t('teams.list')}>{row.list}</span>
          <span role="cell" data-label={$t('teams.startDate')}>{fromDay(row.start)}</span>
          <span role="cell" data-label={$t('teams.dueDate')}>{fromDay(row.end)}</span>
          <span role="cell" data-label={$t('teams.duration')}>{$t('teams.daysCount', { count: days(row) })}</span>
          <span role="cell" data-label={$t('teams.progress')}>
            <span class="tm-bar"><span class="tm-bar-fill tm-st-{row.status}" style="width: {row.card.progress}%"></span></span>{row.card.progress}%
          </span>
        </div>
      {/each}
    </div>
  </section>
{/each}

{#if unscheduled.length}
  <section class="tm-card">
    <h3 class="tm-subtitle">{$t('teams.unscheduled')}</h3>
    <ul class="tm-members">
      {#each unscheduled as row (row.card.id)}
        <li><button class="tm-link tm-link-lg" on:click={() => dispatch('open', row.card.id)}>{row.card.title}</button><span class="tm-meta">{row.list}</span></li>
      {/each}
    </ul>
  </section>
{/if}
