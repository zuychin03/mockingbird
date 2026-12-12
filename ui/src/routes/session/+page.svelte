<script>
  import SignalWave from '$lib/SignalWave.svelte';
  import Icon from '$lib/Icon.svelte';
  import Problem from '$lib/Problem.svelte';
  import Header from '$lib/Header.svelte';
  import VoiceBar from '$lib/VoiceBar.svelte';
  import { set as setLive } from '$lib/live.svelte.js';
  import { refused, unreachable } from '$lib/problem.js';
  import {
    voice,
    setLive as setHandsFree,
    say,
    hush,
    toggleTalking,
    setThinking,
    loadPreferences,
    clearRecording,
    disable as voiceOff
  } from '$lib/audio/voice.svelte.js';

  let typing = $state(false);
  let transcriptOpen = $state(false);
  let session = $state(null);
  let problem = $state(null);
  let busy = $state(false);
  let lastStatus = 0;
  let answer = $state('');
  let sending = $state(null);
  let planPath = $state('');
  let showPath = $state(false);
  let elapsed = $state(0);
  let thinkingFor = $state(0);
  let confirmLeave = $state(false);
  let box = $state();
  let composer = $state();
  // Plain, not reactive: they only exist to stop the same line being spoken or the same
  // transcript being adopted twice, and making them state would re-run the effects that set
  // them.
  let spokenKey = '';
  // `voice` outlives this page, so its last transcript is already here when the page opens.
  // Taking it again put the previous interview's closing answer in front of the next one's
  // opening (27/11/2026).
  let adopted = voice.transcript?.id ?? 0;
  // What the recogniser produced for the answer in the box, before any edit (FR-31). Kept beside
  // the answer so a correction later can be measured against it; empty for typed answers.
  let heard = '';

  const PLANS = [
    {
      path: 'data/interview_reviewed.json',
      name: 'Last saved plan',
      note: ''
    },
    {
      path: 'config/interview_swe_general.json',
      name: 'Software engineering, general',
      note: 'Mid-level · 14 questions · About 1 hour'
    }
  ];

  async function call(path, options = {}) {
    busy = true;
    problem = null;
    try {
      const res = await fetch(path, {
        headers: { 'content-type': 'application/json' },
        ...options
      });
      const body = await res.json();
      lastStatus = res.status;
      if (!res.ok) {
        problem = refused(res.status, body.detail);
        return null;
      }
      return body;
    } catch (e) {
      lastStatus = 0;
      problem = unreachable(e);
      return null;
    } finally {
      busy = false;
    }
  }

  const send = (path, body) => call(path, { method: 'POST', body: JSON.stringify(body) });

  function toBottom() {
    // An explicit behavior wins over the stylesheet, so reduced motion has to be asked here.
    const behavior = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
    queueMicrotask(() => box?.scrollTo({ top: box.scrollHeight, behavior }));
  }

  function adopt(got) {
    if (!got) return false;
    session = got;
    setLive(got);
    toBottom();
    return true;
  }

  async function resume() {
    const got = await call('/api/session');
    if (got) adopt(got);
    else if (lastStatus === 404) problem = null;
  }

  async function start(path) {
    if (adopt(await send('/api/session/start', { plan_path: path }))) {
      typing = false;
      transcriptOpen = false;
      answer = '';
      heard = '';
      clearRecording();
      queueMicrotask(() => composer?.focus());
    }
  }

  async function submit() {
    const text = answer.trim();
    if (!text || busy || capturing) return;
    // Show what they said for the whole wait. Clearing the box and appending nothing left a
    // model-length silence where their answer was nowhere on screen and the placeholder was
    // back in the empty composer, which reads as having lost it.
    sending = text;
    answer = '';
    toBottom();
    setThinking(true);
    // Read, not consumed: a failed submit puts the answer back in the composer, and the
    // recording has to still be attached when they send it again.
    const audio = voice.recorded?.path ?? null;
    const got = await send('/api/session/answer', { text, audio, heard: heard || null });
    setThinking(false);
    if (got) {
      sending = null;
      heard = '';
      clearRecording();
      adopt(got);
      queueMicrotask(() => composer?.focus());
    } else {
      answer = sending;
      sending = null;
      queueMicrotask(() => composer?.focus());
    }
  }

  async function leave() {
    // Voice off first: a live-mode slice landing after this would be sent to a closed interview.
    await voiceOff();
    const got = await send('/api/session/leave', {});
    if (!got) return;
    confirmLeave = false;
    answer = '';
    heard = '';
    clearRecording();
    adopt(got);
  }

  function onKey(event) {
    // Enter sends, shift+enter is a newline. A spoken answer has no newlines in it, and this
    // page is standing in for speech.
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  }

  // What is being asked right now, separated from what has already been answered. The API
  // puts the pending line last; everything before it is the record.
  const pending = $derived.by(() => {
    if (!session || session.done) return null;
    const last = session.turns.at(-1);
    return last?.who === 'interviewer' ? last.text : null;
  });
  const record = $derived(
    !session ? [] : pending ? session.turns.slice(0, -1) : session.turns
  );
  const running = $derived(!!session && !session.done);
  const capturing = $derived(['listening', 'tail', 'reading'].includes(voice.phase));
  const composing = $derived(typing || !!answer || !!voice.recorded);

  function toggleTyping() {
    if (answer || voice.recorded) {
      composer?.focus();
      return;
    }
    if (typing) {
      typing = false;
      return;
    }
    if (voice.phase !== 'off' && voice.live) setHandsFree(false);
    if (voice.phase === 'listening') toggleTalking();
    typing = true;
    queueMicrotask(() => composer?.focus());
  }

  function reader(s) {
    const p = s.provider;
    if (p.mode !== 'cloud') return 'Local mode';
    let line = `Read by ${p.model} on ${p.label}${p.measured ? '' : ' (unmeasured)'}`;
    const u = s.usage || {};
    if (u.calls) {
      const tokens = (u.prompt_tokens || 0) + (u.completion_tokens || 0);
      line += ` / ${tokens.toLocaleString()} tokens`;
      if (u.cost_usd === 0) line += ', free';
      else if (u.cost_usd) line += `, US$${u.cost_usd.toFixed(4)}`;
    }
    return line;
  }

  function clock(secs) {
    const m = Math.floor(secs / 60);
    return `${String(m).padStart(2, '0')}:${String(Math.floor(secs % 60)).padStart(2, '0')}`;
  }

  $effect(() => {
    resume();
  });

  $effect(() => {
    loadPreferences();
  });

  // Teardown on its own, with nothing reactive in it. Sharing an effect with anything that
  // reads state means a later edit turns a caption toggle into "voice switches itself off".
  $effect(() => () => voiceOff());

  // Everything the interviewer has said since the candidate last spoke. Closing a question puts
  // its acknowledgement and the next question in two turns, and speaking only the last left the
  // acknowledgement on screen and silent. Joined, because `say` replaces whatever is playing.
  function unspoken(s) {
    const lines = [];
    for (let i = s.turns.length - 1; i >= 0 && s.turns[i].who === 'interviewer'; i--)
      lines.unshift(s.turns[i].text);
    const text = lines.join(' ');
    return { text, key: `${s.turns.length}:${text}` };
  }

  // Keyed on the turn count as well as the text, because a probe and a reask both keep the
  // question number and are different lines.
  $effect(() => {
    if (!session) return;
    const { text, key } = unspoken(session);
    if (!text || key === spokenKey) return;
    // A finished interview's last line is spoken only as it arrives, never replayed by switching
    // voice on later or reopening the page.
    if (voice.phase === 'off') {
      if (session.done) spokenKey = key;
      return;
    }
    spokenKey = key;
    say(text, { awaitAnswer: !session.done });
  });

  // A recognised answer lands in the composer rather than being sent: 12.6 makes correcting
  // the transcript before scoring a fairness requirement, because unedited ASR scores its own
  // accent bias rather than the person. Live mode is the opt-in exception (FR-26) and says so
  // where it is switched on: it sends what was heard, and noise it declined to send is not
  // left behind in the box either.
  $effect(() => {
    const got = voice.transcript;
    if (!got || got.id === adopted) return;
    adopted = got.id;
    if (!got.text || (got.live && !got.send)) return;
    answer = answer.trim() ? answer.trim() + ' ' + got.text : got.text;
    heard = heard ? heard + ' ' + got.text : got.text;
    if (!got.send) {
      queueMicrotask(() => composer?.focus());
    } else if (busy) {
      // Something else holds the page. Left in the box it can still be sent; dropped it is gone.
      setThinking(false);
    } else {
      submit();
    }
  });

  // A box cleared by hand starts a new answer; what was heard for the old one no longer applies.
  $effect(() => {
    if (!answer.trim() && !sending) heard = '';
  });

  // 12.8: Space talks, Esc stops the interviewer. Space is only ours when the caret is not in
  // a field and the focus is not on a button, or it would swallow the composer's spacebar and
  // every button's activation.
  $effect(() => {
    function onGlobalKey(e) {
      if (e.key === 'Escape' && !document.querySelector('[popover]:popover-open')) return hush();
      if (busy || !running || e.code !== 'Space' || voice.phase === 'off' || e.repeat) return;
      const el = e.target;
      if (el === box || el?.isContentEditable || ['TEXTAREA', 'INPUT', 'BUTTON', 'A', 'SELECT', 'SUMMARY'].includes(el?.tagName))
        return;
      e.preventDefault();
      toggleTalking();
    }
    window.addEventListener('keydown', onGlobalKey);
    return () => window.removeEventListener('keydown', onGlobalKey);
  });

  $effect(() => {
    if (!sending) return;
    const began = Date.now();
    const tick = () => (thinkingFor = (Date.now() - began) / 1000);
    tick();
    const id = setInterval(tick, 250);
    return () => clearInterval(id);
  });

  $effect(() => {
    if (!session || session.done || !session.started_at) return;
    const began = Date.parse(session.started_at);
    if (Number.isNaN(began)) return;
    const tick = () => (elapsed = Math.max(0, (Date.now() - began) / 1000));
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  });
</script>

