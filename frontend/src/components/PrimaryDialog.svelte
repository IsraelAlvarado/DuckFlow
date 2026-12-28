<script lang="ts">
  import './styles/InfoDialog.css';
  import './styles/LaboratoryModule.css';
  import { createEventDispatcher, onMount } from 'svelte';
  import { session } from '../state/auth';
  import { NUMBER_FIELDS, primaryApi, type PrimaryConfig, type PrimaryEvaluation, type PrimaryRecord } from '../state/primary';
  import { nowLocal } from '../state/reception';
  import { t } from '../state/i18n';

  export let config: PrimaryConfig;
  export let recordId = '';
  export let lots: string[] = [];

  type Kind = 'text' | 'number' | 'select' | 'datetime-local';
  interface Field { key: string; kind: Kind; options?: string[]; prefix?: string; wide?: boolean }
  interface Section { title: string; fields: Field[] }

  const dispatch = createEventDispatcher<{ close: void; changed: void }>();
  const DEBOUNCE_MS = 300;

  let form: Record<string, any> = { recorded_at: nowLocal(), defects: {} };
  let evaluation: PrimaryEvaluation | null = null;
  let busy = false;
  let error = '';
  let timer: ReturnType<typeof setTimeout>;

  $: group = config.product_types.find((p) => p.id === form.product_type)?.group ?? '';
  $: defectList = config.defects[group] ?? [];
  $: modules = Array.from({ length: config.rooms.find((r) => r.id === form.room)?.modules ?? 0 }, (_, i) => String(i + 1));
  $: uniformityMax = config.uniformity_max[group];
  $: sections = [
    { title: 'identification', fields: [
      { key: 'recorded_at', kind: 'datetime-local' }, { key: 'shift', kind: 'select', options: config.shifts, prefix: 'primary.shift' },
      { key: 'room', kind: 'select', options: config.rooms.map((r) => r.id), prefix: 'primary.room' },
      { key: 'module', kind: 'select', options: modules, prefix: '' }, { key: 'lot', kind: 'text' },
      { key: 'production_order', kind: 'text' }, { key: 'thermometer', kind: 'text' }, { key: 'analyst', kind: 'text' },
    ] },
    { title: 'product', fields: [
      { key: 'product_type', kind: 'select', options: config.product_types.map((p) => p.id), prefix: 'primary.type' },
      { key: 'size', kind: 'select', options: config.sizes, prefix: '' },
      { key: 'uniformity', kind: 'number' }, { key: 'sample_units', kind: 'number' },
    ] },
    { title: 'temperatures', fields: [...config.temperature.controlled, 'temp_ambient', 'chlorine_ppm'].map((key) => ({ key, kind: 'number' as Kind })) },
    { title: 'flags', fields: Object.entries(config.flags).map(([key, options]) => ({ key, kind: 'select' as Kind, options, prefix: `flag.option` })) },
    { title: 'notes', fields: [{ key: 'corrective_action', kind: 'text', wide: true }, { key: 'observations', kind: 'text', wide: true }] },
  ] as Section[];
  $: if (config) schedule(form);
  $: checks = evaluation?.checks ?? {};

  const fail = (e: unknown): void => { error = e instanceof Error ? e.message : String(e); };
  const required = (key: string): boolean => config.required.includes(key);
  const optionLabel = (field: Field, option: string): string => (field.prefix === undefined || field.prefix === '' ? option : $t(`${field.prefix}.${option}`));

  function payload(): Record<string, any> {
    const out: Record<string, any> = { ...form };
    for (const key of NUMBER_FIELDS) out[key] = form[key] === '' || form[key] === undefined ? null : form[key];
    return out;
  }

  function schedule(_: unknown): void {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      try { evaluation = await primaryApi<PrimaryEvaluation>('/evaluate', 'POST', payload()); error = ''; }
      catch (e) { evaluation = null; fail(e); }
    }, DEBOUNCE_MS);
  }

  function onField(e: Event): void {
    const input = e.currentTarget as HTMLInputElement | HTMLSelectElement;
    const key = input.dataset.key!;
    const value = input.type === 'number' ? (input.value === '' ? null : Number(input.value)) : input.value;
    form = { ...form, [key]: value, ...(key === 'room' ? { module: '' } : {}), ...(key === 'product_type' ? { defects: {} } : {}) };
  }

  function onDefect(e: Event): void {
    const input = e.currentTarget as HTMLInputElement;
    form = { ...form, defects: { ...form.defects, [input.dataset.key!]: input.value === '' ? 0 : Number(input.value) } };
  }

  async function save(): Promise<void> {
    busy = true; error = '';
    try {
      await primaryApi(recordId ? `/${recordId}` : '', recordId ? 'PATCH' : 'POST', payload());
      dispatch('changed');
      dispatch('close');
    } catch (e) { fail(e); } finally { busy = false; }
  }

  onMount(async () => {
    if (!recordId) { form = { ...form, analyst: $session?.user.username ?? '', shift: config.shifts[0] }; return; }
    try { form = { ...(await primaryApi<PrimaryRecord>(`/${recordId}`)) }; } catch (e) { fail(e); }
  });
