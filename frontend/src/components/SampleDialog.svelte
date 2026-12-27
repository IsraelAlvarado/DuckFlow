<script lang="ts">
  import './styles/InfoDialog.css';
  import './styles/LaboratoryModule.css';
  import { createEventDispatcher, onMount } from 'svelte';
  import { session } from '../state/auth';
  import { applies, labApi, limitFor, type Evaluation, type LabConfig, type LabField, type SampleDetail } from '../state/lab';
  import { nowLocal } from '../state/reception';
  import { t } from '../state/i18n';

  export let sampleId: string;
  export let config: LabConfig;

  const dispatch = createEventDispatcher<{ close: void; changed: void }>();
  const DEBOUNCE_MS = 300;

  let detail: SampleDetail | null = null;
  let data: Record<string, any> = {};
  let evaluation: Evaluation | null = null;
  let analyst = '';
  let analyzedAt = nowLocal();
  let busy = false;
  let error = '';
  let message = '';
  let timer: ReturnType<typeof setTimeout>;

  $: method = detail ? config.methods[detail.sample.method] : null;
  $: visible = method ? method.fields.filter((f) => applies(f, data)) : [];
  $: if (detail) schedule(data);

  const fail = (e: unknown): void => { error = e instanceof Error ? e.message : String(e); };

  function schedule(_: unknown): void {
    clearTimeout(timer);
    timer = setTimeout(evaluate, DEBOUNCE_MS);
  }

  async function evaluate(): Promise<void> {
    if (!detail) return;
    try { evaluation = await labApi<Evaluation>('/evaluate', 'POST', { method: detail.sample.method, data }); }
    catch (e) { fail(e); }
  }

  async function load(): Promise<void> {
    try {
      detail = await labApi<SampleDetail>(`/samples/${sampleId}`);
      const fields = config.methods[detail.sample.method].fields;
      data = { ...Object.fromEntries(fields.filter((f) => f.default !== undefined).map((f) => [f.key, f.default])), ...(detail.result?.data ?? {}) };
      analyst = detail.result?.analyst ?? $session?.user.username ?? '';
      analyzedAt = detail.result?.analyzed_at ?? nowLocal();
    } catch (e) { fail(e); }
  }

  async function save(): Promise<void> {
    busy = true; error = ''; message = '';
    try {
      detail = await labApi<SampleDetail>(`/samples/${sampleId}/result`, 'PUT', { data, analyst, analyzed_at: analyzedAt });
      message = $t('lab.saved');
      dispatch('changed');
    } catch (e) { fail(e); } finally { busy = false; }
  }

  const setValue = (key: string, value: unknown): void => {
    if (value === undefined) { const { [key]: _drop, ...rest } = data; data = rest; } else data = { ...data, [key]: value };
  };
  const onBool = (e: Event): void => {
    const input = e.currentTarget as HTMLSelectElement;
    setValue(input.dataset.key!, input.value === '' ? undefined : input.value === 'yes');
  };
  const onText = (e: Event): void => {
    const input = e.currentTarget as HTMLSelectElement | HTMLTextAreaElement;
    setValue(input.dataset.key!, input.value === '' ? undefined : input.value);
  };
  const boolValue = (key: string): string => (data[key] === undefined ? '' : data[key] ? 'yes' : 'no');
  const onNumber = (e: Event): void => {
    const input = e.currentTarget as HTMLInputElement;
    setValue(input.dataset.key!, input.value === '' ? null : Number(input.value));
  };
  const setDefect = (key: string, raw: string): void => { setValue('defects', { ...(data.defects ?? {}), [key]: raw === '' ? 0 : Number(raw) }); };
  const limitText = (spec: LabField): string => {
    const { min, max } = limitFor(spec, data);
    const unit = spec.unit ? ` ${spec.unit}` : '';
    return [min !== undefined && `≥ ${min}${unit}`, max !== undefined && `≤ ${max}${unit}`].filter(Boolean).join(' · ');
  };
  const statusOf = (key: string): string => evaluation?.checks[key]?.status ?? '';
  const when = (value: string): string => value.replace('T', ' ');
  $: computedEntries = evaluation ? Object.entries(evaluation.computed) : [];

  onMount(load);
</script>

<svelte:window on:keydown={(e) => e.key === 'Escape' && dispatch('close')} />

