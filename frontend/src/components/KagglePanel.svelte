<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import './styles/KagglePanel.css';
  import { t } from '../state/i18n';
  import { settings } from '../state/settings';

  export let datasets: any[] = [];
  export let apiBase = 'http://127.0.0.1:8000';
  export let selectedDatasetId: string | null = null;

  const dispatch = createEventDispatcher();

  let searchQuery = '';
  let searchResults: any[] = [];
  let searchLoading = false;
  let searchError = '';

  let downloadRef = '';
  let downloadLoading = false;
  let downloadError = '';
  let downloadSuccess = '';

  let uploadTitle = '';
  let uploadSlug = '';
  let uploadUsername = '';
  let uploadPublic = false;
  let uploadNewVersion = false;
  let uploadLoading = false;
  let uploadError = '';
  let uploadResult: { url: string; message: string } | null = null;

  $: selectedMeta = datasets.find(d => d.id === selectedDatasetId) ?? null;
  $: if (uploadTitle && !uploadSlug) {
    uploadSlug = uploadTitle.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  }

  async function searchKaggle(): Promise<void> {
    searchLoading = true;
    searchError = '';
    searchResults = [];
    try {
      const res = await fetch(`${apiBase}/api/v1/kaggle/search?q=${encodeURIComponent(searchQuery)}`);
      if (!res.ok) { const d = await res.json(); throw new Error(d.detail); }
      const data = await res.json();
      searchResults = data.datasets ?? [];
    } catch (e) {
      searchError = String(e);
    } finally {
      searchLoading = false;
    }
  }

  function useDatasetRef(ref: string): void {
    downloadRef = ref;
  }

  async function downloadDataset(): Promise<void> {
    if (!downloadRef.trim()) return;
    downloadLoading = true;
    downloadError = '';
    downloadSuccess = '';
    try {
      const res = await fetch(`${apiBase}/api/v1/kaggle/download`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ dataset: downloadRef.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail);
      const count = data.loaded?.length ?? 0;
      downloadSuccess = $t('kaggle.loaded', { count, ref: downloadRef });
      if (data.errors?.length) downloadSuccess += ` ${$t('kaggle.errors', { count: data.errors.length })}`;
      dispatch('refresh');
    } catch (e) {
      downloadError = String(e);
    } finally {
      downloadLoading = false;
    }
  }

  async function uploadDataset(): Promise<void> {
    if (!selectedDatasetId || !uploadTitle || !uploadUsername) return;
    uploadLoading = true;
    uploadError = '';
    uploadResult = null;
    try {
      const res = await fetch(`${apiBase}/api/v1/kaggle/upload`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dataset_id: selectedDatasetId,
          title: uploadTitle,
          slug: uploadSlug,
          username: uploadUsername,
          is_public: uploadPublic,
          new_version: uploadNewVersion,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail);
      uploadResult = { url: data.url, message: data.message };
    } catch (e) {
      uploadError = String(e);
    } finally {
      uploadLoading = false;
    }
  }

  function handleSearchKey(e: KeyboardEvent): void {
    if (e.key === 'Enter') searchKaggle();
  }
</script>

