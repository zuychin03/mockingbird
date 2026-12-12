<script>
  import Icon from './Icon.svelte';

  let { questions, index, onselect, focused = true, onoverview } = $props();
  let menu;

  $effect(() => {
    if (focused) menu.children[index]?.scrollIntoView({ block: 'nearest' });
  });
</script>

<div class="head">
  <h2>Questions</h2>
  {#if onoverview}
    <button class="overview" onclick={onoverview}>{focused ? 'Overview' : 'Back to questions'}</button>
  {/if}
</div>
<div class="questions" bind:this={menu}>
  {#each questions as q, i (q.id)}
    <button class="rail-link" onclick={() => onselect(i)} aria-current={focused && index === i ? 'step' : undefined}
      title={q.text} aria-label="Question {i + 1}. {q.phase || ''} {q.text}">
      <span class="num">{String(i + 1).padStart(2, '0')}</span>
      <span class="name">{q.phase || q.text || q.id}</span>
      <Icon name="next" size={13} />
    </button>
  {/each}
</div>

<style>
  .head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    width: 100%;
    margin: 2rem 0 .75rem;
    padding-inline: .25rem;
    min-height: 44px;
  }
  h2 { font-size: 1.125rem; }
  .overview {
    border: none;
    background: transparent;
    padding: 0;
    min-height: 44px;
    color: var(--fg-quiet);
    font-weight: 500;
    cursor: pointer;
  }
  .overview:hover { color: var(--fg); }
  .questions { width: 100%; min-height: 9rem; overflow-y: auto; margin-bottom: 1.5rem; }
  .rail-link { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; outline-offset: -2px; }
  @media (max-width: 55rem) {
    .questions { max-height: 13rem; min-height: 0; }
  }
</style>
