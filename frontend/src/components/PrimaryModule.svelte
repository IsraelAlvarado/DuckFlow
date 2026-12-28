<script lang="ts">
  import './styles/LaboratoryModule.css';
  import { onMount } from 'svelte';
  import PrimaryDialog from './PrimaryDialog.svelte';
  import SettingsMenu from './SettingsMenu.svelte';
  import { API, session } from '../state/auth';
  import { primaryApi, type PrimaryConfig, type PrimaryRecord } from '../state/primary';
  import { receptionApi, type Reception } from '../state/reception';
  import { t } from '../state/i18n';

  export let ui: any = null;
  export let onHome: () => void;

  let config: PrimaryConfig | null = null;
  let items: PrimaryRecord[] = [];
  let totals: Record<string, number> = {};
  let lots: string[] = [];
  let filters = { room: '', conclusion: '', date_from: '', date_to: '', q: '' };
  let open: string | null = null;
  let busy = false;
  let error = '';
  let message = '';

  $: canDelete = !config ? false : !$session || config.delete_roles.includes($session.user.role);

  async function run(task: () => Promise<void | string>, ok = ''): Promise<void> {
    busy = true; error = ''; message = '';
    try { const note = await task(); message = typeof note === 'string' ? note : ok; }
    catch (e) { error = e instanceof Error ? e.message : String(e); }
    finally { busy = false; }
  }

  async function load(): Promise<void> {
    const params = new URLSearchParams(Object.entries(filters).filter(([, v]) => v));
    const data = await primaryApi<{ items: PrimaryRecord[]; totals: Record<string, number> }>(`?${params}`);
    items = data.items;
    totals = data.totals;
  }

  const remove = (r: PrimaryRecord) => {
    if (window.confirm($t('primary.confirmDelete', { lot: r.lot }))) run(async () => { await primaryApi(`/${r.id}`, 'DELETE'); await load(); });
  };

  const toDataset = () => run(async () => {
    const info = await primaryApi('/to-dataset', 'POST');
    return $t('primary.datasetReady', { name: info.name });
  });

  const where = (r: PrimaryRecord): string => [r.room && $t(`primary.room.${r.room}`), r.module && `${$t('primary.module')} ${r.module}`].filter(Boolean).join(' / ');

  onMount(() => run(async () => {
    config = await primaryApi<PrimaryConfig>('/config');
    lots = (await receptionApi<{ items: Reception[] }>('?limit=100')).items.map((r) => r.lot);
    await load();
  }));
</script>

<div class="lb-page">
  <header class="lb-topbar">
    <button class="lb-btn" on:click={onHome}>{$t('app.home')}</button>
    <h1 class="lb-heading">{$t('hub.primary_processes.title')}</h1>
    <SettingsMenu {ui} apiBase={API} />
  </header>

  <main class="lb-main">
    {#if error}<div class="lb-alert lb-error" role="alert">{error}</div>{/if}
    {#if message}<div class="lb-alert lb-success" role="status">{message}</div>{/if}
    {#if config}
      <section class="lb-card">
        <div class="lb-actions">
          <button class="lb-btn lb-primary" on:click={() => (open = '')}>{$t('primary.new')}</button>
          <button class="lb-btn" disabled={busy || !items.length} on:click={toDataset}>{$t('primary.toDataset')}</button>
        </div>
        <div class="lb-chips">
          {#each ['compliant', 'non_compliant'] as key}<span class="lb-chip lb-c-{key}">{$t(`lab.conclusion.${key}`)}: {totals[key] ?? 0}</span>{/each}
        </div>
        <div class="lb-grid">
          <label class="lb-field"><span>{$t('primary.field.room')}</span>
            <select class="lb-input" bind:value={filters.room} on:change={() => run(load)}>
              <option value="">{$t('lab.all')}</option>
              {#each config.rooms as room}<option value={room.id}>{$t(`primary.room.${room.id}`)}</option>{/each}
            </select></label>
          <label class="lb-field"><span>{$t('primary.conclusion')}</span>
            <select class="lb-input" bind:value={filters.conclusion} on:change={() => run(load)}>
              <option value="">{$t('lab.all')}</option>
              {#each ['compliant', 'non_compliant', 'incomplete'] as key}<option value={key}>{$t(`lab.conclusion.${key}`)}</option>{/each}
            </select></label>
          <label class="lb-field"><span>{$t('lab.from')}</span><input class="lb-input" type="date" bind:value={filters.date_from} on:change={() => run(load)} /></label>
          <label class="lb-field"><span>{$t('lab.to')}</span><input class="lb-input" type="date" bind:value={filters.date_to} on:change={() => run(load)} /></label>
          <label class="lb-field"><span>{$t('lab.search')}</span>
            <input class="lb-input" type="search" placeholder={$t('primary.searchHint')} bind:value={filters.q} on:input={() => run(load)} /></label>
        </div>

        {#if !items.length}
          <p class="lb-muted">{$t('primary.empty')}</p>
        {:else}
          <div class="lb-table" role="table">
            <div class="lb-tr lb-th" role="row">
              <span role="columnheader">{$t('primary.field.recorded_at')}</span><span role="columnheader">{$t('primary.field.lot')}</span>
              <span role="columnheader">{$t('primary.field.production_order')}</span><span role="columnheader">{$t('primary.where')}</span>
              <span role="columnheader">{$t('primary.field.product_type')}</span><span role="columnheader">{$t('primary.conclusion')}</span><span role="columnheader"></span>
            </div>
            {#each items as r (r.id)}
              <div class="lb-tr" role="row">
                <span class="lb-code" role="cell">{r.recorded_at.replace('T', ' ')}</span>
                <span role="cell" data-label={$t('primary.field.lot')}>{r.lot}</span>
                <span role="cell" data-label={$t('primary.field.production_order')}>{r.production_order}</span>
                <span role="cell" data-label={$t('primary.where')}>{where(r)}</span>
                <span role="cell" data-label={$t('primary.field.product_type')}>{r.product_type ? $t(`primary.type.${r.product_type}`) : '-'}{r.size ? ` ${r.size}` : ''}</span>
                <span role="cell" data-label={$t('primary.conclusion')}><span class="lb-chip lb-c-{r.conclusion}">{$t(`lab.conclusion.${r.conclusion}`)}</span>
                  {#if r.defects_pct !== null}<span class="lb-chip">{r.defects_pct} %</span>{/if}</span>
                <span class="lb-row-actions" role="cell">
                  <button class="lb-btn lb-primary" on:click={() => (open = r.id)}>{$t('primary.edit')}</button>
                  <button class="lb-btn lb-danger" disabled={busy || !canDelete} on:click={() => remove(r)}>{$t('lab.delete')}</button>
                </span>
              </div>
            {/each}
          </div>
        {/if}
      </section>
    {/if}
  </main>
</div>

{#if open !== null && config}
  <PrimaryDialog {config} recordId={open} {lots} on:close={() => (open = null)} on:changed={() => run(load)} />
{/if}
