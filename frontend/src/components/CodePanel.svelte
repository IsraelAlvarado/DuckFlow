<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import './styles/SqlPanel.css';
  import './styles/CodePanel.css';
  import { t } from '../state/i18n';
  import { settings } from '../state/settings';

  export let datasetId = '';
  export let apiBase = '';

  interface Settings { dataset_var: string; result_var: string; template: string; timeout: number; allowed_imports: string[]; max_preview_rows: number; }
  interface Outcome {
    error: string; stdout: string; elapsed?: number;
    result: { columns: string[]; rows: unknown[][]; total: number } | null;
    dataset: { id: string; name: string; total_rows: number } | null;
  }

  const dispatch = createEventDispatcher<{ imported: { id: string } }>();

  let accessKey = '';
  let config: Settings | null = null;
  let code = '';
  let saveAs = '';
  let outcome: Outcome | null = null;
  let loading = false;
  let error = '';

  async function request(path: string, body?: object): Promise<any> {
    const res = await fetch(`${apiBase}/api/v1/code/${path}`, {
      method: body ? 'POST' : 'GET',
      headers: { 'Content-Type': 'application/json', 'X-Code-Key': accessKey },
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : $t('code.invalidRequest'));
    return data;
  }

  async function guard(task: () => Promise<void>): Promise<void> {
    loading = true; error = '';
    try { await task(); }
    catch (e) { error = e instanceof Error ? e.message : String(e); }
    finally { loading = false; }
  }

  const connect = () => guard(async () => {
    config = await request('config');
    code = config!.template;
  });

  const execute = (save: boolean) => guard(async () => {
    outcome = null;
    outcome = await request(`${datasetId}/run`, { code, save_as: save ? saveAs.trim() : null });
    if (outcome?.dataset) dispatch('imported', { id: outcome.dataset.id });
  });

  function onKey(e: KeyboardEvent): void {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && datasetId && code.trim() && !loading) execute(false);
    if (e.key === 'Tab' && !e.shiftKey) {
      e.preventDefault();
      const el = e.currentTarget as HTMLTextAreaElement;
      const { selectionStart: s, selectionEnd: end } = el;
      code = `${code.slice(0, s)}    ${code.slice(end)}`;
      requestAnimationFrame(() => { el.selectionStart = el.selectionEnd = s + 4; });
    }
  }
</script>

<div class="sql-panel">
  {#if !config}
    <form class="sql-card sql-row" on:submit|preventDefault={connect}>
      <input class="sql-input" type="password" autocomplete="off" placeholder={$t('code.accessKey')}
        aria-label={$t('code.accessKey')} bind:value={accessKey} />
      <button class="sql-btn sql-btn-primary" disabled={loading || !accessKey}>
        {loading ? $t('code.connecting') : $t('code.connect')}
      </button>
    </form>
  {:else if !datasetId}
    <p class="sql-meta">{$t('code.selectDataset')}</p>
  {:else}
    <div class="sql-card">
      <p class="sql-meta">{$t('code.hint', { dataset: config.dataset_var, result: config.result_var, seconds: config.timeout })}</p>
      <p class="sql-meta">{$t('code.imports', { list: config.allowed_imports.join(', ') })}</p>
      <textarea class="sql-editor code-editor" rows="14" spellcheck="false" aria-label={$t('code.editor')}
        bind:value={code} on:keydown={onKey}></textarea>
      <div class="sql-row">
        <button class="sql-btn sql-btn-primary" on:click={() => execute(false)} disabled={loading || !code.trim()}>
          {loading ? $t('code.running') : $t('code.run')}
        </button>
        <input class="sql-input" placeholder={$t('code.datasetName')} aria-label={$t('code.datasetName')} bind:value={saveAs} />
        <button class="sql-btn" on:click={() => execute(true)} disabled={loading || !code.trim() || !saveAs.trim()}>
          {$t('code.runSave')}
        </button>
      </div>
    </div>

    {#if outcome}
      {#if outcome.stdout}
        <div class="sql-card">
          <h3 class="sql-title">{$t('code.output')}</h3>
          <pre class="code-out">{outcome.stdout}</pre>
        </div>
      {/if}
      {#if outcome.error}
        <div class="sql-alert sql-error" role="alert"><pre class="code-out">{outcome.error}</pre></div>
      {/if}
      {#if outcome.dataset}
        <div class="sql-alert sql-ok" role="status">
          {$t('code.saved', { name: outcome.dataset.name, rows: outcome.dataset.total_rows.toLocaleString($settings.language) })}
        </div>
      {/if}
      {#if outcome.result}
        <div class="sql-card">
          <p class="sql-meta">
            {$t('code.rows', { shown: outcome.result.rows.length.toLocaleString($settings.language), total: outcome.result.total.toLocaleString($settings.language) })}
            {outcome.elapsed ? ` · ${outcome.elapsed} s` : ''}
          </p>
          <div class="sql-scroll">
            <table>
              <thead><tr>{#each outcome.result.columns as column}<th>{column}</th>{/each}</tr></thead>
              <tbody>
                {#each outcome.result.rows as row}
                  <tr>{#each row as value}<td>{value ?? 'NULL'}</td>{/each}</tr>
                {/each}
              </tbody>
            </table>
          </div>
        </div>
      {/if}
    {/if}
  {/if}

  {#if error}<div class="sql-alert sql-error" role="alert">{error}</div>{/if}
</div>
