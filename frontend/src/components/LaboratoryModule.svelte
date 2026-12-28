<script lang="ts">
  import './styles/LaboratoryModule.css';
  import { onMount } from 'svelte';
  import SampleDialog from './SampleDialog.svelte';
  import SettingsMenu from './SettingsMenu.svelte';
  import { API, session } from '../state/auth';
  import { labApi, type LabConfig, type Sample } from '../state/lab';
  import { nowLocal, receptionApi, type Reception } from '../state/reception';
  import { t } from '../state/i18n';

  export let ui: any = null;
  export let onHome: () => void;

  let config: LabConfig | null = null;
  let summary: Record<string, { pending: number; completed: number; non_compliant: number }> = {};
  let method = '';
  let items: Sample[] = [];
  let total = 0;
  let receptions: Reception[] = [];
  let filters = { status: '', date_from: '', date_to: '', q: '' };
  let form = { source_area: '', lot: '', delivered_by: '', sampled_at: nowLocal(), notes: '' };
  let open = '';
  let busy = false;
  let error = '';
  let message = '';

  $: canDelete = !config ? false : !$session || config.delete_roles.includes($session.user.role);
  $: linked = receptions.find((r) => r.lot === form.lot.trim());
  $: stats = summary[method] ?? { pending: 0, completed: 0, non_compliant: 0 };

  async function run(task: () => Promise<void | string>, ok = ''): Promise<void> {
    busy = true; error = ''; message = '';
    try { const note = await task(); message = typeof note === 'string' ? note : ok; }
    catch (e) { error = e instanceof Error ? e.message : String(e); }
    finally { busy = false; }
  }

  async function load(): Promise<void> {
    const params = new URLSearchParams(Object.entries({ method, ...filters }).filter(([, v]) => v));
    const data = await labApi<{ items: Sample[]; total: number }>(`/samples?${params}`);
    items = data.items;
    total = data.total;
    summary = await labApi('/summary');
  }

  const select = (name: string) => { method = name; run(load); };

  const create = () => run(async () => {
    const sample = await labApi<Sample>('/samples', 'POST', {
      method, source_area: form.source_area, lot: form.lot, reception_id: linked?.id, material: linked?.material,
      delivered_by: form.delivered_by, sampled_at: form.sampled_at, notes: form.notes,
    });
    form = { ...form, lot: '', notes: '', sampled_at: nowLocal() };
    await load();
    open = sample.id;
  }, '');

  const remove = (s: Sample) => {
    if (window.confirm($t('lab.confirmDelete', { code: s.code }))) run(async () => { await labApi(`/samples/${s.id}`, 'DELETE'); await load(); });
  };

  const toDataset = () => run(async () => {
    const info = await labApi(`/to-dataset?method=${method}`, 'POST');
    return $t('lab.datasetReady', { name: info.name });
  });

  const when = (value: string): string => value.replace('T', ' ');

  onMount(() => run(async () => {
    config = await labApi<LabConfig>('/config');
    method = Object.keys(config.methods)[0];
    form.source_area = config.source_areas[0];
    form.delivered_by = $session?.user.username ?? '';
    receptions = (await receptionApi<{ items: Reception[] }>('?limit=100')).items;
    await load();
  }));
</script>

