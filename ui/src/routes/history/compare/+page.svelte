<script>
  import Hint from '$lib/Hint.svelte';
  import { page } from '$app/state';

  import Icon from '$lib/Icon.svelte';
  import Problem from '$lib/Problem.svelte';
  import { refused, unreachable } from '$lib/problem.js';

  let data = $state(null);
  let problem = $state(null);
  let busy = $state(false);

  async function load() {
    const a = page.url.searchParams.get('a');
    const b = page.url.searchParams.get('b');
    problem = null;
    if (!a || !b) {
      problem = refused(400, 'Pick two interviews on the history page to compare them.');
      return;
    }
    busy = true;
    try {
      const res = await fetch(`/api/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
      const body = await res.json();
      if (res.ok) data = body;
      else problem = refused(res.status, body.detail);
    } catch (e) {
      problem = unreachable(e);
    }
    busy = false;
  }

  $effect(() => {
    load();
  });

  const SIDES = [
    ['a', 'Earlier'],
    ['b', 'Later']
  ];
  const when = iso => iso ? new Date(iso).toLocaleDateString('en-AU', {
    day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'
  }) + ' · ' + iso.slice(11, 16) : 'Unknown date';
  const dashes = (s) => (s || '').replace(/ -- /g, ' - ');
  const labels = $derived(Object.fromEntries((data?.criteria ?? []).map((c) => [c.name, c.label])));
  const named = (met, want) =>
    Object.entries(met ?? {})
      .filter(([, ok]) => ok === want)
      .map(([k]) => (labels[k] ?? k).toLowerCase())
      .join(', ') || 'none';
  const spoke = $derived(data && (data.delivery.a.spoken || data.delivery.b.spoken));
  const FIGURES = [
    ['spoken', 'Answers measured', (v) => v ?? 0],
    ['articulation_rate', 'Syllables per second', (v) => v ?? '-'],
    ['wpm', 'Words per minute', (v) => (v ? Math.round(v) : '-')],
    ['pause_count', 'Pauses', (v) => v ?? '-'],
    ['mid_clause_share', 'Pauses mid-clause', (v) => (v == null ? '-' : `${Math.round(v * 100)}%`)],
    ['speaking_seconds', 'Seconds speaking', (v) => (v ? Math.round(v) : '-')]
  ];
</script>

<main class="workspace">
  <aside class="workspace-rail" data-surface="plum">
    <a class="rail-back" href="/history"><Icon name="back" /> Interview history</a>
    <h1>Compare interviews</h1>
    {#if data}
      {#each SIDES as [k, name]}
        <div class="rail-section">
          <p class="rail-meta">{name} · {when(data[k].started_at)}</p>
          <h2>{data[k].label}</h2>
          <p class="meta">
            {data[k].asked} asked · {data[k].answered} answered ·
            {data[k].scored} scored
          </p>
          {#if data[k].field_label}<p class="meta">{data[k].field_label}</p>{/if}
          {#if data[k].scored_by?.mode === 'cloud'}
            <p class="meta">Scored by {data[k].scored_by.model} on {data[k].scored_by.label}</p>
          {/if}
          {#if data[k].corrected}
            <p class="meta">
              {data[k].corrected} {data[k].corrected === 1 ? 'answer' : 'answers'} corrected before scoring
            </p>
          {/if}
          <a class="open" href="/history?s={data[k].session_id}">Open report <Icon name="next" /></a>
        </div>
      {/each}
    {/if}
  </aside>
  <div class="workspace-main">
    <Problem {problem} onretry={load} />
    {#if busy}
      <p class="waiting" aria-live="polite">Preparing both reports…</p>
    {/if}
    {#if data}
      {#if data.note}<p class="plan-note">{data.note}</p>{/if}
      <section aria-labelledby="crit-head">
        <h2 class="workspace-title" id="crit-head">Scores by criterion
          <Hint label="How scores compare">Each total counts only the answers assessed for that criterion.</Hint>
        </h2>
        <table class="crit">
          <thead>
            <tr><th scope="col">Criterion</th><th scope="col">Earlier</th><th scope="col">Later</th></tr>
          </thead>
          <tbody>
            {#each data.criteria as c (c.name)}
              <tr>
                <th scope="row">{c.label}{#if c.description}<Hint label={c.label + ' details'}>{dashes(c.description)}</Hint>{/if}</th>
                {#each SIDES as [k, name]}
                  <td data-side={name}>
                    {#if c[k]}
                      <span class="marks" aria-hidden="true">
                        {#each { length: c[k].of } as _, i}<span class="tick" class:met={i < c[k].met}></span>{/each}
                      </span>
                      <span class="num count">{c[k].met}<span class="of">/{c[k].of}</span></span>
                    {:else}
                      <span class="none">not scored</span>
                    {/if}
                  </td>
                {/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </section>

      <section aria-labelledby="q-head">
        <h2 id="q-head">Questions</h2>
        {#each data.questions as q, n (n)}
          <div class="question">
            <p class="asked">{q.question}{#if q.duty}<span class="mark gen" title="Written by the model from the description"></span>{/if}</p>
            {#if q.duty}<p class="from">From the description: <span class="duty">{q.duty}</span></p>{/if}
            <div class="pair">
              {#each SIDES as [k, name]}
                <div class="side">
                  <span class="slug">{name}</span>
                  {#if !q[k]}
                    <p class="none">Not asked in this interview.</p>
                  {:else if !q[k].answers.length}
                    <p class="none">Not answered.</p>
                  {:else}
                    {#each q[k].answers as text}<p class="said">{text}</p>{/each}
                    {#if Object.keys(q[k].met).length}
                      <p class="judged">Met: {named(q[k].met, true)}</p>
                      <p class="judged">Missed: {named(q[k].met, false)}</p>
                    {/if}
                  {/if}
                </div>
              {/each}
            </div>
          </div>
        {/each}
      </section>

      {#if spoke}
        <section aria-labelledby="d-head">
          <h2 id="d-head">Delivery <Hint label="About delivery">Delivery does not affect scoring.</Hint></h2>
          <table class="crit figures">
            <thead>
              <tr><th scope="col">Measure</th><th scope="col">Earlier</th><th scope="col">Later</th></tr>
            </thead>
            <tbody>
              {#each FIGURES as [key, label, show]}
                <tr>
                  <th scope="row">{label}</th>
                  <td class="num" data-side="Earlier">{show(data.delivery.a[key])}</td>
                  <td class="num" data-side="Later">{show(data.delivery.b[key])}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </section>
      {/if}
    {/if}
  </div>
</main>

<style>
  .waiting, .plan-note { color: var(--fg-quiet); }
  .plan-note { margin-bottom: 1.5rem; }
  .rail-section h2 { font-size: 1.25rem; margin: .5rem 0; }
  .open { display: inline-flex; align-items: center; gap: .5rem; min-height: 44px; color: var(--fg); text-decoration: none; }
  .open:hover { color: var(--signal); }
  .meta { font-size: .8125rem; color: var(--fg-quiet); }
  section + section { margin-top: 2.5rem; }
  section h2 { margin-bottom: 1rem; }
  .pair {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: var(--s-5);
  }
  .crit {
    width: 100%;
    border-collapse: collapse;
  }
  .crit tr {
    border-bottom: 1px solid var(--rule);
  }
  .crit thead th {
    font-family: var(--font-structure);
    font-size: var(--step--2);
    font-weight: 600;
    color: var(--fg-faint);
    text-align: left;
    padding: 0 var(--s-4) var(--s-2) 0;
  }
  .crit tbody th {
    text-align: left;
    font-family: var(--font-structure);
    font-weight: 500;
    font-size: var(--step--1);
    padding: var(--s-3) var(--s-4) var(--s-3) 0;
  }
  .crit td {
    padding: var(--s-3) var(--s-4) var(--s-3) 0;
    white-space: nowrap;
    width: 22%;
  }
  .marks {
    display: inline-flex;
    gap: 3px;
    margin-right: var(--s-3);
    vertical-align: -2px;
  }
  .tick {
    width: 6px;
    height: 14px;
    border-radius: 1px;
    background: var(--bg-sunk);
    box-shadow: inset 0 0 0 1px var(--rule-strong);
  }
  .tick.met {
    background: var(--fg);
    box-shadow: none;
  }
  .count {
    font-size: var(--step--1);
  }
  .count .of {
    color: var(--fg-faint);
  }
  .none {
    color: var(--fg-faint);
    font-size: var(--step--1);
  }

  .question {
    padding: var(--s-4) 0;
    border-top: 1px solid var(--rule);
  }
  .question .asked {
    font-family: var(--font-structure);
    font-weight: 600;
    margin-bottom: var(--s-3);
    max-width: var(--measure);
  }
  .question .asked:has(+ .from) {
    margin-bottom: var(--s-1);
  }
  /* The plan page's "written by the model" mark and its duty caption. */
  .mark.gen {
    display: inline-block;
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--pending);
    margin-left: var(--s-2);
    vertical-align: 0.12em;
  }
  .question .from {
    margin: 0 0 var(--s-3);
    max-width: var(--measure);
    color: var(--fg-faint);
    font-size: var(--step--1);
  }
  .duty {
    font-style: italic;
    color: var(--fg-quiet);
  }
  .duty::before {
    content: '“';
  }
  .duty::after {
    content: '”';
  }
  .side .slug {
    margin-bottom: var(--s-1);
  }
  .said {
    line-height: 1.6;
  }
  .said + .said {
    margin-top: var(--s-2);
  }
  .judged {
    color: var(--fg-faint);
    font-size: var(--step--1);
    margin-top: var(--s-2);
  }
  .judged + .judged {
    margin-top: 0;
  }

  @media (max-width: 40rem) {
    .pair {
      grid-template-columns: 1fr;
      gap: var(--s-4);
    }
    .crit thead {
      display: none;
    }
    .crit tr {
      display: grid;
      grid-template-columns: 1fr 1fr;
      padding: var(--s-3) 0;
    }
    .crit tbody th {
      grid-column: 1 / -1;
      padding: 0 0 var(--s-2);
    }
    .crit td {
      width: auto;
      padding: 0;
    }
    .crit td::before {
      content: attr(data-side);
      display: block;
      font-family: var(--font-structure);
      font-size: var(--step--2);
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--fg-faint);
    }
  }
</style>
