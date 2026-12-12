<script>
  import { onDestroy } from 'svelte';
  import { position } from './position.js';

  let { label, children } = $props();
  const id = $props.id();
  let anchor = $state();
  let timer;
  let visible = $state(false);
  let pinned = $state(false);

  function show() {
    clearTimeout(timer);
    visible = true;
  }

  function close() {
    clearTimeout(timer);
    pinned = visible = false;
  }

  function leave() {
    if (!pinned && !anchor.matches(':focus-visible')) timer = setTimeout(close, 150);
  }

  $effect(() => {
    if (!visible) return;
    function dismiss(event) {
      if (event.key === 'Escape') {
        event.stopPropagation();
        close();
      }
    }
    function outside(event) {
      if (!anchor.parentElement.contains(event.target)) close();
    }
    document.addEventListener('keydown', dismiss);
    document.addEventListener('pointerdown', outside);
    return () => {
      document.removeEventListener('keydown', dismiss);
      document.removeEventListener('pointerdown', outside);
    };
  });
  onDestroy(() => clearTimeout(timer));
</script>

<span class="hint" role="presentation" onpointerenter={show} onpointerleave={leave}>
  <button
    type="button"
    bind:this={anchor}
    aria-label={label}
    aria-describedby={visible ? id : undefined}
    onfocus={show}
    onblur={close}
    onclick={() => {
      if (pinned) return close();
      pinned = true;
      show();
    }}
  >
    <svg viewBox="0 0 18 18" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true">
      <circle cx="9" cy="9" r="7.1" />
      <path d="M9 8.3v4M9 5.6v.1" stroke-linecap="round" stroke-width="1.7" />
    </svg>
  </button>
  {#if visible}
    <span {id} role="tooltip" popover="manual" use:position={{ anchor }}>
      {@render children()}
    </span>
  {/if}
</span>

<style>
  .hint { display: inline-flex; vertical-align: middle; }
  button {
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    background: transparent;
    color: var(--fg-quiet);
    border: none;
    cursor: help;
    border-radius: var(--r-1);
  }
  button:is(:hover, :focus-visible, [aria-describedby]) { color: var(--signal); background: var(--bg-sunk); }
  [role='tooltip'] {
    position: fixed;
    inset: auto;
    z-index: 40;
    width: max-content;
    max-width: min(21rem, 100vw - 20px);
    margin: 0;
    padding: .7rem .9rem;
    border: 1px solid var(--plum-rule);
    border-radius: var(--r-2);
    background: var(--plum);
    color: var(--plum-ink);
    box-shadow: var(--shadow);
    font: 400 .8125rem/1.55 var(--font-prose);
    text-align: left;
    letter-spacing: normal;
    text-transform: none;
    overflow-wrap: anywhere;
    white-space: normal;
    user-select: text;
  }
</style>
