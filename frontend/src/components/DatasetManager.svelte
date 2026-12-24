<script lang="ts">
  import { createEventDispatcher } from 'svelte';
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
  $: accept = (load?.extensions ?? ['.csv']).join(',');
  $: formatList = (load?.extensions ?? ['.csv']).join(', ');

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
      if (!res.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : `El servidor respondió con el error ${res.status}.`);
      if (handleLoaded(data, 'dataset(s) cargados')) {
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
    if (!r) return '';
    const parts: string[] = [];
    if (r.separator !== ',') parts.push(`separador ${labelOf(load?.separators, r.separator)}`);
    if (r.decimal === ',') parts.push('decimal con coma');
    if (r.encoding !== 'utf-8-sig') parts.push(`codificación ${labelOf(load?.encodings, r.encoding)}`);
    if (r.skip_rows > 0) parts.push(`${r.skip_rows} fila(s) omitidas al inicio`);
    if (!r.header) parts.push('sin cabecera');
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
          : `El servidor respondió con el error ${res.status}.`
      );
    }
    return data;
  }

  function handleLoaded(data: any, what: string): boolean {
    if (data.errors?.length) error = data.errors.map((e: any) => `${e.name}: ${e.error}`).join('\n');
    if (!data.loaded?.length) return false;
    const notes = data.loaded.map(readNote).filter(Boolean);
    showSuccess([`${data.loaded.length} ${what} con ${engineLabel(data.engine)}.`, ...notes].join('\n'));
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
      handleLoaded(await postForm('upload-csv', form), 'dataset(s) cargados');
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
      if (!archiveCsvList.length) error = 'El archivo comprimido no contiene CSVs.';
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
      if (handleLoaded(data, 'archivo(s) extraídos y cargados')) {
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
    <h2 class="sidebar-title">Data Analyzer</h2>
    <p class="sidebar-subtitle">v2.0 — multi-dataset</p>
  </div>

  {#if load}
    <div class="sidebar-section">
      <p class="section-label">Motor de lectura</p>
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
        <summary>Opciones de lectura</summary>
        <p class="field-hint">
          Por defecto todo se detecta automáticamente. Cambia estos valores solo si un archivo no se lee bien.
        </p>
        <label class="opt-field">
          <span>Separador de columnas</span>
          <select class="opt-control" bind:value={separator}>
            {#each load.separators as o}<option value={o.id}>{o.label}</option>{/each}
          </select>
        </label>
        <label class="opt-field">
          <span>Codificación</span>
          <select class="opt-control" bind:value={encoding}>
            {#each load.encodings as o}<option value={o.id}>{o.label}</option>{/each}
          </select>
        </label>
        <label class="opt-field">
          <span>Separador decimal</span>
          <select class="opt-control" bind:value={decimal}>
            {#each load.decimals as o}<option value={o.id}>{o.label}</option>{/each}
          </select>
        </label>
        <label class="opt-field">
          <span>Filas a omitir al inicio</span>
          <input class="opt-control" type="number" min="0" step="1" placeholder="Automático"
            bind:value={skipRows} />
        </label>
        <label class="opt-check">
          <input type="checkbox" bind:checked={header} />
          La primera fila es la cabecera
        </label>
        <p class="field-hint">
          Desmárcala si el archivo trae solo datos: las columnas se llamarán col_1, col_2, etc.
        </p>
      </details>
    </div>
  {/if}

  <!-- Upload CSV -->
  <div class="sidebar-section">
    <p class="section-label">Cargar archivos de datos</p>
    <input type="file" {accept} multiple bind:this={csvInput}
      on:change={uploadCsvs} class="hidden-input" id="csv-upload" />
    <label for="csv-upload" class="upload-btn upload-btn-blue">
      {loadingCsv ? 'Cargando...' : '+ Seleccionar archivos'}
    </label>
    <p class="field-hint">Formatos: {formatList}</p>
  </div>

  {#if remote}
    <div class="sidebar-section">
      <p class="section-label">Cargar desde URL / API</p>
      <input class="opt-control" type="url" placeholder="https://..." bind:value={remoteUrl} aria-label="URL" />
      <details class="read-options">
        <summary>Opciones de la solicitud</summary>
        <label class="opt-field">
          <span>Método</span>
          <select class="opt-control" bind:value={remoteMethod}>
            {#each remote.methods as m}<option value={m}>{m}</option>{/each}
          </select>
        </label>
        <label class="opt-field">
          <span>Formato de respuesta</span>
          <select class="opt-control" bind:value={remoteFormat}>
            {#each remote.formats as f}<option value={f.id}>{f.label}</option>{/each}
          </select>
        </label>
        {#if remoteFormat !== 'csv'}
          <label class="opt-field">
            <span>Ruta de los registros (JSON)</span>
            <input class="opt-control" type="text" placeholder={`Automática, ej. ${remote.json_path_hint}`} bind:value={remotePath} />
          </label>
        {/if}
        {#if remoteMethod === 'POST'}
          <label class="opt-field">
            <span>Cuerpo de la solicitud</span>
            <textarea class="opt-control" rows="3" bind:value={remoteBody}></textarea>
          </label>
        {/if}
        <label class="opt-field">
          <span>Nombre del dataset</span>
          <input class="opt-control" type="text" placeholder="Automático" bind:value={remoteName} />
        </label>
        <p class="section-label">Cabeceras</p>
        {#each remoteHeaders as h, i}
          <div class="header-row">
            <input class="opt-control" type="text" placeholder="Authorization" value={h.key}
              on:input={(e) => setHeader(i, 'key', e.currentTarget.value)} aria-label="Nombre de cabecera" />
            <input class="opt-control" type="password" placeholder="Valor" value={h.value}
              on:input={(e) => setHeader(i, 'value', e.currentTarget.value)} aria-label="Valor de cabecera" />
            <button class="header-del" aria-label="Quitar cabecera"
              on:click={() => (remoteHeaders = remoteHeaders.filter((_, n) => n !== i))}>×</button>
          </div>
        {/each}
        <button class="header-add" on:click={addHeader}>+ Agregar cabecera</button>
        <p class="field-hint">Las cabeceras no se guardan en el servidor.</p>
      </details>
      <button class="upload-btn upload-btn-blue remote-btn" disabled={loadingRemote || !remoteUrl.trim()} on:click={loadRemote}>
        {loadingRemote ? 'Cargando...' : '+ Cargar desde URL'}
      </button>
    </div>
  {/if}

  <!-- Upload Archive -->
  <div class="sidebar-section">
    <p class="section-label">Cargar ZIP / RAR</p>
    <input type="file" accept=".zip,.rar" bind:this={archiveInput}
      on:change={uploadArchive} class="hidden-input" id="archive-upload" />
    <label for="archive-upload" class="upload-btn upload-btn-purple">
      {loadingArchive ? 'Leyendo...' : '+ Archivo Comprimido'}
    </label>

    {#if archiveCsvList.length > 0}
      <div class="archive-picker">
        <div class="archive-picker-header">
          <span class="muted-small">{archiveCsvList.length} CSVs encontrados</span>
          <button class="tiny-btn" on:click={selectAllArchive}>
            {selectedArchiveCsvs.length === archiveCsvList.length ? 'Ninguno' : 'Todos'}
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
          {loadingExtract ? 'Cargando...' : `Cargar ${selectedArchiveCsvs.length} archivo(s)`}
        </button>
      </div>
    {/if}
  </div>

  <!-- Messages -->
  {#if error}
    <div class="msg msg-error" role="alert">
      <span class="msg-text">{error}</span>
      <button class="msg-close" aria-label="Cerrar mensaje" on:click={() => (error = '')}>×</button>
    </div>
  {/if}
  {#if successMsg}
    <div class="msg msg-success" role="status">
      <span class="msg-text">{successMsg}</span>
      <button class="msg-close" aria-label="Cerrar mensaje" on:click={() => (successMsg = '')}>×</button>
    </div>
  {/if}

  <!-- Dataset list -->
  <div class="ds-list">
    <p class="section-label">Datasets cargados ({datasets.length})</p>

    {#if datasets.length === 0}
      <p class="ds-empty">
        Ningun dataset cargado.<br />Sube un CSV o ZIP para comenzar.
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
              aria-label="Eliminar dataset"
            >
              x
            </button>
          </div>
          <div class="ds-stats">
            <span>{ds.total_rows.toLocaleString()} filas</span>
            <span class="dot">·</span>
            <span>{ds.total_features} cols</span>
            <span class="dot">·</span>
            <span class:warn={ds.missing_total > 0} class:ok={ds.missing_total === 0}>
              {ds.missing_total > 0 ? `${ds.missing_total} nulos` : 'completo'}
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