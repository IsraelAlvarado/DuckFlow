<script lang="ts">
  import './styles/ReceptionModule.css';
  import { onMount } from 'svelte';
  import SettingsMenu from './SettingsMenu.svelte';
  import { API, session } from '../state/auth';
  import { printLabels } from '../state/labels';
  import { labApi } from '../state/lab';
  import { KG_PER_LB, nowLocal, receptionApi, type Reception, type ReceptionConfig, type Totals } from '../state/reception';
  import { t } from '../state/i18n';

  export let ui: any = null;
  export let onHome: () => void;

  type Form = {
    lot: string; material: string; origin_type: string; origin_name: string; station: string; pond: string;
    weight: number | null; unit: string; containers: number | null; container_type: string; received_at: string; notes: string;
    cert_asc: string; cert_bap: string; sulfite: string; contamination_free: string;
  };

  let config: ReceptionConfig | null = null;
  let items: Reception[] = [];
  let totals: Totals = { count: 0, weight_kg: 0, containers: 0 };
  let form: Form | null = null;
  let editing = '';
  let filters = { date_from: '', date_to: '', q: '', origin_type: '' };
  let perContainer = true;
  let labMethods: string[] = [];
  let busy = false;
  let error = '';
  let message = '';

  const blank = (cfg: ReceptionConfig): Form => ({
    lot: '', material: '', origin_type: cfg.origin_types[0], origin_name: '', station: '', pond: '', weight: null,
    unit: cfg.default_unit, containers: null, container_type: cfg.default_container, received_at: nowLocal(), notes: '',
    cert_asc: '', cert_bap: '', sulfite: '', contamination_free: '',
  });

  $: canDelete = !config ? false : !$session || config.delete_roles.includes($session.user.role);
  $: thirdParty = form?.origin_type === 'third_party';
  $: weightKg = form?.weight ? (form.unit === 'lb' ? form.weight * KG_PER_LB : form.weight) : 0;
  $: filtered = Object.values(filters).some(Boolean);
  $: limited = config !== null && items.length >= config.list_limit && totals.count > items.length;

  const fmt = (value: number): string => value.toLocaleString(undefined, { maximumFractionDigits: 2 });
  const source = (r: Reception): string => [r.station, r.pond].filter(Boolean).join(' / ');
  const origin = (r: Reception): string => [$t(`reception.origin.${r.origin_type}`), r.origin_name].filter(Boolean).join(' - ');

  async function run(task: () => Promise<void | string>, ok = ''): Promise<void> {
    busy = true; error = ''; message = '';
    try { const note = await task(); message = typeof note === 'string' ? note : ok; }
    catch (e) { error = e instanceof Error ? e.message : String(e); }
    finally { busy = false; }
  }

  async function load(): Promise<void> {
    const params = new URLSearchParams(Object.entries(filters).filter(([, v]) => v));
    const data = await receptionApi<{ items: Reception[]; totals: Totals }>(`?${params}`);
    items = data.items;
    totals = data.totals;
  }

  async function suggestLot(): Promise<void> {
    if (form) form.lot = (await receptionApi<{ lot: string }>(`/next-lot?received_at=${encodeURIComponent(form.received_at)}`)).lot;
  }

  async function reset(): Promise<void> {
    editing = '';
    form = blank(config!);
    await suggestLot();
  }

  const payload = (f: Form) => ({ ...f, weight: Number(f.weight), containers: Number(f.containers) });

  async function save(print: boolean): Promise<void> {
    await run(async () => {
      const saved = await receptionApi<Reception>(editing ? `/${editing}` : '', editing ? 'PATCH' : 'POST', payload(form!));
      if (print) await printLabels([saved], config!.label, $t, perContainer);
      await reset();
      await load();
    }, $t('reception.saved'));
  }

  function edit(r: Reception): void {
    editing = r.id;
    form = { lot: r.lot, material: r.material, origin_type: r.origin_type, origin_name: r.origin_name, station: r.station, pond: r.pond,
      weight: r.weight, unit: r.unit, containers: r.containers, container_type: r.container_type, received_at: r.received_at, notes: r.notes,
      cert_asc: r.cert_asc, cert_bap: r.cert_bap, sulfite: r.sulfite, contamination_free: r.contamination_free };
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  const print = (r: Reception) => run(() => printLabels([r], config!.label, $t, perContainer));

  const remove = (r: Reception) => {
    if (window.confirm($t('reception.confirmDelete', { lot: r.lot }))) {
      run(async () => { await receptionApi(`/${r.id}`, 'DELETE'); if (editing === r.id) await reset(); await load(); });
    }
  };

  async function sendSample(r: Reception, event: Event): Promise<void> {
    const select = event.currentTarget as HTMLSelectElement;
    const method = select.value;
    select.value = '';
    if (!method) return;
    await run(async () => {
      const sample = await labApi<{ code: string }>('/samples', 'POST', { method, source_area: 'reception', reception_id: r.id });
      return $t('lab.sent', { code: sample.code, method: $t(`lab.method.${method}`) });
    });
  }

  const toDataset = () => run(async () => {
    const info = await receptionApi('/to-dataset', 'POST');
    return $t('reception.datasetReady', { name: info.name });
  });

  const clearFilters = () => { filters = { date_from: '', date_to: '', q: '', origin_type: '' }; run(load); };

  onMount(async () => {
    await run(async () => {
      config = await receptionApi<ReceptionConfig>('/config');
      perContainer = config.label.per_container;
      await reset();
      await load();
    });
    labMethods = Object.keys((await labApi<{ methods: object }>('/config').catch(() => ({ methods: {} }))).methods);
  });
</script>

<div class="rc-page">
  <header class="rc-topbar">
    <button class="rc-btn" on:click={onHome}>{$t('app.home')}</button>
    <h1 class="rc-heading">{$t('hub.reception.title')}</h1>
    <SettingsMenu {ui} apiBase={API} />
  </header>

  <main class="rc-main">
    {#if config && form}
      <form class="rc-card" on:submit|preventDefault={() => save(false)}>
        <h2 class="rc-title">{editing ? $t('reception.edit') : $t('reception.new')}</h2>
        <div class="rc-grid">
          <label class="rc-field"><span>{$t('reception.lot')}</span>
            <span class="rc-inline">
              <input class="rc-input" type="text" maxlength="40" bind:value={form.lot} aria-describedby="rc-lot-hint" />
              <button type="button" class="rc-btn" on:click={suggestLot}>{$t('reception.lotSuggest')}</button>
            </span>
            <small id="rc-lot-hint">{$t('reception.lotHint')}</small></label>
          <label class="rc-field"><span>{$t('reception.arrival')}</span>
            <input class="rc-input" type="datetime-local" required bind:value={form.received_at} /></label>
          <label class="rc-field"><span>{$t('reception.material')}</span>
            <input class="rc-input" type="text" list="rc-materials" required maxlength="100" bind:value={form.material} />
            <datalist id="rc-materials">{#each config.materials as m}<option value={m}></option>{/each}</datalist></label>
          <label class="rc-field"><span>{$t('reception.origin')}</span>
            <select class="rc-input" bind:value={form.origin_type}>
              {#each config.origin_types as type}<option value={type}>{$t(`reception.origin.${type}`)}</option>{/each}
            </select></label>
          <label class="rc-field"><span>{$t('reception.supplier')}{thirdParty ? ' *' : ''}</span>
            <input class="rc-input" type="text" maxlength="200" required={thirdParty} bind:value={form.origin_name} /></label>
          <label class="rc-field"><span>{$t('reception.station')}</span>
            <input class="rc-input" type="text" maxlength="100" required={!form.pond} bind:value={form.station} /></label>
          <label class="rc-field"><span>{$t('reception.pond')}</span>
            <input class="rc-input" type="text" maxlength="100" required={!form.station} bind:value={form.pond} />
            <small>{$t('reception.sourceHint')}</small></label>
          <label class="rc-field"><span>{$t('reception.weight')}</span>
            <span class="rc-inline">
              <input class="rc-input" type="number" inputmode="decimal" min="0.001" max={config.max_weight} step="any" required bind:value={form.weight} />
              <select class="rc-input rc-unit" aria-label={$t('reception.unit')} bind:value={form.unit}>
                {#each config.units as unit}<option value={unit}>{unit}</option>{/each}
              </select>
            </span>
            {#if weightKg}<small>{fmt(weightKg)} kg</small>{/if}</label>
          <label class="rc-field"><span>{$t('reception.containers')}</span>
            <span class="rc-inline">
              <input class="rc-input" type="number" inputmode="numeric" min="1" max={config.max_containers} step="1" required bind:value={form.containers} />
              <select class="rc-input" aria-label={$t('reception.containerType')} bind:value={form.container_type}>
                {#each config.container_types as type}<option value={type}>{$t(`reception.container.${type}`)}</option>{/each}
              </select>
            </span></label>
          {#each Object.entries(config.flags) as [flag, options] (flag)}
            <label class="rc-field"><span>{$t(`reception.field.${flag}`)}</span>
              <select class="rc-input" bind:value={form[flag]}>
                <option value=""></option>
                {#each options as option}<option value={option}>{$t(`flag.option.${option}`)}</option>{/each}
              </select></label>
          {/each}
          <label class="rc-field rc-wide"><span>{$t('reception.notes')}</span>
            <textarea class="rc-input" rows="2" maxlength="500" bind:value={form.notes}></textarea></label>
        </div>
        <div class="rc-actions">
          <button class="rc-btn rc-primary" disabled={busy}>{$t('reception.save')}</button>
          <button type="button" class="rc-btn" disabled={busy} on:click={(e) => e.currentTarget.form?.reportValidity() && save(true)}>{$t('reception.saveAndPrint')}</button>
          {#if editing}<button type="button" class="rc-btn" on:click={reset}>{$t('reception.cancel')}</button>{/if}
        </div>
      </form>

      {#if error}<div class="rc-alert rc-error" role="alert">{error}</div>{/if}
      {#if message}<div class="rc-alert rc-ok" role="status">{message}</div>{/if}

      <section class="rc-card">
        <h2 class="rc-title">{$t('reception.list')}</h2>
        <div class="rc-grid rc-filters">
          <label class="rc-field"><span>{$t('reception.from')}</span><input class="rc-input" type="date" bind:value={filters.date_from} on:change={() => run(load)} /></label>
          <label class="rc-field"><span>{$t('reception.to')}</span><input class="rc-input" type="date" bind:value={filters.date_to} on:change={() => run(load)} /></label>
          <label class="rc-field"><span>{$t('reception.origin')}</span>
            <select class="rc-input" bind:value={filters.origin_type} on:change={() => run(load)}>
              <option value="">{$t('reception.all')}</option>
              {#each config.origin_types as type}<option value={type}>{$t(`reception.origin.${type}`)}</option>{/each}
            </select></label>
          <label class="rc-field"><span>{$t('reception.search')}</span>
            <input class="rc-input" type="search" placeholder={$t('reception.searchHint')} bind:value={filters.q} on:input={() => run(load)} /></label>
          <label class="rc-field"><span>{$t('reception.labelMode')}</span>
            <select class="rc-input" bind:value={perContainer}>
              <option value={true}>{$t('reception.perContainer')}</option>
              <option value={false}>{$t('reception.single')}</option>
            </select></label>
          {#if filtered}<div class="rc-field rc-end"><button class="rc-btn" on:click={clearFilters}>{$t('reception.clear')}</button></div>{/if}
          <div class="rc-field rc-end"><button class="rc-btn" disabled={busy || !items.length} on:click={toDataset}>{$t('reception.toDataset')}</button></div>
        </div>

        <div class="rc-totals">
          <span class="rc-chip">{$t('reception.totalCount')}: {totals.count}</span>
          <span class="rc-chip">{$t('reception.totalWeight')}: {fmt(totals.weight_kg)} kg / {fmt(totals.weight_kg / KG_PER_LB)} lb</span>
          <span class="rc-chip">{$t('reception.totalContainers')}: {totals.containers}</span>
        </div>
        {#if limited}<p class="rc-muted">{$t('reception.limit', { count: items.length })}</p>{/if}

        {#if !items.length}
          <p class="rc-muted">{$t('reception.empty')}</p>
        {:else}
          <div class="rc-table" role="table">
            <div class="rc-tr rc-th" role="row">
              <span role="columnheader">{$t('reception.lot')}</span><span role="columnheader">{$t('reception.arrival')}</span>
              <span role="columnheader">{$t('reception.material')}</span><span role="columnheader">{$t('reception.origin')}</span>
              <span role="columnheader">{$t('reception.source')}</span><span role="columnheader">{$t('reception.weight')}</span>
              <span role="columnheader">{$t('reception.totalContainers')}</span><span role="columnheader">{$t('reception.actions')}</span>
            </div>
            {#each items as r (r.id)}
              <div class="rc-tr" role="row">
                <span class="rc-lot" role="cell">{r.lot}</span>
                <span role="cell" data-label={$t('reception.arrival')}>{r.received_at.replace('T', ' ')}</span>
                <span role="cell" data-label={$t('reception.material')}>{r.material}</span>
                <span role="cell" data-label={$t('reception.origin')}>{origin(r)}</span>
                <span role="cell" data-label={$t('reception.source')}>{source(r)}</span>
                <span role="cell" data-label={$t('reception.weight')}>{fmt(r.weight)} {r.unit}{r.unit === 'lb' ? ` (${fmt(r.weight_kg)} kg)` : ''}</span>
                <span role="cell" data-label={$t('reception.totalContainers')}>{r.containers} {$t(`reception.container.${r.container_type}`)}</span>
                <span class="rc-row-actions" role="cell">
                  <button class="rc-btn rc-primary" on:click={() => print(r)} disabled={busy}>{$t('reception.print')}</button>
                  {#if labMethods.length}
                    <select class="rc-input rc-send" aria-label={$t('lab.sendSample')} disabled={busy} on:change={(e) => sendSample(r, e)}>
                      <option value="">{$t('lab.sendSample')}</option>
                      {#each labMethods as m}<option value={m}>{$t(`lab.method.${m}`)}</option>{/each}
                    </select>
                  {/if}
                  <button class="rc-btn" on:click={() => edit(r)}>{$t('reception.editAction')}</button>
                  <button class="rc-btn rc-danger" on:click={() => remove(r)} disabled={busy || !canDelete}>{$t('reception.delete')}</button>
                </span>
              </div>
            {/each}
          </div>
        {/if}
      </section>
    {:else if error}
      <div class="rc-alert rc-error" role="alert">{error}</div>
    {/if}
  </main>
</div>
