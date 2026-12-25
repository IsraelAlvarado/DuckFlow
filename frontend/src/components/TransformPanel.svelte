<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import './styles/TransformPanel.css';
  import { settings } from '../state/settings';
  import { t } from '../state/i18n';

  interface DatasetMeta {
    id: string;
    name: string;
    columns: string[];
    numeric_columns: string[];
    categorical_columns: string[];
  }

  interface TransformResult {
    id: string;
    total_rows: number;
    total_features: number;
  }

  export let options: any = null;
  export let datasetId: string | null = null;
  export let datasetMeta: DatasetMeta | null = null;
  export let datasets: any[] = [];
  export let apiBase = 'http://127.0.0.1:8000';

  const dispatch = createEventDispatcher();

  let loading = false;
  let result: TransformResult | null = null;
  let error = '';
  let log: string[] = [];
  let saveAsName = '';
  let overwrite = false;

  let operation = 'scale';

  let scaleMethod = 'minmax';
  let scaleCols: string[] = [];

  let encodeCol = '';
  let encodeMethod = 'onehot';

  let groupbyCols: string[] = [];
  let groupbyAggCol = '';
  let groupbyAggFn = 'sum';

  let binCol = '';
  let binCount = 5;
  let binMethod = 'cut';

  let dateFeatCol = '';
  let dateFeats: string[] = ['year', 'month', 'day', 'dayofweek'];

  let logCols: string[] = [];
  let logBase = 'e';

  let rollingCol = '';
  let rollingWindow = 7;
  let rollingAgg = 'mean';

  let lagCol = '';
  let lagPeriods = 1;

  let concatIds: string[] = [];
  let concatAxis = 0;

  let outlierCol = '';
  let outlierMethod = 'iqr';
  let outlierThreshold = 1.5;

  let pivotIndex = '';
  let pivotColumns = '';
  let pivotValues = '';
  let pivotAgg = 'mean';

  $: cols           = datasetMeta?.columns ?? [];
  $: numCols        = datasetMeta?.numeric_columns ?? [];
  $: catCols        = datasetMeta?.categorical_columns ?? [];
  $: otherDatasets  = datasets.filter((d: any) => d.id !== datasetId);

  function toggleArr(arr: string[], val: string): string[] {
    return arr.includes(val) ? arr.filter(v => v !== val) : [...arr, val];
  }

  function buildBody(): Record<string, any> {
    const base: Record<string, any> = {
      operation,
      save_as: saveAsName || undefined,
      overwrite,
    };

    switch (operation) {
      case 'scale':
        return { ...base, columns: scaleCols, method: scaleMethod };
      case 'encode':
        return { ...base, column: encodeCol, method: encodeMethod };
      case 'groupby':
        return {
          ...base,
          columns: groupbyCols,
          agg: groupbyAggCol ? { [groupbyAggCol]: groupbyAggFn } : {},
        };
      case 'bin':
        return { ...base, column: binCol, bins: binCount, method: binMethod };
      case 'date_features':
        return { ...base, column: dateFeatCol, features: dateFeats };
      case 'log_transform':
        return { ...base, columns: logCols, base: logBase };
      case 'rolling':
        return { ...base, column: rollingCol, window: rollingWindow, agg: rollingAgg };
      case 'lag':
        return { ...base, column: lagCol, periods: lagPeriods };
      case 'concat':
        return { ...base, dataset_ids: concatIds, axis: concatAxis };
      case 'remove_outliers':
        return { ...base, column: outlierCol, method: outlierMethod, threshold: outlierThreshold };
      case 'pivot':
        return { ...base, index: pivotIndex, columns: pivotColumns, values: pivotValues, aggfunc: pivotAgg };
      default:
        return base;
    }
  }

  async function applyTransform(): Promise<void> {
    if (!datasetId) return;
    loading = true; error = ''; result = null; log = [];
    try {
      const res = await fetch(`${apiBase}/api/v1/transform/${datasetId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(buildBody()),
      });
      if (!res.ok) { const d = await res.json(); throw new Error(d.detail); }
      const data = await res.json();
      result = data.result;
      log = data.operations_applied;
      dispatch('refresh');
    } catch (e) {
      error = String(e);
    } finally {
      loading = false;
    }
  }

  $: config = options?.transform;
  $: if (config) applyDefaults(config.defaults);

  function applyDefaults(d: any): void {
    operation = d.operation;
    scaleMethod = d.scale_method;
    encodeMethod = d.encode_method;
    groupbyAggFn = d.group_agg;
    binCount = d.bins;
    binMethod = d.bin_method;
    dateFeats = [...d.date_features];
    logBase = d.log_base;
    rollingWindow = d.rolling_window;
    rollingAgg = d.rolling_agg;
    lagPeriods = d.lag_periods;
    outlierMethod = d.outlier_method;
    outlierThreshold = d.outlier_threshold;
    pivotAgg = d.pivot_agg;
  }
</script>

<div class="transform-panel">
  {#if !datasetId || !config}
    <div class="empty-state">
      <p>{$t('transform.empty')}</p>
    </div>
  {:else}
    <h3 class="panel-title">
      {$t('transform.title')}
      <span class="panel-subtitle">{datasetMeta?.name}</span>
    </h3>
    <p class="panel-desc">{$t('transform.desc')}</p>

    <div class="op-grid">
      {#each config.operations as op}
        <button
          class="op-btn"
          class:op-btn-active={operation === op.id}
          on:click={() => (operation = op.id)}
        >
          {op.label}
        </button>
      {/each}
    </div>

    <div class="config-card">

      {#if operation === 'scale'}
        <h4 class="section-h4">{$t('transform.scale.title')}</h4>
        <p class="section-desc">{$t('transform.scale.desc')}</p>
        <div class="field">
          <label class="field-label" for="scale-method">{$t('transform.method')}</label>
          <select id="scale-method" class="select" bind:value={scaleMethod}>
              {#each config.scale_methods as o}<option value={o.id}>{o.label}</option>{/each}
          </select>
        </div>
        <p class="field-label">{$t('transform.scale.cols')}</p>
        <div class="check-grid">
          {#each numCols as col}
            <label class="check-label">
              <input type="checkbox" checked={scaleCols.includes(col)}
                on:change={() => (scaleCols = toggleArr(scaleCols, col))} />
              {col}
            </label>
          {/each}
        </div>

      {:else if operation === 'encode'}
        <h4 class="section-h4">{$t('transform.encode.title')}</h4>
        <p class="section-desc">{$t('transform.encode.desc')}</p>
        <div class="grid-2">
          <div class="field">
            <label class="field-label" for="encode-col">{$t('transform.column')}</label>
            <select id="encode-col" class="select" bind:value={encodeCol}>
              {#each catCols as col}<option value={col}>{col}</option>{/each}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="encode-method">{$t('transform.method')}</label>
            <select id="encode-method" class="select" bind:value={encodeMethod}>
              {#each config.encode_methods as o}<option value={o.id}>{o.label}</option>{/each}
            </select>
          </div>
        </div>

      {:else if operation === 'groupby'}
        <h4 class="section-h4">{$t('transform.groupby.title')}</h4>
        <p class="section-desc">{$t('transform.groupby.desc')}</p>
        <p class="field-label">{$t('transform.groupby.cols')}</p>
        <div class="check-grid mb-12">
          {#each cols as col}
            <label class="check-label">
              <input type="checkbox" checked={groupbyCols.includes(col)}
                on:change={() => (groupbyCols = toggleArr(groupbyCols, col))} />
              {col}
            </label>
          {/each}
        </div>
        <div class="grid-2">
          <div class="field">
            <label class="field-label" for="groupby-agg-col">{$t('transform.groupby.aggCol')}</label>
            <select id="groupby-agg-col" class="select" bind:value={groupbyAggCol}>
              {#each numCols as col}<option value={col}>{col}</option>{/each}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="groupby-agg-fn">{$t('transform.function')}</label>
            <select id="groupby-agg-fn" class="select" bind:value={groupbyAggFn}>
              {#each config.group_aggs as fn}
                <option value={fn}>{fn}</option>
              {/each}
            </select>
          </div>
        </div>

      {:else if operation === 'bin'}
        <h4 class="section-h4">{$t('transform.bin.title')}</h4>
        <p class="section-desc">{$t('transform.bin.desc')}</p>
        <div class="grid-3">
          <div class="field">
            <label class="field-label" for="bin-col">{$t('transform.column')}</label>
            <select id="bin-col" class="select" bind:value={binCol}>
              {#each numCols as col}<option value={col}>{col}</option>{/each}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="bin-method">{$t('transform.method')}</label>
            <select id="bin-method" class="select" bind:value={binMethod}>
              {#each config.bin_methods as o}<option value={o.id}>{o.label}</option>{/each}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="bin-count">{$t('transform.bin.count')}</label>
            <input id="bin-count" type="number" class="input" bind:value={binCount} min="2" max="50" />
          </div>
        </div>

      {:else if operation === 'date_features'}
        <h4 class="section-h4">{$t('transform.date.title')}</h4>
        <p class="section-desc">{$t('transform.date.desc')}</p>
        <div class="field">
          <label class="field-label" for="date-feat-col">{$t('transform.date.col')}</label>
          <select id="date-feat-col" class="select" bind:value={dateFeatCol}>
            {#each cols as col}<option value={col}>{col}</option>{/each}
          </select>
        </div>
        <p class="field-label" style="margin-top:12px;">{$t('transform.date.feats')}</p>
        <div class="check-grid">
          {#each config.date_features as feat}
            <label class="check-label">
              <input type="checkbox" checked={dateFeats.includes(feat)}
                on:change={() => (dateFeats = toggleArr(dateFeats, feat))} />
              {feat}
            </label>
          {/each}
        </div>

      {:else if operation === 'log_transform'}
        <h4 class="section-h4">{$t('transform.log.title')}</h4>
        <p class="section-desc">{$t('transform.log.desc')}</p>
        <div class="field">
          <label class="field-label" for="log-base">{$t('transform.log.base')}</label>
          <select id="log-base" class="select" bind:value={logBase}>
              {#each config.log_bases as o}<option value={o.id}>{o.label}</option>{/each}
          </select>
        </div>
        <p class="field-label">{$t('transform.log.cols')}</p>
        <div class="check-grid">
          {#each numCols as col}
            <label class="check-label">
              <input type="checkbox" checked={logCols.includes(col)}
                on:change={() => (logCols = toggleArr(logCols, col))} />
              {col}
            </label>
          {/each}
        </div>

      {:else if operation === 'rolling'}
        <h4 class="section-h4">{$t('transform.rolling.title')}</h4>
        <p class="section-desc">{$t('transform.rolling.desc')}</p>
        <div class="grid-3">
          <div class="field">
            <label class="field-label" for="rolling-col">{$t('transform.column')}</label>
            <select id="rolling-col" class="select" bind:value={rollingCol}>
              {#each numCols as col}<option value={col}>{col}</option>{/each}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="rolling-agg">{$t('transform.function')}</label>
            <select id="rolling-agg" class="select" bind:value={rollingAgg}>
              {#each config.rolling_aggs as fn}
                <option value={fn}>{fn}</option>
              {/each}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="rolling-window">{$t('transform.rolling.window')}</label>
            <input id="rolling-window" type="number" class="input" bind:value={rollingWindow} min="2" max="365" />
          </div>
        </div>

      {:else if operation === 'lag'}
        <h4 class="section-h4">{$t('transform.lag.title')}</h4>
        <p class="section-desc">{$t('transform.lag.desc')}</p>
        <div class="grid-2">
          <div class="field">
            <label class="field-label" for="lag-col">{$t('transform.column')}</label>
            <select id="lag-col" class="select" bind:value={lagCol}>
              {#each numCols as col}<option value={col}>{col}</option>{/each}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="lag-periods">{$t('transform.lag.periods')}</label>
            <input id="lag-periods" type="number" class="input" bind:value={lagPeriods} min="1" max="365" />
          </div>
        </div>

      {:else if operation === 'concat'}
        <h4 class="section-h4">{$t('transform.concat.title')}</h4>
        <p class="section-desc">{$t('transform.concat.desc')}</p>
        <div class="field">
          <label class="field-label" for="concat-axis">{$t('transform.concat.axis')}</label>
          <select id="concat-axis" class="select" bind:value={concatAxis}>
            <option value={0}>{$t('transform.concat.vertical')}</option>
            <option value={1}>{$t('transform.concat.horizontal')}</option>
          </select>
        </div>
        <p class="field-label">{$t('transform.concat.datasets')}</p>
        {#if otherDatasets.length === 0}
          <p class="hint">{$t('transform.concat.none')}</p>
        {:else}
          <div class="check-col">
            {#each otherDatasets as ds}
              <label class="check-label">
                <input type="checkbox" checked={concatIds.includes(ds.id)}
                  on:change={() => (concatIds = toggleArr(concatIds, ds.id))} />
                {ds.name} <span class="muted">({$t('transform.concat.rows', { n: ds.total_rows })})</span>
              </label>
            {/each}
          </div>
        {/if}

      {:else if operation === 'remove_outliers'}
        <h4 class="section-h4">{$t('transform.outlier.title')}</h4>
        <p class="section-desc">{$t('transform.outlier.desc')}</p>
        <div class="grid-3">
          <div class="field">
            <label class="field-label" for="outlier-col">{$t('transform.column')}</label>
            <select id="outlier-col" class="select" bind:value={outlierCol}>
              {#each numCols as col}<option value={col}>{col}</option>{/each}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="outlier-method">{$t('transform.method')}</label>
            <select id="outlier-method" class="select" bind:value={outlierMethod}>
              {#each config.outlier_methods as o}<option value={o.id}>{o.label}</option>{/each}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="outlier-threshold">{$t('transform.outlier.threshold')}</label>
            <input id="outlier-threshold" type="number" class="input" bind:value={outlierThreshold} step="0.1" min="0.5" max="10" />
          </div>
        </div>
        <p class="hint">{$t('transform.outlier.hint')}</p>

      {:else if operation === 'pivot'}
        <h4 class="section-h4">{$t('transform.pivot.title')}</h4>
        <p class="section-desc">{$t('transform.pivot.desc')}</p>
        <div class="grid-2">
          <div class="field">
            <label class="field-label" for="pivot-index">{$t('transform.pivot.index')}</label>
            <select id="pivot-index" class="select" bind:value={pivotIndex}>
              {#each cols as col}<option value={col}>{col}</option>{/each}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="pivot-columns">{$t('transform.pivot.columns')}</label>
            <select id="pivot-columns" class="select" bind:value={pivotColumns}>
              {#each catCols as col}<option value={col}>{col}</option>{/each}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="pivot-values">{$t('transform.pivot.values')}</label>
            <select id="pivot-values" class="select" bind:value={pivotValues}>
              {#each numCols as col}<option value={col}>{col}</option>{/each}
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="pivot-agg">{$t('transform.pivot.agg')}</label>
            <select id="pivot-agg" class="select" bind:value={pivotAgg}>
              {#each config.pivot_aggs as fn}
                <option value={fn}>{fn}</option>
              {/each}
            </select>
          </div>
        </div>
      {/if}
    </div>

    <div class="save-card">
      <p class="field-label">{$t('transform.save.title')}</p>
      <div class="save-row">
        <input
          class="input flex-1"
          bind:value={saveAsName}
          placeholder={$t('transform.save.name')}
        />
        <label class="check-label">
          <input type="checkbox" bind:checked={overwrite} />
          {$t('transform.save.overwrite')}
        </label>
      </div>
    </div>

    <button
      class="apply-btn"
      class:apply-btn-loading={loading}
      on:click={applyTransform}
      disabled={loading}
    >
      {loading ? $t('transform.apply.loading') : $t('transform.apply.run')}
    </button>

    {#if error}
      <div class="alert-error">{error}</div>
    {/if}

    {#if result}
      <div class="result-card">
        <p class="result-title">{$t('transform.result.title')}</p>
        <div class="kpi-grid">
          {#each [
            { l: $t('transform.kpi.rows'), v: result.total_rows.toLocaleString($settings.language) },
            { l: $t('transform.kpi.cols'), v: result.total_features },
          ] as k}
            <div class="kpi-box">
              <div class="kpi-val">{k.v}</div>
              <div class="kpi-label">{k.l}</div>
            </div>
          {/each}
        </div>
        {#if log.length}
          {#each log as l}
            <p class="log-line">- {l}</p>
          {/each}
        {/if}
        <div class="result-actions">
          <button class="btn-primary" on:click={() => dispatch('selectDataset', { id: result!.id })}>
            {$t('transform.view')}
          </button>
          <button class="btn-secondary" on:click={() => window.open(`${apiBase}/api/v1/export/${result!.id}`, '_blank')}>
            {$t('transform.download')}
          </button>
        </div>
      </div>
    {/if}
  {/if}
</div>