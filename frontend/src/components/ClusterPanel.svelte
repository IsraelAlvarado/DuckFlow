<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import Chart from './Chart.svelte';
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
      throw new Error(typeof detail === 'string' ? detail : `El servidor respondió con el error ${res.status}.`);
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

  const fmt = (v: number | null | undefined, digits = 4): string =>
    v === null || v === undefined ? 'N/A' : Number(v).toLocaleString('es', { maximumFractionDigits: digits });

  const colorOf = (label: number, index: number): string =>
    label === -1 ? cfg.noise_color : cfg.palette[index % cfg.palette.length];

  const labelOf = (label: number): string => (label === -1 ? 'Ruido' : `Grupo ${label}`);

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
      xAxis: { type: 'value', scale: true, name: `Componente 1${x != null ? ` (${(x * 100).toFixed(1)}%)` : ''}`, nameLocation: 'middle', nameGap: 28, splitLine: { lineStyle: { color: '#f1f5f9' } } },
      yAxis: { type: 'value', scale: true, name: `Componente 2${y != null ? ` (${(y * 100).toFixed(1)}%)` : ''}`, nameLocation: 'middle', nameGap: 38, splitLine: { lineStyle: { color: '#f1f5f9' } } },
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
    const groups: string[] = p.group ? [...new Set<string>(p.group)] : ['Filas'];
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
      { name: 'Varianza explicada', type: 'bar', data: pcaResult.explained.map((v: number) => +(v * 100).toFixed(2)), itemStyle: { color: cfg.palette[0], borderRadius: [4, 4, 0, 0] } },
      { name: 'Acumulada', type: 'line', symbol: 'circle', data: pcaResult.cumulative.map((v: number) => +(v * 100).toFixed(2)), itemStyle: { color: cfg.palette[1] },
        markLine: { silent: true, symbol: 'none', lineStyle: { color: '#94a3b8', type: 'dashed' }, label: { formatter: `${pcaResult.variance_target * 100}%`, fontSize: 10 }, data: [{ yAxis: pcaResult.variance_target * 100 }] } },
    ],
  } : null;

  $: elbowChart = evalResult ? {
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis' },
    legend: { top: 0, textStyle: { fontSize: 11 } },
    grid: { top: 40, bottom: 36, left: 60, right: 56 },
    xAxis: { type: 'category', name: 'Grupos', nameLocation: 'middle', nameGap: 24, data: evalResult.rows.map((r: any) => r.k) },
    yAxis: [
      { type: 'value', name: 'Inercia', scale: true, splitLine: { lineStyle: { color: '#f1f5f9' } } },
      { type: 'value', name: 'Silhouette', scale: true, splitLine: { show: false } },
    ],
    series: [
      { name: 'Inercia (método del codo)', type: 'line', symbol: 'circle', data: evalResult.rows.map((r: any) => r.inertia), itemStyle: { color: cfg.palette[0] } },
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
      <p>{cfg ? 'Selecciona un dataset para agrupar o reducir dimensiones.' : 'Cargando configuración...'}</p>
    </div>
  {:else}
    <div class="tab-bar" role="tablist">
      <button class="tab-btn" class:tab-active={mode === 'cluster'} role="tab"
        aria-selected={mode === 'cluster'} on:click={() => (mode = 'cluster')}>Agrupar (Clustering)</button>
      <button class="tab-btn" class:tab-active={mode === 'pca'} role="tab"
        aria-selected={mode === 'pca'} on:click={() => (mode = 'pca')}>Reducir dimensiones (PCA)</button>
    </div>

    <div class="scroll-area">
      <div class="card">
        <div class="card-header-row">
          <div>
            <h3 class="card-title">1. Columnas a usar</h3>
            <p class="card-desc">
              {mode === 'cluster'
                ? 'Elige las variables numéricas con las que se parecerán o diferenciarán las filas.'
                : 'Elige las variables numéricas que se combinarán en componentes.'}
              Las filas con valores vacíos en estas columnas se excluyen del cálculo.
            </p>
          </div>
          <div class="cl-actions">
            <button class="tiny-btn" on:click={() => (columns = [...numericColumns])}>Todas</button>
            <button class="tiny-btn" on:click={() => (columns = [])}>Ninguna</button>
          </div>
        </div>
        {#if numericColumns.length < cfg.min_columns}
          <p class="warn-text">Este dataset necesita al menos {cfg.min_columns} columnas numéricas.</p>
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
          <label class="field-label" for="cl-scaler">Escalado</label>
          <select id="cl-scaler" class="select" bind:value={scaler}>
            {#each cfg.scalers as s}<option value={s.id}>{s.label}</option>{/each}
          </select>
          <p class="cl-hint">Escalar evita que las columnas con valores grandes dominen el resultado.</p>
        </div>
      </div>

      {#if mode === 'cluster'}
        <div class="card">
          <h3 class="card-title">2. Algoritmo</h3>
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
                <h3 class="card-title">¿Cuántos grupos elegir?</h3>
                <p class="card-desc">
                  Prueba de {cfg.k_range.min} a {cfg.k_range.max} grupos. Busca el "codo" en la inercia y el valor más alto de silhouette.
                </p>
              </div>
              <button class="tiny-btn" disabled={!canRun || evaluating} on:click={evaluate}>
                {evaluating ? 'Evaluando...' : 'Evaluar'}
              </button>
            </div>
            {#if evalResult}
              <div class="cl-chart cl-chart-short"><Chart options={elbowChart} /></div>
              {#if evalResult.suggested_k}
                <p class="cl-hint">
                  Mejor silhouette con <strong>{evalResult.suggested_k}</strong> grupos.
                  <button class="link-btn" on:click={() => (params = { ...params, [cfg.evaluate_param]: evalResult.suggested_k })}>
                    Usar {evalResult.suggested_k}
                  </button>
                </p>
              {/if}
            {/if}
          </div>
        {/if}
      {:else}
        <div class="card">
          <h3 class="card-title">2. Parámetros de PCA</h3>
          <div class="grid-2">
            <div class="field">
              <label class="field-label" for="cl-comp">Componentes a conservar ({nComponents})</label>
              <div class="slider-row">
                <input id="cl-comp" class="slider" type="range" min="2" max={maxComponents} step="1"
                  bind:value={nComponents} disabled={maxComponents <= 2} />
                <span class="slider-val">{nComponents}</span>
              </div>
            </div>
            <div class="field">
              <label class="field-label" for="cl-color">Colorear puntos por</label>
              <select id="cl-color" class="select" bind:value={colorBy}>
                <option value="">Sin colorear</option>
                {#each colorColumns as c}<option value={c}>{c}</option>{/each}
              </select>
            </div>
          </div>
        </div>
      {/if}

      <div class="card">
        <h3 class="card-title">3. Resultado</h3>
        <label class="check-label">
          <input type="checkbox" bind:checked={saveEnabled} />
          {mode === 'cluster' ? 'Guardar como nuevo dataset con la columna de grupo' : 'Guardar como nuevo dataset con los componentes'}
        </label>
        {#if saveEnabled}
          <div class="field cl-field-top">
            <label class="field-label" for="cl-save">Nombre del dataset</label>
            <input id="cl-save" class="input" type="text" bind:value={saveName} />
          </div>
        {/if}
      </div>

      <button class="run-btn" disabled={!canRun || (saveEnabled && !saveName.trim())} on:click={run}>
        {loading ? 'Calculando...' : mode === 'cluster' ? 'Agrupar' : 'Calcular PCA'}
      </button>
      {#if columns.length < cfg.min_columns}
        <p class="warn-text">Selecciona al menos {cfg.min_columns} columnas.</p>
      {/if}

      {#if error}<div class="alert-error" role="alert">{error}</div>{/if}

      {#if mode === 'cluster' && clusterResult}
        <div class="kpi-row">
          <div class="kpi"><div class="kpi-val">{clusterResult.metrics.clusters}</div><div class="kpi-label">Grupos</div></div>
          <div class="kpi"><div class="kpi-val">{clusterResult.metrics.noise}</div><div class="kpi-label">Filas de ruido</div></div>
          <div class="kpi"><div class="kpi-val">{fmt(clusterResult.metrics.silhouette)}</div><div class="kpi-label">Silhouette</div></div>
          <div class="kpi"><div class="kpi-val">{fmt(clusterResult.metrics.davies_bouldin)}</div><div class="kpi-label">Davies-Bouldin (menor es mejor)</div></div>
          <div class="kpi"><div class="kpi-val">{fmt(clusterResult.metrics.calinski_harabasz, 1)}</div><div class="kpi-label">Calinski-Harabasz (mayor es mejor)</div></div>
          <div class="kpi"><div class="kpi-val">{clusterResult.rows_used.toLocaleString()}</div><div class="kpi-label">Filas usadas{clusterResult.rows_excluded ? ` (${clusterResult.rows_excluded} excluidas)` : ''}</div></div>
        </div>
        {#if level}<p class="cl-verdict cl-verdict-{level.tone}">{level.label}.</p>{/if}
        {#if clusterResult.metrics.clusters < 2}
          <p class="warn-text">Se encontró menos de 2 grupos. Con DBSCAN prueba un radio (eps) mayor o menos puntos mínimos.</p>
        {/if}

        <div class="card">
          <h3 class="card-title">Mapa de grupos</h3>
          <p class="card-desc">
            Proyección en 2 componentes principales
            {#if clusterResult.projection.shown < clusterResult.rows_used}(muestra de {clusterResult.projection.shown.toLocaleString()} puntos){/if}.
          </p>
          <div class="cl-chart"><Chart options={clusterChart} /></div>
        </div>

        <div class="card">
          <h3 class="card-title">Perfil de cada grupo</h3>
          <p class="card-desc">Promedio de cada columna por grupo. Azul indica valores por encima del promedio general y naranja por debajo.</p>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Grupo</th><th>Filas</th><th>%</th>
                  {#each clusterResult.columns as c}<th>{c}</th>{/each}
                </tr>
              </thead>
              <tbody>
                {#each clusterResult.profile.rows as r}
                  <tr>
                    <td class="td-model">{labelOf(r.cluster)}</td>
                    <td>{r.size.toLocaleString()}</td>
                    <td>{fmt(r.pct, 1)}</td>
                    {#each clusterResult.columns as c}
                      <td style="background: {shade(r.means[c], c)}">{fmt(r.means[c], 3)}</td>
                    {/each}
                  </tr>
                {/each}
                <tr class="row-best">
                  <td class="td-model">General</td><td>{clusterResult.rows_used.toLocaleString()}</td><td>100</td>
                  {#each clusterResult.columns as c}<td>{fmt(clusterResult.profile.overall[c], 3)}</td>{/each}
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        {#if clusterResult.saved}
          <div class="success-box">
            Dataset guardado con la columna <code>{clusterResult.column}</code>.
            <button class="link-btn" on:click={() => dispatch('selectDataset', { id: clusterResult.saved.id })}>Ver dataset</button>
          </div>
        {/if}
      {/if}

      {#if mode === 'pca' && pcaResult}
        <div class="kpi-row">
          <div class="kpi"><div class="kpi-val">{fmt((pcaResult.cumulative[nComponents - 1] ?? 0) * 100, 1)}%</div><div class="kpi-label">Varianza con {pcaResult.names.length} componentes</div></div>
          <div class="kpi"><div class="kpi-val">{pcaResult.components_for_target ?? 'N/A'}</div><div class="kpi-label">Componentes para {pcaResult.variance_target * 100}%</div></div>
          <div class="kpi"><div class="kpi-val">{pcaResult.columns.length}</div><div class="kpi-label">Columnas originales</div></div>
          <div class="kpi"><div class="kpi-val">{pcaResult.rows_used.toLocaleString()}</div><div class="kpi-label">Filas usadas{pcaResult.rows_excluded ? ` (${pcaResult.rows_excluded} excluidas)` : ''}</div></div>
        </div>

        <div class="card">
          <h3 class="card-title">Varianza explicada</h3>
          <p class="card-desc">Cuánta información conserva cada componente y cuánta se acumula al sumarlos.</p>
          <div class="cl-chart cl-chart-short"><Chart options={screeChart} /></div>
        </div>

        <div class="card">
          <h3 class="card-title">Proyección en 2 componentes</h3>
          <div class="cl-chart"><Chart options={pcaScatter} /></div>
        </div>

        <div class="card">
          <h3 class="card-title">Peso de cada columna en los componentes</h3>
          <p class="card-desc">Valores altos (en azul o naranja) indican qué columnas definen cada componente.</p>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr><th>Columna</th>{#each pcaResult.loadings as l}<th>{l.name} ({fmt(l.variance, 1)}%)</th>{/each}</tr>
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
            Dataset guardado con las columnas <code>{pcaResult.names.join(', ')}</code>.
            <button class="link-btn" on:click={() => dispatch('selectDataset', { id: pcaResult.saved.id })}>Ver dataset</button>
          </div>
        {/if}
      {/if}
    </div>
  {/if}
</div>