<div class="info-overlay" role="presentation" on:click|self={() => dispatch('close')}>
  <div class="info-dialog" role="dialog" aria-modal="true" aria-label={$t('lab.sample')}>
    <header class="info-header">
      <h2>{detail ? `${detail.sample.code} - ${$t(`lab.method.${detail.sample.method}`)}` : $t('lab.sample')}</h2>
      <button class="info-close" on:click={() => dispatch('close')}>{$t('lab.close')}</button>
    </header>
    <div class="info-body lb-dialog-body">
      {#if error}<div class="lb-alert lb-error" role="alert">{error}</div>{/if}
      {#if detail && method}
        <dl class="lb-info">
          <dt>{$t('lab.lot')}</dt><dd>{detail.sample.lot}</dd>
          <dt>{$t('lab.material')}</dt><dd>{detail.sample.material || '-'}</dd>
          <dt>{$t('lab.source')}</dt><dd>{$t(`lab.source.${detail.sample.source_area}`)}</dd>
          <dt>{$t('lab.sampledAt')}</dt><dd>{when(detail.sample.sampled_at)}</dd>
          <dt>{$t('lab.deliveredBy')}</dt><dd>{detail.sample.delivered_by || '-'}</dd>
          {#if detail.sample.notes}<dt>{$t('lab.notes')}</dt><dd>{detail.sample.notes}</dd>{/if}
        </dl>
        {#if detail.reception}
          <h3 class="lb-subtitle">{$t('lab.receptionData')}</h3>
          <dl class="lb-info">
            <dt>{$t('lab.origin')}</dt><dd>{[$t(`reception.origin.${detail.reception.origin_type}`), detail.reception.origin_name].filter(Boolean).join(' - ')}</dd>
            <dt>{$t('lab.sourcePlace')}</dt><dd>{[detail.reception.station, detail.reception.pond].filter(Boolean).join(' / ')}</dd>
            <dt>{$t('lab.weight')}</dt><dd>{detail.reception.weight} {detail.reception.unit}</dd>
            <dt>{$t('lab.containers')}</dt><dd>{detail.reception.containers} {$t(`reception.container.${detail.reception.container_type}`)}</dd>
            <dt>{$t('lab.arrival')}</dt><dd>{when(detail.reception.received_at)}</dd>
          </dl>
        {/if}

        <h3 class="lb-subtitle">{$t('lab.result')}</h3>
        {#if detail.sample.method === 'microbiology'}<p class="lb-muted">{$t('lab.microNote')}</p>{/if}
        <div class="lb-grid">
          {#each visible as item (item.key)}
            {#if item.type === 'defects'}
              <fieldset class="lb-field lb-wide lb-defects">
                <legend>{$t(`lab.field.${item.key}`)}</legend>
                <div class="lb-grid lb-grid-small">
                  {#each config.defect_types as defect}
                    <label class="lb-field"><span>{$t(`lab.defect.${defect}`)}</span>
                      <input class="lb-input" type="number" min="0" step="1" inputmode="numeric" value={data.defects?.[defect] ?? ''} on:input={(e) => setDefect(defect, e.currentTarget.value)} /></label>
                  {/each}
                </div>
                {#if evaluation}
                  <p class="lb-line lb-{statusOf('defects')}">
                    {$t('lab.defectsTotal')}: {evaluation.computed.defects_units ?? 0}
                    {#if evaluation.computed.defects_percent !== undefined} - {evaluation.computed.defects_percent} %{/if}
                    {#if limitText(item)} <small>({$t('lab.limit')} {limitText(item)})</small>{/if}
                  </p>
                {/if}
              </fieldset>
            {:else}
              <label class="lb-field {item.type === 'text' ? 'lb-wide' : ''}">
                <span>{$t(`lab.field.${item.key}`)}{item.unit ? ` (${item.unit})` : ''}{item.required ? ' *' : ''}</span>
                {#if item.type === 'select'}
                  <select class="lb-input lb-{statusOf(item.key)}" data-key={item.key} value={data[item.key] ?? ''} on:change={onText}>
                    <option value={undefined}></option>
                    {#each item.options ?? [] as option}<option value={option}>{$t(`lab.option.${option}`)}</option>{/each}
                  </select>
                {:else if item.type === 'bool'}
                  <select class="lb-input lb-{statusOf(item.key)}" data-key={item.key} value={boolValue(item.key)} on:change={onBool}>
                    <option value=""></option><option value="yes">{$t('lab.option.yes')}</option><option value="no">{$t('lab.option.no')}</option>
                  </select>
                {:else if item.type === 'number'}
                  <input class="lb-input lb-{statusOf(item.key)}" type="number" step={item.integer ? 1 : 'any'} inputmode="decimal"
                    data-key={item.key} value={data[item.key] ?? ''} on:input={onNumber} />
                {:else}
                  <textarea class="lb-input" rows="2" maxlength="500" data-key={item.key} value={data[item.key] ?? ''} on:input={onText}></textarea>
                {/if}
                {#if limitText(item)}<small class="lb-line lb-{statusOf(item.key)}">{$t('lab.limit')}: {limitText(item)}</small>{/if}
                {#if item.type === 'number' && (data[item.key] === null || data[item.key] === undefined) && evaluation?.computed[item.key] !== undefined}
                  <small>{$t('lab.calculatedValue', { value: evaluation.computed[item.key] })}</small>
                {/if}
              </label>
            {/if}
          {/each}
        </div>

        {#if computedEntries.length}
          <h3 class="lb-subtitle">{$t('lab.computed')}</h3>
          <div class="lb-chips">
            {#each computedEntries as [key, value]}<span class="lb-chip">{$t(`lab.computed.${key}`)}: {value}</span>{/each}
          </div>
        {/if}

        {#if evaluation}
          <div class="lb-banner lb-c-{evaluation.conclusion}" role="status">{$t(`lab.conclusion.${evaluation.conclusion}`)}</div>
        {/if}

        <div class="lb-grid">
          <label class="lb-field"><span>{$t('lab.analyst')}</span><input class="lb-input" type="text" maxlength="60" bind:value={analyst} /></label>
          <label class="lb-field"><span>{$t('lab.analyzedAt')}</span><input class="lb-input" type="datetime-local" bind:value={analyzedAt} /></label>
        </div>
        {#if message}<div class="lb-alert lb-success" role="status">{message}</div>{/if}
        <div class="lb-actions"><button class="lb-btn lb-primary" disabled={busy} on:click={save}>{$t('lab.save')}</button></div>

        <h3 class="lb-subtitle">{$t('lab.trace')}</h3>
        <ul class="lb-events">
          {#each detail.events as event}
            <li><b>{$t(`lab.event.${event.action}`)}</b> <span>{event.username}</span> <time>{String(event.created_at).slice(0, 16).replace('T', ' ')}</time>
              {#if event.detail}<small>{event.detail}</small>{/if}</li>
          {/each}
        </ul>
      {/if}
    </div>
  </div>
</div>
