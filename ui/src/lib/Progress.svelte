<script>
  import Hint from '$lib/Hint.svelte';

  let { progress } = $props();

  const when = (iso) => (iso ? iso.slice(5, 10).split('-').reverse().join('/') : '--');
  const title = (s) => (s ?? '').replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());

  const shown = $derived(progress?.criteria ?? []);
  const sessions = $derived(progress?.sessions ?? []);
  const unread = $derived(Math.max(0, (progress?.readable ?? 0) - (progress?.read ?? 0)));

  function cell(c, i) {
    return c.points.find((p) => p.at === i) ?? null;
  }
</script>

<section class="progress">
  <h2 class="workspace-title">Scores by criterion
    <Hint label="How to read scores">
      Each score shows answers that met the criterion out of all answers assessed. Model readings can vary between runs.
    </Hint>
  </h2>
  {#if progress}
    <p class="note">{progress.read} of {progress.read + unread} interviews scored</p>
    {#if sessions.length}
      <div class="scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Criterion</th>
              {#each sessions as s (s.session_id)}
                <th scope="col" class="num">{when(s.started_at)}</th>
              {/each}
            </tr>
          </thead>
          <tbody>
            {#each shown as c (c.name)}
              <tr>
                <th scope="row">
                  {title(c.name)}
                  {#if c.description}<Hint label={title(c.name) + ' details'}>{c.description}</Hint>{/if}
                </th>
                {#each sessions as s, i (s.session_id)}
                  {@const p = cell(c, i)}
                  <td class="num">
                    {#if p && p.of}
                      <span class="tint" style="--r: {p.rate}"></span>
                      <span class="fig">{p.met}<span class="of">/{p.of}</span></span>
                    {:else}
                      <span class="absent" title="not judged in this interview">&mdash;</span>
                    {/if}
                  </td>
                {/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {:else}
      <p class="note">Open an interview to score it.</p>
    {/if}
  {:else}
    <p class="note">Scores unavailable.</p>
  {/if}
</section>

<style>
  .progress {
    display: flex;
    flex-direction: column;
    gap: var(--s-3);
    padding-bottom: var(--s-5);
  }

  .note {
    margin: 0;
    max-width: var(--measure);
    font-size: var(--step--1);
    line-height: 1.6;
    color: var(--fg-quiet);
  }


  .scroll {
    overflow-x: auto;
  }

  table {
    border-collapse: collapse;
    width: 100%;
    font-size: var(--step--1);
  }

  th,
  td {
    text-align: left;
    padding: var(--s-2) var(--s-3);
    border-bottom: 1px solid var(--rule);
    white-space: nowrap;
  }

  thead th:not(:first-child) { text-align: right; }
  thead th {
    font-family: var(--font-structure);
    font-size: .875rem;
    color: var(--fg-faint);
    border-bottom-color: var(--rule-strong);
  }

  tbody th {
    font-weight: 500;
    color: var(--fg);
    padding-right: var(--s-5);
    white-space: normal;
  }

  .num {
    font-family: var(--font-data);
    font-variant-numeric: tabular-nums;
  }

  td.num {
    position: relative;
    text-align: right;
  }

  /* Behind the figure, never instead of it. */
  .tint {
    position: absolute;
    left: 0;
    right: 0;
    top: 2px;
    bottom: 2px;
    background: var(--signal);
    opacity: calc(0.04 + var(--r) * 0.14);
  }

  .fig {
    position: relative;
  }

  .of {
    color: var(--fg);
  }

  .absent {
    color: var(--fg-faint);
  }
</style>
