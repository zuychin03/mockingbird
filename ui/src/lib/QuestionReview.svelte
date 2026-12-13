<script>
  import QuestionList from './QuestionList.svelte';
  import Icon from '$lib/Icon.svelte';
  import Playback from '$lib/Playback.svelte';
  import AnswerClip from '$lib/AnswerClip.svelte';
  import { excerpt } from '$lib/review.js';

  let { report, sessionId, questions, onback, onoverview, focused, children, oncorrect, index = $bindable(0) } = $props();
  let tab = $state('Evidence');
  const current = $derived(questions[index]);

  const date = $derived(report.started_at && new Date(report.started_at).toLocaleDateString('en-AU', {
    day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'
  }));

  function select(n) {
    if (!focused) onoverview();
    index = n;
    window.scrollTo(0, 0);
  }
</script>

<article class="question-report workspace">
  <aside class="workspace-rail" data-surface="plum">
    <button class="back" onclick={onback}><Icon name="back" /> Interview history</button>
    <h1 class:long={report.label?.length > 30}>{report.label || 'Interview report'}</h1>
    <p class="meta">
      {#if date}{date} <span>·</span>{/if}
      {report.asked ?? questions.length} asked <span>·</span> {report.scored ?? 0} scored
    </p>
    <QuestionList {questions} {index} {focused} {onoverview} onselect={select} />
    <details>
      <summary><Icon name="export" size={14} /> Export</summary>
      <a href="/api/sessions/{sessionId}/export.html" download>HTML with recordings</a>
      <a href="/api/sessions/{sessionId}/export.html?audio=false" download>HTML without recordings</a>
      <a href="/api/sessions/{sessionId}/export.md" download>Markdown</a>
      <a href="/api/sessions/{sessionId}/export.json" download>JSON</a>
    </details>
  </aside>

  <section class="detail workspace-main">
    {#if !focused}
      {@render children()}
    {:else if current}
      <div class="head">
        <p aria-live="polite">
          Question {index + 1} of {questions.length}
          {#if current.phase}<span>·</span>{current.phase}{/if}
        </p>
        <div class="step">
          <button aria-label="Previous question" disabled={index === 0} onclick={() => select(index - 1)}>
            <Icon name="previous" />
          </button>
          <button aria-label="Next question" disabled={index === questions.length - 1} onclick={() => select(index + 1)}>
            <Icon name="next" />
          </button>
        </div>
      </div>
      <h2>{current.text || current.id}</h2>
      <div class="tabs signal-tabs" role="group" aria-label="Question details">
        {#each ['Evidence', 'Transcript', 'Delivery'] as name}
          <button aria-pressed={tab === name} onclick={() => (tab = name)}>{name}</button>
        {/each}
      </div>

      {#key current.id}
        {#if tab === 'Evidence'}
          {@const quote = excerpt(current)}
          {@const met = current.criteria.filter(c => c.met)}
          {@const missed = current.criteria.filter(c => !c.met)}
          {#if quote.text}
            <p class="your-words"><Icon name="quote" /> Your words</p>
            <blockquote class:long={quote.text.length > 210}>“{quote.text.length > 220 ? quote.text.slice(0, 220).replace(/\s+\S*$/, '') + '…' : quote.text}”</blockquote>
            {#if quote.audio}
              <AnswerClip src="/api/sessions/{sessionId}/audio/{quote.audio}" />
            {/if}
          {:else}
            <p>No excerpt available.</p>
          {/if}
          {#if current.criteria.length}
            <div class="reading">
              <div>
                <h3>Model reading</h3>
                <p>{met.length} of {current.criteria.length} criteria met.</p>
                {#if met.length}
                  <details class="criteria">
                    <summary>Supporting evidence</summary>
                    {#each met as item}
                      <p>{item.label}</p>
                      {#if item.quote && item.quote !== quote.text}<q>{item.quote}</q>{/if}
                    {/each}
                  </details>
                {/if}
              </div>
              {#if missed.length}
                <div>
                  <h3>Try next time</h3>
                  {#each missed as item}
                    <p>{item.description || item.label}</p>
                  {/each}
                </div>
              {/if}
            </div>
          {:else}
            <p class="unscored">No individual scores for this question.</p>
          {/if}
        {:else if tab === 'Transcript'}
          {#if current.duty}<p>From the job description · {current.duty}</p>{/if}
          {#each current.lines as line}
            <div class="line">
              <h3>{line.kind === 'answer' ? 'You' : 'Interviewer'}</h3>
              <p>{line.corrected ?? line.text}</p>
              {#if line.corrected}<p>Originally heard · {line.text}</p>{/if}
              {#if line.source}<p class="source">Quoting {line.source}</p>{/if}
              {#if line.audio}<AnswerClip src="/api/sessions/{sessionId}/audio/{line.audio}" />{/if}
            </div>
          {:else}
            <p>No transcript is available for this question.</p>
          {/each}
          <button class="correct" onclick={oncorrect}>Correct transcript</button>
        {:else if current.recordings.length}
          {#each current.recordings as clip, i}
            {#if clip.wpm != null}<p>Answer {i + 1} · {Math.round(clip.wpm)} words per minute</p>{/if}
          {/each}
          <Playback {sessionId} delivery={{ answers: current.recordings }} />
        {:else}
          <p>No delivery data for this question.</p>
        {/if}
      {/key}
    {:else}
      <h2>Interview overview</h2>
      <p>This report has no individual question data.</p>
      <button class="correct" onclick={onoverview}>Open overview</button>
    {/if}
  </section>
</article>

<style>
  .back, .step button, .correct, summary {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: .6rem;
    background: transparent;
    border: 0;
    padding: 0;
    color: var(--fg-quiet);
    font-weight: 500;
    cursor: pointer;
    min-height: 44px;
    border-radius: var(--r-1);
  }
  button:hover:not(:disabled), summary:hover { color: var(--fg); }
  button:disabled { cursor: default; opacity: .45; }
  p, q { color: var(--fg-quiet); }
  p > span { margin: 0 .5rem; }
  .meta { font-size: clamp(.75rem, 1vw, .875rem); }
  .head, .step { display: flex; align-items: center; gap: .75rem; }
  .head { justify-content: space-between; width: 100%; }
  .tabs button { display: inline-flex; align-items: center; }
  .your-words { display: flex; align-items: center; gap: .6rem; }
  details { margin-top: auto; }
  summary { padding: 0 1rem; color: var(--fg); border: 1px solid var(--rule-strong); }
  details a { display: block; padding-top: .75rem; color: var(--fg); }
  .detail h2 { max-width: 36ch; font-size: clamp(1.65rem, 2.3vw, 3rem); line-height: 1.2; margin: 1rem 0; }
  .step button { width: 44px; border: 1px solid var(--rule); }
  .step button:hover:not(:disabled) { border-color: var(--fg-quiet); }
  blockquote {
    margin: .875rem 0 1.5rem;
    font: 600 clamp(1.75rem, 2.6vw, 3.3rem)/1.28 var(--font-structure);
    color: var(--review-quote);
    letter-spacing: -.026em;
  }
  blockquote.long { font-size: clamp(1.25rem, 1.65vw, 1.65rem); line-height: 1.45; }
  .criteria { margin-top: .4rem; }
  .criteria summary {
    color: var(--signal);
    border: none;
    padding: 0;
    min-height: 36px;
    display: list-item;
    line-height: 36px;
  }
  .criteria q { display: block; margin-top: .3rem; font-size: .875rem; color: var(--review-quote); }
  .unscored { margin-top: 1.5rem; }
  .reading { display: grid; grid-template-columns: 1fr 1.2fr; gap: 2rem; padding-top: 1.75rem; margin-top: 1.5rem; border-top: 1px solid var(--rule); }
  .reading > :only-child { grid-column: 1 / -1; }
  .reading p, .line p { margin-top: .6rem; font-size: .9375rem; }
  .reading h3, .line h3 { font: 600 .9375rem var(--font-prose); letter-spacing: 0; }
  .line { max-width: var(--measure); margin: 1rem 0 1.5rem; }
  .line .source { margin-top: .35rem; font-size: .8125rem; color: var(--fg-faint); }
  .correct { color: var(--signal); margin-top: 1rem; }
  @media (max-width: 55rem) {
    .reading { grid-template-columns: minmax(0, 1fr); }
  }
</style>
