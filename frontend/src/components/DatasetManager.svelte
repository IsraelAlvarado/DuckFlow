<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import { t } from '../state/i18n';
  import './styles/DatasetManager.css';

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

  export let datasets: Dataset[] = [];
  export let selectedId: string | null = null;
  export let apiBase = 'http://127.0.0.1:8000';
  export let load: any = null;
  export let remote: any = null;
  export let formats: any = null;

  const dispatch = createEventDispatcher();

  let engine = 'pandas';
  let separator = 'auto';
  let encoding = 'auto';
  let decimal = 'auto';
  let header = true;
  let skipRows = '';
  let defaultsApplied = false;

  $: if (load && !defaultsApplied) {
    const d = load.defaults ?? {};
    engine = load.engines?.[0]?.id ?? engine;
    separator = d.separator ?? separator;
    encoding = d.encoding ?? encoding;
    decimal = d.decimal ?? decimal;
    header = d.header ?? header;
    skipRows = d.skip_rows == null ? '' : String(d.skip_rows);
    defaultsApplied = true;
  }

  $: engines = load?.engines ?? [];
  $: readable = (formats?.list ?? []).filter((f: any) => f.read);
  $: accept = (readable.length
    ? [...readable.flatMap((f: any) => [...f.extensions, f.mime]), ...(load?.mime_types ?? [])]
    : [...(load?.extensions ?? ['.csv']), ...(load?.mime_types ?? [])]
  ).join(',');
  $: formatList = (readable.length ? readable.map((f: any) => f.label) : (load?.extensions ?? ['.csv'])).join(', ');

  let remoteUrl = '';
  let remoteName = '';
  let remoteMethod = '';
  let remoteFormat = '';
  let remotePath = '';
  let remoteBody = '';
  let remoteHeaders: { key: string; value: string }[] = [];
  let loadingRemote = false;

  $: if (remote && !remoteMethod) {
    remoteMethod = remote.methods[0];
    remoteFormat = remote.formats[0].id;
  }

  function addHeader(): void {
    if (remoteHeaders.length < (remote?.max_headers ?? 10)) remoteHeaders = [...remoteHeaders, { key: '', value: '' }];
  }

  function setHeader(index: number, field: 'key' | 'value', value: string): void {
    remoteHeaders = remoteHeaders.map((h, i) => (i === index ? { ...h, [field]: value } : h));
  }

  async function loadRemote(): Promise<void> {
    if (!remoteUrl.trim()) return;
    loadingRemote = true;
    error = '';
    try {
      const res = await fetch(`${apiBase}/api/v1/load-url`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          url: remoteUrl.trim(),
          name: remoteName,
          method: remoteMethod,
          format: remoteFormat,
          json_path: remotePath,
          body: remoteBody,
          headers: Object.fromEntries(remoteHeaders.filter((h) => h.key.trim()).map((h) => [h.key, h.value])),
          engine, separator, encoding, decimal, header, skip_rows: skipRows,
        }),
      });
      let data: any = null;
      try { data = await res.json(); } catch { /* respuesta sin JSON */ }
      if (!res.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : $t('core.serverError', { status: res.status }));
      if (handleLoaded(data, $t('ds.whatDatasets'))) {
        remoteUrl = '';
        remoteName = '';
      }
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      loadingRemote = false;
    }
  }

  let archiveId: string | null = null;
  let archiveCsvList: string[] = [];
  let selectedArchiveCsvs: string[] = [];
  let loadingCsv = false;
  let loadingArchive = false;
  let loadingExtract = false;
  let error = '';
  let successMsg = '';
  let successTimer: ReturnType<typeof setTimeout>;

  let csvInput: HTMLInputElement | null = null;
  let archiveInput: HTMLInputElement | null = null;

  function showSuccess(msg: string): void {
    clearTimeout(successTimer);
    successMsg = msg;
    successTimer = setTimeout(() => (successMsg = ''), 8000);
  }

  function labelOf(list: any[] | undefined, id: string): string {
    return list?.find((o) => o.id === id)?.label ?? id;
  }

  function readNote(info: any): string {
    const r = info.read;
    if (!r || (r.format && !['csv', 'tsv'].includes(r.format))) return '';
    const parts: string[] = [];
    if (r.separator !== ',') parts.push($t('ds.note.separator', { name: labelOf(load?.separators, r.separator) }));
    if (r.decimal === ',') parts.push($t('ds.note.decimalComma'));
    if (r.encoding !== 'utf-8-sig') parts.push($t('ds.note.encoding', { name: labelOf(load?.encodings, r.encoding) }));
    if (r.skip_rows > 0) parts.push($t('ds.note.skipRows', { n: r.skip_rows }));
    if (!r.header) parts.push($t('ds.note.noHeader'));
    return parts.length ? `${info.name}: ${parts.join(', ')}` : '';
  }

  function appendReadOptions(form: FormData): void {
    form.append('engine', engine);
    form.append('separator', separator);
    form.append('encoding', encoding);
    form.append('decimal', decimal);
    form.append('header', String(header));
    form.append('skip_rows', skipRows === '' ? '' : String(skipRows));
  }

  async function postForm(path: string, form: FormData): Promise<any> {
    const res = await fetch(`${apiBase}/api/v1/${path}`, { method: 'POST', body: form });
    let data: any = null;
    try { data = await res.json(); } catch { /* respuesta sin JSON */ }
    if (!res.ok) {
      const detail = data?.detail;
      throw new Error(
        typeof detail === 'string' ? detail
          : Array.isArray(detail) ? detail.map((d: any) => d.msg).join(' | ')
          : $t('core.serverError', { status: res.status })
      );
    }
    return data;
  }

  function handleLoaded(data: any, what: string): boolean {
    if (data.errors?.length) error = data.errors.map((e: any) => `${e.name}: ${e.error}`).join('\n');
    if (!data.loaded?.length) return false;
    const notes = data.loaded.map(readNote).filter(Boolean);
    showSuccess([$t('ds.loadedWith', { n: data.loaded.length, what, engine: engineLabel(data.engine) }), ...notes].join('\n'));
    dispatch('refresh');
    return true;
  }

  async function uploadCsvs(): Promise<void> {
    if (!csvInput?.files?.length) return;
    loadingCsv = true;
    error = '';
    const form = new FormData();
    for (const f of csvInput.files) form.append('files', f);
    appendReadOptions(form);
    try {
      handleLoaded(await postForm('upload-csv', form), $t('ds.whatDatasets'));
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      loadingCsv = false;
      if (csvInput) csvInput.value = '';
    }
  }

  async function uploadArchive(): Promise<void> {
    if (!archiveInput?.files?.[0]) return;
    loadingArchive = true;
    error = '';
    archiveId = null;
    archiveCsvList = [];
    selectedArchiveCsvs = [];
    const form = new FormData();
    form.append('file', archiveInput.files[0]);
    try {
      const data = await postForm('upload-archive', form);
      archiveId = data.archive_id;
      archiveCsvList = data.files;
      if (!archiveCsvList.length) error = $t('ds.noCsvInArchive');
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      loadingArchive = false;
    }
  }

  function toggleArchiveCsv(fname: string): void {
    selectedArchiveCsvs = selectedArchiveCsvs.includes(fname)
      ? selectedArchiveCsvs.filter(f => f !== fname)
      : [...selectedArchiveCsvs, fname];
  }

  function selectAllArchive(): void {
    selectedArchiveCsvs = selectedArchiveCsvs.length === archiveCsvList.length
      ? []
      : [...archiveCsvList];
  }

  async function extractSelected(): Promise<void> {
    if (!selectedArchiveCsvs.length || !archiveId) return;
    loadingExtract = true;
    error = '';
    const form = new FormData();
    form.append('archive_id', archiveId);
    form.append('selected_files', JSON.stringify(selectedArchiveCsvs));
    appendReadOptions(form);
    try {
      const data = await postForm('extract-from-archive', form);
      if (handleLoaded(data, $t('ds.whatExtracted'))) {
        archiveId = null; archiveCsvList = []; selectedArchiveCsvs = [];
        if (archiveInput) archiveInput.value = '';
      }
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      loadingExtract = false;
    }
  }

  async function removeDataset(id: string): Promise<void> {
    await fetch(`${apiBase}/api/v1/datasets/${id}`, { method: 'DELETE' });
    if (selectedId === id) dispatch('select', { id: null });
    dispatch('refresh');
  }

  function fmtBytes(kb: number): string {
    return kb < 1024 ? `${kb} KB` : `${(kb / 1024).toFixed(1)} MB`;
  }

  function engineLabel(e: string): string {
    return labelOf(engines, e);
  }