<Header {running}>
  {#if session?.provider}
    <span class="reader">{#if session.provider.mode === 'local'}<Icon name="lock" size={14} />{/if}{reader(session)}</span>
  {/if}
  {#if running}
    {#if session.started_at}
      <span class="num time"><Icon name="clock" size={15} />{clock(elapsed)}</span>
    {/if}
    <button class="leave" aria-expanded={confirmLeave} disabled={busy || !!sending}
      onclick={() => (confirmLeave = !confirmLeave)}>Leave</button>
  {/if}
</Header>

<main class:running class:finished={session?.done} class:compact={composing || transcriptOpen || !!sending}>
  {#if !session}
    <div class="door">
      <div class="door-title">
        <h1>Start an interview</h1>
        <p class="lede">Choose a plan or <a href="/">create your own</a>.</p>
        <div class="illustration"><SignalWave speaker="interviewer" /></div>
      </div>
      <div class="options">
      <Problem {problem} onretry={resume} />
      <h2>Standard plans</h2>
      <div class="plans">
        {#each PLANS as p}
          <button class="plan" disabled={busy} onclick={() => start(p.path)}>
            <span class="plan-name">{p.name}</span>
            {#if p.note}<span class="plan-note">{p.note}</span>{/if}
            <Icon name="next" />
          </button>
        {/each}
      </div>

      <button class="ghost" onclick={() => (showPath = !showPath)}>
        {showPath ? 'Hide file path' : 'Use a plan file'}
      </button>
      {#if showPath}
        <div class="other">
          <input bind:value={planPath} placeholder="path/to/plan.json" spellcheck="false"
            aria-label="Path to a plan file" />
          <button class="go" disabled={busy || !planPath.trim()} onclick={() => start(planPath.trim())}>
            Start
          </button>
        </div>
      {/if}
      </div>
    </div>
  {:else}
    {#if confirmLeave && !session.done}
      <div class="leaving" role="group" aria-label="Leave the interview">
        <p>
          Leave this interview? Your answers stay in History. You won’t be able to resume.
        </p>
        <div class="leaving-actions">
          <button class="go" disabled={busy || !!sending} onclick={leave}>Leave interview</button>
          <button class="ghost" onclick={() => (confirmLeave = false)}>Keep going</button>
        </div>
      </div>
    {/if}
    {#if transcriptOpen || sending || session.done}
      <!-- svelte-ignore a11y_no_noninteractive_tabindex (The scrollable transcript needs keyboard focus.) -->
      <div
        class="record"
        bind:this={box}
        role="log"
        tabindex="0"
        aria-label="Interview transcript"
      >
        {#each record as turn, i (i)}
          <div class="turn {turn.who}">
            <span class="who">{turn.who === 'interviewer' ? 'Interviewer' : 'You'}</span>
            <p>{turn.text}</p>
          </div>
        {/each}

        {#if sending}
          <div class="turn candidate awaiting">
            <span class="who">You</span>
            <p>{sending}</p>
            <p class="thinking" aria-live="polite">
              <span class="sweep"><span></span></span>
              Considering your answer <span class="num">{thinkingFor.toFixed(0)}s</span>
            </p>
          </div>
        {/if}

        {#if record.length === 0 && !sending}
          <p class="empty">The interview starts here.</p>
        {/if}
      </div>
    {/if}

    {#if session.done}
      <div class="closed">
        {#if session.status === 'left'}
          <h1>Interview ended</h1>
          <p><a href="/history">View history</a></p>
        {:else}
          <h1>Interview complete</h1>
          <p>
            {#if session.session_id}
              <a class="review-link" href="/history?s={encodeURIComponent(session.session_id)}">Review this interview <Icon name="next" /></a>
            {:else}
              <a href="/history">View history</a>
            {/if}
          </p>
        {/if}
        <Problem {problem} />
        <div class="again">
          <h2>Start another</h2>
          <div class="plans">
            {#each PLANS as p}
              <button class="plan" disabled={busy} onclick={() => start(p.path)}>
                <span class="plan-name">{p.name}</span>
                {#if p.note}<span class="plan-note">{p.note}</span>{/if}
                <Icon name="next" />
              </button>
            {/each}
          </div>
        </div>
      </div>
    {:else}
      <Problem {problem} />
      <div class="stage">
        <div class="prompt">
          <div class="position">
            <div class="ticks" aria-hidden="true">
              {#each Array(session.question_total) as _, i}
                <i class:past={i + 1 < session.question_number} class:current={i + 1 === session.question_number}></i>
              {/each}
            </div>
            Question {session.question_number} of {session.question_total}
          </div>
          <h1 class="asking" class:long={pending?.length > 140} aria-live="polite">{pending ?? ''}</h1>
          {#if voice.phase !== 'off' && pending}
            <button class="ghost hear" disabled={busy || !['idle', 'speaking'].includes(voice.phase)}
              onclick={() => say(pending)}><Icon name="sound" /> Hear question</button>
          {/if}
        </div>
        <VoiceBar {busy} {pending}>
          {#snippet transcript()}
            <button class="ghost toggle" aria-expanded={transcriptOpen} disabled={!!sending}
              onclick={() => {
                transcriptOpen = !transcriptOpen;
                if (transcriptOpen) toBottom();
              }}>
              <Icon name="transcript" size={18} /> Transcript
            </button>
          {/snippet}
          {#snippet keyboard()}
            <button class="ghost toggle type" disabled={!!sending}
              aria-expanded={composing} onclick={toggleTyping}>
              <Icon name="keyboard" size={18} /> {answer || voice.recorded ? 'Edit answer' : typing ? 'Hide keyboard' : 'Type instead'}
            </button>
          {/snippet}
        </VoiceBar>
      </div>
      {#if composing && !sending}
        <div class="composer">
          <textarea
            bind:this={composer}
            bind:value={answer}
            onkeydown={onKey}
            rows="3"
            readonly={busy}
            aria-label="Your answer"
            placeholder={busy ? '' : 'Type your answer'}
          ></textarea>
          <div class="send">
            <span class="keyhint">
              <b>Enter</b> to send · <b>Shift + Enter</b> for a new line
            </span>
            <button class="go" disabled={busy || capturing || !answer.trim()} onclick={submit}>
              {busy ? 'Sending' : 'Send'}
            </button>
          </div>
        </div>
      {/if}
    {/if}
  {/if}
</main>

<style>
  main { min-height: calc(100dvh - var(--strip-h, 80px)); }
  main.running { display: flex; flex-direction: column; padding: 0 5vw; }
  .door, main.finished {
    display: grid;
    grid-template-columns: minmax(0, .85fr) minmax(0, 1.15fr);
    align-items: center;
    gap: 8vw;
    padding: 3rem 5vw;
    min-height: inherit;
  }
  main.finished { min-height: calc(100dvh - var(--strip-h, 80px)); }
  .door h1, .closed h1 { font-size: clamp(2.5rem, 4.35vw, 5.5rem); line-height: 1.08; }
  .illustration { height: clamp(10rem, 26vh, 20rem); margin: 1.5rem -3vw 0 -5vw; }
  .lede { color: var(--fg-quiet); margin-top: 1rem; }
  .lede a { color: var(--signal); }
  .plans { margin: 1.25rem 0; border-top: 1px solid var(--rule-strong); }
  .plans .plan {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: .25rem;
    width: 100%;
    text-align: left;
    background: transparent;
    border: none;
    border-radius: 0;
    border-bottom: 1px solid var(--rule);
    padding: 1.4rem .25rem;
  }
  .plan :global(svg) { grid-column: 2; grid-row: 1 / 3; color: var(--signal); }
  .plans .plan:hover:not(:disabled) { background: var(--bg-raised); }
  .plan:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }
  .plan-name {
    font-family: var(--font-structure);
    font-weight: 600;
    font-size: var(--step-1);
    color: var(--fg);
  }
  .plan-note {
    color: var(--fg-quiet);
    font-size: var(--step--1);
  }

  .other {
    display: flex;
    gap: var(--s-2);
    margin-top: var(--s-3);
    max-width: 32rem;
  }
  .other input {
    font-family: var(--font-data);
    font-size: var(--step--1);
  }

  button {
    font-family: var(--font-structure);
    font-size: var(--step--1);
    font-weight: 500;
    background: transparent;
    color: var(--fg);
    border: 1px solid var(--rule-strong);
    border-radius: var(--r-1);
    padding: 10px 14px;
    min-height: 44px;
    cursor: pointer;
    transition: border-color 140ms var(--ease), background 140ms var(--ease);
  }
  button:disabled {
    opacity: 0.45;
    cursor: not-allowed;
  }
  .go {
    background: var(--signal-fill);
    border-color: var(--signal-fill);
    color: var(--signal-fill-ink);
    font-weight: 600;
    white-space: nowrap;
  }
  .go:hover:not(:disabled) {
    background: var(--signal-fill-hover);
    border-color: var(--signal-fill-hover);
  }
  .ghost {
    border-color: transparent;
    color: var(--fg-quiet);
  }
  .ghost:hover {
    color: var(--fg);
    border-color: var(--rule-strong);
  }

  .reader { display: inline-flex; align-items: center; gap: .5rem; max-width: 24rem; text-align: right; font-size: .8125rem; }
  .time { display: inline-flex; gap: .6rem; align-items: center; }
  .leave:hover { border-color: var(--fg); }
  .leaving {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--s-4);
    padding: var(--s-3) var(--s-4);
    border: 1px solid var(--rule-strong);
    border-top: 0;
    background: var(--bg-raised);
    flex: none;
  }
  .leaving p {
    color: var(--fg-quiet);
    font-size: var(--step--1);
    max-width: var(--measure);
  }
  .leaving-actions {
    display: flex;
    gap: var(--s-2);
    flex: none;
  }

  .record {
    flex: none;
    max-height: 45vh;
    overflow-wrap: anywhere;
    overflow-y: auto;
    margin-top: var(--s-3);
    padding: var(--s-5) var(--s-5) var(--s-4);
    background: color-mix(in srgb, var(--bg-sunk) 64%, transparent);
    border: 1px solid var(--rule);
    display: flex;
    flex-direction: column;
    gap: var(--s-5);
  }
  .running .record { max-height: clamp(7rem, 19vh, 14rem); }
  .empty {
    color: var(--fg-faint);
    font-size: var(--step--1);
  }

  .turn .who { display: block; font: 600 .875rem var(--font-structure); color: var(--signal); margin-bottom: .5rem; }
  .turn.interviewer .who { color: var(--interviewer-rose-gold); }
  .turn p {
    white-space: pre-wrap;
    max-width: var(--measure);
  }
  .turn.interviewer p {
    color: var(--fg-quiet);
  }
  .turn.candidate {
    padding: var(--s-3) var(--s-4);
    border-left: 1px solid var(--rule-strong);
    background: color-mix(in srgb, var(--bg-raised) 56%, transparent);
  }
  .turn.candidate p {
    color: var(--fg);
  }
  .turn.awaiting {
    border-left-color: var(--signal);
  }
  .thinking {
    display: flex;
    align-items: center;
    gap: var(--s-3);
    color: var(--fg-quiet);
    font-size: var(--step--1);
    margin-top: var(--s-3);
  }
  .sweep {
    display: block;
    flex: none;
    width: 3rem;
    height: 2px;
    background: var(--rule);
    overflow: hidden;
  }
  .sweep span {
    display: block;
    height: 100%;
    width: 40%;
    background: var(--signal);
    animation: sweep 1.5s var(--ease) infinite;
  }
  @keyframes sweep {
    from {
      transform: translateX(-100%);
    }
    to {
      transform: translateX(300%);
    }
  }

  .stage {
    flex: 1;
    display: grid;
    grid-template-columns: 49% 45%;
    justify-content: space-between;
    grid-template-rows: 1fr auto;
    align-items: center;
  }
  .position, .ticks, .hear, .toggle { display: flex; align-items: center; gap: .6rem; }
  .position { color: var(--fg-quiet); font-size: .875rem; gap: 1rem; }
  .ticks { width: 7.5rem; gap: 3px; }
  .ticks i { height: 4px; background: var(--rule); flex: 1; border-radius: 2px; }
  .ticks .past { background: var(--rule-strong); }
  .ticks .current { background: var(--signal); }
  .prompt { padding-block: 2rem; min-width: 0; }
  .asking {
    margin: 1.5rem 0;
    font-size: clamp(2.25rem, min(4.35vw, 7.3vh), 5rem);
    line-height: 1.11;
    overflow-wrap: anywhere;
  }
  .asking.long { font-size: clamp(1.75rem, 3vw, 3rem); }
  .compact .stage :global(.monitor .art) { height: 17vh; }
  .compact .prompt { padding-block: .75rem; }
  .compact .asking { font-size: clamp(1.5rem, min(2.5vw, 3.8vh), 2.6rem); margin-block: .75rem; }
  .compact .stage :global(.dock) { padding-block: .9rem; }
  .hear, .toggle { font-family: var(--font-prose); font-size: .875rem; }
  .hear { margin-left: -.875rem; }
  .toggle { justify-self: start; }
  .type { justify-self: end; }
  .composer { padding-bottom: 1rem; }
  .composer textarea {
    resize: none;
    min-height: 5.5rem;
    font-size: var(--step-1);
    line-height: 1.5;
  }
  .send {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--s-4);
    margin-top: var(--s-3);
  }
  .keyhint {
    color: var(--fg-faint);
    font-size: var(--step--1);
  }
  .keyhint b {
    font-weight: 500;
    color: var(--fg-quiet);
  }

  .finished .record {
    grid-column: 2;
    grid-row: 1;
    max-height: calc(100dvh - var(--strip-h) - 6rem);
    border: none;
    border-left: 1px solid var(--rule);
    background: transparent;
    padding: 0 2.5rem;
  }
  .closed { grid-column: 1; grid-row: 1; }
  .closed p { margin-top: 1.5rem; }
  .closed a { color: var(--signal); }
  .closed .review-link {
    display: inline-flex;
    align-items: center;
    gap: .75rem;
    padding: .8rem 1.25rem;
    color: var(--signal-fill-ink);
    background: var(--signal-fill);
    border-radius: var(--r-1);
    font-weight: 600;
    text-decoration: none;
  }
  .again { margin-top: 2.5rem; }
  .again h2 { font-size: 1.125rem; }
  @media (max-width: 55rem) {
    .door, main.finished { display: flex; flex-direction: column; align-items: stretch; }
    .closed { order: -1; }
  }

  @media (max-width: 40rem) {
    main.running {
      padding: var(--s-3) var(--s-4) var(--s-4);
    }
    .record {
      padding-inline: var(--s-3);
    }
    .send {
      flex-direction: column-reverse;
      align-items: stretch;
      gap: var(--s-2);
    }
    .send .go {
      width: 100%;
    }
    .leaving {
      flex-direction: column;
      align-items: stretch;
      gap: var(--s-3);
    }
    .leaving-actions .go {
      flex: 1;
    }
    .keyhint {
      text-align: center;
    }
  }
  @media (max-width: 48rem) {
    .stage { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto 1fr auto; }
    .reader { max-width: 44vw; font-size: .75rem; }
    .prompt { padding-bottom: 0; }
    .asking { font-size: 2rem; }
    .toggle { padding-inline: .25rem; }
  }
</style>