</script>

<svelte:window on:keydown={(e) => e.key === 'Escape' && dispatch('close')} />

<div class="info-overlay" role="presentation" on:click|self={() => dispatch('close')}>
  <div class="info-dialog" role="dialog" aria-modal="true" aria-label={$t('primary.record')}>
    <header class="info-header">
      <h2>{$t(recordId ? 'primary.edit' : 'primary.new')}</h2>
      <button class="info-close" on:click={() => dispatch('close')}>{$t('lab.close')}</button>
    </header>
    <div class="info-body lb-dialog-body">
      {#if error}<div class="lb-alert lb-error" role="alert">{error}</div>{/if}
      <datalist id="pp-lots">{#each lots as lot}<option value={lot}></option>{/each}</datalist>
      {#each sections as section (section.title)}
        <h3 class="lb-subtitle">{$t(`primary.section.${section.title}`)}</h3>
        <div class="lb-grid">
          {#each section.fields as spec (spec.key)}
            <label class="lb-field {spec.wide ? 'lb-wide' : ''}">
              <span>{$t(`primary.field.${spec.key}`)}{required(spec.key) ? ' *' : ''}</span>
              {#if spec.kind === 'select'}
                <select class="lb-input lb-{checks[spec.key]?.status ?? ''}" data-key={spec.key} value={form[spec.key] ?? ''} on:change={onField}>
                  <option value=""></option>
                  {#each spec.options ?? [] as option}<option value={option}>{optionLabel(spec, option)}</option>{/each}
                </select>
              {:else if spec.kind === 'number'}
                <input class="lb-input lb-{checks[spec.key]?.status ?? ''}" type="number" step="any" inputmode="decimal" data-key={spec.key} value={form[spec.key] ?? ''} on:input={onField} />
              {:else}
                <input class="lb-input" type={spec.kind} maxlength="500" list={spec.key === 'lot' ? 'pp-lots' : undefined} data-key={spec.key} value={form[spec.key] ?? ''} on:input={onField} />
              {/if}
              {#if spec.key === 'uniformity' && uniformityMax !== undefined}<small>{$t('lab.limit')}: ≤ {uniformityMax}</small>{/if}
              {#if config.temperature.controlled.includes(spec.key)}<small>{$t('lab.limit')}: {config.temperature.min} - {config.temperature.max} °C</small>{/if}
            </label>
          {/each}
        </div>
        {#if section.title === 'product' && defectList.length}
          <fieldset class="lb-field lb-wide lb-defects">
            <legend>{$t('primary.section.defects')}</legend>
            <div class="lb-grid lb-grid-small">
              {#each defectList as item (item.id)}
                <label class="lb-field"><span>{$t(`primary.defect.${item.id}`)}</span>
                  <input class="lb-input lb-{evaluation?.defects[item.id]?.status ?? ''}" type="number" min="0" step="1" inputmode="numeric"
                    data-key={item.id} value={form.defects?.[item.id] ?? ''} on:input={onDefect} />
                  <small class="lb-line lb-{evaluation?.defects[item.id]?.status ?? ''}">
                    {#if evaluation?.defects[item.id]?.units}{evaluation.defects[item.id].pct} % · {/if}{$t('primary.max')} {item.max} %
                  </small></label>
              {/each}
            </div>
            {#if evaluation}
              <p class="lb-line">{$t('lab.defectsTotal')}: {evaluation.computed.defects_units}{evaluation.computed.defects_pct !== undefined ? ` - ${evaluation.computed.defects_pct} %` : ''}</p>
            {/if}
          </fieldset>
        {/if}
      {/each}

      {#if evaluation}
        <div class="lb-banner lb-c-{evaluation.conclusion}" role="status">{$t(`lab.conclusion.${evaluation.conclusion}`)}</div>
      {/if}
      <div class="lb-actions"><button class="lb-btn lb-primary" disabled={busy} on:click={save}>{$t('lab.save')}</button></div>
    </div>
  </div>
</div>
