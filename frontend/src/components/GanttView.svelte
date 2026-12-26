<script lang="ts">
  import { createEventDispatcher, onMount, tick as nextTick } from 'svelte';
  import { settings } from '../state/settings';
  import { t } from '../state/i18n';
  import { fromDay, spanOf, todayDay } from '../state/schedule';
  import { teamsApi, type Board, type Card, type TeamConfig } from '../state/teams';

  export let board: Board;
  export let config: TeamConfig;

  const dispatch = createEventDispatcher<{ open: string; changed: void; error: string }>();
  const HEADER_ROWS = 2;
  const HANDLE_PX = 8;
  const DRAG_THRESHOLD = 3;

  interface Item { card: Card; start: number; end: number; }
  interface Drag { id: string; mode: 'move' | 'resize'; originX: number; moved: boolean; shift: number; }

  let scale = config.schedule.default_scale;
  let drag: Drag | null = null;
  let viewport = 0;
  let scroller: HTMLElement;

  $: cfg = config.schedule;
  $: pxDay = cfg.scales[scale].px_per_day;
  $: tick = cfg.scales[scale].tick_days;
  $: today = todayDay();
  $: items = board.lists.flatMap((l) => l.cards).flatMap((card) => {
    const span = spanOf(card);
    return span ? [{ card, start: span.start, end: span.end } as Item] : [];
  }).sort((a, b) => a.start - b.start || a.end - b.end);
  $: skipped = board.lists.reduce((n, l) => n + l.cards.length, 0) - items.length;
  $: first = Math.min(today, ...items.map((i) => i.start)) - cfg.padding_days;
  $: lastItem = Math.max(today, ...items.map((i) => i.end)) + cfg.padding_days;
  $: last = Math.max(lastItem, first + Math.ceil(viewport / pxDay));
  $: total = last - first + 1;
  $: width = total * pxDay;
  $: headerH = cfg.row_height * HEADER_ROWS / 2 + 6;
  $: height = headerH + items.length * cfg.row_height;
  $: x = (day: number) => (day - first) * pxDay;
  $: fmt = (opts: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat($settings.language, { ...opts, timeZone: 'UTC' });
  $: monthFmt = fmt({ month: 'long', year: 'numeric' });
  $: tickFmt = scale === 'day' ? fmt({ day: 'numeric' }) : fmt({ day: 'numeric', month: 'short' });
  $: months = (() => {
    const out: { key: string; label: string; from: number; to: number }[] = [];
    for (let d = first; d <= last; d++) {
      const key = fromDay(d).slice(0, 7);
      const prev = out[out.length - 1];
      if (prev && prev.key === key) prev.to = d;
      else out.push({ key, label: capitalize(monthFmt.format(new Date(d * 86400000))), from: d, to: d });
    }
    return out;
  })();
  const capitalize = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
  $: ticks = Array.from({ length: Math.ceil(total / tick) }, (_, i) => first + i * tick);
  $: weekends = scale === 'day' ? Array.from({ length: total }, (_, i) => first + i).filter((d) => [0, 6].includes(new Date(d * 86400000).getUTCDay())) : [];
  $: names = Object.fromEntries(board.lists.map((l) => [l.id, l.name]));

  async function focusToday(): Promise<void> {
    await nextTick();
    const el = scroller;
    if (el) el.scrollLeft = Math.max(0, x(today) - el.clientWidth / 3);
  }

  const setScale = (key: string): void => { scale = key; focusToday(); };

  onMount(focusToday);

  const color = (card: Card): string => board.labels[card.labels[0]] ?? '#3b82f6';

  function geometry(item: Item) {
    const shift = drag && drag.id === item.card.id ? drag.shift : 0;
    const resize = drag?.id === item.card.id && drag.mode === 'resize';
    const start = resize ? item.start : item.start + shift;
    const end = Math.max(start + cfg.min_bar_days - 1, item.end + shift);
    return { start, end, left: x(start), w: (end - start + 1) * pxDay };
  }

  function begin(e: PointerEvent, item: Item, mode: Drag['mode']): void {
    (e.currentTarget as Element).setPointerCapture(e.pointerId);
    drag = { id: item.card.id, mode, originX: e.clientX, moved: false, shift: 0 };
  }

  function move(e: PointerEvent): void {
    if (!drag) return;
    const dx = e.clientX - drag.originX;
    if (Math.abs(dx) >= DRAG_THRESHOLD) drag.moved = true;
    drag.shift = Math.round(dx / pxDay);
  }

  async function finish(item: Item): Promise<void> {
    const current = drag;
    drag = null;
    if (!current) return;
    if (!current.moved) { dispatch('open', item.card.id); return; }
    if (!current.shift) return;
    const start = current.mode === 'move' ? item.start + current.shift : item.start;
    const end = Math.max(start + cfg.min_bar_days - 1, item.end + current.shift);
    try {
      await teamsApi(`/cards/${item.card.id}`, 'PATCH', { start_date: fromDay(start), due_date: fromDay(end) });
      dispatch('changed');
    } catch (err) { dispatch('error', err instanceof Error ? err.message : String(err)); dispatch('changed'); }
  }
</script>

<div class="tm-filters">
  <div class="tm-seg" role="group" aria-label={$t('teams.scale')}>
    {#each Object.keys(cfg.scales) as key}
      <button class="tm-btn" class:tm-primary={scale === key} aria-pressed={scale === key} on:click={() => setScale(key)}>{$t(`teams.scale.${key}`)}</button>
    {/each}
  </div>
  <span class="tm-meta">{$t('teams.ganttHint')}</span>
</div>

{#if !items.length}
  <p class="tm-muted">{$t('teams.scheduleEmpty')}</p>
{:else}
  <div class="tm-gantt" style="--tm-row: {cfg.row_height}px; --tm-head: {headerH}px; --tm-label: {cfg.label_width}px">
    <div class="tm-g-labels">
      <div class="tm-g-corner"></div>
      {#each items as item (item.card.id)}
        <button class="tm-g-label" title={item.card.title} on:click={() => dispatch('open', item.card.id)}>
          <span class="tm-g-name">{item.card.title}</span>
          <span class="tm-meta">{item.card.assignee || names[item.card.list_id]}</span>
        </button>
      {/each}
    </div>

    <div class="tm-g-scroll" bind:this={scroller} bind:clientWidth={viewport}>
      <svg {width} {height} viewBox="0 0 {width} {height}" role="img" aria-label={$t('teams.gantt')} on:pointermove={move}>
        {#each weekends as day}<rect x={x(day)} y={headerH} width={pxDay} height={height - headerH} class="tm-g-weekend" />{/each}
        {#each months as m}
          <g>
            <rect x={x(m.from)} y="0" width={(m.to - m.from + 1) * pxDay} height={headerH / 2} class="tm-g-month" />
            <text x={x(m.from) + 6} y={headerH / 4 + 4} class="tm-g-text">{m.label}</text>
          </g>
        {/each}
        {#each ticks as day}
          <line x1={x(day)} x2={x(day)} y1={headerH / 2} y2={height} class="tm-g-grid" />
          <text x={x(day) + 4} y={headerH * 0.75 + 4} class="tm-g-text tm-g-small">{tickFmt.format(new Date(day * 86400000))}</text>
        {/each}
        <line x1="0" x2={width} y1={headerH} y2={headerH} class="tm-g-grid" />
        {#each items as item, row (item.card.id)}
          {@const g = geometry(item)}
          {@const y = headerH + row * cfg.row_height}
          <line x1="0" x2={width} y1={y + cfg.row_height} y2={y + cfg.row_height} class="tm-g-row" />
          <g class="tm-g-bar" class:tm-dragging={drag?.id === item.card.id}>
            <rect x={g.left} y={y + 7} width={g.w} height={cfg.row_height - 14} rx="5" fill={color(item.card)} opacity="0.35"
              role="button" tabindex="0" aria-label={item.card.title}
              on:pointerdown={(e) => begin(e, item, 'move')} on:pointerup={() => finish(item)} on:pointercancel={() => (drag = null)}
              on:keydown={(e) => e.key === 'Enter' && dispatch('open', item.card.id)} />
            <rect x={g.left} y={y + 7} width={g.w * item.card.progress / 100} height={cfg.row_height - 14} rx="5" fill={color(item.card)} pointer-events="none" />
            <rect x={g.left + g.w - HANDLE_PX} y={y + 7} width={HANDLE_PX} height={cfg.row_height - 14} class="tm-g-handle"
              on:pointerdown|stopPropagation={(e) => begin(e, item, 'resize')} on:pointerup={() => finish(item)} on:pointercancel={() => (drag = null)} />
            <title>{item.card.title} · {fromDay(g.start)} - {fromDay(g.end)} · {item.card.progress}%</title>
          </g>
        {/each}
        <line x1={x(today) + pxDay / 2} x2={x(today) + pxDay / 2} y1="0" y2={height} class="tm-g-today" />
      </svg>
    </div>
  </div>
  {#if skipped}<p class="tm-meta">{$t('teams.ganttSkipped', { count: skipped })}</p>{/if}
{/if}