<div class="lb-page">
  <header class="lb-topbar">
    <button class="lb-btn" on:click={onHome}>{$t('app.home')}</button>
    <h1 class="lb-heading">{$t('hub.laboratory.title')}</h1>
    <SettingsMenu {ui} apiBase={API} />
  </header>

  <main class="lb-main">
    {#if config}
      <div class="lb-tabs" role="tablist" aria-label={$t('hub.laboratory.title')}>
        {#each Object.keys(config.methods) as name}
          <button class="lb-tab" class:lb-active={method === name} role="tab" aria-selected={method === name} on:click={() => select(name)}>
            {$t(`lab.method.${name}`)}
            {#if summary[name]?.pending}<span class="lb-badge">{summary[name].pending}</span>{/if}
          </button>
        {/each}
      </div>

      {#if error}<div class="lb-alert lb-error" role="alert">{error}</div>{/if}
      {#if message}<div class="lb-alert lb-success" role="status">{message}</div>{/if}

      <form class="lb-card" on:submit|preventDefault={create}>
        <h2 class="lb-title">{$t('lab.new')} - {$t(`lab.method.${method}`)}</h2>
        <div class="lb-grid">
          <label class="lb-field"><span>{$t('lab.source')}</span>
            <select class="lb-input" bind:value={form.source_area}>
              {#each config.source_areas as area}<option value={area}>{$t(`lab.source.${area}`)}</option>{/each}
            </select></label>
          <label class="lb-field"><span>{$t('lab.lot')}</span>
            <input class="lb-input" type="text" list="lb-lots" required maxlength="40" bind:value={form.lot} />
            <datalist id="lb-lots">{#each receptions as r}<option value={r.lot}>{r.material}</option>{/each}</datalist>
            <small>{linked ? `${$t('lab.linked')}: ${linked.material}` : $t('lab.lotHint')}</small></label>
          <label class="lb-field"><span>{$t('lab.sampledAt')}</span><input class="lb-input" type="datetime-local" required bind:value={form.sampled_at} /></label>
          <label class="lb-field"><span>{$t('lab.deliveredBy')}</span><input class="lb-input" type="text" maxlength="60" bind:value={form.delivered_by} /></label>
          <label class="lb-field lb-wide"><span>{$t('lab.notes')}</span><textarea class="lb-input" rows="2" maxlength="500" bind:value={form.notes}></textarea></label>
        </div>
        <div class="lb-actions"><button class="lb-btn lb-primary" disabled={busy}>{$t('lab.create')}</button></div>
      </form>

      <section class="lb-card">
        <h2 class="lb-title">{$t('lab.list')}</h2>
        <div class="lb-chips">
          <span class="lb-chip">{$t('lab.pendingCount', { count: stats.pending })}</span>
          <span class="lb-chip lb-c-non_compliant">{$t('lab.nonCompliantCount', { count: stats.non_compliant })}</span>
          <button class="lb-btn" disabled={busy || !items.length} on:click={toDataset}>{$t('lab.toDataset')}</button>
        </div>
        <div class="lb-grid">
          <label class="lb-field"><span>{$t('lab.status')}</span>
            <select class="lb-input" bind:value={filters.status} on:change={() => run(load)}>
              <option value="">{$t('lab.all')}</option>
              <option value="pending">{$t('lab.status.pending')}</option><option value="completed">{$t('lab.status.completed')}</option>
            </select></label>
          <label class="lb-field"><span>{$t('lab.from')}</span><input class="lb-input" type="date" bind:value={filters.date_from} on:change={() => run(load)} /></label>
          <label class="lb-field"><span>{$t('lab.to')}</span><input class="lb-input" type="date" bind:value={filters.date_to} on:change={() => run(load)} /></label>
          <label class="lb-field"><span>{$t('lab.search')}</span>
            <input class="lb-input" type="search" placeholder={$t('lab.searchHint')} bind:value={filters.q} on:input={() => run(load)} /></label>
        </div>

        {#if !items.length}
          <p class="lb-muted">{$t('lab.empty')}</p>
        {:else}
          <div class="lb-table" role="table">
            <div class="lb-tr lb-th" role="row">
              <span role="columnheader">{$t('lab.code')}</span><span role="columnheader">{$t('lab.lot')}</span>
              <span role="columnheader">{$t('lab.material')}</span><span role="columnheader">{$t('lab.source')}</span>
              <span role="columnheader">{$t('lab.sampledAt')}</span><span role="columnheader">{$t('lab.status')}</span><span role="columnheader"></span>
            </div>
            {#each items as s (s.id)}
              <div class="lb-tr" role="row">
                <span class="lb-code" role="cell">{s.code}</span>
                <span role="cell" data-label={$t('lab.lot')}>{s.lot}</span>
                <span role="cell" data-label={$t('lab.material')}>{s.material || '-'}</span>
                <span role="cell" data-label={$t('lab.source')}>{$t(`lab.source.${s.source_area}`)}</span>
                <span role="cell" data-label={$t('lab.sampledAt')}>{when(s.sampled_at)}</span>
                <span role="cell" data-label={$t('lab.status')}>
                  <span class="lb-chip">{$t(`lab.status.${s.status}`)}</span>
                  {#if s.conclusion}<span class="lb-chip lb-c-{s.conclusion}">{$t(`lab.conclusion.${s.conclusion}`)}</span>{/if}
                </span>
                <span class="lb-row-actions" role="cell">
                  <button class="lb-btn lb-primary" on:click={() => (open = s.id)}>{s.status === 'pending' ? $t('lab.open') : $t('lab.view')}</button>
                  <button class="lb-btn lb-danger" disabled={busy || !canDelete} on:click={() => remove(s)}>{$t('lab.delete')}</button>
                </span>
              </div>
            {/each}
          </div>
        {/if}
      </section>
    {/if}
  </main>
</div>

{#if open && config}
  <SampleDialog sampleId={open} {config} on:close={() => { open = ''; run(load); }} on:changed={() => run(load)} />
{/if}
