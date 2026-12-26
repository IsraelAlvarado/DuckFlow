<script lang="ts">
  import './styles/InfoDialog.css';
  import './styles/AccountDialog.css';
  import { createEventDispatcher, onMount } from 'svelte';
  import { authUrl, logout, session } from '../state/auth';
  import { settings } from '../state/settings';
  import { t } from '../state/i18n';

  interface Account { username: string; role: string; active: boolean; created_at: string; }

  const dispatch = createEventDispatcher();

  let roles: string[] = [];
  let users: Account[] = [];
  let current = '';
  let next = '';
  let me = { email: '', notify: true, mail_enabled: false };
  let email = '';
  let newEmail = '';
  let newUser = '';
  let newPassword = '';
  let newRole = '';
  let message = '';
  let error = '';
  let busy = false;

  $: isAdmin = $session?.user.role === 'admin';

  async function call(path: string, method = 'GET', body?: object): Promise<any> {
    const res = await fetch(authUrl(path), {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : $t('auth.invalid'));
    return data;
  }

  async function run(task: () => Promise<void>, ok = ''): Promise<void> {
    busy = true; error = ''; message = '';
    try { await task(); message = ok; }
    catch (e) { error = e instanceof Error ? e.message : String(e); }
    finally { busy = false; }
  }

  const loadUsers = async () => { users = (await call('users')).users; };

  const changePassword = () => run(async () => {
    const data = await call('password', 'POST', { current, new: next });
    session.update((s) => (s ? { ...s, token: data.token } : s));
    current = ''; next = '';
  }, $t('account.saved'));

  const saveEmail = () => run(async () => {
    me.email = (await call('email', 'POST', { email })).email;
    email = me.email;
  }, $t('account.emailSaved'));

  const saveNotify = () => run(async () => { await call('notifications', 'POST', { notify: me.notify }); }, $t('account.notifySaved'));

  const testMail = () => run(async () => { await call('mail/test', 'POST'); }, $t('account.testSent', { email: me.email }));

  const createUser = () => run(async () => {
    await call('users', 'POST', { username: newUser, password: newPassword, role: newRole, email: newEmail });
    newUser = ''; newPassword = ''; newEmail = '';
    await loadUsers();
  }, $t('account.created'));

  const toggle = (u: Account) => run(async () => {
    await call(`users/${encodeURIComponent(u.username)}/active`, 'POST', { active: !u.active });
    await loadUsers();
  });

  const reset = (u: Account) => {
    const value = window.prompt($t('account.resetPrompt', { user: u.username }));
    if (value) run(async () => { await call(`users/${encodeURIComponent(u.username)}/password`, 'POST', { new: value }); }, $t('account.saved'));
  };

  const remove = (u: Account) => {
    if (window.confirm($t('account.confirmDelete', { user: u.username }))) {
      run(async () => { await call(`users/${encodeURIComponent(u.username)}`, 'DELETE'); await loadUsers(); });
    }
  };

  onMount(async () => {
    const status = await (await fetch(authUrl('status'))).json();
    roles = status.roles;
    me = await call('me');
    if (!email) email = me.email;
    newRole = roles[roles.length - 1];
    if (isAdmin) run(loadUsers);
  });
</script>

<svelte:window on:keydown={(e) => e.key === 'Escape' && dispatch('close')} />

<div class="info-overlay" role="presentation" on:click|self={() => dispatch('close')}>
  <div class="info-dialog" role="dialog" aria-modal="true" aria-label={$t('account.title')}>
    <header class="info-header">
      <h2>{$t('account.title')}</h2>
      <button class="info-close" on:click={() => dispatch('close')}>{$t('account.close')}</button>
    </header>
    <div class="info-body acc-body">
      <p class="acc-meta">{$t('account.signedInAs', { user: $session?.user.username ?? '', role: $t(`account.role.${$session?.user.role}`) })}</p>

      <form class="acc-card" on:submit|preventDefault={saveEmail}>
        <h3>{$t('account.email')}</h3>
        <input type="email" autocomplete="email" placeholder={$t('account.email')} aria-label={$t('account.email')} bind:value={email} required />
        <button class="acc-btn acc-primary" disabled={busy || !email || email === me.email}>{$t('account.saveEmail')}</button>
        <label class="acc-check">
          <input type="checkbox" bind:checked={me.notify} on:change={saveNotify} disabled={busy || !me.email} />
          <span>{$t('account.notify')}</span>
        </label>
        {#if me.mail_enabled && me.email}
          <button type="button" class="acc-btn" on:click={testMail} disabled={busy}>{$t('account.testMail')}</button>
        {/if}
      </form>

      <form class="acc-card" on:submit|preventDefault={changePassword}>
        <h3>{$t('account.changePassword')}</h3>
        <input type="password" autocomplete="current-password" placeholder={$t('account.current')} aria-label={$t('account.current')} bind:value={current} required />
        <input type="password" autocomplete="new-password" placeholder={$t('account.new')} aria-label={$t('account.new')} bind:value={next} required />
        <button class="acc-btn acc-primary" disabled={busy || !current || !next}>{$t('account.save')}</button>
      </form>

      {#if isAdmin}
        <section class="acc-card">
          <h3>{$t('account.users')}</h3>
          <div class="acc-scroll">
            <table>
              <thead><tr><th>{$t('auth.username')}</th><th>{$t('account.email')}</th><th>{$t('account.role')}</th><th>{$t('account.active')}</th><th></th></tr></thead>
              <tbody>
                {#each users as u}
                  <tr>
                    <td>{u.username}</td>
                    <td>{u.email || '-'}</td>
                    <td>{$t(`account.role.${u.role}`)}</td>
                    <td><input type="checkbox" checked={u.active} disabled={busy || u.username === $session?.user.username} on:change={() => toggle(u)} aria-label={$t('account.active')} /></td>
                    <td class="acc-actions">
                      <button class="acc-btn" on:click={() => reset(u)} disabled={busy}>{$t('account.reset')}</button>
                      <button class="acc-btn acc-danger" on:click={() => remove(u)} disabled={busy || u.username === $session?.user.username}>{$t('account.delete')}</button>
                    </td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        </section>

        <form class="acc-card" on:submit|preventDefault={createUser}>
          <h3>{$t('account.newUser')}</h3>
          <input type="text" autocomplete="off" autocapitalize="none" placeholder={$t('auth.username')} aria-label={$t('auth.username')} bind:value={newUser} required />
          <input type="email" autocomplete="off" placeholder={$t('account.email')} aria-label={$t('account.email')} bind:value={newEmail} required />
          <input type="password" autocomplete="new-password" placeholder={$t('auth.password')} aria-label={$t('auth.password')} bind:value={newPassword} required />
          <select aria-label={$t('account.role')} bind:value={newRole}>
            {#each roles as role}<option value={role}>{$t(`account.role.${role}`)}</option>{/each}
          </select>
          <button class="acc-btn acc-primary" disabled={busy || !newUser || !newPassword || !newEmail}>{$t('account.create')}</button>
        </form>
      {/if}

      {#if error}<div class="acc-alert acc-error" role="alert">{error}</div>{/if}
      {#if message}<div class="acc-alert acc-ok" role="status">{message}</div>{/if}

      <button class="acc-btn acc-danger acc-logout" on:click={logout}>{$t('account.logout')}</button>
    </div>
  </div>
</div>
