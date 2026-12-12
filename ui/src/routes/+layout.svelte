<script>
  import { beforeNavigate, goto } from '$app/navigation';
  import { page, updated } from '$app/state';
  import Header from '$lib/Header.svelte';
  import { live, sync } from '$lib/live.svelte.js';
  import '$lib/theme.css';

  let { children } = $props();

  // Pick up new builds on navigation without interrupting an active interview.
  beforeNavigate(({ willUnload, to }) => {
    if (updated.current && !willUnload && to?.url) location.href = to.url.href;
  });

  const room = $derived(page.url.pathname === '/session' ? 'studio' : 'document');

  $effect(() => {
    document.documentElement.setAttribute('data-room', room);
  });

  $effect(() => {
    sync();
    const controller = new AbortController();
    fetch('/api/settings', { signal: controller.signal })
      .then(r => r.ok ? r.json() : null)
      .then(view => { if (!live.mode && view?.configured) live.mode = view.configured.mode; })
      .catch(() => {});
    return () => controller.abort();
  });

  // A fresh install has nothing to interview with yet, so every page sends it to setup until it
  // has chosen. Asked once per load; a copy run from source is never sent.
  $effect(() => {
    fetch('/api/setup')
      .then((r) => (r.ok ? r.json() : null))
      .then((s) => {
        if (s?.managed && !s.set_up && page.url.pathname !== '/setup') goto('/setup');
      })
      .catch(() => {});
  });
</script>

{#if room !== 'studio'}<Header />{/if}
{@render children()}
