<script lang="ts">
  import './styles/OptimizeSettings.css';
  import { t } from '../state/i18n';

  export let models: Record<string, { label: string; search?: Record<string, unknown[]> }> = {};
  export let selected: string[] = [];
  export let scoringOptions: string[] = [];
  export let maxIterations = 200;
  export let value: object | null = null;

  let enabled = false;
  let method = 'random';
  let iterations = 20;
  let scoring = '';
  let edited: Record<string, string> = {};

  $: if (!scoringOptions.includes(scoring)) scoring = scoringOptions[0] ?? '';
  $: rows = selected.filter(id => models[id]?.search).map(id => ({ id, ...models[id] }));
  $: value = enabled ? { method, iterations, scoring, grids: buildGrids(rows, edited) } : null;

  function format(values: unknown[]): string {
    return values.map(v => String(v)).join(', ');
  }

  function parse(text: string): unknown[] {
    return text.split(',').map(t => t.trim()).filter(Boolean).map(t => {
      if (t === 'null') return null;
      if (t === 'true' || t === 'false') return t === 'true';
      return Number.isNaN(Number(t)) ? t : Number(t);
    });
  }

  function buildGrids(list: typeof rows, changes: Record<string, string>) {
    return Object.fromEntries(list.map(model => [
      model.id,
      Object.fromEntries(Object.entries(model.search ?? {}).map(([param, values]) => [
        param,
        parse(changes[`${model.id}.${param}`] ?? format(values)),
      ])),
    ]));
  }

  function edit(key: string, event: Event): void {
    edited = { ...edited, [key]: (event.target as HTMLInputElement).value };
  }
</script>

<div class="card">
  <label class="opt-toggle">
    <input type="checkbox" bind:checked={enabled} />
    <span class="card-title">{$t('optimize.title')}</span>
  </label>

  {#if enabled}
    <div class="opt-grid">
      <label class="field">
        <span class="field-label">{$t('optimize.method')}</span>
        <select class="select" bind:value={method}>
          <option value="random">{$t('optimize.random')}</option>
          <option value="grid">{$t('optimize.grid')}</option>
        </select>
      </label>
      {#if method === 'random'}
        <label class="field">
          <span class="field-label">{$t('optimize.iterations')}</span>
          <input class="input" type="number" min="1" max={maxIterations} bind:value={iterations} />
        </label>
      {/if}
      <label class="field">
        <span class="field-label">{$t('optimize.scoring')}</span>
        <select class="select" bind:value={scoring}>
          {#each scoringOptions as option}<option value={option}>{option}</option>{/each}
        </select>
      </label>
    </div>

    {#each rows as model (model.id)}
      <details class="opt-model">
        <summary>{model.label}</summary>
        <div class="opt-grid">
          {#each Object.entries(model.search ?? {}) as [param, values]}
            <label class="field">
              <span class="field-label">{param}</span>
              <input class="input" value={edited[`${model.id}.${param}`] ?? format(values)}
                on:input={(e) => edit(`${model.id}.${param}`, e)} />
            </label>
          {/each}
        </div>
      </details>
    {/each}
  {/if}
</div>
