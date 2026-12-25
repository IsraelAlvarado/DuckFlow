<script lang="ts">
  import { createEventDispatcher, onMount } from 'svelte';
  import { t } from '../state/i18n';
  import { settings } from '../state/settings';
  import './styles/TrainPanel.css';
  import './styles/ModelsPanel.css';

  export let options: any = null;
  export let datasets: any[] = [];
  export let apiBase = 'http://127.0.0.1:8000';

  const dispatch = createEventDispatcher();

  type Mode = 'dataset' | 'file' | 'manual';

  let models: any[] = [];
  let loadingList = true;
  let selectedId: string | null = null;
  let mode: Mode = 'dataset';
  let datasetId = '';
  let fileInput: HTMLInputElement | null = null;
  let fileName = '';
  let values: Record<string, string> = {};
  let saveEnabled = false;
  let saveName = '';
  let running = false;
  let error = '';
  let result: any = null;
  let confirmDelete: string | null = null;

  $: cfg = options?.predict ?? null;
  $: selected = models.find((m) => m.id === selectedId) ?? null;
  $: required = (selected?.inputs ?? []).map((i: any) => i.name) as string[];
  $: compatible = datasets.map((d) => ({ ...d, missing: required.filter((c) => !d.columns.includes(c)) }));
  $: if (selected && !compatible.some((d) => d.id === datasetId)) {
    datasetId = (compatible.find((d) => !d.missing.length) ?? compatible[0])?.id ?? '';
  }
  $: chosen = compatible.find((d) => d.id === datasetId);
  $: acceptTypes = (options?.load?.extensions ?? ['.csv']).join(',');
  $: canRun = !!selected && !running && (
    mode === 'dataset' ? !!chosen && !chosen.missing.length
      : mode === 'file' ? !!fileName
      : true
  ) && (!saveEnabled || mode === 'manual' || !!saveName.trim());

  function setMode(next: Mode): void {
    mode = next;
    result = null;
    error = '';
  }

  async function request(path: string, init?: RequestInit): Promise<any> {
    const res = await fetch(`${apiBase}/api/v1/${path}`, init);
    let data: any = null;
    try { data = await res.json(); } catch { /* sin cuerpo JSON */ }
    if (!res.ok) {
      throw new Error(typeof data?.detail === 'string' ? data.detail : $t('models.serverError', { status: res.status }));
    }
    return data;
  }

  async function loadModels(): Promise<void> {
    loadingList = true;
    try {
      models = (await request('models')).models;
      if (selectedId && !models.some((m) => m.id === selectedId)) selectedId = null;
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      loadingList = false;
    }
  }

  onMount(loadModels);

  function selectModel(model: any): void {
    selectedId = model.id;
    result = null;
    error = '';
    values = {};
    fileName = '';
    mode = 'dataset';
    saveEnabled = false;
    saveName = $t('models.saveNameDefault', { name: model.name });
  }

  async function removeModel(id: string): Promise<void> {
    if (confirmDelete !== id) { confirmDelete = id; return; }
    confirmDelete = null;
    try {
      await request(`models/${id}`, { method: 'DELETE' });
      if (selectedId === id) { selectedId = null; result = null; }
      await loadModels();
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  }

  function manualRow(): Record<string, any> {
    return Object.fromEntries((selected?.inputs ?? []).map((i: any) => {
      const raw = values[i.name];
      if (raw === undefined || raw === '') return [i.name, null];
      if (i.kind === 'number') return [i.name, Number(raw)];
      if (i.kind === 'boolean') return [i.name, raw === 'true'];
      return [i.name, raw];
    }));
  }

  async function run(): Promise<void> {
    running = true;
    error = '';
    const save_as = saveEnabled ? saveName.trim() : '';
    try {
      if (mode === 'file') {
        const form = new FormData();
        form.append('file', fileInput!.files![0]);
        form.append('save_as', save_as);
        result = await request(`models/${selectedId}/predict-file`, { method: 'POST', body: form });
      } else {
        const body = mode === 'manual' ? { rows: [manualRow()] } : { dataset_id: datasetId, save_as };
        result = await request(`models/${selectedId}/predict`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        });
      }
      if (result.saved) dispatch('refresh');
    } catch (e) {
      result = null;
      error = e instanceof Error ? e.message : String(e);
    } finally {
      running = false;
    }
  }

  const formatMetric = (key: string, value: number): string =>
    cfg.percent_metrics.includes(key) ? `${(value * 100).toFixed(1)}%` : value.toFixed(2);

  const topMetrics = (model: any): [string, number][] =>
    cfg.metric_keys.filter((k: string) => k in model.metrics).slice(0, 3).map((k: string) => [k, model.metrics[k]]);

  $: formatDate = (iso: string): string =>
    new Date(iso).toLocaleString($settings.language, { dateStyle: 'medium', timeStyle: 'short' });

  const statKeys = ['min', 'max', 'mean', 'median'];

  const isPrediction = (column: string): boolean =>
    column === result.prediction_column || column.startsWith(cfg.probability_prefix);

  const cell = (value: any): string =>
    value === null || value === undefined ? '' : typeof value === 'number' ? String(Number(value.toFixed(4))) : String(value);

  $: totalImputed = result ? Object.values(result.imputed as Record<string, number>).reduce((a, b) => a + b, 0) : 0;
  $: distribution = result && selected?.task === 'classification'
    ? Object.entries(result.summary as Record<string, number>).map(([label, count]) => ({
        label, count, pct: (count / result.total) * 100,
      }))
    : [];
  $: probabilities = result && mode === 'manual' && selected?.task === 'classification' && result.rows[0]
    ? Object.entries(result.rows[0] as Record<string, any>)
        .filter(([k]) => k.startsWith(cfg.probability_prefix))
        .map(([k, v]) => ({ label: k.slice(cfg.probability_prefix.length), pct: Number(v) * 100 }))
    : [];
