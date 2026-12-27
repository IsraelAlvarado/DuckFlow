<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import { settings } from '../state/settings';
  import { t } from '../state/i18n';

  interface DatasetMeta {
    id: string;
    name: string;
    columns: string[];
    numeric_columns: string[];
    categorical_columns: string[];
  }

  interface FillOp {
    column: string;
    method: string;
    value: string;
  }

  interface ReplaceOp {
    column: string;
    find: string;
    match: string;
    replace: string;
  }

  interface RenameOp {
    from: string;
    to: string;
  }

  interface ConvertOp {
    column: string;
    dtype: string;
  }

  interface CleanResult {
    id: string;
    total_rows: number;
    total_features: number;
    missing_total: number;
    duplicates: number;
  }

  export let options: any = null;
  export let datasetId: string | null = null;
  export let datasetMeta: DatasetMeta | null = null;
  export let apiBase = 'http://127.0.0.1:8000';

  const dispatch = createEventDispatcher();

  // ── State ──
  let loading = false;
  let result: CleanResult | null = null;
  let error = '';
  let log: string[] = [];

  // Operations toggles
  let emptyEnabled = false;
  let emptyTokens = '';
  let emptyCols: string[] = [];
  let replaceOps: ReplaceOp[] = [];
  let tokensReady = false;

  let dropDuplicates = false;
  let dropNullsMode = 'none'; // none | all | columns
  let dropNullsCols: string[] = [];

  let fillOps: FillOp[] = [];
  let dropCols: string[] = [];
  let renameOps: RenameOp[] = [];

  let filterRows = { enabled: false, column: '', operator: '==', value: '' };

  let convertOps: ConvertOp[] = [];

  let saveAsName = '';
  let overwrite = false;

  $: cols = datasetMeta?.columns ?? [];
  $: if (options && !options.clean.operators.includes(filterRows.operator))
       filterRows.operator = options.clean.operators[0];
  $: numericCols = datasetMeta?.numeric_columns ?? [];
  $: categoricalCols = datasetMeta?.categorical_columns ?? [];

  $: if (options && !tokensReady) { emptyTokens = options.clean.values.empty_tokens.filter((t: string) => t !== '').join(', '); tokensReady = true; }
  $: allColumns = options?.clean.values.all_columns ?? '*';

  function addReplaceOp(): void {
    replaceOps = [...replaceOps, { column: allColumns, find: '', match: options.clean.values.match_modes[0].id, replace: '' }];
  }
  function removeReplaceOp(i: number): void { replaceOps = replaceOps.filter((_, idx) => idx !== i); }
  function toggleEmptyCol(col: string): void {
    emptyCols = emptyCols.includes(col) ? emptyCols.filter(c => c !== col) : [...emptyCols, col];
  }

  // ── Helpers ──
  function addFillOp(): void {
    fillOps = [...fillOps, { column: cols[0] ?? '', method: options.clean.fill_methods[0].id, value: '' }];
  }
  function removeFillOp(i: number): void { fillOps = fillOps.filter((_, idx) => idx !== i); }

  function addRenameOp(): void {
    renameOps = [...renameOps, { from: cols[0] ?? '', to: '' }];
  }
  function removeRenameOp(i: number): void { renameOps = renameOps.filter((_, idx) => idx !== i); }

  function addConvertOp(): void {
    convertOps = [...convertOps, { column: cols[0] ?? '', dtype: options.clean.dtypes[0].id }];
  }
  function removeConvertOp(i: number): void { convertOps = convertOps.filter((_, idx) => idx !== i); }

  function toggleDropCol(col: string): void {
    dropCols = dropCols.includes(col) ? dropCols.filter(c => c !== col) : [...dropCols, col];
  }

  function toggleDropNullCol(col: string): void {
    dropNullsCols = dropNullsCols.includes(col) ? dropNullsCols.filter(c => c !== col) : [...dropNullsCols, col];
  }

  async function applyClean(): Promise<void> {
    if (!datasetId) return;
    loading = true; error = ''; result = null; log = [];

    const body: Record<string, any> = {};
    if (emptyEnabled) {
      const tokens = emptyTokens.split(',').map((t) => t.trim()).filter(Boolean);
      body.empty_as_null = { columns: emptyCols.length ? emptyCols : allColumns, tokens: ['', ...tokens] };
    }
    const rules = replaceOps.filter((op) => op.find.trim() !== '');
    if (rules.length) body.replace_values = rules.map((op) => ({ ...op, replace: op.replace === '' ? null : op.replace }));

    if (dropDuplicates) body.drop_duplicates = true;

    if (dropNullsMode === 'all') body.drop_nulls = 'all';
    else if (dropNullsMode === 'columns' && dropNullsCols.length)
      body.drop_nulls = { columns: dropNullsCols };

    if (fillOps.length) {
      body.fill_nulls = fillOps.map(op => ({
        column: op.column,
        method: op.method,
        ...(op.method === 'value' ? { value: op.value } : {}),
      }));
    }

    if (dropCols.length) body.drop_columns = dropCols;

    if (renameOps.length) {
      body.rename_columns = Object.fromEntries(
        renameOps.filter(r => r.from && r.to).map(r => [r.from, r.to])
      );
    }

    if (filterRows.enabled && filterRows.column) {
      const rawVal: string = filterRows.value;
      const n = Number(rawVal);
      const val: string | number = !isNaN(n) && rawVal !== '' ? n : rawVal;
      body.filter_rows = { column: filterRows.column, operator: filterRows.operator, value: val };
    }

    if (convertOps.length) {
      body.convert_dtype = convertOps.map(op => ({ column: op.column, dtype: op.dtype }));
    }

    body.save_as = saveAsName || undefined;
    body.overwrite = overwrite;

    try {
      const res = await fetch(`${apiBase}/api/v1/clean/${datasetId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!res.ok) { const d = await res.json(); throw new Error(d.detail); }
      const data = await res.json();
      result = data.result;
      log = data.operations_applied;
      dispatch('refresh');
    } catch (e) {
      error = String(e);
    } finally {
      loading = false;
    }
  }

  function exportDataset(id: string): void {
    window.open(`${apiBase}/api/v1/export/${id}`, '_blank');
  }

</script>

<div style="height: 100%; overflow-y: auto; padding: 20px; max-width: 900px; margin: 0 auto;">
  {#if !datasetId || !options}
    <div style="display: flex; align-items: center; justify-content: center; height: 200px; color: #94a3b8; flex-direction: column; gap: 12px;">
      <span style="font-size: 40px;"></span>
      <p style="margin: 0;">{$t('clean.empty')}</p>
    </div>
  {:else}
    <h3 style="margin: 0 0 20px; font-size: 16px; color: #0f172a;">
      {$t('clean.title')}
      <span style="font-weight: 400; font-size: 13px; color: #64748b; margin-left: 8px;">{datasetMeta?.name}</span>
    </h3>

    <!-- ── Empty values ── -->
    <section style={sectionStyle}>
      <label style="display: flex; align-items: center; gap: 10px; cursor: pointer;">
        <input type="checkbox" bind:checked={emptyEnabled} style="width: 16px; height: 16px;" />
        <div>
          <span style="font-size: 14px; font-weight: 600; color: #1e293b;">{$t('clean.empty.title')}</span>
          <p style="margin: 2px 0 0; font-size: 12px; color: #94a3b8;">{$t('clean.empty.desc')}</p>
        </div>
      </label>
      {#if emptyEnabled}
        <input bind:value={emptyTokens} aria-label={$t('clean.empty.tokens')} placeholder={$t('clean.empty.tokens')}
          style="width: 100%; box-sizing: border-box; margin-top: 10px; {inputStyle}" />
        <p style="margin: 10px 0 4px; font-size: 12px; color: #64748b;">{$t('clean.empty.columns')}: {emptyCols.length ? '' : $t('clean.values.allColumns')}</p>
        <div style="display: flex; flex-wrap: wrap; gap: 8px;">
          {#each cols as col}
            <label style="display: flex; align-items: center; gap: 5px; cursor: pointer; font-size: 12px; color: #475569;">
              <input type="checkbox" checked={emptyCols.includes(col)} on:change={() => toggleEmptyCol(col)} />
              {col}
            </label>
          {/each}
        </div>
      {/if}
    </section>

    <!-- ── Replace values ── -->
    <section style={sectionStyle}>
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
        <p style={sectionTitle}>{$t('clean.values.title')}</p>
        <button on:click={addReplaceOp} style={addBtnStyle}>{$t('clean.add')}</button>
      </div>
      <p style="margin: 0 0 10px; font-size: 12px; color: #94a3b8;">{$t('clean.values.desc')}</p>
      {#each replaceOps as op, i}
        <div style="display: flex; gap: 8px; align-items: center; margin-bottom: 8px; flex-wrap: wrap;">
          <select bind:value={op.column} style={selectStyle}>
            <option value={allColumns}>{$t('clean.values.allColumns')}</option>
            {#each cols as col}<option value={col}>{col}</option>{/each}
          </select>
          <select bind:value={op.match} style={selectStyle}>
            {#each options.clean.values.match_modes as m}<option value={m.id}>{$t(`clean.values.${m.id}`)}</option>{/each}
          </select>
          <input bind:value={op.find} placeholder={$t('clean.values.find')} style={inputStyle} />
          <span style="color: #94a3b8; font-size: 16px;">→</span>
          <input bind:value={op.replace} placeholder={$t('clean.values.replace')} style={inputStyle} />
          <button on:click={() => removeReplaceOp(i)} style={removeBtnStyle}>×</button>
        </div>
      {/each}
    </section>

    <!-- ── Drop duplicates ── -->
    <section style={sectionStyle}>
      <label style="display: flex; align-items: center; gap: 10px; cursor: pointer;">
        <input type="checkbox" bind:checked={dropDuplicates} style="width: 16px; height: 16px;" />
        <div>
          <span style="font-size: 14px; font-weight: 600; color: #1e293b;">{$t('clean.dupes.title')}</span>
          <p style="margin: 2px 0 0; font-size: 12px; color: #94a3b8;">{$t('clean.dupes.desc')}</p>
        </div>
      </label>
    </section>

    <!-- ── Drop nulls ── -->
    <section style={sectionStyle}>
      <p style={sectionTitle}>{$t('clean.nulls.title')}</p>
      <div style="display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 10px;">
        {#each [['none','clean.nulls.none'],['all','clean.nulls.all'],['columns','clean.nulls.columns']] as [val, lbl]}
          <label style="display: flex; align-items: center; gap: 6px; cursor: pointer; font-size: 13px; color: #334155;">
            <input type="radio" name="dropNulls" value={val} bind:group={dropNullsMode} />
            {$t(lbl)}
          </label>
        {/each}
      </div>
      {#if dropNullsMode === 'columns'}
        <div style="display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px;">
          {#each cols as col}
            <label style="display: flex; align-items: center; gap: 5px; cursor: pointer; font-size: 12px; color: #475569;">
              <input type="checkbox" checked={dropNullsCols.includes(col)} on:change={() => toggleDropNullCol(col)} />
              {col}
            </label>
          {/each}
        </div>
      {/if}
    </section>

    <!-- ── Fill nulls ── -->
    <section style={sectionStyle}>
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
        <p style={sectionTitle}>{$t('clean.fill.title')}</p>
        <button on:click={addFillOp} style={addBtnStyle}>{$t('clean.fill.add')}</button>
      </div>
      {#each fillOps as op, i}
        <div style="display: flex; gap: 8px; align-items: center; margin-bottom: 8px; flex-wrap: wrap;">
          <select bind:value={op.column} style={selectStyle}>
            <option value={allColumns}>{$t('clean.values.allColumns')}</option>
            {#each cols as col}<option value={col}>{col}</option>{/each}
          </select>
          <select bind:value={op.method} style={selectStyle}>
            {#each options.clean.fill_methods as m}<option value={m.id}>{m.label}</option>{/each}
          </select>
          {#if op.method === 'value'}
            <input bind:value={op.value} placeholder={$t('clean.fill.value')} style={inputStyle} />
          {/if}
          <button on:click={() => removeFillOp(i)} style={removeBtnStyle}>×</button>
        </div>
      {/each}
    </section>

    <!-- ── Drop columns ── -->
    <section style={sectionStyle}>
      <p style={sectionTitle}>{$t('clean.dropcols.title')}</p>
      <div style="display: flex; flex-wrap: wrap; gap: 8px;">
        {#each cols as col}
          <label style="display: flex; align-items: center; gap: 5px; cursor: pointer;">
            <input type="checkbox" checked={dropCols.includes(col)} on:change={() => toggleDropCol(col)} />
            <span style="font-size: 12px; color: #475569; {dropCols.includes(col) ? 'text-decoration: line-through; color: #ef4444;' : ''}">{col}</span>
          </label>
        {/each}
      </div>
    </section>

    <!-- ── Rename columns ── -->
    <section style={sectionStyle}>
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
        <p style={sectionTitle}>{$t('clean.rename.title')}</p>
        <button on:click={addRenameOp} style={addBtnStyle}>{$t('clean.add')}</button>
      </div>
      {#each renameOps as op, i}
        <div style="display: flex; gap: 8px; align-items: center; margin-bottom: 8px;">
          <select bind:value={op.from} style={selectStyle}>
            {#each cols as col}<option value={col}>{col}</option>{/each}
          </select>
          <span style="color: #94a3b8; font-size: 16px;">→</span>
          <input bind:value={op.to} placeholder={$t('clean.rename.newName')} style={inputStyle} />
          <button on:click={() => removeRenameOp(i)} style={removeBtnStyle}>×</button>
        </div>
      {/each}
    </section>

    <!-- ── Filter rows ── -->
    <section style={sectionStyle}>
      <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 10px;">
        <label style="display: flex; align-items: center; gap: 8px; cursor: pointer;">
          <input type="checkbox" bind:checked={filterRows.enabled} />
          <p style={sectionTitle}>{$t('clean.filter.title')}</p>
        </label>
      </div>
      {#if filterRows.enabled}
        <div style="display: flex; gap: 8px; align-items: center; flex-wrap: wrap;">
          <select bind:value={filterRows.column} style={selectStyle}>
            {#each cols as col}<option value={col}>{col}</option>{/each}
          </select>
          <select bind:value={filterRows.operator} style={selectStyle}>
            {#each options.clean.operators as op}<option value={op}>{op}</option>{/each}
          </select>
          <input bind:value={filterRows.value} placeholder={$t('clean.filter.value')} style={inputStyle} />
        </div>
        <p style="margin: 8px 0 0; font-size: 11px; color: #94a3b8;">
          {$t('clean.filter.hint')}
        </p>
      {/if}
    </section>

    <!-- ── Convert dtypes ── -->
    <section style={sectionStyle}>
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
        <p style={sectionTitle}>{$t('clean.convert.title')}</p>
        <button on:click={addConvertOp} style={addBtnStyle}>{$t('clean.add')}</button>
      </div>
      {#each convertOps as op, i}
        <div style="display: flex; gap: 8px; align-items: center; margin-bottom: 8px;">
          <select bind:value={op.column} style={selectStyle}>
            {#each cols as col}<option value={col}>{col}</option>{/each}
          </select>
          <span style="color: #94a3b8;">→</span>
          <select bind:value={op.dtype} style={selectStyle}>
            {#each options.clean.dtypes as d}<option value={d.id}>{d.label}</option>{/each}
          </select>
          <button on:click={() => removeConvertOp(i)} style={removeBtnStyle}>×</button>
        </div>
      {/each}
    </section>

    <!-- ── Save options ── -->
    <section style={sectionStyle}>
      <p style={sectionTitle}>{$t('clean.save.title')}</p>
      <div style="display: flex; gap: 12px; align-items: center; flex-wrap: wrap;">
        <input bind:value={saveAsName} placeholder={$t('clean.save.name')}
          style="flex: 1; min-width: 200px; {inputStyle}" />
        <label style="display: flex; align-items: center; gap: 6px; cursor: pointer; font-size: 13px; color: #475569;">
          <input type="checkbox" bind:checked={overwrite} />
          {$t('clean.save.overwrite')}
        </label>
      </div>
    </section>

    <!-- ── Apply button ── -->
    <div style="margin-top: 8px; margin-bottom: 24px; display: flex; gap: 12px; align-items: center;">
      <button on:click={applyClean} disabled={loading} style="
        padding: 11px 28px; background: {loading ? '#94a3b8' : '#0f172a'}; color: white;
        border: none; border-radius: 7px; font-size: 14px; font-weight: 700;
        cursor: {loading ? 'not-allowed' : 'pointer'};
      ">
        {loading ? $t('clean.apply.loading') : $t('clean.apply.run')}
      </button>
    </div>

    <!-- Error -->
    {#if error}
      <div style="padding: 12px 16px; background: #fee2e2; color: #991b1b; border-radius: 8px; margin-bottom: 16px; font-size: 13px;">
        ⚠ {error}
      </div>
    {/if}

    <!-- Result -->
    {#if result}
      <div style="padding: 16px; background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 8px; margin-bottom: 16px;">
        <p style="margin: 0 0 10px; font-size: 14px; font-weight: 700; color: #166534;">✓ {$t('clean.result.ok')}</p>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin-bottom: 12px;">
          {#each [
            { l: $t('clean.kpi.rows'), v: result.total_rows.toLocaleString($settings.language) },
            { l: $t('clean.kpi.cols'), v: result.total_features },
            { l: $t('clean.kpi.nulls'), v: result.missing_total },
            { l: $t('clean.kpi.dupes'), v: result.duplicates },
          ] as k}
            <div style="background: white; border-radius: 6px; padding: 10px; text-align: center;">
              <div style="font-size: 18px; font-weight: 700; color: #0f172a;">{k.v}</div>
              <div style="font-size: 11px; color: #64748b;">{k.l}</div>
            </div>
          {/each}
        </div>
        {#if log.length}
          <div style="margin-bottom: 12px;">
            <p style="margin: 0 0 6px; font-size: 12px; font-weight: 600; color: #15803d;">{$t('clean.log.title')}</p>
            {#each log as l}
              <p style="margin: 2px 0; font-size: 12px; color: #166534; padding-left: 12px;">• {l}</p>
            {/each}
          </div>
        {/if}
        <div style="display: flex; gap: 10px;">
          <button on:click={() => dispatch('selectDataset', { id: result!.id })} style="
            padding: 8px 16px; background: #1d4ed8; color: white; border: none;
            border-radius: 6px; font-size: 13px; font-weight: 600; cursor: pointer;
          ">{$t('clean.view')}</button>
          <button on:click={() => exportDataset(result!.id)} style="
            padding: 8px 16px; background: white; color: #0f172a; border: 1px solid #e2e8f0;
            border-radius: 6px; font-size: 13px; font-weight: 600; cursor: pointer;
          ">⬇ {$t('clean.download')}</button>
        </div>
      </div>
    {/if}
  {/if}
</div>

<script context="module">
  const sectionStyle = `
    background: white; border: 1px solid #e2e8f0; border-radius: 8px;
    padding: 16px; margin-bottom: 14px;
  `;
  const sectionTitle = `margin: 0 0 0; font-size: 14px; font-weight: 600; color: #334155;`;
  const addBtnStyle = `
    padding: 5px 12px; background: #eff6ff; color: #1d4ed8;
    border: 1px solid #bfdbfe; border-radius: 5px; font-size: 12px;
    font-weight: 600; cursor: pointer;
  `;
  const removeBtnStyle = `
    padding: 4px 10px; background: #fee2e2; color: #ef4444;
    border: 1px solid #fecaca; border-radius: 5px; font-size: 14px;
    cursor: pointer;
  `;
  const selectStyle = `
    padding: 6px 10px; border: 1px solid #e2e8f0; border-radius: 6px;
    font-size: 12px; color: #334155; background: white; cursor: pointer;
  `;
  const inputStyle = `
    padding: 6px 10px; border: 1px solid #e2e8f0; border-radius: 6px;
    font-size: 12px; color: #334155; outline: none;
  `;
</script>