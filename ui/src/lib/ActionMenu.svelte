<script>
  import { position } from './position.js';

  let { label, trigger, children, disabled = false, quiet = false } = $props();
  const id = $props.id();
  let anchor;
  let panel;
  let open = $state(false);

  function close() {
    panel.hidePopover();
  }

  $effect(() => {
    if (!open) return;
    return position(panel, { anchor }).destroy;
  });
</script>

<button type="button" bind:this={anchor} popovertarget={id} class:quiet
  {disabled} aria-label={label} title={label} aria-expanded={open} aria-controls={id}>
  {@render trigger()}
</button>
<div {id} bind:this={panel} popover="auto" role="group" aria-label={label}
  ontoggle={event => (open = event.newState === 'open')}>
  {#if open}{@render children(close)}{/if}
</div>

<style>
  button {
    display: inline-flex;
    justify-content: center;
    align-items: center;
    min-width: 44px;
    min-height: 44px;
    padding: .65rem;
    gap: .55rem;
    border: 1px solid var(--rule-strong);
    border-radius: var(--r-1);
    background: transparent;
    color: var(--fg);
    font-size: .875rem;
    cursor: pointer;
  }
  button.quiet { border-color: transparent; color: var(--fg-quiet); }
  button:hover, button[aria-expanded='true'] { background: var(--bg-sunk); color: var(--signal); }
  button:disabled { opacity: .5; cursor: default; }
  div {
    position: fixed;
    inset: auto;
    margin: 0;
    width: max-content;
    min-width: 12rem;
    max-width: min(23rem, 100vw - 20px);
    padding: .4rem;
    background: var(--bg-raised);
    color: var(--fg);
    border: 1px solid var(--rule);
    box-shadow: var(--shadow);
    border-radius: var(--r-2);
    font: 400 .875rem/1.4 var(--font-prose);
  }
</style>