<div class="kaggle-panel">
  <section class="card">
    <h4 class="section-title">{$t('kaggle.searchTitle')}</h4>
    <p class="section-desc">{$t('kaggle.searchDesc')}</p>

    <div class="search-row">
      <input
        class="text-input flex-1"
        bind:value={searchQuery}
        on:keydown={handleSearchKey}
        placeholder={$t('kaggle.searchPlaceholder')}
      />
      <button class="btn btn-primary" on:click={searchKaggle} disabled={searchLoading}>
        {searchLoading ? $t('kaggle.searching') : $t('kaggle.search')}
      </button>
    </div>

    {#if searchError}
      <div class="alert alert-error">{searchError}</div>
    {/if}

    {#if searchResults.length > 0}
      <div class="results-list">
        {#each searchResults as ds}
          <div class="result-item">
            <div class="result-info">
              <span class="result-ref">{ds.ref ?? ds.title ?? '—'}</span>
              <span class="result-meta">
                {#if ds.size} {ds.size} &nbsp;·&nbsp; {/if}
                {#if ds.lastUpdated} {$t('kaggle.updated')} {ds.lastUpdated} {/if}
              </span>
            </div>
            <button
              class="btn btn-sm btn-ghost"
              on:click={() => useDatasetRef(ds.ref ?? '')}
              title={$t('kaggle.useThis')}
            >
              {$t('kaggle.use')}
            </button>
          </div>
        {/each}
      </div>
    {:else if !searchLoading && searchQuery}
      <p class="muted-text">{$t('kaggle.noResults')}</p>
    {/if}
  </section>

  <section class="card">
    <h4 class="section-title">{$t('kaggle.downloadTitle')}</h4>
    <p class="section-desc">
      {@html $t('kaggle.downloadDesc')}
    </p>

    <div class="search-row">
      <input
        class="text-input flex-1"
        bind:value={downloadRef}
        placeholder={$t('kaggle.downloadPlaceholder')}
      />
      <button class="btn btn-primary" on:click={downloadDataset} disabled={downloadLoading || !downloadRef.trim()}>
        {downloadLoading ? $t('kaggle.downloading') : $t('kaggle.download')}
      </button>
    </div>

    {#if downloadLoading}
      <div class="progress-bar">
        <div class="progress-bar-fill"></div>
      </div>
      <p class="muted-text" style="margin-top: 6px;">{$t('kaggle.downloadingHint')}</p>
    {/if}

    {#if downloadError}
      <div class="alert alert-error">{downloadError}</div>
    {/if}
    {#if downloadSuccess}
      <div class="alert alert-success">{downloadSuccess}</div>
    {/if}

    <div class="info-box">
      <strong>{$t('kaggle.authTitle')}</strong> {@html $t('kaggle.authDesc')}
    </div>
  </section>

  <section class="card">
    <h4 class="section-title">{$t('kaggle.publishTitle')}</h4>
    <p class="section-desc">
      {$t('kaggle.publishDesc')}
    </p>

    {#if !selectedDatasetId}
      <div class="empty-state">{$t('kaggle.selectDataset')}</div>
    {:else}
      <div class="selected-badge">
        {$t('kaggle.selectedDataset')} <strong>{selectedMeta?.name}</strong>
        &nbsp;·&nbsp; {$t('kaggle.rows', { count: selectedMeta?.total_rows?.toLocaleString($settings.language) ?? '' })}
      </div>

      <div class="form-grid">
        <div class="form-field">
          <label class="field-label" for="up-username">{$t('kaggle.username')}</label>
          <input id="up-username" class="text-input" bind:value={uploadUsername} placeholder={$t('kaggle.usernamePlaceholder')} />
        </div>
        <div class="form-field">
          <label class="field-label" for="up-title">{$t('kaggle.datasetTitle')}</label>
          <input id="up-title" class="text-input" bind:value={uploadTitle} placeholder={$t('kaggle.datasetTitlePlaceholder')} />
        </div>
        <div class="form-field">
          <label class="field-label" for="up-slug">{$t('kaggle.slug')}</label>
          <input id="up-slug" class="text-input" bind:value={uploadSlug} placeholder={$t('kaggle.slugPlaceholder')} />
        </div>
      </div>

      <div class="checkbox-row">
        <label class="checkbox-label">
          <input type="checkbox" bind:checked={uploadPublic} />
          {$t('kaggle.makePublic')}
        </label>
        <label class="checkbox-label">
          <input type="checkbox" bind:checked={uploadNewVersion} />
          {$t('kaggle.newVersion')}
        </label>
      </div>

      <button
        class="btn btn-primary"
        on:click={uploadDataset}
        disabled={uploadLoading || !uploadTitle || !uploadUsername}
      >
        {uploadLoading ? $t('kaggle.uploading') : $t('kaggle.publish')}
      </button>

      {#if uploadError}
        <div class="alert alert-error">{uploadError}</div>
      {/if}

      {#if uploadResult}
        <div class="alert alert-success">
          {$t('kaggle.published')}
          <a href={uploadResult.url} target="_blank" rel="noopener noreferrer" class="link">
            {$t('kaggle.viewOnKaggle')}
          </a>
        </div>
      {/if}
    {/if}
  </section>
</div>