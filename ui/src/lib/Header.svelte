<script>
  import Icon from './Icon.svelte';
  import { page } from '$app/state';
  import { live } from '$lib/live.svelte.js';

  let { children, running = false } = $props();
  let height = $state(80);
  const report = $derived(page.url.pathname === '/history' &&
    (page.url.searchParams.has('s') || page.url.searchParams.has('reports')));
  const selected = $derived(report ? page.url.searchParams.get('s') : live.reportId);
  const reportHref = $derived(selected ? '/history?s=' + encodeURIComponent(selected) : '/history?reports');
  const tabs = $derived([
    ['Plan', '/'], ['Library', '/library'], ['Interview', '/session'],
    ['Report', reportHref], ['History', '/history'], ['Settings', '/settings']
  ].filter(([label]) => !running || ['Plan', 'Interview', 'Report'].includes(label)));

  function active(href) {
    if (href === reportHref) return report;
    if (href === '/history') return !report && page.url.pathname.startsWith('/history');
    return href === page.url.pathname;
  }

  $effect(() => {
    document.documentElement.style.setProperty('--strip-h', height + 'px');
  });
</script>

<header bind:offsetHeight={height} class:running>
  <a class="brand" href="/" aria-label="Mockingbird home">
      <svg class="brand-mark" viewBox="15 28 485 365" aria-hidden="true" focusable="false">
        <path class="ink-stroke" stroke-width="15" stroke-linecap="butt" d="M232 303 290 378M291 305l74 73" />
        <path class="ink" d="M224 183 135 272l33-3L23 356c21 3 42 5 63 6l73-50-3-3c30-17 58-38 83-62-14-19-19-41-15-64Z" />
        <path class="accent" d="M354 133c-30 4-60 9-89 14-21 4-32 21-33 46-1 23 10 46 36 56-11 16-28 29-51 40 26-4 46-9 62-16 18-7 28-15 38-25 17-18 26-44 31-74l6-41Z" />
        <path class="ink" fill-rule="evenodd" d="M488 72 446 62c-17-19-40-27-67-24-24 3-38 20-51 39l-16 26-36 30 91-14c-3 29-7 56-14 82-8 25-23 49-45 68-12 10-24 17-35 19l-108 22c61 3 122 2 178-5 32-14 62-40 80-70 15-27 14-58 6-86l-6-20c-3-9-1-17 6-26l11-13 48-18Zm-88 0a10 10 0 1 0 20 0 10 10 0 0 0-20 0Z" />
        <rect class="ink" x="254" y="169" width="70" height="12" rx="1" />
        <rect class="ink" x="254" y="195" width="70" height="12" rx="1" />
        <rect class="ink" x="254" y="221" width="39" height="12" rx="1" />
        <rect class="ink" x="102" y="370" width="349" height="15" rx="7.5" />
      </svg>
    <strong>Mockingbird</strong>
  </a>
  <nav aria-label="Main">
    {#each tabs as [label, href]}
      <a {href} aria-current={active(href) ? 'page' : undefined}>{label}</a>
    {/each}
  </nav>
  <div class="status">
    {#if children}
      {@render children()}
    {:else if live.on}
      <a href="/session" class="resume">Resume interview <span class="num">{live.question}/{live.total}</span></a>
    {:else if live.mode}
      <a class="mode" href="/settings">
        {#if live.mode === 'local'}<Icon name="lock" size={15} /> Local mode{:else}Cloud mode{/if}
      </a>
    {/if}
  </div>
</header>

<style>
  header {
    position: sticky;
    top: 0;
    z-index: 20;
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    align-items: center;
    gap: 1.25rem;
    padding: 0 4vw;
    background: var(--bg);
    border-bottom: 1px solid var(--rule);
  }
  a { display: flex; align-items: center; text-decoration: none; color: var(--fg); min-height: 44px; }
  .brand { justify-self: start; gap: 10px; font: 700 1.375rem/1 'Archivo', sans-serif; letter-spacing: -.04em; }
  .brand-mark { width: 40px; height: 35px; overflow: visible; }
  .ink { fill: currentColor; }
  .ink-stroke { fill: none; stroke: currentColor; }
  .accent { fill: var(--brand-accent); }
  nav { display: flex; gap: 8px; }
  nav a {
    justify-content: center;
    padding: 0 clamp(.5rem, 1.1vw, 1rem);
    min-height: 79px;
    color: var(--fg-quiet);
    font-size: .875rem;
    font-weight: 500;
    position: relative;
    outline-offset: -4px;
  }
  nav a:hover, nav a[aria-current] { color: var(--fg); }
  nav a[aria-current]::after {
    content: '';
    position: absolute;
    inset: auto .65rem -1px;
    height: 3px;
    background: var(--signal);
  }
  .status, .resume { display: flex; align-items: center; gap: .9rem; justify-content: flex-end; }
  .mode { gap: .5rem; color: var(--fg-quiet); font-size: .8125rem; }
  .mode:hover { color: var(--fg); }
  .status { font-size: .85rem; color: var(--fg-quiet); }
  .resume { color: var(--signal); font-weight: 600; font-size: .8125rem; gap: .5rem; }
  .resume::before { content: ''; width: 8px; height: 8px; border-radius: 50%; background: currentColor; }
  @media (max-width: 70rem) {
    header { display: flex; justify-content: space-between; gap: .75rem; padding-inline: 3vw; }
    .brand { font-size: 1.125rem; }
    nav { gap: 0; }
    .resume .num { display: none; }
  }
  @media (max-width: 57rem) {
    header { display: flex; flex-wrap: wrap; gap: 0; padding-top: 5px; }
    .brand-mark { width: 32px; }
    /* overflow-x alone makes overflow-y auto too, and the underline's -1px then scrolls. */
    nav { order: 3; width: 100%; justify-content: center; overflow-x: auto; overflow-y: hidden; }
    nav a { flex: 1; min-height: 45px; padding-inline: 6px; font-size: .8125rem; }
    nav a[aria-current]::after { bottom: 0; }
    .running .status { margin-left: auto; }
  }
  @media (max-width: 30rem) {
    nav { justify-content: start; }
    .running strong { display: none; }
    .status { gap: .5rem; }
  }
</style>
