<script lang="ts">
  import './styles/LoginPage.css';
  import { createEventDispatcher } from 'svelte';
  import { authUrl, session } from '../state/auth';
  import { t } from '../state/i18n';

  export let configured = true;
  export let detail = '';
  export let offline = false;

  const dispatch = createEventDispatcher();
  let username = '';
  let password = '';
  let error = '';
  let loading = false;

  async function submit(): Promise<void> {
    loading = true; error = '';
    try {
      const res = await fetch(authUrl('login'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : $t('auth.invalid'));
      session.set(data);
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      loading = false;
    }
  }
</script>

<main class="login-page">
  <form class="login-card" on:submit|preventDefault={submit}>
    <h1 class="login-title">DuckFlow</h1>
    <p class="login-subtitle">{$t('auth.subtitle')}</p>

    {#if offline}
      <div class="login-alert" role="alert">{$t('auth.offline')}</div>
      <button type="button" class="login-btn" on:click={() => dispatch('retry')}>{$t('auth.retry')}</button>
    {:else}
      {#if !configured}<div class="login-alert" role="alert">{detail || $t('auth.notConfigured')}</div>{/if}
      <label class="login-field">
        <span>{$t('auth.username')}</span>
        <input type="text" autocomplete="username" autocapitalize="none" spellcheck="false" bind:value={username} required />
      </label>
      <label class="login-field">
        <span>{$t('auth.password')}</span>
        <input type="password" autocomplete="current-password" bind:value={password} required />
      </label>
      {#if error}<div class="login-alert" role="alert">{error}</div>{/if}
      <button class="login-btn" disabled={loading || !username || !password}>
        {loading ? $t('auth.signingIn') : $t('auth.signIn')}
      </button>
    {/if}
  </form>
</main>
