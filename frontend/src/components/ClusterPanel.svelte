<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import Chart from './Chart.svelte';
  import { t } from '../state/i18n';
  import { settings } from '../state/settings';
  import './styles/TrainPanel.css';
  import './styles/ClusterPanel.css';

  export let options: any = null;
  export let datasetId: string | null = null;
  export let datasetMeta: any = null;
  export let apiBase = 'http://127.0.0.1:8000';

  const dispatch = createEventDispatcher();

  $: cfg = options?.cluster ?? null;
  $: algorithms = cfg ? Object.entries(cfg.algorithms).map(([id, a]: [string, any]) => ({ id, ...a })) : [];
  $: numericColumns = (datasetMeta?.numeric_columns ?? []) as string[];
  $: colorColumns = (datasetMeta?.categorical_columns ?? []) as string[];

  let mode: 'cluster' | 'pca' = 'cluster';
  let initializedFor = '';
  let columns: string[] = [];
  let scaler = '';
  let algorithm = '';
  let params: Record<string, any> = {};
  let nComponents = 2;
  let colorBy = '';
  let saveEnabled = false;
  let saveName = '';

  let loading = false;
  let evaluating = false;
  let error = '';
  let evalResult: any = null;
  let clusterResult: any = null;
  let pcaResult: any = null;

  $: if (cfg && datasetMeta && initializedFor !== datasetMeta.id) {
    initializedFor = datasetMeta.id;
    columns = numericColumns.slice(0, cfg.suggest_columns);
    scaler = cfg.default_scaler;
    nComponents = cfg.pca.default_components;
    colorBy = '';
    evalResult = clusterResult = pcaResult = null;
    error = '';
    selectAlgorithm(algorithms[0]?.id ?? '');
    updateSaveName();
  }

  $: if (mode) updateSaveName();

  function updateSaveName(): void {
    const base = (datasetMeta?.name ?? 'dataset').replace(/\.[^.]+$/, '');
    saveName = `${base}_${mode === 'cluster' ? 'clusters' : 'pca'}`;
  }

  function selectAlgorithm(id: string): void {
    algorithm = id;
    params = Object.fromEntries(
      Object.entries(cfg?.algorithms[id]?.params ?? {}).map(([k, f]: [string, any]) => [k, f.default])
    );
    evalResult = null;
  }

  function setParam(field: any, raw: string): void {
    const value = field.type === 'select' ? raw : raw === '' ? '' : Number(raw);
    params = { ...params, [field.name]: value };
  }

  function toggleColumn(col: string): void {
    columns = columns.includes(col) ? columns.filter((c) => c !== col) : [...columns, col];
  }

  $: maxComponents = Math.max(2, Math.min(columns.length, cfg?.pca.max_components ?? 2));
  $: if (nComponents > maxComponents) nComponents = maxComponents;
  $: canRun = columns.length >= (cfg?.min_columns ?? 2) && !loading && !!datasetId;
  $: evaluable = !!cfg && cfg.evaluate_param in (cfg.algorithms[algorithm]?.params ?? {});
  $: spec = cfg?.algorithms[algorithm];
  $: paramList = Object.entries(spec?.params ?? {}).map(([name, f]: [string, any]) => ({ name, ...f }));

  async function post(path: string, body: Record<string, any>): Promise<any> {
    const res = await fetch(`${apiBase}/api/v1/cluster/${datasetId}/${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    let data: any = null;
    try { data = await res.json(); } catch { /* sin cuerpo JSON */ }
    if (!res.ok) {
      const detail = data?.detail;
      throw new Error(typeof detail === 'string' ? detail : $t('cluster.serverError', { status: res.status }));
    }
    return data;
  }

  const common = () => ({
    columns,
    scaler,
    save_as: saveEnabled ? saveName.trim() : '',
  });

  async function evaluate(): Promise<void> {
    evaluating = true;
    error = '';
    try {
      evalResult = await post('evaluate', { columns, scaler });
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      evaluating = false;
    }
  }

  async function run(): Promise<void> {
    loading = true;
    error = '';
    try {
      if (mode === 'cluster') {
        clusterResult = await post('run', { ...common(), algorithm, params });
        if (clusterResult.saved) dispatch('refresh');
      } else {
        pcaResult = await post('pca', { ...common(), n_components: nComponents, color_by: colorBy });
        if (pcaResult.saved) dispatch('refresh');
      }
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      loading = false;
    }
  }

  $: fmt = (v: number | null | undefined, digits = 4): string =>
    v === null || v === undefined ? $t('cluster.na') : Number(v).toLocaleString($settings.language, { maximumFractionDigits: digits });

  const colorOf = (label: number, index: number): string =>
    label === -1 ? cfg.noise_color : cfg.palette[index % cfg.palette.length];

  $: labelOf = (label: number): string => (label === -1 ? $t('cluster.noise') : $t('cluster.group', { n: label }));

  $: level = clusterResult?.metrics?.silhouette == null
    ? null
    : cfg.silhouette_levels.find((l: any) => clusterResult.metrics.silhouette >= l.min);

  function scatterOption(proj: any, series: { name: string; color: string; points: number[][] }[]): any {
    const [x, y] = proj.explained;
    return {
      backgroundColor: 'transparent',
      tooltip: { trigger: 'item', formatter: (p: any) => `${p.seriesName}<br/>${fmt(p.value[0], 2)} ; ${fmt(p.value[1], 2)}` },
      legend: { top: 0, type: 'scroll', textStyle: { fontSize: 11 } },
      grid: { top: 40, bottom: 48, left: 52, right: 20 },
      xAxis: { type: 'value', scale: true, name: `${$t('cluster.component', { n: 1 })}${x != null ? ` (${(x * 100).toFixed(1)}%)` : ''}`, nameLocation: 'middle', nameGap: 28, splitLine: { lineStyle: { color: '#f1f5f9' } } },
      yAxis: { type: 'value', scale: true, name: `${$t('cluster.component', { n: 2 })}${y != null ? ` (${(y * 100).toFixed(1)}%)` : ''}`, nameLocation: 'middle', nameGap: 38, splitLine: { lineStyle: { color: '#f1f5f9' } } },
      series: series.map((s) => ({
        name: s.name, type: 'scatter', symbolSize: 6, data: s.points,
        itemStyle: { color: s.color, opacity: 0.75 },
      })),
    };
  }

  $: clusterChart = clusterResult ? (() => {
    const p = clusterResult.projection;
    const labels: number[] = [...new Set<number>(p.cluster)].sort((a, b) => a - b);
    return scatterOption(p, labels.map((label, i) => ({
      name: labelOf(label),
      color: colorOf(label, i),
      points: p.x.map((x: number, k: number) => [x, p.y[k]]).filter((_: any, k: number) => p.cluster[k] === label),
    })));
  })() : null;

  $: pcaScatter = pcaResult ? (() => {
    const p = pcaResult.projection;
    const groups: string[] = p.group ? [...new Set<string>(p.group)] : [$t('cluster.rows')];
    return scatterOption({ ...p, explained: pcaResult.explained.slice(0, 2) }, groups.map((g, i) => ({
      name: g,
      color: cfg.palette[i % cfg.palette.length],
      points: p.x.map((x: number, k: number) => [x, p.y[k]]).filter((_: any, k: number) => !p.group || p.group[k] === g),
    })));
  })() : null;

  $: screeChart = pcaResult ? {
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis', valueFormatter: (v: number) => `${v.toFixed(1)}%` },
    legend: { top: 0, textStyle: { fontSize: 11 } },
    grid: { top: 40, bottom: 36, left: 52, right: 20 },
    xAxis: { type: 'category', data: pcaResult.explained.map((_: number, i: number) => `${cfg.pca.prefix}${i + 1}`) },
    yAxis: { type: 'value', max: 100, axisLabel: { formatter: '{value}%' }, splitLine: { lineStyle: { color: '#f1f5f9' } } },
    series: [
      { name: $t('cluster.explained'), type: 'bar', data: pcaResult.explained.map((v: number) => +(v * 100).toFixed(2)), itemStyle: { color: cfg.palette[0], borderRadius: [4, 4, 0, 0] } },
      { name: $t('cluster.cumulative'), type: 'line', symbol: 'circle', data: pcaResult.cumulative.map((v: number) => +(v * 100).toFixed(2)), itemStyle: { color: cfg.palette[1] },
        markLine: { silent: true, symbol: 'none', lineStyle: { color: '#94a3b8', type: 'dashed' }, label: { formatter: `${pcaResult.variance_target * 100}%`, fontSize: 10 }, data: [{ yAxis: pcaResult.variance_target * 100 }] } },
    ],
  } : null;

  $: elbowChart = evalResult ? {
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis' },
    legend: { top: 0, textStyle: { fontSize: 11 } },
    grid: { top: 40, bottom: 36, left: 60, right: 56 },
    xAxis: { type: 'category', name: $t('cluster.groups'), nameLocation: 'middle', nameGap: 24, data: evalResult.rows.map((r: any) => r.k) },
    yAxis: [
      { type: 'value', name: $t('cluster.inertia'), scale: true, splitLine: { lineStyle: { color: '#f1f5f9' } } },
      { type: 'value', name: 'Silhouette', scale: true, splitLine: { show: false } },
    ],
    series: [
      { name: $t('cluster.inertiaElbow'), type: 'line', symbol: 'circle', data: evalResult.rows.map((r: any) => r.inertia), itemStyle: { color: cfg.palette[0] } },
      { name: 'Silhouette', type: 'line', yAxisIndex: 1, symbol: 'diamond', data: evalResult.rows.map((r: any) => r.silhouette), itemStyle: { color: cfg.palette[1] } },
    ],
  } : null;

  function shade(value: number, column: string): string {
    const rows = clusterResult.profile.rows;
    const means = rows.map((r: any) => r.means[column]);
    const range = Math.max(...means) - Math.min(...means);
    if (!range) return 'transparent';
    const t = Math.max(-1, Math.min(1, (value - clusterResult.profile.overall[column]) / range));
    return t >= 0 ? `rgba(59, 130, 246, ${t * 0.45})` : `rgba(249, 115, 22, ${-t * 0.45})`;
  }

  function loadingShade(value: number, values: number[]): string {
    const top = Math.max(...values.map(Math.abs));
    if (!top) return 'transparent';
    const t = value / top;
    return t >= 0 ? `rgba(59, 130, 246, ${t * 0.5})` : `rgba(249, 115, 22, ${-t * 0.5})`;
  }
</script>

<div class="train-panel">
  {#if !datasetId || !cfg}
    <div class="empty-state">
      <p>{cfg ? $t('cluster.selectDataset') : $t('cluster.loadingConfig')}</p>
    </div>
  {:else}
    <div class="tab-bar" role="tablist">
      <button class="tab-btn" class:tab-active={mode === 'cluster'} role="tab"
        aria-selected={mode === 'cluster'} on:click={() => (mode = 'cluster')}>{$t('cluster.tabCluster')}</button>
      <button class="tab-btn" class:tab-active={mode === 'pca'} role="tab"
        aria-selected={mode === 'pca'} on:click={() => (mode = 'pca')}>{$t('cluster.tabPca')}</button>
    </div>

    <div class="scroll-area">
      <div class="card">
        <div class="card-header-row">
          <div>
            <h3 class="card-title">{$t('cluster.cols.title')}</h3>
            <p class="card-desc">
              {mode === 'cluster' ? $t('cluster.cols.descCluster') : $t('cluster.cols.descPca')}
              {$t('cluster.cols.excluded')}
            </p>
          </div>
          <div class="cl-actions">
            <button class="tiny-btn" on:click={() => (columns = [...numericColumns])}>{$t('cluster.cols.all')}</button>
            <button class="tiny-btn" on:click={() => (columns = [])}>{$t('cluster.cols.none')}</button>
          </div>
        </div>
        {#if numericColumns.length < cfg.min_columns}
          <p class="warn-text">{$t('cluster.cols.needMin', { min: cfg.min_columns })}</p>
        {:else}
          <div class="cl-chips">
            {#each numericColumns as col}
              <label class="cl-chip" class:cl-chip-active={columns.includes(col)}>
                <input type="checkbox" checked={columns.includes(col)} on:change={() => toggleColumn(col)} />
                {col}
              </label>
            {/each}
          </div>
        {/if}
        <div class="field cl-field-top">
          <label class="field-label" for="cl-scaler">{$t('cluster.scaling')}</label>
          <select id="cl-scaler" class="select" bind:value={scaler}>
            {#each cfg.scalers as s}<option value={s.id}>{s.label}</option>{/each}
          </select>
          <p class="cl-hint">{$t('cluster.scalingHint')}</p>
        </div>
      </div>

      {#if mode === 'cluster'}
        <div class="card">
          <h3 class="card-title">{$t('cluster.algo.title')}</h3>
          <div class="cl-algos">
            {#each algorithms as a}
              <button class="cl-algo" class:cl-algo-active={algorithm === a.id}
                on:click={() => selectAlgorithm(a.id)}>
                <strong>{a.label}</strong>
                <span>{a.desc}</span>
              </button>
            {/each}
          </div>
          <div class="grid-3 cl-params">
            {#each paramList as field (`${algorithm}-${field.name}`)}
              <div class="field">
                <label class="field-label" for={`cl-${field.name}`}>{field.label}</label>
                {#if field.type === 'select'}
                  <select id={`cl-${field.name}`} class="select" value={params[field.name]}
                    on:change={(e) => setParam(field, e.currentTarget.value)}>
                    {#each field.options as o}<option value={o}>{o}</option>{/each}
                  </select>
                {:else}
                  <input id={`cl-${field.name}`} class="input" type="number" min={field.min} max={field.max}
                    step={field.step ?? (field.type === 'int' ? 1 : 'any')} value={params[field.name]}
                    on:input={(e) => setParam(field, e.currentTarget.value)} />
                {/if}
              </div>
            {/each}
          </div>
        </div>

        {#if evaluable}
          <div class="card">
            <div class="card-header-row">
              <div>
                <h3 class="card-title">{$t('cluster.k.title')}</h3>
                <p class="card-desc">
                  {$t('cluster.k.desc', { min: cfg.k_range.min, max: cfg.k_range.max })}
                </p>
              </div>
              <button class="tiny-btn" disabled={!canRun || evaluating} on:click={evaluate}>
                {evaluating ? $t('cluster.k.evaluating') : $t('cluster.k.evaluate')}
              </button>
            </div>
            {#if evalResult}
              <div class="cl-chart cl-chart-short"><Chart options={elbowChart} /></div>
              {#if evalResult.suggested_k}
                <p class="cl-hint">
                  {$t('cluster.k.bestPre')} <strong>{evalResult.suggested_k}</strong> {$t('cluster.k.bestPost')}
                  <button class="link-btn" on:click={() => (params = { ...params, [cfg.evaluate_param]: evalResult.suggested_k })}>
                    {$t('cluster.k.use', { k: evalResult.suggested_k })}
                  </button>
                </p>
              {/if}
            {/if}
          </div>
        {/if}
      {:else}
        <div class="card">
          <h3 class="card-title">{$t('cluster.pca.title')}</h3>
          <div class="grid-2">
            <div class="field">
              <label class="field-label" for="cl-comp">{$t('cluster.pca.components', { n: nComponents })}</label>
              <div class="slider-row">
                <input id="cl-comp" class="slider" type="range" min="2" max={maxComponents} step="1"
                  bind:value={nComponents} disabled={maxComponents <= 2} />
                <span class="slider-val">{nComponents}</span>
              </div>
            </div>
            <div class="field">
              <label class="field-label" for="cl-color">{$t('cluster.pca.colorBy')}</label>
              <select id="cl-color" class="select" bind:value={colorBy}>
                <option value="">{$t('cluster.pca.noColor')}</option>
                {#each colorColumns as c}<option value={c}>{c}</option>{/each}
              </select>
            </div>
          </div>
        </div>
      {/if}

      <div class="card">
        <h3 class="card-title">{$t('cluster.result.title')}</h3>
        <label class="check-label">
          <input type="checkbox" bind:checked={saveEnabled} />
          {mode === 'cluster' ? $t('cluster.result.saveCluster') : $t('cluster.result.savePca')}
        </label>
        {#if saveEnabled}
          <div class="field cl-field-top">
            <label class="field-label" for="cl-save">{$t('cluster.result.name')}</label>
            <input id="cl-save" class="input" type="text" bind:value={saveName} />
          </div>
        {/if}
      </div>

      <button class="run-btn" disabled={!canRun || (saveEnabled && !saveName.trim())} on:click={run}>
        {loading ? $t('cluster.run.loading') : mode === 'cluster' ? $t('cluster.run.cluster') : $t('cluster.run.pca')}
      </button>
      {#if columns.length < cfg.min_columns}
        <p class="warn-text">{$t('cluster.needColumns', { min: cfg.min_columns })}</p>
      {/if}

      {#if error}<div class="alert-error" role="alert">{error}</div>{/if}

      {#if mode === 'cluster' && clusterResult}
        <div class="kpi-row">
          <div class="kpi"><div class="kpi-val">{clusterResult.metrics.clusters}</div><div class="kpi-label">{$t('cluster.groups')}</div></div>
          <div class="kpi"><div class="kpi-val">{clusterResult.metrics.noise}</div><div class="kpi-label">{$t('cluster.kpi.noise')}</div></div>
          <div class="kpi"><div class="kpi-val">{fmt(clusterResult.metrics.silhouette)}</div><div class="kpi-label">Silhouette</div></div>
          <div class="kpi"><div class="kpi-val">{fmt(clusterResult.metrics.davies_bouldin)}</div><div class="kpi-label">{$t('cluster.kpi.daviesBouldin')}</div></div>
          <div class="kpi"><div class="kpi-val">{fmt(clusterResult.metrics.calinski_harabasz, 1)}</div><div class="kpi-label">{$t('cluster.kpi.calinskiHarabasz')}</div></div>
          <div class="kpi"><div class="kpi-val">{clusterResult.rows_used.toLocaleString($settings.language)}</div><div class="kpi-label">{clusterResult.rows_excluded ? $t('cluster.kpi.rowsUsedExcluded', { n: clusterResult.rows_excluded }) : $t('cluster.kpi.rowsUsed')}</div></div>
        </div>
        {#if level}<p class="cl-verdict cl-verdict-{level.tone}">{level.label}.</p>{/if}
        {#if clusterResult.metrics.clusters < 2}
          <p class="warn-text">{$t('cluster.fewGroups')}</p>
        {/if}

        <div class="card">
          <h3 class="card-title">{$t('cluster.map.title')}</h3>
          <p class="card-desc">
            {$t('cluster.map.projection')}
            {#if clusterResult.projection.shown < clusterResult.rows_used}{$t('cluster.map.sample', { n: clusterResult.projection.shown.toLocaleString($settings.language) })}{/if}.
          </p>
          <div class="cl-chart"><Chart options={clusterChart} /></div>
        </div>

        <div class="card">
          <h3 class="card-title">{$t('cluster.profile.title')}</h3>
          <p class="card-desc">{$t('cluster.profile.desc')}</p>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>{$t('cluster.groupHead')}</th><th>{$t('cluster.rows')}</th><th>%</th>
                  {#each clusterResult.columns as c}<th>{c}</th>{/each}
                </tr>
              </thead>
              <tbody>
                {#each clusterResult.profile.rows as r}
                  <tr>
                    <td class="td-model">{labelOf(r.cluster)}</td>
                    <td>{r.size.toLocaleString($settings.language)}</td>
                    <td>{fmt(r.pct, 1)}</td>
                    {#each clusterResult.columns as c}
                      <td style="background: {shade(r.means[c], c)}">{fmt(r.means[c], 3)}</td>
                    {/each}
                  </tr>
                {/each}
                <tr class="row-best">
                  <td class="td-model">{$t('cluster.profile.general')}</td><td>{clusterResult.rows_used.toLocaleString($settings.language)}</td><td>100</td>
                  {#each clusterResult.columns as c}<td>{fmt(clusterResult.profile.overall[c], 3)}</td>{/each}
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        {#if clusterResult.saved}
          <div class="success-box">
            {$t('cluster.saved.colPre')} <code>{clusterResult.column}</code>.
            <button class="link-btn" on:click={() => dispatch('selectDataset', { id: clusterResult.saved.id })}>{$t('cluster.saved.view')}</button>
          </div>
        {/if}
      {/if}

      {#if mode === 'pca' && pcaResult}
        <div class="kpi-row">
          <div class="kpi"><div class="kpi-val">{fmt((pcaResult.cumulative[nComponents - 1] ?? 0) * 100, 1)}%</div><div class="kpi-label">{$t('cluster.kpi.variance', { n: pcaResult.names.length })}</div></div>
          <div class="kpi"><div class="kpi-val">{pcaResult.components_for_target ?? $t('cluster.na')}</div><div class="kpi-label">{$t('cluster.kpi.componentsFor', { pct: pcaResult.variance_target * 100 })}</div></div>
          <div class="kpi"><div class="kpi-val">{pcaResult.columns.length}</div><div class="kpi-label">{$t('cluster.kpi.originalColumns')}</div></div>
          <div class="kpi"><div class="kpi-val">{pcaResult.rows_used.toLocaleString($settings.language)}</div><div class="kpi-label">{pcaResult.rows_excluded ? $t('cluster.kpi.rowsUsedExcluded', { n: pcaResult.rows_excluded }) : $t('cluster.kpi.rowsUsed')}</div></div>
        </div>

        <div class="card">
          <h3 class="card-title">{$t('cluster.scree.title')}</h3>
          <p class="card-desc">{$t('cluster.scree.desc')}</p>
          <div class="cl-chart cl-chart-short"><Chart options={screeChart} /></div>
        </div>

        <div class="card">
          <h3 class="card-title">{$t('cluster.proj.title')}</h3>
          <div class="cl-chart"><Chart options={pcaScatter} /></div>
        </div>

        <div class="card">
          <h3 class="card-title">{$t('cluster.loadings.title')}</h3>
          <p class="card-desc">{$t('cluster.loadings.desc')}</p>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr><th>{$t('cluster.loadings.column')}</th>{#each pcaResult.loadings as l}<th>{l.name} ({fmt(l.variance, 1)}%)</th>{/each}</tr>
              </thead>
              <tbody>
                {#each pcaResult.columns as c, i}
                  <tr>
                    <td class="td-model">{c}</td>
                    {#each pcaResult.loadings as l}
                      <td style="background: {loadingShade(l.values[i], l.values)}">{fmt(l.values[i], 3)}</td>
                    {/each}
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        </div>

        {#if pcaResult.saved}
          <div class="success-box">
            {$t('cluster.saved.colsPre')} <code>{pcaResult.names.join(', ')}</code>.
            <button class="link-btn" on:click={() => dispatch('selectDataset', { id: pcaResult.saved.id })}>{$t('cluster.saved.view')}</button>
          </div>
        {/if}
      {/if}
    </div>
  {/if}
</div>
