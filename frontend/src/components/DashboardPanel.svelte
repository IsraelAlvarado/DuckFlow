<script context="module" lang="ts">
  let rememberedSqlKey = '';
</script>

<script lang="ts">
  import { createEventDispatcher, onDestroy } from 'svelte';
  import './styles/DashboardPanel.css';
  import * as echarts from 'echarts';
  import Chart from './Chart.svelte';
  import { settings } from '../state/settings';
  import { t } from '../state/i18n';

  export let options: any = null;
  export let datasetId: string | null = null;
  export let apiBase = 'http://127.0.0.1:8000';

  type Widget = Record<string, any>;
  type Filter = Record<string, any>;

  let schema: any = null;
  let widgets: Widget[] = [];
  let filters: Filter[] = [];
  let results: Record<string, any> = {};
  let rows = 0;
  let total = 0;
  let loading = false;
  let error = '';
  let editing: string | null = null;
  let newKind = '';
  let newFilter = '';
  let loadedFor: string | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let counter = 0;
  let ai: any = null;
  let question = '';
  let asking = false;
  let answer = '';
  const MAP_NAME = 'adian-world';
  let mapReady = false;
  let mapError = '';

  const dispatch = createEventDispatcher<{ live: { id: string } }>();

  interface Connection { id: string; label: string; active: boolean; database: string }
  interface TableInfo { name: string; columns: { name: string; type: string }[] }

  let source: 'dataset' | 'db' = 'dataset';
  let sqlKey = rememberedSqlKey;
  let connections: Connection[] = [];
  let connectionId = '';
  let tables: TableInfo[] = [];
  let tableName = '';
  let liveId: string | null = null;
  let liveInfo: any = null;
  let sourceBusy = false;
  let interval = 0;
  let ticker: ReturnType<typeof setInterval> | undefined;
  let refreshing = false;
  let lastDatasetId = datasetId;

  $: activeId = source === 'db' ? liveId : datasetId;
  $: if (datasetId !== lastDatasetId) { lastDatasetId = datasetId; source = 'dataset'; stopLive(); }
  $: setTicker(interval);

  async function sqlRequest(path: string, body?: object): Promise<any> {
    const res = await fetch(`${apiBase}/api/v1/sql/${path}`, {
      method: body ? 'POST' : 'GET',
      headers: { 'Content-Type': 'application/json', 'X-SQL-Key': sqlKey },
      body: body ? JSON.stringify(body) : undefined,
    });
    let data: any = null;
    try { data = await res.json(); } catch { /* sin cuerpo JSON */ }
    if (!res.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : $t('core.serverError', { status: res.status }));
    return data;
  }

  async function guardSource(task: () => Promise<void>): Promise<void> {
    sourceBusy = true; error = '';
    try { await task(); }
    catch (e) { error = e instanceof Error ? e.message : String(e); }
    finally { sourceBusy = false; }
  }

  const connectDb = () => guardSource(async () => {
    connections = (await sqlRequest('connections')).connections;
    rememberedSqlKey = sqlKey;
    const first = connections.find((c) => c.active);
    if (first) await pickConnection(first.id);
  });

  async function pickConnection(id: string): Promise<void> {
    connectionId = id; tableName = '';
    tables = (await sqlRequest(`${id}/tables`)).tables;
    tableName = tables[0]?.name ?? '';
  }

  const useTable = () => guardSource(async () => {
    const info = await sqlRequest(`${connectionId}/live`, { table: tableName });
    liveId = info.id; liveInfo = info.live; loadedFor = null;
    dispatch('live', { id: info.id });
  });

  async function refreshLive(): Promise<void> {
    if (!liveId || refreshing || document.hidden) return;
    refreshing = true;
    try {
      const info = await sqlRequest(`live/${liveId}/refresh`, {});
      liveInfo = info.live;
      schema = await request(`dashboard/${liveId}/schema`);
      await runQuery();
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
      interval = 0;
    } finally { refreshing = false; }
  }

  function setTicker(seconds: number): void {
    clearInterval(ticker);
    if (seconds > 0 && liveId) ticker = setInterval(refreshLive, seconds * 1000);
  }

  function stopLive(): void { interval = 0; liveId = null; liveInfo = null; clearInterval(ticker); }
  onDestroy(() => { clearInterval(ticker); clearTimeout(timer); });

  const stamp = (iso: string): string => new Date(iso).toLocaleTimeString($settings.language);

  $: cfg = options?.dashboard ?? null;
  $: kinds = (cfg?.kinds ?? []) as any[];
  $: aggregations = (cfg?.aggregations ?? []) as any[];
  $: periods = (cfg?.periods ?? []) as any[];
  $: label = (prefix: string, item: any): string => {
    const key = `${prefix}.${item.id}`;
    const text = $t(key);
    return text === key ? item.label : text;
  };
  $: kindById = Object.fromEntries(kinds.map((k) => [k.id, k]));
  $: if (cfg && activeId && activeId !== loadedFor) loadSchema(activeId);
  $: if (!activeId) { schema = null; widgets = []; filters = []; results = {}; loadedFor = null; }
  $: availableFilters = (schema?.filters ?? []).filter((f: any) => !filters.some((a) => a.column === f.column));
  $: if (cfg && !mapReady && !mapError && widgets.some((w) => w.kind.startsWith('map_'))) loadMap();
  $: activeCount = filters.filter(isActive).length;

  async function request(path: string, init?: RequestInit): Promise<any> {
    const res = await fetch(`${apiBase}/api/v1/${path}`, init);
    let data: any = null;
    try { data = await res.json(); } catch { /* sin cuerpo JSON */ }
    if (!res.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : $t('core.serverError', { status: res.status }));
    return data;
  }

  async function loadMap(): Promise<void> {
    mapError = '';
    try {
      const res = await fetch(cfg.geo.map_url);
      if (!res.ok) throw new Error($t('core.mapError', { status: res.status }));
      echarts.registerMap(MAP_NAME, await res.json());
      mapReady = true;
    } catch (e) {
      mapError = e instanceof Error ? e.message : String(e);
    }
  }

  function groupOf(input: string): string {
    return input === 'category' || input === 'country' ? 'category' : input === 'time' ? 'time' : 'numeric';
  }

  function withId(w: Widget): Widget {
    counter += 1;
    return { ...w, id: `w${counter}` };
  }

  async function loadAi(): Promise<void> {
    try { ai = await request('assistant/status'); } catch { ai = null; }
  }

  $: if (cfg && !ai) loadAi();

  function toFilter(spec: any): Filter | null {
    const meta = schema.filters.find((f: any) => f.column === spec.column);
    if (!meta) return null;
    if (meta.type === 'category') return { ...meta, values: (spec.values ?? []).map(String) };
    if (meta.type === 'numeric') return { ...meta, min: spec.min ?? '', max: spec.max ?? '' };
    return { ...meta, start: spec.start ?? '', end: spec.end ?? '' };
  }

  async function ask(): Promise<void> {
    if (!question.trim() || !activeId) return;
    asking = true;
    error = '';
    answer = '';
    try {
      const data = await request(`assistant/${activeId}/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, model: $settings.model }),
      });
      answer = data.answer;
      filters = data.filters.map(toFilter).filter(Boolean);
      const room = cfg.max_widgets - widgets.length;
      widgets = [...widgets, ...data.widgets.slice(0, Math.max(room, 0)).map((w: Widget) => withId({ period: cfg.default_period, ...w }))];
      question = '';
      await runQuery();
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      asking = false;
    }
  }

  async function loadSchema(id: string): Promise<void> {
    loadedFor = id;
    error = '';
    loading = true;
    try {
      schema = await request(`dashboard/${id}/schema`);
      filters = [];
      widgets = schema.suggested.map((w: Widget) => withId({ period: cfg.default_period, ...w }));
      editing = null;
      await runQuery();
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
      loading = false;
    }
  }

  function isActive(f: Filter): boolean {
    if (f.type === 'category') return (f.values ?? []).length > 0;
    if (f.type === 'numeric') return f.min !== '' && f.min != null || f.max !== '' && f.max != null;
    return !!f.start || !!f.end;
  }

  function payloadFilters(): any[] {
    return filters.filter(isActive).map((f) => {
      if (f.type === 'category') return { column: f.column, values: f.values };
      if (f.type === 'numeric') return {
        column: f.column,
        min: f.min === '' ? null : Number(f.min),
        max: f.max === '' ? null : Number(f.max),
      };
      return { column: f.column, start: f.start || null, end: f.end || null };
    });
  }

  async function runQuery(): Promise<void> {
    if (!activeId) return;
    loading = true;
    try {
      const data = await request(`dashboard/${activeId}/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filters: payloadFilters(), widgets }),
      });
      results = data.results;
      rows = data.rows;
      total = data.total;
      error = '';
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      loading = false;
    }
  }

  function refresh(): void {
    clearTimeout(timer);
    timer = setTimeout(runQuery, 250);
  }

  function addFilter(): void {
    const meta = schema.filters.find((f: any) => f.column === newFilter);
    if (!meta) return;
    const base = meta.type === 'category' ? { values: [] } : meta.type === 'numeric' ? { min: '', max: '' } : { start: '', end: '' };
    filters = [...filters, { ...meta, ...base }];
    newFilter = '';
  }

  function removeFilter(column: string): void {
    filters = filters.filter((f) => f.column !== column);
    refresh();
  }

  function clearFilters(): void {
    filters = [];
    refresh();
  }

  function toggleValue(f: Filter, value: string): void {
    const values = f.values.includes(value) ? f.values.filter((v: string) => v !== value) : [...f.values, value];
    filters = filters.map((x) => (x.column === f.column ? { ...x, values } : x));
    refresh();
  }

  function setFilterField(column: string, key: string, value: string): void {
    filters = filters.map((x) => (x.column === column ? { ...x, [key]: value } : x));
    refresh();
  }

  function defaultsFor(kind: string): Widget {
    const c = schema.columns;
    const spec = kindById[kind];
    const w: Widget = { kind, agg: cfg.default_aggregation, period: cfg.default_period };
    for (const input of spec.inputs) {
      if (input === 'category') w.category = c.category[0];
      if (input === 'country') w.country = schema.geo.country ?? c.category[0];
      if (input === 'lat') w.lat = schema.geo.lat ?? c.numeric[0];
      if (input === 'lon') w.lon = schema.geo.lon ?? c.numeric[1] ?? c.numeric[0];
      if (input === 'size') w.size = '';
      if (input === 'time') w.time = c.time[0];
      if (input === 'value') w.value = c.numeric[0];
      if (input === 'x') w.x = c.numeric[0];
      if (input === 'y') w.y = c.numeric[1] ?? c.numeric[0];
    }
    return w;
  }

  function supported(kind: any, c: any): boolean {
    if (!c) return false;
    const needed = kind.inputs.filter((i: string) => i !== 'size');
    const numeric = needed.filter((i: string) => groupOf(i) === 'numeric').length;
    return needed.every((i: string) => groupOf(i) === 'category' ? c.category.length : groupOf(i) === 'time' ? c.time.length : true)
      && c.numeric.length >= (['lat', 'lon'].some((i) => needed.includes(i)) ? 2 : Math.min(numeric, 1));
  }

  function addWidget(): void {
    if (!newKind || widgets.length >= cfg.max_widgets) return;
    widgets = [...widgets, withId(defaultsFor(newKind))];
    editing = widgets[widgets.length - 1].id;
    newKind = '';
    refresh();
  }

  function removeWidget(id: string): void {
    widgets = widgets.filter((w) => w.id !== id);
    if (editing === id) editing = null;
    refresh();
  }

  function setWidget(id: string, key: string, value: any): void {
    widgets = widgets.map((w) => (w.id === id ? { ...w, [key]: value } : w));
    refresh();
  }

  function fmt(value: number | null | undefined): string {
    if (value == null) return '—';
    return Math.abs(value) >= 1000 ? value.toLocaleString('es', { maximumFractionDigits: 0 }) : value.toLocaleString('es', { maximumFractionDigits: 2 });
  }

  function title(w: Widget, aggs: any[], per: any[], tr: typeof $t): string {
    const aggId = w.agg ?? cfg.default_aggregation;
    const agg = (aggs.find((a) => a.id === aggId) ? label('agg', aggs.find((a) => a.id === aggId)) : '').toLowerCase();
    const period = (per.find((p) => p.id === w.period) ? label('period', per.find((p) => p.id === w.period)) : '').toLowerCase();
    const useValue = w.agg && w.agg !== 'count' && w.value;
    const measure = useValue ? tr('db.title.measureOf', { agg, column: w.value }) : tr('db.title.count');
    switch (w.kind) {
      case 'kpi': return useValue ? measure : tr('db.title.records');
      case 'bar':
      case 'pie': return tr('db.title.measureBy', { measure, column: w.category });
      case 'histogram': return tr('db.title.distribution', { column: w.value });
      case 'line': return tr('db.title.byPeriod', { measure, period });
      case 'map_points': return tr('db.title.places', { lat: w.lat, lon: w.lon });
      case 'map_country': return tr('db.title.byCountry', { measure });
      default: return `${w.y} vs ${w.x}`;
    }
  }

  const baseGeo = { map: MAP_NAME, roam: true, itemStyle: { areaColor: '#f1f5f9', borderColor: '#cbd5e1' }, emphasis: { disabled: true } };

  function mapPoints(r: any): any {
    const base = cfg.geo.point_size;
    const span = (r.max ?? 0) - (r.min ?? 0);
    const scale = (v: number[]) => (r.size && span > 0 ? base + ((v[2] - r.min) / span) * base * 3 : base);
    return {
      tooltip: { trigger: 'item', confine: true, formatter: (p: any) => `${r.lat}: ${p.value[1]}<br/>${r.lon}: ${p.value[0]}${r.size ? `<br/>${r.size}: ${fmt(p.value[2])}` : ''}` },
      geo: baseGeo,
      series: [{ type: 'scatter', coordinateSystem: 'geo', data: r.points, symbolSize: scale, itemStyle: { opacity: 0.7 } }],
    };
  }

  function mapCountry(r: any): any {
    const values = r.data.map((d: any) => d.value);
    return {
      tooltip: { trigger: 'item', confine: true, formatter: (p: any) => `${r.labels[p.name] ?? p.name}: ${fmt(p.value)}` },
      visualMap: { min: Math.min(...values, 0), max: Math.max(...values, 1), calculable: true, orient: 'horizontal', left: 'center', bottom: 0, inRange: { color: cfg.geo.colors } },
      series: [{ type: 'map', map: MAP_NAME, roam: true, data: r.data, itemStyle: { areaColor: '#f1f5f9', borderColor: '#cbd5e1' }, emphasis: { label: { show: false } } }],
    };
  }

  function chartOptions(w: Widget, r: any): any {
    const grid = { left: 8, right: 16, top: 16, bottom: 8, containLabel: true };
    const tip = { trigger: 'axis', confine: true };
    if (w.kind === 'bar') return { grid, tooltip: tip, xAxis: { type: 'category', data: r.labels, axisLabel: { hideOverlap: true } }, yAxis: { type: 'value' }, series: [{ type: 'bar', data: r.values }] };
    if (w.kind === 'pie') return { tooltip: { trigger: 'item', confine: true }, legend: { type: 'scroll', bottom: 0 }, series: [{ type: 'pie', radius: ['40%', '65%'], center: ['50%', '45%'], data: r.labels.map((n: string, i: number) => ({ name: n, value: r.values[i] })) }] };
    if (w.kind === 'histogram') {
      const labels = r.counts.map((_: number, i: number) => `${fmt(r.edges[i])} – ${fmt(r.edges[i + 1])}`);
      return { grid, tooltip: tip, xAxis: { type: 'category', data: labels, axisLabel: { hideOverlap: true } }, yAxis: { type: 'value' }, series: [{ type: 'bar', data: r.counts, barCategoryGap: '8%' }] };
    }
    if (w.kind === 'line') return { grid, tooltip: tip, xAxis: { type: 'category', data: r.labels }, yAxis: { type: 'value' }, series: [{ type: 'line', data: r.values, smooth: true, areaStyle: { opacity: 0.15 } }] };
    if (w.kind === 'map_points') return mapPoints(r);
    if (w.kind === 'map_country') return mapCountry(r);
    return { grid, tooltip: { trigger: 'item', confine: true }, xAxis: { type: 'value', name: r.x, scale: true }, yAxis: { type: 'value', name: r.y, scale: true }, series: [{ type: 'scatter', data: r.points, symbolSize: 6 }] };
  }