</script>

<aside class="sidebar">
  <!-- Header -->
  <div class="sidebar-header">
    <h2 class="sidebar-title">{$t('ds.title')}</h2>
    <p class="sidebar-subtitle">{$t('ds.subtitle')}</p>
  </div>

  {#if load}
    <div class="sidebar-section">
      <p class="section-label">{$t('ds.engine')}</p>
      <div class="engine-toggle">
        {#each engines as opt}
          <button
            class="engine-btn"
            class:engine-btn-active={engine === opt.id}
            on:click={() => (engine = opt.id)}
            title={opt.desc}
          >
            {opt.label}
          </button>
        {/each}
      </div>
      <p class="engine-desc">{engines.find((o) => o.id === engine)?.desc ?? ''}</p>

      <details class="read-options">
        <summary>{$t('ds.readOptions')}</summary>
        <p class="field-hint">{$t('ds.readHint')}</p>
        <label class="opt-field">
          <span>{$t('ds.separator')}</span>
          <select class="opt-control" bind:value={separator}>
            {#each load.separators as o}<option value={o.id}>{o.label}</option>{/each}
          </select>
        </label>
        <label class="opt-field">
          <span>{$t('ds.encoding')}</span>
          <select class="opt-control" bind:value={encoding}>
            {#each load.encodings as o}<option value={o.id}>{o.label}</option>{/each}
          </select>
        </label>
        <label class="opt-field">
          <span>{$t('ds.decimal')}</span>
          <select class="opt-control" bind:value={decimal}>
            {#each load.decimals as o}<option value={o.id}>{o.label}</option>{/each}
          </select>
        </label>
        <label class="opt-field">
          <span>{$t('ds.skipRows')}</span>
          <input class="opt-control" type="number" min="0" step="1" placeholder={$t('ds.auto')}
            bind:value={skipRows} />
        </label>
        <label class="opt-check">
          <input type="checkbox" bind:checked={header} />
          {$t('ds.headerRow')}
        </label>
        <p class="field-hint">{$t('ds.headerHint')}</p>
      </details>
    </div>
  {/if}

  <!-- Upload CSV -->
  <div class="sidebar-section">
    <p class="section-label">{$t('ds.loadFiles')}</p>
    <input type="file" {accept} multiple bind:this={csvInput}
      on:change={uploadCsvs} class="hidden-input" id="csv-upload" />
    <label for="csv-upload" class="upload-btn upload-btn-blue">
      {loadingCsv ? $t('ds.loading') : $t('ds.selectFiles')}
    </label>
    <p class="field-hint">{$t('ds.formats', { list: formatList })}</p>
  </div>

  {#if remote}
    <div class="sidebar-section">
      <p class="section-label">{$t('ds.loadUrl')}</p>
      <input class="opt-control" type="url" placeholder="https://..." bind:value={remoteUrl} aria-label="URL" />
      <details class="read-options">
        <summary>{$t('ds.requestOptions')}</summary>
        <label class="opt-field">
          <span>{$t('ds.method')}</span>
          <select class="opt-control" bind:value={remoteMethod}>
            {#each remote.methods as m}<option value={m}>{m}</option>{/each}
          </select>
        </label>
        <label class="opt-field">
          <span>{$t('ds.responseFormat')}</span>
          <select class="opt-control" bind:value={remoteFormat}>
            {#each remote.formats as f}<option value={f.id}>{f.label}</option>{/each}
          </select>
        </label>
        {#if remoteFormat !== 'csv'}
          <label class="opt-field">
            <span>{$t('ds.jsonPath')}</span>
            <input class="opt-control" type="text" placeholder={$t('ds.jsonPathHint', { hint: remote.json_path_hint })} bind:value={remotePath} />
          </label>
        {/if}
        {#if remoteMethod === 'POST'}
          <label class="opt-field">
            <span>{$t('ds.body')}</span>
            <textarea class="opt-control" rows="3" bind:value={remoteBody}></textarea>
          </label>
        {/if}
        <label class="opt-field">
          <span>{$t('ds.datasetName')}</span>
          <input class="opt-control" type="text" placeholder={$t('ds.auto')} bind:value={remoteName} />
        </label>
        <p class="section-label">{$t('ds.headers')}</p>
        {#each remoteHeaders as h, i}
          <div class="header-row">
            <input class="opt-control" type="text" placeholder="Authorization" value={h.key}
              on:input={(e) => setHeader(i, 'key', e.currentTarget.value)} aria-label="Nombre de cabecera" />
            <input class="opt-control" type="password" placeholder={$t('ds.headerValue')} value={h.value}
              on:input={(e) => setHeader(i, 'value', e.currentTarget.value)} aria-label="Valor de cabecera" />
            <button class="header-del" aria-label="Quitar cabecera"
              on:click={() => (remoteHeaders = remoteHeaders.filter((_, n) => n !== i))}>×</button>
          </div>
        {/each}
        <button class="header-add" on:click={addHeader}>{$t('ds.addHeader')}</button>
        <p class="field-hint">{$t('ds.headersHint')}</p>
      </details>
      <button class="upload-btn upload-btn-blue remote-btn" disabled={loadingRemote || !remoteUrl.trim()} on:click={loadRemote}>
        {loadingRemote ? $t('ds.loading') : $t('ds.loadFromUrl')}
      </button>
    </div>
  {/if}

  <!-- Upload Archive -->
  <div class="sidebar-section">
    <p class="section-label">{$t('ds.zip')}</p>
    <input type="file" accept=".zip,.rar" bind:this={archiveInput}
      on:change={uploadArchive} class="hidden-input" id="archive-upload" />
    <label for="archive-upload" class="upload-btn upload-btn-purple">
      {loadingArchive ? $t('ds.reading') : $t('ds.zipButton')}
    </label>

    {#if archiveCsvList.length > 0}
      <div class="archive-picker">
        <div class="archive-picker-header">
          <span class="muted-small">{$t('ds.csvFound', { n: archiveCsvList.length })}</span>
          <button class="tiny-btn" on:click={selectAllArchive}>
            {selectedArchiveCsvs.length === archiveCsvList.length ? $t('ds.none') : $t('ds.all')}
          </button>
        </div>
        <div class="archive-list">
          {#each archiveCsvList as fname}
            <label class="archive-item">
              <input type="checkbox"
                checked={selectedArchiveCsvs.includes(fname)}
                on:change={() => toggleArchiveCsv(fname)} />
              {fname.split('/').pop()}
            </label>
          {/each}
        </div>
        <button on:click={extractSelected}
          disabled={!selectedArchiveCsvs.length || loadingExtract}
          class="extract-btn"
          class:extract-btn-active={!!selectedArchiveCsvs.length}
        >
          {loadingExtract ? $t('ds.loading') : $t('ds.loadN', { n: selectedArchiveCsvs.length })}
        </button>
      </div>
    {/if}
  </div>

  <!-- Messages -->
  {#if error}
    <div class="msg msg-error" role="alert">
      <span class="msg-text">{error}</span>
      <button class="msg-close" aria-label={$t('ds.closeMessage')} on:click={() => (error = '')}>×</button>
    </div>
  {/if}
  {#if successMsg}
    <div class="msg msg-success" role="status">
      <span class="msg-text">{successMsg}</span>
      <button class="msg-close" aria-label={$t('ds.closeMessage')} on:click={() => (successMsg = '')}>×</button>
    </div>
  {/if}

  <!-- Dataset list -->
  <div class="ds-list">
    <p class="section-label">{$t('ds.loaded', { n: datasets.length })}</p>

    {#if datasets.length === 0}
      <p class="ds-empty">
        {$t('ds.empty')}<br />{$t('ds.emptyHint')}
      </p>
    {:else}
      {#each datasets as ds}
        <!-- svelte-ignore a11y-click-events-have-key-events a11y-no-static-element-interactions -->
        <div
          class="ds-card"
          class:ds-card-selected={ds.id === selectedId}
          on:click={() => dispatch('select', { id: ds.id })}
        >
          <div class="ds-card-header">
            <span class="ds-name">{ds.name}</span>
            <button
              class="ds-remove"
              on:click|stopPropagation={() => removeDataset(ds.id)}
              aria-label={$t('ds.remove')}
            >
              x
            </button>
          </div>
          <div class="ds-stats">
            <span>{$t('ds.rows', { n: ds.total_rows.toLocaleString() })}</span>
            <span class="dot">·</span>
            <span>{$t('ds.cols', { n: ds.total_features })}</span>
            <span class="dot">·</span>
            <span class:warn={ds.missing_total > 0} class:ok={ds.missing_total === 0}>
              {ds.missing_total > 0 ? $t('ds.nulls', { n: ds.missing_total }) : $t('ds.complete')}
            </span>
          </div>
          <div class="ds-footer">
            {fmtBytes(ds.memory_kb)} — ID: {ds.id}
          </div>
        </div>
      {/each}
    {/if}
  </div>
</aside>