</script>

<div class="train-panel">
  {#if !cfg}
    <div class="empty-state"><p>{$t('models.loadingConfig')}</p></div>
  {:else}
    <div class="scroll-area">
      <div class="card">
        <div class="card-header-row">
          <div>
            <h3 class="card-title">{$t('models.title')}</h3>
            <p class="card-desc">
              {$t('models.desc')}
            </p>
          </div>
          <button class="tiny-btn" on:click={loadModels}>{$t('models.refresh')}</button>
        </div>

        {#if loadingList}
          <p class="muted-text">{$t('models.loading')}</p>
        {:else if !models.length}
          <p class="muted-text">
            {$t('models.empty')}
          </p>
        {:else}
          <div class="md-grid">
            {#each models as m (m.id)}
              <div class="md-card" class:md-card-active={m.id === selectedId}>
                <div class="md-card-head">
                  <strong class="md-name" title={m.name}>{m.name}</strong>
                  <span class="md-badge">{m.task === 'classification' ? $t('models.classification') : $t('models.regression')}</span>
                </div>
                <p class="md-meta">{$t('models.target')} <strong>{m.target}</strong></p>
                <p class="md-meta">{m.label} · {m.dataset_name ?? $t('models.datasetDeleted')}</p>
                <p class="md-meta">{formatDate(m.created_at)} · {m.size_kb} KB</p>
                <div class="md-metrics">
                  {#each topMetrics(m) as [key, value]}
                    <span><em>{cfg.metric_labels[key] ?? key}</em> {formatMetric(key, value)}</span>
                  {/each}
                </div>
                <div class="md-actions">
                  <button class="tiny-btn md-primary" on:click={() => selectModel(m)}>{$t('models.use')}</button>
                  <button class="tiny-btn"
                    on:click={() => window.open(`${apiBase}/api/v1/models/${m.id}/download`, '_blank')}>{$t('models.download')}</button>
                  <button class="tiny-btn md-danger" on:click={() => removeModel(m.id)}
                    on:blur={() => (confirmDelete = null)}>
                    {confirmDelete === m.id ? $t('models.confirm') : $t('models.delete')}
                  </button>
                </div>
              </div>
            {/each}
          </div>
        {/if}
      </div>

      {#if selected}
        <div class="card">
          <h3 class="card-title">{$t('models.predictWith', { name: selected.name })}</h3>
          <p class="card-desc">
            {$t('models.needsColumns', { columns: required.join(', ') })}
            {selected.task === 'classification' ? $t('models.returnsClass') : $t('models.returnsNumber')}
          </p>
          <div class="tab-bar md-modes" role="tablist">
            <button class="tab-btn" class:tab-active={mode === 'dataset'} role="tab"
              aria-selected={mode === 'dataset'} on:click={() => setMode('dataset')}>{$t('models.modeDataset')}</button>
            <button class="tab-btn" class:tab-active={mode === 'file'} role="tab"
              aria-selected={mode === 'file'} on:click={() => setMode('file')}>{$t('models.modeFile')}</button>
            <button class="tab-btn" class:tab-active={mode === 'manual'} role="tab"
              aria-selected={mode === 'manual'} on:click={() => setMode('manual')}>{$t('models.modeManual')}</button>
          </div>

          {#if mode === 'dataset'}
            {#if !datasets.length}
              <p class="warn-text">{$t('models.noDatasets')}</p>
            {:else}
              <div class="field">
                <label class="field-label" for="md-dataset">{$t('models.dataset')}</label>
                <select id="md-dataset" class="select" bind:value={datasetId}>
                  {#each compatible as d}
                    <option value={d.id}>{$t(d.missing.length ? 'models.datasetOptionIncompatible' : 'models.datasetOption', { name: d.name, rows: d.total_rows.toLocaleString($settings.language) })}</option>
                  {/each}
                </select>
              </div>
              {#if chosen?.missing.length}
                <p class="warn-text">{$t('models.missingColumns', { columns: chosen.missing.join(', ') })}</p>
              {/if}
            {/if}
          {:else if mode === 'file'}
            <div class="field">
              <label class="field-label" for="md-file">{$t('models.fileLabel')}</label>
              <input id="md-file" class="input" type="file" accept={acceptTypes} bind:this={fileInput}
                on:change={() => (fileName = fileInput?.files?.[0]?.name ?? '')} />
              <p class="md-hint">{$t('models.fileHint')}</p>
            </div>
          {:else}
            <div class="md-form">
              {#each selected.inputs as input (input.name)}
                <div class="field">
                  <label class="field-label" for={`md-in-${input.name}`}>{input.name}</label>
                  {#if input.kind === 'number'}
                    <input id={`md-in-${input.name}`} class="input" type="number" step="any"
                      placeholder={input.median != null ? $t('models.emptyMedian', { value: Number(input.median.toFixed(2)) }) : ''}
                      bind:value={values[input.name]} />
                  {:else if input.kind === 'boolean'}
                    <select id={`md-in-${input.name}`} class="select" bind:value={values[input.name]}>
                      <option value="">{$t('models.unspecified')}</option>
                      <option value="true">{$t('models.yes')}</option>
                      <option value="false">{$t('models.no')}</option>
                    </select>
                  {:else if input.truncated}
                    <input id={`md-in-${input.name}`} class="input" type="text" list={`md-list-${input.name}`}
                      bind:value={values[input.name]} />
                    <datalist id={`md-list-${input.name}`}>
                      {#each input.options as o}<option value={o}></option>{/each}
                    </datalist>
                  {:else}
                    <select id={`md-in-${input.name}`} class="select" bind:value={values[input.name]}>
                      <option value="">{$t('models.unspecified')}</option>
                      {#each input.options as o}<option value={o}>{o}</option>{/each}
                    </select>
                  {/if}
                </div>
              {/each}
            </div>
          {/if}

          {#if mode !== 'manual'}
            <label class="check-label md-save">
              <input type="checkbox" bind:checked={saveEnabled} />
              {$t('models.saveResult')}
            </label>
            {#if saveEnabled}
              <div class="field">
                <label class="field-label" for="md-save">{$t('models.datasetName')}</label>
                <input id="md-save" class="input" type="text" bind:value={saveName} />
              </div>
            {/if}
          {/if}

          <button class="run-btn md-run" disabled={!canRun} on:click={run}>
            {running ? $t('models.calculating') : $t('models.predict')}
          </button>
        </div>
      {/if}

      {#if error}<div class="alert-error" role="alert">{error}</div>{/if}

      {#if result && selected}
        {#if mode === 'manual' && result.rows[0]}
          <div class="md-hero">
            <span class="md-hero-label">{$t('models.predictionFor', { target: selected.target })}</span>
            <strong class="md-hero-value">{cell(result.rows[0][result.prediction_column])}</strong>
            {#if probabilities.length}
              <div class="md-dist">
                {#each probabilities as p}
                  <div class="md-dist-row">
                    <span class="md-dist-label">{p.label}</span>
                    <div class="md-dist-bar"><div style="width: {p.pct}%"></div></div>
                    <span class="md-dist-pct">{p.pct.toFixed(1)}%</span>
                  </div>
                {/each}
              </div>
            {/if}
          </div>
        {:else}
          <div class="kpi-row">
            <div class="kpi"><div class="kpi-val">{result.total.toLocaleString($settings.language)}</div><div class="kpi-label">{$t('models.rowsPredicted')}</div></div>
            {#if selected.task === 'regression'}
              {#each Object.entries(result.summary) as [key, value]}
                <div class="kpi"><div class="kpi-val">{Number(value).toLocaleString($settings.language, { maximumFractionDigits: 2 })}</div><div class="kpi-label">{statKeys.includes(key) ? $t(`models.stat.${key}`) : key}</div></div>
              {/each}
            {/if}
            {#if result.evaluation}
              {#each Object.entries(result.evaluation).filter(([k]) => k !== 'rows') as [key, value]}
                <div class="kpi"><div class="kpi-val">{formatMetric(key, Number(value))}</div><div class="kpi-label">{$t('models.versusTarget', { metric: cfg.metric_labels[key] ?? key, target: selected.target, rows: result.evaluation.rows })}</div></div>
              {/each}
            {/if}
          </div>
          {#if distribution.length}
            <div class="card">
              <h3 class="card-title">{$t('models.distribution')}</h3>
              <div class="md-dist">
                {#each distribution as d}
                  <div class="md-dist-row">
                    <span class="md-dist-label">{d.label}</span>
                    <div class="md-dist-bar"><div style="width: {d.pct}%"></div></div>
                    <span class="md-dist-pct">{d.count.toLocaleString($settings.language)} ({d.pct.toFixed(1)}%)</span>
                  </div>
                {/each}
              </div>
            </div>
          {/if}
        {/if}

        {#if totalImputed}
          <p class="warn-text">
            {$t('models.imputed', { total: totalImputed, list: Object.entries(result.imputed).map(([c, n]) => `${c} (${n})`).join(', ') })}
          </p>
        {/if}

        <div class="card">
          <h3 class="card-title">{$t('models.results')}</h3>
          {#if result.total > result.rows.length}
            <p class="card-desc">{$t('models.showing', { shown: result.rows.length, total: result.total.toLocaleString($settings.language) })}</p>
          {/if}
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>{#each result.columns as c}<th class:th-pred={isPrediction(c)}>{c}</th>{/each}</tr>
              </thead>
              <tbody>
                {#each result.rows as row}
                  <tr>{#each result.columns as c}<td class:td-pred={isPrediction(c)}>{cell(row[c])}</td>{/each}</tr>
                {/each}
              </tbody>
            </table>
          </div>
        </div>

        {#if result.saved}
          <div class="success-box">
            {$t('models.savedPre')} <strong>{result.saved.name}</strong>.
            <button class="link-btn" on:click={() => dispatch('selectDataset', { id: result.saved.id })}>{$t('models.viewDataset')}</button>
          </div>
        {/if}
      {/if}
    </div>
  {/if}
</div>