</script>

<div class="db-root">
  <section class="db-source">
    <div class="db-source-row" role="tablist">
      {#each ['dataset', 'db'] as item}
        <button class="db-source-btn" class:db-source-active={source === item} role="tab" aria-selected={source === item}
          on:click={() => (source = item as 'dataset' | 'db')}>{$t(`db.source.${item}`)}</button>
      {/each}
    </div>
    {#if source === 'db'}
      {#if !connections.length}
        <form class="db-source-row" on:submit|preventDefault={connectDb}>
          <input type="password" autocomplete="off" bind:value={sqlKey} placeholder={$t('db.source.key')} aria-label={$t('db.source.key')} />
          <button class="db-ask-btn" disabled={sourceBusy || !sqlKey}>{sourceBusy ? $t('code.connecting') : $t('code.connect')}</button>
        </form>
      {:else}
        <div class="db-source-row">
          <select aria-label={$t('db.source.connection')} bind:value={connectionId} on:change={() => guardSource(() => pickConnection(connectionId))}>
            {#each connections.filter((c) => c.active) as c}<option value={c.id}>{c.label}{c.database ? ` · ${c.database}` : ''}</option>{/each}
          </select>
          <select aria-label={$t('db.source.table')} bind:value={tableName}>
            {#each tables as tb}<option value={tb.name}>{tb.name} ({tb.columns.length})</option>{/each}
          </select>
          <button class="db-ask-btn" disabled={sourceBusy || !tableName} on:click={useTable}>{$t('db.source.use')}</button>
        </div>
        {#if liveInfo}
          <div class="db-source-row">
            <label class="db-source-label">{$t('db.source.interval')}
              <select bind:value={interval}>
                {#each cfg?.live.intervals ?? [] as seconds}<option value={seconds}>{seconds === 0 ? $t('db.source.manual') : $t('db.source.every', { seconds })}</option>{/each}
              </select>
            </label>
            <button class="db-ask-btn" disabled={refreshing} on:click={refreshLive}>{refreshing ? $t('db.source.refreshing') : $t('db.source.refresh')}</button>
            <span class="db-note">{$t('db.source.updated', { table: liveInfo.table, time: stamp(liveInfo.refreshed_at) })}</span>
            {#if liveInfo.truncated}<span class="db-note">{$t('db.source.truncated', { rows: liveInfo.max_rows.toLocaleString($settings.language) })}</span>{/if}
          </div>
        {/if}
      {/if}
    {/if}
  </section>

  {#if !activeId}
    <div class="empty-panel"><p>{source === 'db' ? $t('db.source.pick') : $t('db.selectDataset')}</p></div>
  {:else if !cfg}
    <div class="empty-panel"><p>{$t('db.loadingConfig')}</p></div>
  {:else}
    {#if error}<div class="db-error" role="alert">{error}</div>{/if}

    <section class="db-assistant">
      {#if ai?.enabled}
        <form class="db-ask" on:submit|preventDefault={ask}>
          <input type="text" bind:value={question} maxlength={500} placeholder={$t('db.askPlaceholder')} aria-label={$t('db.askLabel')} disabled={asking} />
          <button class="db-ask-btn" type="submit" disabled={asking || !question.trim()}>{asking ? $t('db.asking') : $t('db.ask')}</button>
        </form>
        {#if answer}<p class="db-answer">{answer}</p>{/if}
      {:else if ai}
        <p class="db-note">{$t('db.aiOff', { key: ai.key_env, provider: ai.provider, model: ai.model })}</p>
      {/if}
    </section>

    <section class="db-filters">
      <div class="db-filters-head">
        <strong>{$t('db.filters')}</strong>
        <span class="db-count">{$t('db.records', { rows: fmt(rows), total: fmt(total) })}</span>
        <div class="db-filters-actions">
          <select bind:value={newFilter} on:change={addFilter} aria-label={$t('db.addFilter')}>
            <option value="">{$t('db.addFilter')}</option>
            {#each availableFilters as f}<option value={f.column}>{f.column}</option>{/each}
          </select>
          {#if filters.length}<button class="db-link" on:click={clearFilters}>{$t('db.clearAll')}</button>{/if}
        </div>
      </div>
      {#if filters.length}
        <div class="db-filter-list">
          {#each filters as f (f.column)}
            <div class="db-filter" class:db-filter-on={isActive(f)}>
              <div class="db-filter-title">
                <span>{f.column}</span>
                <button class="db-x" aria-label={$t('db.removeFilter')} on:click={() => removeFilter(f.column)}>×</button>
              </div>
              {#if f.type === 'category'}
                <div class="db-chips">
                  {#each f.options as o}
                    <button class="db-chip" class:db-chip-on={f.values.includes(o)} on:click={() => toggleValue(f, o)}>{o}</button>
                  {/each}
                </div>
              {:else if f.type === 'numeric'}
                <div class="db-range">
                  <input type="number" placeholder={String(f.min)} value={f.min} on:input={(e) => setFilterField(f.column, 'min', e.currentTarget.value)} aria-label={$t('db.min')} />
                  <input type="number" placeholder={String(f.max)} value={f.max} on:input={(e) => setFilterField(f.column, 'max', e.currentTarget.value)} aria-label={$t('db.max')} />
                </div>
              {:else}
                <div class="db-range">
                  <input type="date" min={f.min} max={f.max} value={f.start} on:input={(e) => setFilterField(f.column, 'start', e.currentTarget.value)} aria-label={$t('db.from')} />
                  <input type="date" min={f.min} max={f.max} value={f.end} on:input={(e) => setFilterField(f.column, 'end', e.currentTarget.value)} aria-label={$t('db.to')} />
                </div>
              {/if}
            </div>
          {/each}
        </div>
      {/if}
    </section>

    <div class="db-toolbar">
      <select bind:value={newKind} on:change={addWidget} aria-label={$t('db.addWidget')} disabled={widgets.length >= cfg.max_widgets}>
        <option value="">{$t('db.addWidget')}</option>
        {#each kinds.filter((k) => supported(k, schema?.columns)) as k}<option value={k.id}>{label('kind', k)}</option>{/each}
      </select>
      <span class="db-count">{$t('db.widgets', { n: widgets.length, max: cfg.max_widgets })}{#if activeCount}{' · '}{$t('db.activeFilters', { n: activeCount })}{/if}</span>
      {#if loading}<span class="db-count">{$t('db.updating')}</span>{/if}
    </div>

    <div class="db-grid">
      {#each widgets as w (w.id)}
        {@const spec = kindById[w.kind]}
        {@const r = results[w.id]}
        <article class="db-card" style="--span: {spec?.span ?? 1}">
          <header class="db-card-head">
            <h3>{title(w, aggregations, periods, $t)}</h3>
            <div class="db-card-actions">
              <button class="db-link" on:click={() => (editing = editing === w.id ? null : w.id)}>{editing === w.id ? $t('db.close') : $t('db.edit')}</button>
              <button class="db-x" aria-label={$t('db.removeWidget')} on:click={() => removeWidget(w.id)}>×</button>
            </div>
          </header>
          {#if editing === w.id}
            <div class="db-edit">
              {#each spec.inputs as input}
                <label>
                  <span>{$t(`db.input.${input}`)}</span>
                  <select value={w[input]} on:change={(e) => setWidget(w.id, input, e.currentTarget.value)}>
                    {#if input === 'size'}<option value="">{$t('db.none')}</option>{/if}
                    {#each schema.columns[groupOf(input)] as c}<option value={c}>{c}</option>{/each}
                  </select>
                </label>
              {/each}
              {#if ['kpi', 'bar', 'pie', 'line', 'map_country'].includes(w.kind)}
                <label>
                  <span>{$t('db.measure')}</span>
                  <select value={w.agg} on:change={(e) => setWidget(w.id, 'agg', e.currentTarget.value)}>
                    {#each aggregations as a}<option value={a.id}>{label('agg', a)}</option>{/each}
                  </select>
                </label>
              {/if}
              {#if w.kind === 'line'}
                <label>
                  <span>{$t('db.period')}</span>
                  <select value={w.period} on:change={(e) => setWidget(w.id, 'period', e.currentTarget.value)}>
                    {#each periods as p}<option value={p.id}>{label('period', p)}</option>{/each}
                  </select>
                </label>
              {/if}
            </div>
          {/if}
          {#if !r}
            <div class="db-empty">{$t('db.noData')}</div>
          {:else if w.kind === 'kpi'}
            <div class="db-kpi">{fmt(r.value)}</div>
          {:else if (r.labels ?? r.counts ?? r.points ?? r.data ?? []).length === 0}
            <div class="db-empty">{$t('db.noDataFiltered')}</div>
          {:else if w.kind.startsWith('map_') && !mapReady}
            <div class="db-empty">{mapError || $t('db.loadingMap')}</div>
          {:else}
            <div class="db-chart" class:db-chart-map={w.kind.startsWith('map_')}><Chart options={chartOptions(w, r)} /></div>
            {#if r.unmatched_total}
              <p class="db-note">{$t('db.unmatched', { n: r.unmatched_total, list: r.unmatched.join(', ') })}{r.unmatched_total > r.unmatched.length ? '...' : ''}</p>
            {/if}
            {#if r.skipped}<p class="db-note">{$t('db.skipped', { n: r.skipped })}</p>{/if}
          {/if}
        </article>
      {/each}
    </div>
  {/if}
</div>
