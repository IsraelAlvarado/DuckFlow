<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import './styles/SqlPanel.css';

  export let apiBase = 'http://127.0.0.1:8000';

  interface Connection { id: string; label: string; active: boolean; database: string; }
  interface Table { name: string; columns: { name: string; type: string }[]; }
  interface Result { columns: string[]; rows: unknown[][]; truncated: boolean; affected: number; }

  const dispatch = createEventDispatcher<{ imported: { id: string } }>();

  let accessKey = '';
  let connections: Connection[] = [];
  let connectionId = '';
  let tables: Table[] = [];
  let query = '';
  let datasetName = '';
  let result: Result | null = null;
  let loading = false;
  let error = '';
  let message = '';

  async function request(path: string, body?: object): Promise<any> {
    const res = await fetch(`${apiBase}/api/v1/sql/${path}`, {
      method: body ? 'POST' : 'GET',
      headers: { 'Content-Type': 'application/json', 'X-SQL-Key': accessKey },
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Solicitud no válida');
    return data;
  }

  async function run(task: () => Promise<void>): Promise<void> {
    loading = true; error = ''; message = '';
    try { await task(); }
    catch (e) { error = e instanceof Error ? e.message : String(e); }
    finally { loading = false; }
  }

  const connect = () => run(async () => {
    connections = (await request('connections')).connections;
    const first = connections.find(c => c.active);
    if (first) await loadTables(first.id);
  });

  async function loadTables(id: string): Promise<void> {
    connectionId = id; tables = []; result = null;
    tables = (await request(`${id}/tables`)).tables;
  }

  const execute = () => run(async () => {
    result = null;
    result = await request(`${connectionId}/query`, { query });
    if (result && !result.columns.length) {
      message = `Consulta ejecutada. Filas afectadas: ${result.affected}`;
      tables = (await request(`${connectionId}/tables`)).tables;
    }
  });

  const importDataset = () => run(async () => {
    const info = await request(`${connectionId}/import`, { query, name: datasetName.trim() });
    message = `Dataset "${info.name}" creado con ${info.total_rows.toLocaleString()} filas.`;
    dispatch('imported', { id: info.id });
  });

  function selectTable(name: string): void {
    query = `SELECT * FROM \`${name.replaceAll('`', '``')}\` LIMIT 100`;
    datasetName = name;
  }

  function onShortcut(event: KeyboardEvent): void {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter' && query.trim() && !loading) execute();
  }
</script>

<div class="sql-panel">
  {#if !connections.length}
    <form class="sql-card sql-row" on:submit|preventDefault={connect}>
      <input class="sql-input" type="password" autocomplete="off" placeholder="Clave de acceso SQL"
        aria-label="Clave de acceso SQL" bind:value={accessKey} />
      <button class="sql-btn sql-btn-primary" disabled={loading || !accessKey}>
        {loading ? 'Conectando...' : 'Conectar'}
      </button>
    </form>
  {:else}
    <div class="sql-card sql-row">
      {#each connections as c}
        <button class="sql-btn" class:sql-btn-primary={c.id === connectionId}
          disabled={!c.active || loading} on:click={() => run(() => loadTables(c.id))}>
          {c.label}{c.active ? '' : ' (local, inactivo)'}
        </button>
      {/each}
    </div>

    <div class="sql-layout">
      <aside class="sql-card sql-tables">
        <h3 class="sql-title">Tablas ({tables.length})</h3>
        {#each tables as table}
          <details>
            <summary>{table.name}</summary>
            <button class="sql-link" on:click={() => selectTable(table.name)}>Consultar</button>
            <ul>
              {#each table.columns as column}
                <li><span>{column.name}</span><small>{column.type}</small></li>
              {/each}
            </ul>
          </details>
        {/each}
      </aside>

      <section class="sql-main">
        <div class="sql-card">
          <textarea class="sql-editor" rows="7" spellcheck="false" aria-label="Consulta SQL"
            placeholder="SELECT ... (Ctrl + Enter para ejecutar)" bind:value={query}
            on:keydown={onShortcut}></textarea>
          <div class="sql-row">
            <button class="sql-btn sql-btn-primary" on:click={execute}
              disabled={loading || !connectionId || !query.trim()}>
              {loading ? 'Procesando...' : 'Ejecutar'}
            </button>
            <input class="sql-input" placeholder="Nombre del dataset" aria-label="Nombre del dataset"
              bind:value={datasetName} />
            <button class="sql-btn" on:click={importDataset}
              disabled={loading || !connectionId || !query.trim() || !datasetName.trim()}>
              Crear dataset
            </button>
          </div>
        </div>

        {#if result?.columns.length}
          <div class="sql-card">
            <p class="sql-meta">
              {result.rows.length.toLocaleString()} filas{result.truncated ? ' (resultado recortado)' : ''}
            </p>
            <div class="sql-scroll">
              <table>
                <thead>
                  <tr>{#each result.columns as column}<th>{column}</th>{/each}</tr>
                </thead>
                <tbody>
                  {#each result.rows as row}
                    <tr>{#each row as value}<td>{value ?? 'NULL'}</td>{/each}</tr>
                  {/each}
                </tbody>
              </table>
            </div>
          </div>
        {/if}
      </section>
    </div>
  {/if}

  {#if error}<div class="sql-alert sql-error" role="alert">{error}</div>{/if}
  {#if message}<div class="sql-alert sql-ok" role="status">{message}</div>{/if}
</div>
