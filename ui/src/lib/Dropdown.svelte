<script>
  import Icon from './Icon.svelte';
  import { position } from './position.js';

  let { id, options, value, onchange, disabled = false, placeholder = 'Select…', compact = false } = $props();
  let anchor = $state();
  let menu = $state();
  let active = $state(-1);
  let prefix = '', lastKey = 0;
  const selected = $derived(options.findIndex(option => option.value === value));
  const open = $derived(!disabled && active >= 0 && active < options.length);
  const list = $derived(id + '-options');

  function close() {
    active = -1;
    prefix = '';
  }

  function choose(index) {
    close();
    anchor.focus({ preventScroll: true });
    if (index !== selected) onchange(options[index].value);
  }

  function keydown(event) {
    if (event.ctrlKey || event.metaKey || event.isComposing) return;
    const { key } = event;
    const last = options.length - 1;
    if (key === 'Tab') return close();
    if (key === 'Escape' && !open) return;
    if (key === 'Escape' || (event.altKey && key === 'ArrowUp')) close();
    else if (key === ' ' || key === 'Enter') {
      if (open) choose(active);
      else active = Math.max(0, selected);
    } else if (key === 'Home') active = 0;
    else if (key === 'End') active = last;
    else if (key === 'ArrowDown') active = open ? Math.min(last, active + 1) : Math.max(0, selected);
    else if (key === 'ArrowUp') active = open ? Math.max(0, active - 1) : selected < 0 ? last : selected;
    else if (key.length === 1 && !event.altKey) {
      const now = performance.now();
      const letter = key.toLocaleLowerCase();
      prefix = now - lastKey < 600 && prefix !== letter ? prefix + letter : letter;
      lastKey = now;
      const start = (open ? active : selected) + (prefix.length === 1 ? 1 : 0);
      for (let i = 0; i < options.length; i++) {
        const index = (Math.max(0, start) + i) % options.length;
        if (options[index].label.toLocaleLowerCase().startsWith(prefix)) {
          active = index;
          break;
        }
      }
    } else return;
    event.preventDefault();
    event.stopPropagation();
  }

  $effect(() => {
    if (!open) {
      close();
      return;
    }
    function outside(event) {
      if (!anchor.contains(event.target) && !menu?.contains(event.target)) close();
    }
    document.addEventListener('pointerdown', outside, true);
    document.addEventListener('focusin', outside);
    window.addEventListener('blur', close);
    return () => {
      document.removeEventListener('pointerdown', outside, true);
      document.removeEventListener('focusin', outside);
      window.removeEventListener('blur', close);
    };
  });

  $effect(() => {
    if (open && menu) menu.children[active]?.scrollIntoView({ block: 'nearest' });
  });
</script>

<button
  {id} type="button" role="combobox" class="trigger" class:compact
  bind:this={anchor}
  disabled={disabled || !options.length}
  aria-expanded={open}
  aria-controls={open ? list : undefined}
  aria-activedescendant={open ? list + '-' + active : undefined}
  aria-haspopup="listbox"
  onkeydown={keydown}
  onclick={() => { if (open) close(); else active = Math.max(0, selected); }}
>
  <span class:placeholder={selected < 0}>{options[selected]?.label ?? placeholder}</span>
  <span class="arrow"><Icon name="next" size={15} /></span>
</button>

{#if open}
  <div id={list} role="listbox" aria-labelledby={id + '-label'} popover="manual"
    bind:this={menu} use:position={{ anchor, matchWidth: true }} class:compact>
    {#each options as option, index (option.value)}
      <button
        id={list + '-' + index} type="button" role="option" tabindex="-1"
        aria-selected={selected === index} class:active={active === index}
        title={option.title} onmousedown={event => event.preventDefault()}
        onpointermove={() => (active = index)} onclick={() => choose(index)}
      >
        <span>{option.label}</span>
        {#if selected === index}<Icon name="check" />{/if}
      </button>
    {/each}
  </div>
{/if}

<style>
  button {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: .65rem;
    color: var(--fg);
    font: 400 .9375rem/1.4 var(--font-prose);
    letter-spacing: normal;
    text-transform: none;
    text-align: left;
    border-radius: var(--r-1);
    cursor: pointer;
  }
  .trigger {
    background: var(--bg-raised);
    border: 1px solid var(--rule-strong);
    width: var(--dropdown-width, 16rem);
    max-width: 100%;
    padding: .6rem .875rem;
    min-height: 44px;
    transition: border-color 140ms, box-shadow 140ms;
  }
  .trigger > span:first-child { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .trigger:disabled { cursor: not-allowed; opacity: .55; }
  .trigger:enabled:hover { border-color: var(--fg-quiet); }
  .trigger[aria-expanded='true'], .trigger:focus-visible {
    border-color: var(--signal);
    box-shadow: 0 0 0 3px var(--selection);
  }
  .placeholder, .arrow { color: var(--fg-quiet); }
  .arrow { transform: rotate(90deg); transition: transform 160ms var(--ease); }
  [aria-expanded='true'] .arrow { transform: rotate(-90deg); color: var(--signal); }
  .compact, .compact button { font-size: .8125rem; }
  .trigger.compact { padding-inline: .7rem; }
  [role='listbox'] {
    position: fixed;
    inset: auto;
    z-index: 35;
    margin: 0;
    padding: .3rem;
    border-radius: var(--r-2);
    border: 1px solid var(--rule);
    background: var(--bg-raised);
    box-shadow: var(--shadow);
    overflow-y: auto;
    overscroll-behavior: contain;
    animation: appear 110ms var(--ease);
  }
  [role='option'] {
    border: none;
    background: transparent;
    min-height: 44px;
    padding: .55rem .6rem;
    width: 100%;
    overflow-wrap: anywhere;
  }
  [role='option'].active { background: var(--bg-sunk); }
  [aria-selected='true'] { font-weight: 600; color: var(--signal); }
  @keyframes appear { from { opacity: 0; } }
  @media (forced-colors: active) {
    [role='option'].active { outline: 2px solid Highlight; outline-offset: -2px; }
  }
</style>
