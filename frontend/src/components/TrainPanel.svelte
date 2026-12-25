<script lang="ts">
  import { createEventDispatcher, onDestroy, onMount } from 'svelte';
  import OptimizeSettings from './OptimizeSettings.svelte';
  import './styles/TrainPanel.css';
  import * as echarts from 'echarts';
  import { t } from '../state/i18n';
  import { settings } from '../state/settings';

  interface Dataset {
    id: string;
    name: string;
    total_rows: number;
    columns: string[];
    numeric_columns: string[];
    categorical_columns: string[];
  }

  interface ModelResult {
    label: string;
    error?: string;
    accuracy?: number;
    f1?: number;
    precision?: number;
    recall?: number;
    roc_auc?: number;
    r2?: number;
    mae?: number;
    rmse?: number;
    mape?: number;
    cv_mean?: number;
    cv_std?: number;
    confusion_matrix?: number[][];
    feature_importances?: { feature: string; importance: number; importance_pct: number }[];
  }

  interface TrainResult {
    task: string;
    target: string;
    n_samples_used: number;
    n_samples_total: number;
    n_features: number;
    feature_names: string[];
    best_model: string;
    best_score: number;
    primary_metric: string;
    classes: string[];
    cv_folds: number;
    ranking: any[];
    models: Record<string, ModelResult>;
    predictions_dataset_id?: string;
    shap_available?: boolean;
  }

  interface ShapData {
    model_id: string;
    model_label: string;
    explainer_type: string;
    task: string;
    n_explained: number;
    base_value: number;
    global_importance: { feature: string; mean_abs: number; importance_pct: number }[];
    beeswarm: {
      feature: string;
      mean_abs: number;
      shap_values: number[];
      feature_norm: number[];
      feature_raw: number[];
    }[];
    waterfall: {
      base_value: number;
      final_value: number;
      bars: { feature: string; shap: number; start: number; end: number; positive: boolean }[];
      sample_index: number;
    };
    dependence: {
      feature: string;
      feature_vals: number[];
      shap_vals: number[];
      mean_abs: number;
    }[];
  }

  export let datasetId: string | null = null;
  export let datasetMeta: Dataset | null = null;
  export let apiBase = 'http://127.0.0.1:8000';

  const dispatch = createEventDispatcher();

  let savingModel = '';
  let savedModel: any = null;
  let saveModelError = '';

  async function saveModel(modelId: string): Promise<void> {
    savingModel = modelId;
    saveModelError = '';
    try {
      const res = await fetch(`${apiBase}/api/v1/models`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ dataset_id: datasetId, model: modelId }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : $t('train.error.status', { status: res.status }));
      savedModel = data;
    } catch (e) {
      saveModelError = e instanceof Error ? e.message : String(e);
    } finally {
      savingModel = '';
    }
  }

  // ── Config state ──
  let target        = '';
  let task          = 'classification';
  let testSize      = 0.2;
  let sampleMode    = 'all';
  let sampleFixed   = 1000;
  let samplePct     = 100;
  let cvFolds       = 5;
  let scaleFeats    = true;
  let saveAs        = '';
  let selectedModels: string[] = [];

  // ── Training result ──
  let loading   = false;
  let result: TrainResult | null = null;
  let error     = '';
  let activeTab = 'config';

  // ── SHAP state ──
  let shapLoading     = false;
  let shapError       = ''
  let shapData: ShapData | null = null;
  let shapModelId     = '';
  let shapSampleSize  = 200;
  let shapMaxFeatures = 15;
  let shapSampleIdx   = 0;
  let shapChartType   = 'beeswarm'; // beeswarm | waterfall | dependence
  let shapDepFeature  = '';

  // ECharts instances
  let beeswarmContainer: HTMLDivElement | null = null;
  let waterfallContainer: HTMLDivElement | null = null;
  let dependenceContainer: HTMLDivElement | null = null;
  let beeswarmChart: echarts.ECharts | null = null;
  let waterfallChart: echarts.ECharts | null = null;
  let dependenceChart: echarts.ECharts | null = null;

  type ModelConfig = { label: string; search?: Record<string, unknown[]> };
  let catalog: {
    classification: Record<string, ModelConfig>;
    regression: Record<string, ModelConfig>;
    scoring: Record<string, string[]>;
    max_iterations: number;
  } | null = null;
  let optimize: object | null = null;

  onMount(async () => {
    try {
      const res = await fetch(`${apiBase}/api/v1/train/models`);
      if (!res.ok) throw new Error($t('train.error.catalog'));
      catalog = await res.json();
    } catch (e) { error = String(e); }
  });

  $: cols     = datasetMeta?.columns ?? [];
  $: taskModels = catalog?.[task as 'classification' | 'regression'] ?? {};
  $: modelMap = Object.fromEntries(Object.entries(taskModels).map(([id, m]) => [id, m.label]));

  $: if (!target && cols.length) target = cols[cols.length - 1];
  $: resetModels(modelMap);

  function resetModels(map: Record<string, string>): void {
    selectedModels = Object.keys(map);
  }

  $: effectiveSample = (() => {
    const total = datasetMeta?.total_rows ?? 0;
    if (sampleMode === 'all')   return total;
    if (sampleMode === 'fixed') return Math.min(sampleFixed, total);
    return Math.round(total * samplePct / 100);
  })();

  // Cuando cambia shapData o el tipo de gráfico, renderizar
  $: if (shapData && activeTab === 'shap') {
    setTimeout(() => renderShapChart(), 80);
  }

  function toggleModel(id: string): void {
    selectedModels = selectedModels.includes(id)
      ? selectedModels.filter(m => m !== id)
      : [...selectedModels, id];
  }

  function selectAllModels(): void {
    selectedModels = selectedModels.length === Object.keys(modelMap).length
      ? [] : Object.keys(modelMap);
  }

  function getSampleSize(): number | null {
    const total = datasetMeta?.total_rows ?? 0;
    if (sampleMode === 'all')   return null;
    if (sampleMode === 'fixed') return Math.min(sampleFixed, total);
    return Math.max(10, Math.round(total * samplePct / 100));
  }

  async function runTraining(): Promise<void> {
    if (!datasetId || !target) return;
    loading = true; error = ''; result = null; shapData = null; savedModel = null; saveModelError = '';
    try {
      const res = await fetch(`${apiBase}/api/v1/train/${datasetId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          target,
          task,
          test_size:      testSize,
          sample_size:    getSampleSize(),
          cv_folds:       cvFolds,
          scale_features: scaleFeats,
          models:         selectedModels.length > 0 ? selectedModels : null,
          save_as:        saveAs || undefined,
          optimize:       optimize ?? undefined,
        }),
      });
      if (!res.ok) { const d = await res.json(); throw new Error(d.detail); }
      result = await res.json();
      // Preseleccionar modelo para SHAP = mejor del entrenamiento
      if (result?.best_model) shapModelId = result.best_model;
      activeTab = 'results';
      dispatch('refresh');
    } catch (e) {
      error = String(e);
    } finally {
      loading = false;
    }
  }

  async function runShap(): Promise<void> {
    if (!datasetId || !target) return;
    shapLoading = true; shapError = ''; shapData = null;
    destroyShapCharts();
    try {
      const res = await fetch(`${apiBase}/api/v1/train/${datasetId}/shap`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          target,
          task,
          model_id:       shapModelId || result?.best_model || 'random_forest',
          sample_size:    shapSampleSize,
          max_features:   shapMaxFeatures,
          test_size:      testSize,
          random_state:   42,
          scale_features: scaleFeats,
          sample_index:   shapSampleIdx,
        }),
      });
      if (!res.ok) { const d = await res.json(); throw new Error(d.detail); }
      shapData = await res.json();
      // Preseleccionar feature de dependencia = la más importante
      if (shapData?.dependence?.length) {
        shapDepFeature = shapData.dependence[0].feature;
      }
      shapChartType = 'beeswarm';
      setTimeout(() => renderShapChart(), 100);
    } catch (e) {
      shapError = String(e);
    } finally {
      shapLoading = false;
    }
  }

  function destroyShapCharts(): void {
    [beeswarmChart, waterfallChart, dependenceChart].forEach(c => {
      try { c?.dispose(); } catch (_) {}
    });
    beeswarmChart = waterfallChart = dependenceChart = null;
  }

  onDestroy(destroyShapCharts);

  // Color para valores SHAP positivos/negativos y feature_norm
  function shapColor(norm: number): string {
    // norm: 0 = bajo valor feature (azul), 1 = alto (rojo)
    const r = Math.round(norm * 220 + (1 - norm) * 52);
    const g = Math.round(norm * 50  + (1 - norm) * 152);
    const b = Math.round(norm * 50  + (1 - norm) * 235);
    return `rgb(${r},${g},${b})`;
  }

  function renderShapChart(): void {
    if (!shapData) return;

    if (shapChartType === 'beeswarm') renderBeeswarm();
    else if (shapChartType === 'waterfall') renderWaterfall();
    else if (shapChartType === 'dependence') renderDependence();
  }

  function renderBeeswarm(): void {
    if (!beeswarmContainer || !shapData) return;
    if (beeswarmChart) beeswarmChart.dispose();
    beeswarmChart = echarts.init(beeswarmContainer);

    const features = [...shapData.beeswarm].reverse(); // menor importancia abajo
    const seriesData: any[] = [];

    features.forEach((feat, yIdx) => {
      feat.shap_values.forEach((sv, i) => {
        seriesData.push({
          value: [sv, yIdx],
          itemStyle: { color: shapColor(feat.feature_norm[i]) },
        });
      });
    });

    beeswarmChart.setOption({
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'item',
        formatter: (p: any) => {
          const feat = features[p.value[1]];
          const i    = feat.shap_values.indexOf(p.value[0]);
          return `<b>${feat.feature}</b><br/>SHAP: ${p.value[0].toFixed(4)}<br/>${$t('train.chart.value')}: ${feat.feature_raw[i]?.toFixed(3) ?? '?'}`;
        },
      },
      grid: { top: 20, bottom: 50, left: 180, right: 80 },
      xAxis: {
        type: 'value',
        name: $t('train.chart.shapValue'),
        nameLocation: 'middle',
        nameGap: 32,
        axisLine: { lineStyle: { color: '#94a3b8' } },
        axisLabel: { color: '#64748b', fontSize: 11 },
        splitLine: { lineStyle: { color: '#f1f5f9' } },
      },
      yAxis: {
        type: 'category',
        data: features.map(f => f.feature),
        axisLabel: {
          color: '#334155',
          fontSize: 11,
          width: 160,
          overflow: 'truncate',
        },
        axisLine: { show: false },
        axisTick: { show: false },
      },
      series: [{
        type: 'scatter',
        data: seriesData,
        symbolSize: 5,
        opacity: 0.75,
      }],
      visualMap: {
        show: true,
        type: 'continuous',
        min: 0,
        max: 1,
        text: [$t('train.chart.high'), $t('train.chart.low')],
        orient: 'vertical',
        right: 10,
        top: 'center',
        itemHeight: 120,
        textStyle: { fontSize: 10, color: '#64748b' },
        inRange: {
          color: ['#3498db', '#e74c3c'],
        },
        dimension: 0,
        seriesIndex: 0,
        calculable: false,
      },
    });
  }

  function renderWaterfall(): void {
    if (!waterfallContainer || !shapData) return;
    if (waterfallChart) waterfallChart.dispose();
    waterfallChart = echarts.init(waterfallContainer);

    const bars = shapData.waterfall.bars;
    const labels = bars.map(b => b.feature);
    const base   = shapData.waterfall.base_value;

    // Datos para gráfico de cascada horizontal
    const positiveData: (number | null)[] = bars.map(b => b.positive ? b.shap : null);
    const negativeData: (number | null)[] = bars.map(b => !b.positive ? b.shap : null);

    // Invisible offset para posicionar barras
    const offsetData: number[] = bars.map(b => b.positive ? b.start : b.end);

    waterfallChart.setOption({
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params: any[]) => {
          const b = bars[params[0].dataIndex];
          const sign = b.shap >= 0 ? '+' : '';
          return `<b>${b.feature}</b><br/>SHAP: ${sign}${b.shap.toFixed(4)}<br/>${$t('train.chart.cumulative')}: ${b.end.toFixed(4)}`;
        },
      },
      grid: { top: 20, bottom: 50, left: 220, right: 30 },
      xAxis: {
        type: 'value',
        name: $t('train.chart.shapCumulative'),
        nameLocation: 'middle',
        nameGap: 32,
        axisLabel: { color: '#64748b', fontSize: 11 },
        splitLine: { lineStyle: { color: '#f1f5f9' } },
      },
      yAxis: {
        type: 'category',
        data: labels,
        inverse: false,
        axisLabel: {
          color: '#334155',
          fontSize: 11,
          width: 200,
          overflow: 'truncate',
        },
        axisLine: { show: false },
        axisTick: { show: false },
      },
      series: [
        // Offset invisible
        {
          type: 'bar',
          stack: 'total',
          data: offsetData,
          itemStyle: { color: 'transparent' },
          emphasis: { disabled: true },
        },
        // Barras positivas
        {
          name: $t('train.chart.positive'),
          type: 'bar',
          stack: 'total',
          data: bars.map(b => b.positive ? b.shap : 0),
          itemStyle: {
            color: '#e74c3c',
            borderRadius: [0, 4, 4, 0],
          },
          label: {
            show: true,
            position: 'right',
            formatter: (p: any) => {
              const v = bars[p.dataIndex].shap;
              return v !== 0 ? `+${v.toFixed(3)}` : '';
            },
            fontSize: 10,
            color: '#e74c3c',
          },
        },
        // Barras negativas
        {
          name: $t('train.chart.negative'),
          type: 'bar',
          stack: 'total',
          data: bars.map(b => !b.positive ? b.shap : 0),
          itemStyle: {
            color: '#3498db',
            borderRadius: [4, 0, 0, 4],
          },
          label: {
            show: true,
            position: 'left',
            formatter: (p: any) => {
              const v = bars[p.dataIndex].shap;
              return v !== 0 ? v.toFixed(3) : '';
            },
            fontSize: 10,
            color: '#3498db',
          },
        },
      ],
      graphic: [
        {
          type: 'line',
          shape: { x1: 0, y1: 0, x2: 0, y2: '100%' },
          style: { stroke: '#94a3b8', lineWidth: 1, lineDash: [4, 4] },
        },
      ],
    });
  }

  function renderDependence(): void {
    if (!dependenceContainer || !shapData || !shapDepFeature) return;
    if (dependenceChart) dependenceChart.dispose();
    dependenceChart = echarts.init(dependenceContainer);

    const feat = shapData.dependence.find(d => d.feature === shapDepFeature);
    if (!feat) return;

    const data = feat.feature_vals.map((fv, i) => [fv, feat.shap_vals[i]]);

    dependenceChart.setOption({
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'item',
        formatter: (p: any) => `<b>${shapDepFeature}</b><br/>${$t('train.chart.value')}: ${p.value[0].toFixed(4)}<br/>SHAP: ${p.value[1].toFixed(4)}`,
      },
      grid: { top: 20, bottom: 55, left: 70, right: 30 },
      xAxis: {
        type: 'value',
        name: shapDepFeature,
        nameLocation: 'middle',
        nameGap: 36,
        axisLabel: { color: '#64748b', fontSize: 11 },
        splitLine: { lineStyle: { color: '#f1f5f9' } },
      },
      yAxis: {
        type: 'value',
        name: $t('train.chart.shapValue'),
        nameLocation: 'middle',
        nameGap: 50,
        axisLabel: { color: '#64748b', fontSize: 11 },
        splitLine: { lineStyle: { color: '#f1f5f9' } },
        axisLine: { lineStyle: { color: '#94a3b8' } },
      },
      series: [{
        type: 'scatter',
        data,
        symbolSize: 6,
        itemStyle: { color: '#5b21b6', opacity: 0.65 },
      }],
    });
  }

  const METRIC_KEYS: Record<string, string> = {
    accuracy: 'train.metric.accuracy', f1: 'train.metric.f1', precision: 'train.metric.precision',
    recall: 'train.metric.recall', roc_auc: 'train.metric.roc_auc',
    r2: 'train.metric.r2', mae: 'train.metric.mae', rmse: 'train.metric.rmse', mape: 'train.metric.mape',
    cv_mean: 'train.metric.cv_mean',
  };

  function metricLabel(metric: string, tr: (key: string) => string): string {
    return METRIC_KEYS[metric] ? tr(METRIC_KEYS[metric]) : metric;
  }

  function scoreColor(key: string, val: number | undefined | null): string {
    if (val == null) return '#94a3b8';
    if (['mae', 'rmse', 'mape'].includes(key))
      return val < 10 ? '#10b981' : val < 30 ? '#f59e0b' : '#ef4444';
    return val >= 0.85 ? '#10b981' : val >= 0.70 ? '#f59e0b' : '#ef4444';
  }

  function fmt(v: number | undefined | null, decimals = 4): string {
    if (v == null) return '—';
    return typeof v === 'number' ? v.toFixed(decimals) : String(v);
  }

  function fmtPct(v: number | undefined | null): string {
    if (v == null) return '—';
    return (v * 100).toFixed(2) + '%';
  }

  const CLASS_METRICS = ['accuracy', 'f1', 'precision', 'recall', 'roc_auc', 'cv_mean'];
  const REG_METRICS   = ['r2', 'mae', 'rmse', 'mape', 'cv_mean'];

  $: activeMetrics = result?.task === 'classification' ? CLASS_METRICS : REG_METRICS;

  // Re-renderizar SHAP si cambia tipo o feature de dependencia
  $: if (shapData && activeTab === 'shap' && shapChartType && $t) {
    setTimeout(() => {
      destroyShapCharts();
      renderShapChart();
    }, 60);
  }
</script>

<div class="train-panel">
  {#if !datasetId}
    <div class="empty-state">
      <p>{$t('train.empty')}</p>
    </div>

  {:else}
    <!-- ── Tabs ── -->
    <div class="tab-bar">
      {#each [
        { id: 'config',    label: $t('train.tab.config'),  disabled: false },
        { id: 'results',   label: $t('train.tab.results'),    disabled: !result },
        { id: 'features',  label: $t('train.tab.features'),       disabled: !result },
        { id: 'confusion', label: $t('train.tab.confusion'),      disabled: !result || result.task !== 'classification' },
        { id: 'shap',      label: $t('train.tab.shap'),           disabled: false },
      ] as tab}
        <button
          class="tab-btn"
          class:tab-active={activeTab === tab.id}
          disabled={tab.disabled}
          on:click={() => { if (!tab.disabled) activeTab = tab.id; }}
        >{tab.label}</button>
      {/each}
    </div>

    <!-- ══════════════ TAB CONFIG ══════════════ -->
    {#if activeTab === 'config'}
      <div class="scroll-area">
        <div class="card">
          <p class="card-title">{$t('train.data.title')}</p>
          <p class="card-desc">{$t('train.data.summary', { name: datasetMeta?.name ?? '', rows: datasetMeta?.total_rows?.toLocaleString($settings.language) ?? '' })}</p>
          <div class="grid-2">
            <div class="field">
              <label class="field-label" for="target-col">{$t('train.data.target')}</label>
              <select id="target-col" class="select" bind:value={target}>
                {#each cols as col}<option value={col}>{col}</option>{/each}
              </select>
            </div>
            <div class="field">
              <label class="field-label" for="task-sel">{$t('train.data.task')}</label>
              <select id="task-sel" class="select" bind:value={task}>
                <option value="classification">{$t('train.task.classification')}</option>
                <option value="regression">{$t('train.task.regression')}</option>
              </select>
            </div>
          </div>
        </div>

        <div class="card">
          <p class="card-title">{$t('train.sample.title')}</p>
          <div class="mode-row">
            {#each [['all', $t('train.sample.all')],['fixed', $t('train.sample.fixed')],['pct', $t('train.sample.pct')]] as [val, lbl]}
              <label class="radio-label">
                <input type="radio" name="sampleMode" value={val} bind:group={sampleMode} />
                {lbl}
              </label>
            {/each}
          </div>
          {#if sampleMode === 'fixed'}
            <div class="field" style="max-width:260px; margin-top:10px;">
              <label class="field-label" for="sample-fixed">{$t('train.sample.rows')}</label>
              <input id="sample-fixed" type="number" class="input"
                bind:value={sampleFixed}
                min="10" max={datasetMeta?.total_rows ?? 1000000} step="100" />
            </div>
          {:else if sampleMode === 'pct'}
            <div class="field" style="max-width:260px; margin-top:10px;">
              <label class="field-label" for="sample-pct">{$t('train.sample.percent')}</label>
              <div class="slider-row">
                <input id="sample-pct" type="range" class="slider" min="5" max="100" step="5" bind:value={samplePct} />
                <span class="slider-val">{samplePct}%</span>
              </div>
            </div>
          {/if}
          <div class="sample-summary">
            <span class="sample-pill">
              {$t('train.sample.effective')}: <strong>{effectiveSample.toLocaleString($settings.language)}</strong>
              {$t('train.sample.of', { total: datasetMeta?.total_rows?.toLocaleString($settings.language) ?? '' })}
            </span>
            {#if sampleMode !== 'all' && effectiveSample < 100}
              <span class="warn-chip">{$t('train.sample.small')}</span>
            {/if}
          </div>
        </div>

        <OptimizeSettings
          models={taskModels}
          selected={selectedModels}
          scoringOptions={catalog?.scoring[task] ?? []}
          maxIterations={catalog?.max_iterations}
          bind:value={optimize}
        />

        <div class="card">
          <p class="card-title">{$t('train.hyper.title')}</p>
          <div class="grid-3">
            <div class="field">
              <label class="field-label" for="test-size">
                {$t('train.hyper.testSize', { value: (testSize * 100).toFixed(0) })}
              </label>
              <input id="test-size" type="range" class="slider" min="0.1" max="0.4" step="0.05" bind:value={testSize} />
            </div>
            <div class="field">
              <label class="field-label" for="cv-folds">{$t('train.hyper.cvFolds')}</label>
              <input id="cv-folds" type="number" class="input" bind:value={cvFolds} min="2" max="10" />
            </div>
            <div class="field" style="align-self:flex-end;">
              <label class="check-label">
                <input type="checkbox" bind:checked={scaleFeats} />
                {$t('train.hyper.scale')}
              </label>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-header-row">
            <p class="card-title">{$t('train.models.title')}</p>
            <button class="tiny-btn" on:click={selectAllModels}>
              {selectedModels.length === Object.keys(modelMap).length ? $t('train.models.none') : $t('train.models.all')}
            </button>
          </div>
          <div class="model-grid">
            {#each Object.entries(modelMap) as [id, lbl]}
              <label class="model-card" class:model-card-active={selectedModels.includes(id)}>
                <input type="checkbox"
                  checked={selectedModels.includes(id)}
                  on:change={() => toggleModel(id)} />
                <span class="model-name">{lbl}</span>
              </label>
            {/each}
          </div>
          {#if selectedModels.length === 0}
            <p class="warn-text">{$t('train.models.required')}</p>
          {/if}
        </div>

        <div class="card">
          <p class="card-title">{$t('train.predictions.title')}</p>
          <input class="input" bind:value={saveAs} placeholder={$t('train.predictions.placeholder')} />
        </div>

        <button class="run-btn" on:click={runTraining}
          disabled={loading || !target || selectedModels.length === 0}>
          {loading ? $t('train.run.loading') : $t('train.run.start')}
        </button>

        {#if loading}
          <div class="loading-hint">{$t('train.run.hint')}</div>
        {/if}

        {#if error}
          <div class="alert-error">{error}</div>
        {/if}
      </div>

    <!-- ══════════════ TAB RESULTADOS ══════════════ -->
    {:else if activeTab === 'results' && result}
      <div class="scroll-area">
        {#if result.ranking.some(row => row.scoring)}
          <div class="card opt-table">
            <p class="card-title">{$t('train.opt.title')}</p>
            <table>
              <thead>
                <tr><th>{$t('train.opt.model')}</th><th>{$t('train.opt.metric')}</th><th>{$t('train.opt.base')}</th><th>{$t('train.opt.optimized')}</th><th>{$t('train.opt.params')}</th></tr>
              </thead>
              <tbody>
                {#each result.ranking.filter(row => row.scoring) as row}
                  <tr>
                    <td>{row.label}</td>
                    <td>{row.scoring}</td>
                    <td>{fmt(row.base_score)}</td>
                    <td>{fmt(row.search_score)}</td>
                    <td>{Object.entries(row.best_params).map(([k, val]) => `${k}=${val}`).join(', ') || $t('train.opt.defaults')}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        {/if}

        <div class="kpi-row">
          {#each [
            { l: $t('train.kpi.rows'),  v: (result.n_samples_total ?? 0).toLocaleString($settings.language) },
            { l: $t('train.kpi.features'),      v: result.n_features },
            { l: $t('train.kpi.folds'),      v: result.cv_folds },
            { l: $t('train.kpi.best'),  v: result.models[result.best_model]?.label ?? result.best_model },
            { l: result.primary_metric.toUpperCase(), v: fmt(result.best_score) },
          ] as k}
            <div class="kpi">
              <div class="kpi-val">{k.v}</div>
              <div class="kpi-label">{k.l}</div>
            </div>
          {/each}
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>{$t('train.opt.model')}</th>
                {#each activeMetrics as m}
                  <th>{metricLabel(m, $t)}</th>
                {/each}
                <th></th>
              </tr>
            </thead>
            <tbody>
              {#each result.ranking as row}
                <tr class:row-best={row.model === result.best_model}>
                  <td class="td-model">
                    {row.label}
                    {#if row.model === result.best_model}
                      <span class="best-badge">{$t('train.best')}</span>
                    {/if}
                  </td>
                  {#each activeMetrics as m}
                    <td class="td-metric" style="color:{scoreColor(m, row[m])}">
                      {['mae','rmse','mape'].includes(m) ? fmt(row[m], 2) : fmtPct(row[m])}
                    </td>
                  {/each}
                  <td>
                    <button class="tiny-btn" disabled={!!savingModel}
                      on:click={() => saveModel(row.model)}>
                      {savingModel === row.model ? $t('train.save.saving') : $t('train.save.action')}
                    </button>
                  </td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
        {#if saveModelError}
          <div class="alert-error" role="alert">{saveModelError}</div>
        {/if}
        {#if savedModel}
          <div class="success-box">
            {$t('train.save.savedAs')} <strong>{savedModel.name}</strong>. {$t('train.save.savedHint')}
            <button class="link-btn" on:click={() => dispatch('openModels')}>{$t('train.save.goModels')}</button>
          </div>
        {/if}
        {#if result.predictions_dataset_id}
          <div class="success-box">
            {$t('train.save.predictionsSaved')}
            <button class="link-btn"
              on:click={() => dispatch('selectDataset', { id: result!.predictions_dataset_id })}>
              {$t('train.save.viewDataset')}
            </button>
          </div>
        {/if}
      </div>

    <!-- ══════════════ TAB FEATURES ══════════════ -->
    {:else if activeTab === 'features' && result}
      <div class="scroll-area">
        {#if result.models[result.best_model]?.feature_importances?.length}
          <p class="section-h4">
            {$t('train.features.title')} — {result.models[result.best_model]?.label}
          </p>
          <div class="feat-list">
            {#each (result.models[result.best_model]?.feature_importances ?? []) as fi}
              <div class="feat-row">
                <span class="feat-name" title={fi.feature}>{fi.feature}</span>
                <div class="feat-bar-wrap">
                  <div class="feat-bar" style="width:{fi.importance_pct}%"></div>
                </div>
                <span class="feat-pct">{fi.importance_pct.toFixed(1)}%</span>
              </div>
            {/each}
          </div>
        {:else}
          <p class="muted-text">{$t('train.features.none')}</p>
        {/if}
      </div>

    <!-- ══════════════ TAB CONFUSION ══════════════ -->
    {:else if activeTab === 'confusion' && result}
      <div class="scroll-area">
        {#if result.models[result.best_model]?.confusion_matrix}
          {@const cm  = result.models[result.best_model]?.confusion_matrix ?? []}
          {@const cls = result.classes}
          <p class="section-h4">{$t('train.confusion.title')} — {result.models[result.best_model]?.label}</p>
          <p class="card-desc">{$t('train.confusion.desc')}</p>
          <div style="overflow-x:auto;">
            <table class="cm-table">
              <thead>
                <tr>
                  <th class="cm-corner">{$t('train.confusion.corner')}</th>
                  {#each cls as c}<th class="cm-head">{c}</th>{/each}
                </tr>
              </thead>
              <tbody>
                {#each cm as row, i}
                  {@const rowSum = row.reduce((a, b) => a + b, 0)}
                  <tr>
                    <td class="cm-label">{cls[i] ?? i}</td>
                    {#each row as cell, j}
                      {@const pct = rowSum > 0 ? cell / rowSum : 0}
                      <td class="cm-cell"
                        class:cm-diagonal={i === j}
                        style="background:rgba(59,130,246,{pct * 0.75 + 0.05}); color:{pct > 0.5 ? 'white' : '#1e293b'};">
                        {cell}
                        <span class="cm-pct">{(pct * 100).toFixed(0)}%</span>
                      </td>
                    {/each}
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        {:else}
          <p class="muted-text">{$t('train.confusion.none')}</p>
        {/if}
      </div>

    <!-- ══════════════ TAB SHAP ══════════════ -->
    {:else if activeTab === 'shap'}
      <div class="scroll-area">
        <!-- ── Panel de configuración SHAP ── -->
        <div class="card shap-config-card">
          <p class="card-title">{$t('train.shap.title')}</p>
          <p class="card-desc">
            {$t('train.shap.desc')}
          </p>

          <div class="shap-config-grid">
            <div class="field">
              <label class="field-label" for="shap-target">{$t('train.shap.target')}</label>
              <select id="shap-target" class="select" bind:value={target}>
                {#each cols as col}<option value={col}>{col}</option>{/each}
              </select>
            </div>
            <div class="field">
              <label class="field-label" for="shap-task">{$t('train.shap.task')}</label>
              <select id="shap-task" class="select" bind:value={task}>
                <option value="classification">{$t('train.task.classification')}</option>
                <option value="regression">{$t('train.task.regression')}</option>
              </select>
            </div>
            <div class="field">
              <label class="field-label" for="shap-model">{$t('train.shap.model')}</label>
              <select id="shap-model" class="select" bind:value={shapModelId}>
                {#each Object.entries(modelMap) as [id, lbl]}
                  <option value={id}>{lbl}</option>
                {/each}
              </select>
            </div>
            <div class="field">
              <label class="field-label" for="shap-samples">
                {$t('train.shap.samples', { value: shapSampleSize })}
              </label>
              <input id="shap-samples" type="range" class="slider"
                min="50" max="500" step="50" bind:value={shapSampleSize} />
            </div>
            <div class="field">
              <label class="field-label" for="shap-features">
                {$t('train.shap.topFeatures', { value: shapMaxFeatures })}
              </label>
              <input id="shap-features" type="range" class="slider"
                min="5" max="30" step="1" bind:value={shapMaxFeatures} />
            </div>
            <div class="field" style="align-self:flex-end;">
              <button class="run-btn shap-run-btn"
                on:click={runShap}
                disabled={shapLoading || !target}>
                {shapLoading ? $t('train.shap.calculating') : $t('train.shap.calculate')}
              </button>
            </div>
          </div>

          {#if !result}
            <div class="shap-notice">
              {$t('train.shap.notice')}
            </div>
          {/if}
        </div>

        {#if shapLoading}
          <div class="shap-loading">
            <div class="shap-spinner"></div>
            <span>{$t('train.shap.loading', { count: shapSampleSize })}</span>
          </div>
        {/if}

        {#if shapError}
          <div class="alert-error">{shapError}</div>
        {/if}

        {#if shapData}
          <!-- ── Encabezado de resultados ── -->
          <div class="shap-result-header">
            <div class="shap-meta-pills">
              <span class="shap-pill shap-pill-model">{shapData.model_label}</span>
              <span class="shap-pill shap-pill-explainer">{shapData.explainer_type}Explainer</span>
              <span class="shap-pill shap-pill-n">{$t('train.shap.nSamples', { count: shapData.n_explained })}</span>
              <span class="shap-pill shap-pill-base">
                {$t('train.shap.baseValue', { value: shapData.base_value.toFixed(3) })}
              </span>
            </div>
          </div>

          <!-- ── Ranking global de importancia ── -->
          <div class="card shap-importance-card">
            <p class="card-title">{$t('train.global.title')}</p>
            <p class="card-desc">
              {$t('train.global.desc')}
            </p>
            <div class="shap-importance-list">
              {#each shapData.global_importance as feat, i}
                {@const maxVal = shapData.global_importance[0].mean_abs}
                <div class="shap-imp-row">
                  <span class="shap-imp-rank">{i + 1}</span>
                  <span class="shap-imp-name" title={feat.feature}>{feat.feature}</span>
                  <div class="shap-imp-bar-wrap">
                    <div class="shap-imp-bar"
                      style="width:{(feat.mean_abs / maxVal * 100).toFixed(1)}%;
                             background: {i < 3 ? '#7c3aed' : i < 7 ? '#1d4ed8' : '#64748b'}">
                    </div>
                  </div>
                  <span class="shap-imp-val">{feat.mean_abs.toFixed(4)}</span>
                  <span class="shap-imp-pct">{feat.importance_pct.toFixed(1)}%</span>
                </div>
              {/each}
            </div>
          </div>

          <!-- ── Selector de tipo de gráfico ── -->
          <div class="shap-chart-tabs">
            {#each [
              { id: 'beeswarm',   label: 'Beeswarm',     desc: $t('train.tabs.beeswarmDesc') },
              { id: 'waterfall',  label: 'Waterfall',    desc: $t('train.tabs.waterfallDesc') },
              { id: 'dependence', label: $t('train.tabs.dependence'),  desc: $t('train.tabs.dependenceDesc') },
            ] as ct}
              <button
                class="shap-chart-tab"
                class:shap-chart-tab-active={shapChartType === ct.id}
                on:click={() => shapChartType = ct.id}
              >
                <span class="sct-label">{ct.label}</span>
                <span class="sct-desc">{ct.desc}</span>
              </button>
            {/each}
          </div>

          <!-- ── Beeswarm ── -->
          {#if shapChartType === 'beeswarm'}
            <div class="card shap-chart-card">
              <p class="card-title">SHAP Summary Plot (Beeswarm)</p>
              <p class="card-desc">
                {$t('train.beeswarm.desc')}
                <span style="color:#e74c3c;font-weight:600;">{$t('train.beeswarm.red')}</span>,
                <span style="color:#3498db;font-weight:600;">{$t('train.beeswarm.blue')}</span>.
              </p>
              <div class="shap-color-legend">
                <span style="font-size:11px;color:#64748b;">{$t('train.beeswarm.legend')}:</span>
                <div class="shap-color-gradient"></div>
                <span style="font-size:10px;color:#3498db;">{$t('train.chart.low')}</span>
                <span style="font-size:10px;color:#e74c3c;">{$t('train.chart.high')}</span>
              </div>
              <div
                bind:this={beeswarmContainer}
                style="height:{Math.max(300, shapData.beeswarm.length * 28 + 80)}px; width:100%;">
              </div>
            </div>

          <!-- ── Waterfall ── -->
          {:else if shapChartType === 'waterfall'}
            <div class="card shap-chart-card">
              <p class="card-title">SHAP Waterfall Plot</p>
              <p class="card-desc">
                {$t('train.waterfall.desc', { base: shapData.waterfall.base_value.toFixed(3), final: shapData.waterfall.final_value.toFixed(3) })}
                <span style="color:#e74c3c;font-weight:600;">{$t('train.waterfall.up')}</span>,
                <span style="color:#3498db;font-weight:600;">{$t('train.waterfall.down')}</span>.
              </p>
              <div class="shap-waterfall-meta">
                <label class="field-label" for="shap-sample-idx" style="margin-right:8px;">
                  {$t('train.waterfall.sample')}:
                </label>
                <input id="shap-sample-idx" type="number" class="input"
                  style="width:90px; display:inline-block;"
                  bind:value={shapSampleIdx}
                  min="0"
                  max={shapData.n_explained - 1}
                  on:change={() => {
                    if (shapData) {
                      runShap();
                    }
                  }}
                />
                <span style="font-size:11px;color:#94a3b8;margin-left:6px;">
                  {$t('train.waterfall.available', { max: shapData.n_explained - 1 })}
                </span>
              </div>
              <div
                bind:this={waterfallContainer}
                style="height:{Math.max(300, shapData.waterfall.bars.length * 34 + 100)}px; width:100%;">
              </div>
            </div>

          <!-- ── Dependencia ── -->
          {:else if shapChartType === 'dependence'}
            <div class="card shap-chart-card">
              <p class="card-title">SHAP Dependence Plot</p>
              <p class="card-desc">
                {$t('train.dependence.desc')}
              </p>
              <div class="shap-dep-selector">
                <label class="field-label" for="dep-feature">{$t('train.dependence.feature')}</label>
                <select id="dep-feature" class="select" style="max-width:280px;"
                  bind:value={shapDepFeature}
                  on:change={() => setTimeout(() => { destroyShapCharts(); renderShapChart(); }, 60)}>
                  {#each shapData.dependence as feat}
                    <option value={feat.feature}>
                      {feat.feature} ({$t('train.dependence.meanShap')}: {feat.mean_abs.toFixed(4)})
                    </option>
                  {/each}
                </select>
              </div>
              <div
                bind:this={dependenceContainer}
                style="height:360px; width:100%;">
              </div>
            </div>
          {/if}

          <!-- ── Guía de interpretación ── -->
          <div class="card shap-guide-card">
            <p class="card-title">{$t('train.guide.title')}</p>
            <div class="shap-guide-grid">
              <div class="shap-guide-item">
                <span class="shap-guide-icon shap-guide-icon-beeswarm"></span>
                <div>
                  <p class="shap-guide-title">Beeswarm</p>
                  <p class="shap-guide-text">
                    {$t('train.guide.beeswarm')}
                  </p>
                </div>
              </div>
              <div class="shap-guide-item">
                <span class="shap-guide-icon shap-guide-icon-waterfall"></span>
                <div>
                  <p class="shap-guide-title">Waterfall</p>
                  <p class="shap-guide-text">
                    {$t('train.guide.waterfall')}
                  </p>
                </div>
              </div>
              <div class="shap-guide-item">
                <span class="shap-guide-icon shap-guide-icon-dep"></span>
                <div>
                  <p class="shap-guide-title">{$t('train.tabs.dependence')}</p>
                  <p class="shap-guide-text">
                    {$t('train.guide.dependence')}
                  </p>
                </div>
              </div>
            </div>
          </div>
        {/if}
      </div>
    {/if}
  {/if}
</div>

