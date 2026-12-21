<script lang="ts">
  import { onMount } from 'svelte';
  import DatasetManager from './components/DatasetManager.svelte';
  import EdaPanel from './components/EdaPanel.svelte';
  import CleaningPanel from './components/CleaningPanel.svelte';
  import MergePanel from './components/MergePanel.svelte';
  import KagglePanel from './components/KagglePanel.svelte';
  import TransformPanel from './components/TransformPanel.svelte';
  import StoragePanel from './components/Storagepanel.svelte';
  import TrainPanel from './components/TrainPanel.svelte';
  import Chart from './components/Chart.svelte';
  import type { EChartsOption } from 'echarts';

  const API = import.meta.env.VITE_API_URL || '/api';

  interface Dataset {
    id: string;
    name: string;
    total_rows: number;
    total_features: number;
    columns: string[];
    numeric_columns: string[];
    categorical_columns: string[];
    missing_total: number;
    duplicates: number;
    memory_kb: number;
  }

  let datasets: Dataset[] = [];
  let selectedDatasetId: string | null = null;
  let activeTab = 'eda';
  let sidebarOpen = false;

  let chartLoading = false;
  let chartError   = '';
  let chartOptions: EChartsOption = {};
  let chartCatCol  = '';
  let chartNumCol  = '';
  let chartNumCol2 = '';
  let chartType    = 'bar';

  const CHART_TYPES = [
    { value: 'bar',       label: 'Barras'        },
    { value: 'pie',       label: 'Dona / Pie'    },
    { value: 'line',      label: 'Distribución'  },
    { value: 'scatter',   label: 'Dispersión'    },
    { value: 'box',       label: 'Cajas (Box)'   },
    { value: 'heatmap',   label: 'Heatmap Corr.' },
    { value: 'treemap',   label: 'Treemap'       },
    { value: 'histogram', label: 'Histograma'    },
    { value: 'funnel',    label: 'Embudo'        },
    { value: 'radar',     label: 'Radar'         },
  ];

  let showExportPanel   = false;
  let exportFormat: 'py' | 'ipynb' = 'ipynb';
  let exportLoading     = false;
  let exportError       = '';
  const ALL_SECTIONS = [
    { id: 'overview',      label: 'Resumen general'          },
    { id: 'missing',       label: 'Valores faltantes'        },
    { id: 'numeric',       label: 'Estadísticas numéricas'   },
    { id: 'categorical',   label: 'Estadísticas categóricas' },
    { id: 'correlation',   label: 'Correlación'              },
    { id: 'distributions', label: 'Distribuciones'           },
    { id: 'outliers',      label: 'Outliers (IQR)'           },
    { id: 'normality',     label: 'Test de normalidad'       },
    { id: 'clean',         label: 'Limpieza'                 },
    { id: 'transform',     label: 'Transformar'              },
    { id: 'merge',         label: 'Combinar'                 },
    { id: 'train',         label: 'Entrenar'                 },
    { id: 'chart',         label: 'Gráficos'                 },
  ];
  type ChartSpec = { type: string; category: string; x: string; y: string };
  let chartHistory: Record<string, ChartSpec[]> = {};

  function rememberChart(id: string, spec: ChartSpec): void {
    const key = JSON.stringify(spec);
    const previous = (chartHistory[id] ?? []).filter(c => JSON.stringify(c) !== key);
    chartHistory = { ...chartHistory, [id]: [...previous, spec] };
  }
  let selectedSections: string[] = ALL_SECTIONS.map(s => s.id);

  function toggleSection(id: string): void {
    selectedSections = selectedSections.includes(id)
      ? selectedSections.filter(s => s !== id)
      : [...selectedSections, id];
  }
  function toggleAllSections(): void {
    selectedSections = selectedSections.length === ALL_SECTIONS.length
      ? [] : ALL_SECTIONS.map(s => s.id);
  }

  async function downloadAnalysis(): Promise<void> {
    if (!selectedDatasetId || selectedSections.length === 0) return;
    exportLoading = true; exportError = '';
    try {
      const res = await fetch(`${API}/api/v1/export-analysis/${selectedDatasetId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          format: exportFormat,
          sections: selectedSections,
          charts: chartHistory[selectedDatasetId] ?? [],
        }),
      });
      if (!res.ok) { const d = await res.json(); throw new Error(d.detail ?? 'Error al exportar'); }
      const blob = await res.blob();
      const cd   = res.headers.get('Content-Disposition') ?? '';
      const m    = cd.match(/filename="(.+?)"/);
      const fn   = m ? m[1] : `analisis.${exportFormat}`;
      const url  = URL.createObjectURL(blob);
      const a    = document.createElement('a');
      a.href = url; a.download = fn; a.click();
      URL.revokeObjectURL(url);
      showExportPanel = false;
    } catch (e) { exportError = String(e); }
    finally { exportLoading = false; }
  }

  $: selectedMeta = datasets.find((d: Dataset) => d.id === selectedDatasetId) ?? null;
  $: if (selectedMeta && activeTab === 'chart') refreshChartCols(selectedMeta);

  async function refreshDatasets(): Promise<void> {
    try {
      const res  = await fetch(`${API}/api/v1/datasets`);
      const data = await res.json();
      datasets = data.datasets;
    } catch (e) { console.error(e); }
  }

  function selectDataset(id: string | null): void {
    selectedDatasetId = id;
    sidebarOpen       = false;
    showExportPanel   = false;
  }

  function refreshChartCols(meta: Dataset): void {
    if (!meta) return;
    if (!chartCatCol || !meta.categorical_columns.includes(chartCatCol))
      chartCatCol = meta.categorical_columns[0] ?? '';
    if (!chartNumCol || !meta.numeric_columns.includes(chartNumCol))
      chartNumCol = meta.numeric_columns[0] ?? '';
    if (!chartNumCol2 || !meta.numeric_columns.includes(chartNumCol2))
      chartNumCol2 = meta.numeric_columns[1] ?? meta.numeric_columns[0] ?? '';
  }

  const needsCat  = ['bar', 'pie', 'treemap', 'funnel', 'radar'];
  const needsNum2 = ['scatter'];
  const numOnly   = ['line', 'box', 'histogram'];

  async function buildChart(): Promise<void> {
    if (!selectedDatasetId) return;
    chartLoading = true; chartError = '';
    const datasetId = selectedDatasetId;
    const spec: ChartSpec = { type: chartType, category: chartCatCol, x: chartNumCol, y: chartNumCol2 };
    try {
      const res = await fetch(`${API}/api/v1/eda/${selectedDatasetId}`);
      if (!res.ok) throw new Error('Error cargando EDA');
      const eda = await res.json();

      const catStat  = eda.categorical_stats?.find((s: any) => s.column === chartCatCol);
      const catData: { name: string; value: number }[] = catStat?.top_10 ?? [];
      const dist     = eda.distributions?.[chartNumCol];
      const numStats = eda.numeric_stats ?? [];

      switch (chartType) {
        case 'bar':
          chartOptions = {
            title: { text: `${chartCatCol} — Top valores`, left: 'center', textStyle: { fontSize: 13 } },
            tooltip: { trigger: 'axis' },
            grid: { top: 48, bottom: 70, left: 60, right: 20 },
            xAxis: { type: 'category', data: catData.map(d => d.name), axisLabel: { rotate: 30, fontSize: 11 } },
            yAxis: { type: 'value' },
            series: [{ type: 'bar', data: catData.map(d => d.value), itemStyle: { color: '#3b82f6', borderRadius: [4,4,0,0] } }],
          }; break;

        case 'pie':
          chartOptions = {
            title: { text: `${chartCatCol}`, left: 'center', textStyle: { fontSize: 13 } },
            tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
            legend: { bottom: 0, type: 'scroll' },
            series: [{ name: chartCatCol, type: 'pie', radius: ['35%','65%'],
                       avoidLabelOverlap: false,
                       itemStyle: { borderRadius: 6, borderColor: '#fff', borderWidth: 2 },
                       data: catData.map(d => ({ name: d.name, value: d.value })) }],
          }; break;

        case 'line':
          if (!dist) throw new Error('Sin distribución para esta columna');
          chartOptions = {
            title: { text: `Distribución de ${chartNumCol}`, left: 'center', textStyle: { fontSize: 13 } },
            tooltip: { trigger: 'axis' },
            grid: { top: 48, bottom: 70, left: 60, right: 20 },
            xAxis: { type: 'category',
                     data: dist.bins.slice(0,-1).map((b: number, i: number) => `${b.toFixed(1)}-${dist.bins[i+1].toFixed(1)}`),
                     axisLabel: { rotate: 30, fontSize: 10, interval: 2 } },
            yAxis: { type: 'value' },
            series: [{ type: 'line', data: dist.counts, smooth: true,
                       areaStyle: { opacity: 0.2 },
                       itemStyle: { color: '#8b5cf6' }, lineStyle: { width: 2 } }],
          }; break;

        case 'scatter': {
          const raw = await fetch(`${API}/api/v1/export/${selectedDatasetId}`);
          const text = await raw.text();
          const rows = text.trim().split('\n');
          const header = rows[0].split(',');
          const xi = header.indexOf(chartNumCol);
          const yi = header.indexOf(chartNumCol2);
          if (xi < 0 || yi < 0) throw new Error('Columnas no encontradas en CSV');
          const scatterData = rows.slice(1).map(r => {
            const cols = r.split(',');
            return [parseFloat(cols[xi]), parseFloat(cols[yi])];
          }).filter(([x,y]) => !isNaN(x) && !isNaN(y));
          chartOptions = {
            title: { text: `${chartNumCol} vs ${chartNumCol2}`, left: 'center', textStyle: { fontSize: 13 } },
            tooltip: { trigger: 'item', formatter: (p: any) => `${chartNumCol}: ${p.value[0]}<br/>${chartNumCol2}: ${p.value[1]}` },
            grid: { top: 48, bottom: 50, left: 70, right: 20 },
            xAxis: { type: 'value', name: chartNumCol, nameLocation: 'middle', nameGap: 30 },
            yAxis: { type: 'value', name: chartNumCol2, nameLocation: 'middle', nameGap: 50 },
            series: [{ type: 'scatter', data: scatterData, symbolSize: 5, itemStyle: { color: '#f59e0b', opacity: 0.6 } }],
          }; break;
        }

        case 'box': {
          const boxCols = selectedMeta?.numeric_columns.slice(0, 8) ?? [];
          const boxData: [number, number, number, number, number][] = boxCols
            .map(col => {
              const s = numStats.find((n: any) => n.column === col);
              if (!s) return null;
              return [s.min, s.q25, s.median, s.q75, s.max] as [number, number, number, number, number];
            })
            .filter((v): v is [number, number, number, number, number] => v !== null);
          chartOptions = {
            title: { text: 'Box plots — variables numéricas', left: 'center', textStyle: { fontSize: 13 } },
            tooltip: { trigger: 'item' },
            grid: { top: 48, bottom: 70, left: 60, right: 20 },
            xAxis: { type: 'category', data: boxCols, axisLabel: { rotate: 30, fontSize: 10 } },
            yAxis: { type: 'value' },
            series: [{ name: 'boxplot', type: 'boxplot', data: boxData,
                       itemStyle: { color: '#eff6ff', borderColor: '#3b82f6', borderWidth: 2 },
                       boxWidth: ['20%', '50%'] }],
          }; break;
        }

        case 'heatmap': {
          const corr = eda.correlation;
          if (!corr?.columns?.length) throw new Error('Se necesitan columnas numéricas para correlación');
          const cols = corr.columns;
          const heatData: [number,number,number][] = [];
          for (let i = 0; i < cols.length; i++)
            for (let j = 0; j < cols.length; j++)
              heatData.push([i, j, corr.matrix[i][j] ?? 0]);
          chartOptions = {
            title: { text: 'Matriz de correlación', left: 'center', textStyle: { fontSize: 13 } },
            tooltip: { formatter: (p: any) => `${cols[p.value[1]]} / ${cols[p.value[0]]}<br/>r = ${p.value[2]}` },
            grid: { top: 48, bottom: 80, left: 120, right: 20 },
            xAxis: { type: 'category', data: cols, axisLabel: { rotate: 45, fontSize: 10 } },
            yAxis: { type: 'category', data: cols, axisLabel: { fontSize: 10 } },
            visualMap: { min: -1, max: 1, calculable: true, orient: 'horizontal',
                         left: 'center', bottom: 0,
                         inRange: { color: ['#3b82f6','#f8fafc','#ef4444'] } },
            series: [{ type: 'heatmap', data: heatData, label: { show: cols.length <= 8, fontSize: 9 } }],
          }; break;
        }

        case 'treemap':
          if (!catData.length) throw new Error('Sin datos categóricos');
          chartOptions = {
            title: { text: `Treemap — ${chartCatCol}`, left: 'center', textStyle: { fontSize: 13 } },
            tooltip: { formatter: (p: any) => `${p.name}: ${p.value}` },
            series: [{
              type: 'treemap',
              data: catData.map(d => ({ name: d.name, value: d.value })),
              roam: false, breadcrumb: { show: false },
              label: { show: true, fontSize: 11 },
              itemStyle: { borderWidth: 2, borderColor: '#fff' },
              levels: [{ itemStyle: { borderWidth: 3, borderColor: '#fff', gapWidth: 3 } }],
            }],
          }; break;

        case 'histogram':
          if (!dist) throw new Error('Sin datos de distribución');
          chartOptions = {
            title: { text: `Histograma — ${chartNumCol}`, left: 'center', textStyle: { fontSize: 13 } },
            tooltip: { trigger: 'axis' },
            grid: { top: 48, bottom: 70, left: 60, right: 20 },
            xAxis: { type: 'category',
                     data: dist.bins.slice(0,-1).map((b: number) => `${b.toFixed(1)}`),
                     axisLabel: { rotate: 30, fontSize: 10, interval: 2 } },
            yAxis: { type: 'value', name: 'Frecuencia' },
            series: [{ type: 'bar', data: dist.counts, barCategoryGap: '2%',
                       itemStyle: { color: '#10b981', borderRadius: [2,2,0,0] } }],
          }; break;

        case 'funnel':
          if (!catData.length) throw new Error('Sin datos categóricos');
          chartOptions = {
            title: { text: `Embudo — ${chartCatCol}`, left: 'center', textStyle: { fontSize: 13 } },
            tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
            series: [{
              type: 'funnel', left: '10%', width: '80%', top: 48,
              data: [...catData].sort((a,b) => b.value - a.value).slice(0,8).map(d => ({ name: d.name, value: d.value })),
              label: { position: 'inside', formatter: '{b}\n{d}%', fontSize: 11 },
              itemStyle: { borderWidth: 1, borderColor: '#fff' },
            }],
          }; break;

        case 'radar': {
          const radarCols = selectedMeta?.numeric_columns.slice(0, 7) ?? [];
          if (radarCols.length < 3) throw new Error('Se necesitan al menos 3 columnas numéricas');
          const indicators = radarCols.map(col => {
            const s = numStats.find((n: any) => n.column === col);
            return { name: col, max: s ? s.max : 1 };
          });
          const values = radarCols.map(col => {
            const s = numStats.find((n: any) => n.column === col);
            return s ? s.mean ?? 0 : 0;
          });
          chartOptions = {
            title: { text: 'Radar — medias de variables numéricas', left: 'center', textStyle: { fontSize: 13 } },
            tooltip: {},
            radar: { indicator: indicators, center: ['50%','55%'], radius: '65%' },
            series: [{ type: 'radar',
                       data: [{ value: values, name: 'Media',
                                areaStyle: { opacity: 0.25 },
                                lineStyle: { color: '#6366f1', width: 2 },
                                itemStyle: { color: '#6366f1' } }] }],
          }; break;
        }
      }
      rememberChart(datasetId, spec);
    } catch (e) {
      chartError = String(e);
    } finally {
      chartLoading = false;
    }
  }

  onMount(refreshDatasets);

  const tabs = [
    { id: 'eda',       label: 'Análisis'   },
    { id: 'clean',     label: 'Limpiar'    },
    { id: 'transform', label: 'Transformar'},
    { id: 'merge',     label: 'Combinar'   },
    { id: 'train',     label: 'Entrenar'   },
    { id: 'chart',     label: 'Gráficas'   },
    { id: 'kaggle',    label: 'Kaggle'     },
    { id: 'storage',   label: 'Almacén'    },
  ];
</script>

{#if sidebarOpen}
  <!-- svelte-ignore a11y-click-events-have-key-events a11y-no-static-element-interactions -->
  <div class="sidebar-overlay" on:click={() => (sidebarOpen = false)}></div>
{/if}

{#if showExportPanel}
  <!-- svelte-ignore a11y-click-events-have-key-events a11y-no-static-element-interactions -->
  <div class="export-overlay" on:click={() => (showExportPanel = false)}></div>
  <!-- svelte-ignore a11y-click-events-have-key-events a11y-no-static-element-interactions -->
  <div class="export-panel" on:click|stopPropagation>
    <div class="export-panel-header">
      <h3 class="export-panel-title">Exportar análisis</h3>
      <button class="export-close" on:click={() => (showExportPanel = false)}>×</button>
    </div>
    <p class="export-desc">Genera un archivo con el análisis completo, incluyendo resultados reales calculados y código reproducible.</p>
    <p class="export-label">Formato</p>
    <div class="format-row">
      {#each [['ipynb','nb','Jupyter Notebook','.ipynb — celdas ejecutables'],['py','py','Script Python','.py — archivo plano']] as [val,icon,title,sub]}
        <button class="format-btn" class:format-active={exportFormat === val}
          on:click={() => (exportFormat = val as 'py'|'ipynb')}>
          <span class="format-icon">{icon}</span>
          <span><strong>{title}</strong><small>{sub}</small></span>
        </button>
      {/each}
    </div>
    <div class="sections-header">
      <p class="export-label">Secciones</p>
      <button class="toggle-all-btn" on:click={toggleAllSections}>
        {selectedSections.length === ALL_SECTIONS.length ? 'Ninguna' : 'Todas'}
      </button>
    </div>
    <div class="sections-grid">
      {#each ALL_SECTIONS as sec, i}
        <label class="section-check" class:section-selected={selectedSections.includes(sec.id)}>
          <input type="checkbox" checked={selectedSections.includes(sec.id)}
            on:change={() => toggleSection(sec.id)} />
          <span class="section-num">{String(i+1).padStart(2,'0')}</span>
          {sec.label}
        </label>
      {/each}
    </div>
    {#if exportError}<div class="export-error">{exportError}</div>{/if}
    <button class="download-btn"
      disabled={exportLoading || selectedSections.length === 0 || !selectedDatasetId}
      on:click={downloadAnalysis}>
      {exportLoading ? 'Generando...' : `Descargar .${exportFormat}`}
    </button>
    {#if selectedSections.length === 0}<p class="export-warn">Selecciona al menos una sección.</p>{/if}
  </div>
{/if}

<div class="app-layout">

  <div class="sidebar-wrapper" class:sidebar-open={sidebarOpen}>
    <DatasetManager
      {datasets}
      selectedId={selectedDatasetId}
      apiBase={API}
      on:refresh={refreshDatasets}
      on:select={(e) => selectDataset(e.detail.id)}
    />
  </div>

  <div class="main-content">

    <div class="topbar">
      <button class="menu-btn" on:click={() => (sidebarOpen = !sidebarOpen)} aria-label="Menu">
        <span></span><span></span><span></span>
      </button>
      <div class="tab-list">
        {#each tabs as tab}
          <button class="tab-btn" class:tab-active={activeTab === tab.id}
            on:click={() => (activeTab = tab.id)}>{tab.label}</button>
        {/each}
      </div>
      {#if selectedMeta}
        <div class="topbar-meta">
          <span class="meta-name">{selectedMeta.name}</span>
          <span class="meta-dim">{selectedMeta.total_rows.toLocaleString()} × {selectedMeta.total_features}</span>
          <button class="analysis-btn" on:click={() => (showExportPanel 
