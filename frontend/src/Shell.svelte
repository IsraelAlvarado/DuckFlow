<script lang="ts">
  import { onMount } from 'svelte';
  import Workspace from './Workspace.svelte';
  import LoginPage from './components/LoginPage.svelte';
  import { authRequired, authUrl, installNetwork, session } from './state/auth';

  installNetwork();

  let required: boolean | null = null;
  let configured = true;
  let detail = '';
  let failed = false;
  let verified = false;

  async function loadStatus(): Promise<void> {
    try {
      const data = await (await fetch(authUrl('status'))).json();
      required = data.enabled;
      authRequired.set(data.enabled);
      configured = data.configured;
      detail = data.error ?? '';
    } catch {
      failed = true;
    }
  }

  async function verify(): Promise<void> {
    verified = false;
    if (!required || !$session) return;
    const res = await fetch(authUrl('me'));
    verified = res.ok;
  }

  $: if (required !== null) $session, verify();

  onMount(loadStatus);
</script>

{#if failed}
  <LoginPage {configured} offline={true} on:retry={() => { failed = false; loadStatus(); }} />
{:else if required === null}
  <div class="login-wait" aria-busy="true"></div>
{:else if !required}
  <Workspace />
{:else if $session && verified}
  {#key $session.user.username}<Workspace />{/key}
{:else if !$session}
  <LoginPage {configured} {detail} />
{/if}
