<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import './styles/SqlPanel.css';
  import { t } from '../state/i18n';
  import { settings } from '../state/settings';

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
  let question = '';
  let answer = '';
  let lastError = '';
  let assisting = false;

  async function request(path: string, body?: object): Promise<any> {
    const res = await fetch(`${apiBase}/api/v1/sql/${path}`, {
      method: body ? 'POST' : 'GET',
      headers: { 'Content-Type': 'application/json', 'X-SQL-Key': accessKey },
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : $t('sql.invalidRequest'));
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
    result = null; lastError = '';
    try { result = await request(`${connectionId}/query`, { query }); }
    catch (e) { lastError = e instanceof Error ? e.message : String(e); throw e; }
    if (result && !result.columns.length) {
      message = $t('sql.executed', { affected: result.affected });
      tables = (await request(`${connectionId}/tables`)).tables;
    }
  });

  async function assist(fix: boolean): Promise<void> {
    assisting = true; error = ''; message = ''; answer = '';
    try {
      const data = await request(`${connectionId}/assist`, {
        question: question.trim() || $t('sql.fixDefault'),
        query,
        error: fix ? lastError : '',
        model: $settings.model || null,
      });
      answer = data.answer;
      if (data.query) { query = data.query; lastError = ''; }
    } catch (e) { error = e instanceof Error ? e.message : String(e); }
    finally { assisting = false; }
  }

  const importDataset = () => run(async () => {
    const info = await request(`${connectionId}/import`, { query, name: datasetName.trim() });
    message = $t('sql.datasetCreated', { name: info.name, rows: info.total_rows.toLocaleString($settings.language) });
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
      <input class="sql-input" type="password" autocomplete="off" placeholder={$t('sql.accessKey')}
        aria-label={$t('sql.accessKey')} bind:value={accessKey} />
      <button class="sql-btn sql-btn-primary" disabled={loading || !accessKey}>
        {loading ? $t('sql.connecting') : $t('sql.connect')}
      </button>
    </form>
  {:else}
    <div class="sql-card sql-row">
      {#each connections as c}
        <button class="sql-btn" class:sql-btn-primary={c.id === connectionId}
          disabled={!c.active || loading} on:click={() => run(() => loadTables(c.id))}>
          {c.label}{c.active ? '' : ` ${$t('sql.inactive')}`}
        </button>
      {/each}
    </div>

    <div class="sql-layout">
      <aside class="sql-card sql-tables">
        <h3 class="sql-title">{$t('sql.tables', { count: tables.length })}</h3>
        {#each tables as table}
          <details>
            <summary>{table.name}</summary>
            <button class="sql-link" on:click={() => selectTable(table.name)}>{$t('sql.query')}</button>
            <ul>
              {#each table.columns as column}
                <li><span>{column.name}</span><small>{column.type}</small></li>
              {/each}
            </ul>
          </details>
        {/each}
      </aside>

      <section class="sql-main">
        <div class="sql-card sql-assist">
          <div class="sql-row">
            <input class="sql-input" placeholder={$t('sql.askPlaceholder')} aria-label={$t('sql.askPlaceholder')}
              bind:value={question} on:keydown={(e) => e.key === 'Enter' && question.trim() && !assisting && assist(false)} />
            <button class="sql-btn sql-btn-primary" on:click={() => assist(false)}
              disabled={assisting || loading || !connectionId || !question.trim()}>
              {assisting ? $t('sql.assisting') : $t('sql.suggest')}
            </button>
            {#if lastError}
              <button class="sql-btn" on:click={() => assist(true)} disabled={assisting || loading}>{$t('sql.fix')}</button>
            {/if}
          </div>
          {#if answer}<p class="sql-answer">{answer}</p>{/if}
        </div>

        <div class="sql-card">
          <textarea class="sql-editor" rows="7" spellcheck="false" aria-label={$t('sql.queryLabel')}
            placeholder={$t('sql.queryPlaceholder')} bind:value={query}
            on:keydown={onShortcut}></textarea>
          <div class="sql-row">
            <button class="sql-btn sql-btn-primary" on:click={execute}
              disabled={loading || !connectionId || !query.trim()}>
              {loading ? $t('sql.processing') : $t('sql.run')}
            </button>
            <input class="sql-input" placeholder={$t('sql.datasetName')} aria-label={$t('sql.datasetName')}
              bind:value={datasetName} />
            <button class="sql-btn" on:click={importDataset}
              disabled={loading || !connectionId || !query.trim() || !datasetName.trim()}>
              {$t('sql.createDataset')}
            </button>
          </div>
        </div>

        {#if result?.columns.length}
          <div class="sql-card">
            <p class="sql-meta">
              {$t('sql.rows', { count: result.rows.length.toLocaleString($settings.language) })}{result.truncated ? ` ${$t('sql.truncated')}` : ''}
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
