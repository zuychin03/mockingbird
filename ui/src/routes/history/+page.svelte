<script>
  import AnswerClip from '$lib/AnswerClip.svelte';
  import QuestionList from '$lib/QuestionList.svelte';
  import { correctionGroups, reviewQuestions, initialQuestion } from '$lib/review.js';
  import Hint from '$lib/Hint.svelte';
  import { page } from '$app/state';
  import { goto, replaceState } from '$app/navigation';

  import { live } from '$lib/live.svelte.js';
  import QuestionReview from '$lib/QuestionReview.svelte';
  import Icon from '$lib/Icon.svelte';
  import Playback from '$lib/Playback.svelte';
  import Problem from '$lib/Problem.svelte';
  import Progress from '$lib/Progress.svelte';
  import { refused, unreachable } from '$lib/problem.js';

  let sessions = $state([]);
  let report = $state(null);
  let problem = $state(null);
  let busy = $state(false);
  let opened = $state('');
  let focused = $state(true);
  let index = $state(0);
  const questions = $derived(report ? reviewQuestions(report, transcript?.lines) : []);
  const chooser = $derived(page.url.searchParams.has('reports'));
  const selected = $derived(sessions.find(s => s.session_id === opened));
  const scored = $derived(new Set(progress?.sessions?.map(s => s.session_id)));
  let scores = $state(false);
  let reviewIndex = $state(0);

  function selectAnswer(n) {
    reviewIndex = n;
    window.scrollTo(0, 0);
  }

  function showQuestions(on) {
    focused = on;
    view = 'report';
    window.scrollTo(0, 0);
  }

  async function openReport(id, got) {
    const lines = transcript?.session_id === id ? transcript : await call(`/api/sessions/${id}/transcript`);
    if (opened !== id) return;
    transcript = lines;
    live.reportId = id;
    report = got;
    index = initialQuestion(questions);
    showQuestions(true);
    if (!scored.has(id)) progress = await call('/api/progress');
  }

  async function readExamples(id) {
    const result = await call(`/api/sessions/${id}/examples`);
    if (opened === id) examplesView = result;
  }
  let showAbandoned = $state(false);
  let storage = $state(null);
  let progress = $state(null);
  let arming = $state('');
  let wiping = $state('');

  const LIMIT = 50;

  // Reconfirm before switching a local interview to a cloud model.
  let offer = $state('');
  let confirmSwitch = $state(false);
  let lastStatus = 0;

  async function call(path, init) {
    problem = null;
    try {
      const res = await fetch(path, init);
      lastStatus = res.status;
      const body = await res.json();
      if (!res.ok) {
        problem = refused(res.status, body.detail);
        return null;
      }
      return body;
    } catch (e) {
      problem = unreachable(e);
      return null;
    }
  }

  async function load() {
    const got = await call(`/api/sessions?limit=${LIMIT}`);
    if (got) sessions = got;
    storage = await call('/api/storage');
    progress = await call('/api/progress');
  }

  async function wipe(id) {
    if (arming !== id) {
      arming = id;
      return;
    }
    arming = '';
    wiping = id;
    const gone = await call(`/api/sessions/${id}`, { method: 'DELETE' });
    wiping = '';
    if (gone) {
      if (live.reportId === id) live.reportId = null;
      if (opened === id) close();
      await load();
    }
  }

  function openSession(id) {
    if (picking) return pick(id);
    if (opened === id) return build(id);
    return goto('/history?s=' + encodeURIComponent(id), { replaceState: true });
  }

  async function build(id) {
    busy = true;
    opened = id;
    reviewIndex = 0;
    report = null;
    view = 'report';
    expanded = null;
    // A deep link can open before the router is ready for a history write.
    if (page.url.searchParams.get('s') !== id) replaceState(`?s=${id}`, {});
    offer = '';
    confirmSwitch = false;
    review = null;
    examplesView = null;
    confirmExamples = false;
    const check = await call(`/api/sessions/${id}/corrections`);
    if (opened !== id) return;
    if (!check) {
      busy = false;
      return;
    }
    if (check.spoken && !check.reviewed && !check.report_cached && check.editable) {
      const lines = await call(`/api/sessions/${id}/transcript`);
      if (opened !== id) return;
      transcript = lines;
      review = check;
      busy = false;
      return;
    }
    const got = await call(`/api/sessions/${id}/report`);
    if (opened !== id) return;
    if (got) await openReport(id, got);
    else if (lastStatus === 503 && storage?.answers_leave) offer = id;
    if (opened !== id) return;
    busy = false;
    if (got) await readExamples(id);
  }

  let examplesView = $state(null);
  let writing = $state(false);
  let confirmExamples = $state(false);

  async function writeExamples(id) {
    const switching = examplesView?.offer?.switching;
    if (switching && !confirmExamples) {
      confirmExamples = true;
      return;
    }
    confirmExamples = false;
    writing = true;
    const got = await call(`/api/sessions/${id}/examples${switching ? '?ack=true' : ''}`, {
      method: 'POST'
    });
    writing = false;
    if (got && opened === id) examplesView = got;
  }

  // Brackets mark a fact only the candidate knows, which the model was told to leave open.
  const pieces = (text) =>
    text
      .split(/(\[[^\]]+\])/)
      .filter(Boolean)
      .map((t) => ({ t, gap: /^\[.*\]$/.test(t) }));

  let picking = $state(false);
  let picked = $state([]);

  function pick(id) {
    picked = picked.includes(id) ? picked.filter((x) => x !== id) : [...picked.slice(-1), id];
  }

  function stopPicking() {
    picking = false;
    picked = [];
  }

  let review = $state(null);
  let saving = $state(false);

  async function correct(id) {
    const got = await call(`/api/sessions/${id}/corrections`);
    if (got && id === opened) {
      review = got;
      selectAnswer(Math.max(0, reviewGroups.findIndex(group => group.id === questions[index]?.id)));
      report = null;
    }
  }

  async function saveCorrections(id) {
    saving = true;
    const got = await call(`/api/sessions/${id}/corrections`, {
      method: 'PUT',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        answers: review.answers.map((a) => ({ question_id: a.question_id, index: a.index, text: a.text }))
      })
    });
    saving = false;
    if (got && id === opened) {
      review = null;
      transcript = null;
      await build(id);
    }
  }

  const reviewGroups = $derived(correctionGroups(review?.answers ?? [], transcript?.lines));

  async function scoreWithCurrent(id) {
    if (!confirmSwitch) {
      confirmSwitch = true;
      return;
    }
    confirmSwitch = false;
    busy = true;
    const got = await call(`/api/sessions/${id}/report?provider=current&ack=true`);
    if (opened !== id) return;
    if (got) {
      await openReport(id, got);
      offer = '';
    }
    if (opened !== id) return;
    busy = false;
    if (got) await readExamples(id);
  }

  function retry() {
    if (opened) build(opened);
    else load();
  }

  function resetReport() {
    busy = false;
    report = null;
    transcript = null;
    offer = '';
    problem = null;
    view = 'report';
    review = null;
    examplesView = null;
    opened = '';
  }

  function close() {
    goto('/history', { replaceState: true });
  }

  const day = (iso) => iso ? new Date(iso).toLocaleDateString('en-AU', {
    day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'
  }) : 'Unknown date';
  const at = (iso) => (iso ? iso.slice(11, 16) : '--:--');
  const finished = (s) => s.status === 'complete';
  const size = (n) =>
    n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : `${Math.max(1, Math.round(n / 1e6))} MB`;

  const shownSessions = $derived(showAbandoned ? sessions : sessions.filter(finished));
  const abandoned = $derived(sessions.length - sessions.filter(finished).length);
  const days = $derived.by(() => {
    const out = [];
    for (const s of shownSessions) {
      const d = day(s.started_at);
      if (!out.length || out.at(-1).day !== d) out.push({ day: d, rows: [] });
      out.at(-1).rows.push(s);
    }
    return out;
  });

  const shown = $derived(report?.structure?.sections ?? []);
  const signoff = $derived(report?.structure?.signoff ?? []);

  const written = $derived(new Set((report?.about?.generated ?? []).map((g) => g.question_id)));

  let jd = $state(null);
  async function readJd(e) {
    if (!e.currentTarget.open || jd?.id === opened) return;
    const id = opened;
    const got = await call(`/api/sessions/${id}/job-description`);
    if (got) jd = { id, text: got.text };
  }

  let view = $state('report');
  let transcript = $state(null);
  async function showTranscript() {
    view = 'transcript';
    if (transcript?.session_id === opened) return;
    const got = await call(`/api/sessions/${opened}/transcript`);
    if (got && opened === got.session_id) transcript = got;
  }
  // As stored (UTC), like the rows' times.
  const clock = (iso) => (iso ? iso.slice(11, 19) : '--:--:--');

  const rubric = $derived(
    [...(report?.rubric ?? [])].sort(
      (a, b) => a.met / (a.of || 1) - b.met / (b.of || 1) || a.name.localeCompare(b.name)
    )
  );

  const title = (s) => s.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
  const dashes = (s) => s.replace(/ -- /g, ' - ');

  const detailed = (c) => Array.isArray(c.evidence) && c.evidence.length > 0;
  const heading = (c) => (detailed(c) && c.label ? c.label : title(c.name));

  let expanded = $state(null);
  const toggle = (name) => (expanded = expanded === name ? null : name);

  function says(e) {
    if (e.quote) return null;
    return e.met ? 'Detected without a quote.' : 'Not found in this answer.';
  }

  const isRubric = (s) => rubric.length > 0 && s.blocks.some((b) => b.kind === 'rubric');

  $effect(() => {
    load();
  });

  $effect(() => {
    const want = page.url.searchParams.get('s');
    if ((chooser || want) && picking) stopPicking();
    if (chooser || want) scores = false;
    if (want === (opened || null)) return;
    if (opened) resetReport();
    if (want) build(want);
  });
</script>

<main>
  {#if !report}
    <div class="workspace">
      <aside class="workspace-rail" data-surface="plum">
        {#if opened || chooser}
          <button class="rail-back" onclick={close}><Icon name="back" /> Interview history</button>
        {/if}
        {#if opened}
          <h1 class:long={selected?.label?.length > 30}>{selected?.label || 'Interview report'}</h1>
          {#if selected}
            <p class="rail-meta">{day(selected.started_at)} · {selected.questions} questions</p>
          {/if}
          {#if reviewGroups.length}
            <QuestionList questions={reviewGroups} index={reviewIndex} onselect={selectAnswer} />
          {/if}
        {:else}
          <h1>{chooser ? 'Reports' : 'Interview history'}</h1>
          {#if storage}
            <p class="rail-meta">{storage.sessions} interviews · {storage.recordings} recordings</p>
          {/if}
          {#if chooser}
            {#if scored.size}
              <div class="rail-section">
                <h2>Scored interviews</h2>
                {#each [...progress.sessions].reverse() as item (item.session_id)}
                  <button class="rail-link" onclick={() => openSession(item.session_id)}>
                    <span class="name">{day(item.started_at)} · {at(item.started_at)}</span>
                    <Icon name="next" size={13} />
                  </button>
                {/each}
              </div>
            {/if}
          {:else}
            <div class="rail-section">
              <button class="rail-link" aria-current={!scores ? 'page' : undefined} onclick={() => { scores = false; window.scrollTo(0, 0); }}>
                Recent interviews <Icon name="next" size={13} />
              </button>
              <button class="rail-link" aria-current={scores ? 'page' : undefined} onclick={() => { scores = true; stopPicking(); window.scrollTo(0, 0); }}>
                Scores by criterion <Icon name="next" size={13} />
              </button>
            </div>
          {/if}
        {/if}
        {#if storage}
          <div class="rail-end">
            <p class="rail-meta">
              {storage.served_remotely ? 'Stored on the server' : 'Stored locally'} · {size(storage.bytes)}
              <Hint label="Storage details">
                {storage.path}
                <br />Each interview stores its own job description and role notes, if supplied.
              </Hint>
            </p>
            {#if storage.answers_leave}
              <p class="rail-meta">Questions and answers go to <b>{storage.provider.host}</b>. Asking a closing question also sends your role notes.</p>
            {/if}
          </div>
        {/if}
      </aside>
      <div class="workspace-main">
        <Problem {problem} onretry={retry} />
        {#if offer && offer === opened && !report}
          <div class="offer">
            <p>
              The local model is offline. Scoring with {storage.provider.vendor} sends your answers to
              <code class="where">{storage.provider.host}</code>.
            </p>
            <button class="toggle" class:armed={confirmSwitch} disabled={busy}
              onclick={() => scoreWithCurrent(offer)} onblur={() => (confirmSwitch = false)}>
              {confirmSwitch ? `Send to ${storage.provider.vendor} and score` : `Score with ${storage.provider.vendor} instead`}
            </button>
          </div>
        {/if}

        {#if busy}
          <div class="waiting" role="status">
            <span class="sweep"><span></span></span>
            Preparing your report…
          </div>
        {:else if review && opened}
          <section class="review" aria-labelledby="review-head">
            <div class="review-top">
              <h2 id="review-head">Check your transcript
                <Hint label="How corrections work">Edit any misheard words before scoring. The original transcript is kept.</Hint>
              </h2>
              {#if reviewGroups.length}
                <div class="step">
                  <button aria-label="Previous question" disabled={!reviewIndex} onclick={() => selectAnswer(reviewIndex - 1)}><Icon name="previous" /></button>
                  <button aria-label="Next question" disabled={reviewIndex >= reviewGroups.length - 1} onclick={() => selectAnswer(reviewIndex + 1)}><Icon name="next" /></button>
                </div>
              {/if}
            </div>
            {#if reviewGroups[reviewIndex]}
              {@const g = reviewGroups[reviewIndex]}
              <div class="review-q">
                <p class="note" aria-live="polite">Question {reviewIndex + 1} of {reviewGroups.length}{g.phase ? ' · ' + g.phase : ''}</p>
                <p class="review-question">{g.text}</p>
                {#each g.answers as a (g.id + ':' + a.index)}
                  {@const prompt = g.prompts[a.index - 1]}
                  <div class="review-a">
                    {#if a.index > 0}<h3>{prompt || 'Follow-up ' + a.index}</h3>{/if}
                    {#if a.audio}
                      <AnswerClip src="/api/sessions/{opened}/audio/{a.audio}" />
                    {/if}
                    <textarea bind:value={a.text} rows="3" aria-label="Answer to: {prompt || g.text}"
                      disabled={saving || !review.editable}></textarea>
                    {#if a.heard && a.heard.trim() !== a.original.trim()}
                      <p class="was">Heard · {a.heard}</p>
                    {/if}
                    {#if a.text.trim() !== a.original.trim()}
                      <p class="was">Original · {a.original}</p>
                    {/if}
                  </div>
                {/each}
              </div>
            {:else}
              <p class="note">No spoken answers.</p>
            {/if}
            <div class="review-actions">
              <button class="go" disabled={saving || !review.editable} onclick={() => saveCorrections(opened)}>
                {saving ? 'Saving…' : reviewGroups.length > 1 ? 'Score all answers' : 'Score these answers'}
              </button>
              {#if !review.editable}<span class="note">This interview is still running.</span>{/if}
            </div>
          </section>
        {:else if opened}
          {#if !problem && !offer}<p class="note">Report unavailable.</p>{/if}
        {:else if scores && !chooser}
          <Progress {progress} />
        {:else}
          <div class="pickbar">
            <h2 class="workspace-title">{chooser ? 'Choose an interview' : 'Recent interviews'}
              <Hint label="About reports">Opening an unscored interview starts a review. Scoring can take a minute.</Hint>
            </h2>
            {#if !chooser}
              <div class="pick-actions">
              {#if picking}
                <span class="note" aria-live="polite">
                  {picked.length === 2
                    ? 'Two picked.'
                    : `Pick ${2 - picked.length} ${picked.length ? 'more interview' : 'interviews'} to compare.`}
                </span>
                <button class="toggle" disabled={picked.length < 2}
                  onclick={() => goto(`/history/compare?a=${picked[0]}&b=${picked[1]}`)}>Compare</button>
                <button class="toggle" onclick={stopPicking}>Cancel</button>
              {:else if sessions.filter(finished).length > 1}
                <button class="toggle" onclick={() => (picking = true)} disabled={busy}>Compare two</button>
              {/if}
              </div>
            {/if}
          </div>
          {#if !sessions.length}
            <p class="empty">No interviews yet. <a href="/session">Start an interview</a></p>
          {/if}
          {#each days as group (group.day)}
            <section class="day" aria-label="Interviews on {group.day}">
              <h2 class="slug">{group.day}</h2>
              {#each group.rows as s (s.session_id)}
                <div class="tape">
                  <button
                    class="tape-row"
                    class:picked={picking && picked.includes(s.session_id)}
                    aria-pressed={picking ? picked.includes(s.session_id) : undefined}
                    onclick={() => openSession(s.session_id)}
                  >
                    <span class="num at">{at(s.started_at)}</span>
                    <span class="label">
                      {s.label}
                      {#if !finished(s)}<span class="tag">unfinished</span>{/if}
                      {#if s.field_label}<span class="field">{s.field_label}{#if s.library} · {s.library}{/if}</span>{/if}
                    </span>
                    <span class="counts">
                      {s.questions} questions <span class="dot">·</span> {s.turns} turns
                    </span>
                    <span class="read">
                      {picking ? (picked.includes(s.session_id) ? 'Picked' : 'Pick') : scored.has(s.session_id) ? 'Open' : 'Review'}
                      <Icon name="next" size={14} />
                    </span>
                  </button>
                  {#if !picking && !chooser}
                  <button
                    class="wipe"
                    class:armed={arming === s.session_id}
                    disabled={busy || wiping === s.session_id}
                    onclick={() => wipe(s.session_id)}
                    onblur={() => { if (arming === s.session_id) arming = ''; }}
                    aria-label={arming === s.session_id
                      ? `Confirm deleting the interview at ${at(s.started_at)}, including its recordings`
                      : `Delete the interview at ${at(s.started_at)}`}
                  >
                    {#if wiping === s.session_id}…{:else if arming === s.session_id}Delete
                    {:else}<Icon name="remove" size={14} />{/if}
                  </button>
                  {/if}
                </div>
                {#if arming === s.session_id}
                  <p class="warning" role="alert">Deleting this interview also removes its recordings, job description and role notes.</p>
                {/if}
              {/each}
            </section>
          {/each}

          {#if abandoned}
            <button class="toggle" onclick={() => (showAbandoned = !showAbandoned)}>
              {showAbandoned ? 'Hide' : 'Show'} {abandoned} unfinished
            </button>
          {/if}
          {#if sessions.length === LIMIT}
            <p class="note">Showing the latest {LIMIT} interviews.</p>
          {/if}
        {/if}
      </div>
    </div>
  {:else}
    <Problem {problem} onretry={retry} />
    <QuestionReview {report} sessionId={opened} {questions} bind:index {focused}
      onback={close} onoverview={() => showQuestions(!focused)} oncorrect={() => correct(opened)}>
      <article class="report">
        <header>
          <h2 class="workspace-title">Interview overview</h2>
          <p class="meta">{report.answered} of {report.asked} questions answered</p>
          <div class="signal-tabs" role="group" aria-label="What to read">
            <button aria-pressed={view === 'report'} onclick={() => (view = 'report')}>Overview</button>
            <button aria-pressed={view === 'transcript'} onclick={showTranscript}>Transcript</button>
            <button class="inline" onclick={() => correct(opened)}>Correct transcript</button>
          </div>
        {#if report.about}
          <p class="meta">
            {report.about.field_label}{report.about.job_description ? ' · Job description' : ''}{report.about.library ? ` · ${report.about.library}` : ''}
          </p>
          {#if report.about.measured}<Hint label="Scoring coverage">{report.about.measured}</Hint>{/if}
        {/if}
        {#if report.provider?.mode === 'cloud' || report.scored_by?.mode === 'cloud'}
          <p class="meta reader">
            Interviewed by {report.provider?.mode === 'cloud' ? `${report.provider.model} on ${report.provider.label}` : 'the model on this computer'}{#if report.scored_by && report.scored_by.model !== report.provider?.model}, scored by {report.scored_by.mode === 'cloud' ? `${report.scored_by.model} on ${report.scored_by.label}` : 'the model on this computer'}{/if}{#if report.usage?.calls} · {((report.usage.prompt_tokens || 0) + (report.usage.completion_tokens || 0)).toLocaleString()} tokens{report.usage.cost_usd === 0 ? ', free' : report.usage.cost_usd ? `, US$${report.usage.cost_usd.toFixed(4)}` : ''}{/if}.
          </p>
        {/if}
        {#if report.corrections?.length}
          <details class="fixes">
            <summary>{report.corrections.length} {report.corrections.length === 1 ? 'answer was' : 'answers were'} corrected before scoring</summary>
            <ul>
              {#each report.corrections as c}
                <li>
                  <span class="asked">{c.question}</span>
                  <span class="heard">Heard · {c.original}</span>
                  <span>Scored · {c.corrected}</span>
                </li>
              {/each}
            </ul>
          </details>
        {/if}
        {#if report.about?.job_description}
          <details class="fixes" ontoggle={readJd}>
            <summary>Job description</summary>
            {#if jd?.id === opened}
              <p class="jd">{jd.text}</p>
            {:else}
              <p class="note">Reading…</p>
            {/if}
          </details>
        {/if}
      </header>

      {#if view === 'transcript'}
        <section class="transcript" aria-label="Transcript">
          {#if transcript?.session_id !== opened}
            <p class="note">Reading the transcript…</p>
          {:else if !transcript.lines.length}
            <p class="note">Nothing was said in this interview.</p>
          {:else}
            {#each transcript.lines as line, n (n)}
              {#if line.kind === 'question'}
                <div class="line q">
                  <span class="who">Interviewer · {(line.phase || '').replace(/_/g, ' ')}</span>
                  <p>{line.text}{#if line.duty}<span class="mark gen" title="Written by the model from the description"></span>{/if}</p>
                  {#if line.duty}<p class="from">From the description: <span class="duty">{line.duty}</span></p>{/if}
                </div>
              {:else if line.kind === 'answer'}
                <div class="line you">
                  <span class="who">You · <span class="num">{clock(line.at)}</span></span>
                  {#if line.audio}
                    <AnswerClip src="/api/sessions/{opened}/audio/{line.audio}" />
                  {/if}
                  <p>{line.corrected ?? line.text}</p>
                  {#if line.corrected}
                    <details class="heard">
                      <summary>Corrected after the interview</summary>
                      <p>Heard: {line.text}</p>
                    </details>
                  {/if}
                </div>
              {:else}
                <div class="line them">
                  <span class="who">Interviewer</span>
                  <p>{line.text}</p>
                  {#if line.source}<p class="from">Quoting {line.source}</p>{/if}
                </div>
              {/if}
            {/each}
          {/if}
        </section>
      {:else}

      {#each shown as s}
        <section>
          {#if s.heading}<h3>{s.heading}</h3>{/if}

          {#if isRubric(s)}
            <table class="rubric">
              <tbody>
                {#each rubric as c}
                  <tr class:open={expanded === c.name}>
                    <th scope="row">
                      {#if detailed(c)}
                        <button
                          class="crit"
                          aria-expanded={expanded === c.name}
                          onclick={() => toggle(c.name)}
                        >
                          {heading(c)}
                          <span class="cue" aria-hidden="true">{expanded === c.name ? '−' : '+'}</span>
                        </button>
                      {:else}
                        {heading(c)}
                      {/if}
                      {#if c.description}<Hint label={heading(c) + ' details'}>{dashes(c.description)}</Hint>{/if}
                    </th>
                    <td class="ticks">
                      <span class="marks" aria-hidden="true">
                        {#if detailed(c)}
                          {#each c.evidence as e (e.question_id)}
                            <span class="tick" class:met={e.met} title={e.question}></span>
                          {/each}
                        {:else}
                          {#each { length: c.of } as _, i}
                            <span class="tick" class:met={i < c.met}></span>
                          {/each}
                        {/if}
                      </span>
                      <span class="num count">{c.met}<span class="of">/{c.of}</span></span>
                    </td>
                  </tr>

                  {#if expanded === c.name}
                    <tr class="evidence">
                      <td colspan="2">
                        <ol>
                          {#each c.evidence as e (e.question_id)}
                            <li class:met={e.met}>
                              <span class="asked">{e.question}{#if written.has(e.question_id)}<span class="mark gen" title="Written by the model from the description"></span>{/if}</span>
                              {#if e.quote}
                                <q>{dashes(e.quote)}</q>
                              {:else}
                                <span class="none">{says(e)}</span>
                              {/if}
                            </li>
                          {/each}
                        </ol>
                      </td>
                    </tr>
                  {/if}
                {/each}
              </tbody>
            </table>
          {:else}
            <div class="prose">
              {#each s.blocks as b}
                {#if b.kind === 'delivery'}
                  <dl class="measures">
                    {#each b.rows ?? [] as r}
                      <div>
                        <dt>{r.label}</dt>
                        <dd>{r.text}{#if r.note}<Hint label={r.label + ' details'}>{r.note}</Hint>{/if}</dd>
                      </div>
                    {/each}
                  </dl>
                {:else}
                  <p class={b.kind}>{dashes(b.text)}</p>
                {/if}
              {/each}
            </div>
          {/if}

          {#if s.id === 'delivery'}
            <Playback sessionId={opened} delivery={report.delivery} />
          {/if}
        </section>
      {/each}

      {#if report.about?.generated?.length}
        <section aria-labelledby="written-head">
          <h3 id="written-head">Questions from the job description</h3>
          <div class="prose">
            {#each report.about.generated as g (g.question_id)}
              <p class="item">{g.question}<span class="mark gen" title="Written by the model from the description"></span></p>
              <p class="from">From the description: <span class="duty">{g.duty}</span></p>
            {/each}
          </div>
        </section>
      {/if}

      {#if examplesView && (examplesView.offer || examplesView.examples)}
        <section class="examples" aria-labelledby="examples-head">
          <h3 id="examples-head">Example answers</h3>
          {#if examplesView.examples?.examples?.length}
            <p class="ex-lede">Replace the bracketed details with your own.</p>
            {#each examplesView.examples.examples as e (e.question_id)}
              <div class="example">
                <p class="asked">{e.question}</p>
                <p class="missed">
                  Missed: {e.missing.map((m) => m.label.toLowerCase()).join(', ')}
                </p>
                <blockquote>
                  {#each pieces(e.example) as p}{#if p.gap}<span class="gap">{p.t}</span>{:else}{p.t}{/if}{/each}
                </blockquote>
                <p class="by">
                  Example by {examplesView.examples.provider?.model} · Unscored.
                  {#if e.stale}Written before this answer was corrected.{/if}
                </p>
              </div>
            {/each}
          {:else if examplesView.examples}
            <p class="ex-lede">All scored answers met their criteria.</p>
          {/if}
          {#if examplesView.offer}
            <div class="ex-actions">
              <button class="toggle" class:armed={confirmExamples} disabled={writing}
                onclick={() => writeExamples(opened)} onblur={() => (confirmExamples = false)}>
                {writing
                  ? 'Writing…'
                  : confirmExamples
                    ? `Send to ${examplesView.offer.label} and write`
                    : examplesView.examples ? 'Write them again' : 'Show example answers'}
              </button>
              <p class="note">
                Sends up to {examplesView.most} of the weakest scored answers, their questions and
                what each missed to <code class="where">{examplesView.offer.host}</code>
                ({examplesView.offer.model}){examplesView.offer.switching
                  ? ', which has not read this interview before'
                  : ''}.
              </p>
            </div>
          {/if}
        </section>
      {/if}

      {#if signoff.length}
        <details class="limits">
          <summary>Evidence limits</summary>
          <div>
            {#each signoff as line}
              {#if line.trim()}<p>{dashes(line.trim())}</p>{/if}
            {/each}
          </div>
        </details>
      {/if}
      {/if}
      </article>
    </QuestionReview>
  {/if}
</main>

<style>
  .empty a, .warning { color: var(--signal); }
  .note, .empty, .meta, .was { color: var(--fg-quiet); }
  .pickbar, .review-top, .pick-actions, .step, .read, .tape, .review-actions {
    display: flex;
    gap: .75rem;
    align-items: center;
  }
  .pickbar, .review-top { justify-content: space-between; flex-wrap: wrap; margin-bottom: 1.75rem; }
  .pickbar h2 { margin: 0; }
  .pick-actions { flex-wrap: wrap; }
  .day { margin: 2rem 0; }
  .day h2 { margin-bottom: .6rem; }
  .tape { border-bottom: 1px solid var(--rule); gap: .25rem; }
  .tape-row {
    display: grid;
    grid-template-columns: 3.6rem minmax(0, 1fr) auto 5rem;
    flex: 1;
    min-width: 0;
    gap: 1.1rem;
    align-items: center;
    padding: 1.1rem .5rem;
    text-align: left;
    background: transparent;
    color: inherit;
    border: 0;
    border-radius: var(--r-1);
    cursor: pointer;
  }
  .tape-row:hover, .tape-row.picked, .wipe:hover { background: var(--bg-sunk); }
  .at, .field, .tag, .counts, .wipe { font: 400 .8125rem/1.5 var(--font-prose); color: var(--fg-quiet); }
  .at { font-variant-numeric: tabular-nums; }
  .label { font: 600 1.0625rem/1.4 var(--font-structure); letter-spacing: -.02em; }
  .field { display: block; margin-top: .2rem; letter-spacing: normal; }
  .tag { margin-left: .65rem; }
  .read { color: var(--signal); justify-self: end; gap: .5rem; font-weight: 500; }
  .wipe, .step button, .toggle, .go {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    min-width: 44px;
    min-height: 44px;
    border-radius: var(--r-1);
    border: 1px solid var(--rule);
    background: transparent;
  }
  .wipe { border-color: transparent; }
  .wipe:hover, .warning { color: var(--signal); }
  .warning { padding-top: .5rem; }
  .toggle, .go { padding: 0 1rem; font-weight: 500; }
  .toggle:hover, .step button:hover:not(:disabled) { border-color: var(--fg-quiet); }
  .armed, .go { color: var(--signal-fill-ink); background: var(--signal-fill); border-color: transparent; }
  .armed:hover, .go:hover { background: var(--signal-fill-hover); color: var(--signal-fill-ink); }
  button:disabled { cursor: default; opacity: .5; }
  .offer p { margin-bottom: 1rem; }
  .where { overflow-wrap: anywhere; }
  .review-top h2 { font-size: 1.125rem; color: var(--fg-quiet); }
  .review-question { max-width: 36ch; font: 600 clamp(1.65rem, 2.3vw, 3rem)/1.2 var(--font-structure); letter-spacing: -.035em; margin: 1rem 0 2rem; }
  .review-a + .review-a { margin-top: 1.75rem; }
  .review-a h3 { margin-bottom: .875rem; font-size: 1.125rem; line-height: 1.4; }
  .review-a textarea {
    field-sizing: content;
    min-height: 6rem;
    max-height: 20rem;
    font: 400 1rem/1.6 var(--font-prose);
    border-color: var(--rule);
    resize: vertical;
  }
  .was,
  .fixes .heard {
    color: var(--fg-faint);
    font-size: var(--step--1);
    margin-top: var(--s-1);
  }
  .review-actions { margin-top: 1.5rem; }
  .signal-tabs .inline { margin-left: auto; color: var(--signal); }
  .meta { display: inline; }
  .meta.reader { display: block; margin-top: .5rem; }
  .fixes {
    margin-top: var(--s-3);
    font-size: var(--step--1);
  }
  .fixes summary {
    cursor: pointer;
    color: var(--fg-quiet);
  }
  .fixes ul {
    list-style: none;
    padding: 0;
    margin: var(--s-2) 0 0;
    display: grid;
    gap: var(--s-3);
  }
  .fixes li {
    display: grid;
    gap: 2px;
    padding-left: var(--s-3);
    border-left: 2px solid var(--rule-strong);
  }
  .fixes .asked {
    color: var(--fg-faint);
  }
  .transcript {
    max-width: var(--measure);
    margin-top: var(--s-5);
    display: grid;
    gap: var(--s-4);
  }
  .line p {
    margin: 0;
  }
  .line .who { color: var(--fg-quiet); font-weight: 600; }
  .line.q {
    padding-top: var(--s-4);
    border-top: 1px solid var(--rule);
  }
  .line.q > p:first-of-type {
    font-family: var(--font-structure);
    font-weight: 600;
  }
  .line.q .from, .line.them .from {
    margin-top: var(--s-1);
    color: var(--fg-faint);
    font-size: var(--step--1);
  }
  .line.them p {
    color: var(--fg-quiet);
  }
  .line .heard {
    margin-top: var(--s-1);
    font-size: var(--step--1);
    color: var(--fg-faint);
  }
  .line .heard summary {
    cursor: pointer;
  }
  .jd {
    margin: var(--s-2) 0 0;
    max-width: var(--measure);
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    color: var(--fg-quiet);
  }

  .mark.gen {
    display: inline-block;
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--pending);
    margin-left: var(--s-2);
    vertical-align: 0.12em;
  }
  .prose .from {
    margin-top: var(--s-1);
    padding-left: var(--s-4);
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

  .examples .ex-lede {
    color: var(--fg-quiet);
    font-size: var(--step--1);
    max-width: var(--measure);
    margin-bottom: var(--s-4);
  }
  .example {
    max-width: var(--measure);
    padding: var(--s-4) 0;
    border-top: 1px solid var(--rule);
  }
  .example .asked {
    font-family: var(--font-structure);
    font-weight: 600;
  }
  .example .missed,
  .example .by {
    color: var(--fg-faint);
    font-size: var(--step--1);
    margin-top: var(--s-1);
  }
  .example blockquote {
    margin: var(--s-3) 0 0;
    padding: var(--s-3) var(--s-4);
    background: color-mix(in srgb, var(--review-tint) 6%, var(--bg-sunk));
    border-left: 1px solid var(--review-tint);
    line-height: 1.65;
  }
  .gap {
    font-family: var(--font-data);
    font-size: 0.88em;
    color: var(--review-heading);
    border-bottom: 1px dashed var(--review-tint);
  }
  .ex-actions .toggle {
    margin-top: var(--s-2);
  }

  .sweep {
    position: absolute;
    left: 0;
    right: 0;
    bottom: -1px;
    height: 2px;
    overflow: hidden;
    background: var(--rule);
  }
  .sweep span {
    display: block;
    height: 100%;
    width: 30%;
    background: var(--signal);
    animation: sweep 1.6s var(--ease) infinite;
  }
  @keyframes sweep {
    from {
      transform: translateX(-100%);
    }
    to {
      transform: translateX(400%);
    }
  }
  .waiting {
    position: relative;
    padding-bottom: 1rem;
    color: var(--fg-quiet);
    font-size: var(--step--1);
    margin-top: var(--s-4);
    max-width: var(--measure);
  }

  .report section { margin-top: 2.25rem; }
  .report h3 { font-size: 1.35rem; margin-bottom: 1rem; }
  .report h3::first-letter { text-transform: uppercase; }
  .prose {
    max-width: var(--measure);
  }
  .prose p {
    margin: 0;
  }
  .prose p + p {
    margin-top: var(--s-3);
  }
  .prose .lead {
    font-weight: 600;
    font-family: var(--font-structure);
    margin-top: var(--s-4);
  }
  .prose .item {
    padding-left: var(--s-4);
    position: relative;
  }
  .prose .item::before {
    content: '';
    position: absolute;
    left: 0;
    top: 0.62em;
    width: 5px;
    height: 5px;
    border-radius: 50%;
    background: var(--fg-faint);
  }
  .prose .measures {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: var(--s-2) var(--s-4);
    margin: var(--s-3) 0 0;
  }
  .prose .measures div {
    display: contents;
  }
  .prose .measures dt {
    font-family: var(--font-structure);
    font-size: var(--step--2);
    color: var(--fg-faint);
    padding-top: 0.2em;
  }
  .prose .measures dd {
    margin: 0;
  }
  .prose .quote {
    font-family: var(--font-data);
    font-size: var(--step--1);
    line-height: 1.6;
    color: var(--review-quote);
    padding: var(--s-3) var(--s-4);
    margin: var(--s-3) 0 var(--s-3) var(--s-4);
    background: color-mix(in srgb, var(--review-tint) 6%, var(--bg-sunk));
    border-left: 1px solid var(--review-tint);
  }

  .rubric {
    width: 100%;
    border-collapse: collapse;
  }
  .rubric tr {
    border-bottom: 1px solid var(--rule);
  }
  .rubric th {
    text-align: left;
    font-family: var(--font-structure);
    font-weight: 500;
    font-size: var(--step--1);
    padding: var(--s-3) var(--s-4) var(--s-3) 0;
  }
  .rubric td {
    padding: var(--s-3) var(--s-4) var(--s-3) 0;
    vertical-align: middle;
  }
  .ticks {
    display: flex;
    align-items: center;
    gap: var(--s-3);
    width: 1%;
    white-space: nowrap;
  }
  .marks {
    display: inline-flex;
    gap: 3px;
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
  .crit {
    font: inherit;
    display: inline-flex;
    align-items: baseline;
    gap: var(--s-2);
    padding: 0;
    border: 0;
    background: none;
    color: inherit;
    cursor: pointer;
    text-align: left;
  }
  .crit:hover,
  .crit:focus-visible {
    color: var(--signal);
  }
  .cue {
    font-family: var(--font-data);
    font-size: var(--step--2);
    color: var(--fg-faint);
  }
  .rubric tr.open {
    border-bottom-color: transparent;
  }

  .evidence td {
    padding: 0 0 var(--s-4);
  }
  .evidence ol {
    margin: 0;
    padding: 0;
    list-style: none;
    display: flex;
    flex-direction: column;
    gap: var(--s-3);
  }
  /* The rail carries the judgement, so a met and a missed answer are told apart without
     colour and without a word for it. */
  .evidence li {
    border-left: 2px solid var(--rule-strong);
    padding-left: var(--s-3);
    max-width: var(--measure);
  }
  .evidence li.met {
    border-left-color: var(--fg);
  }
  .evidence .asked {
    display: block;
    font-size: var(--step--2);
    color: var(--fg-faint);
  }
  .evidence q {
    display: block;
    margin-top: 2px;
    font-size: var(--step--1);
    line-height: 1.6;
  }
  .evidence .none {
    display: block;
    margin-top: 2px;
    font-size: var(--step--1);
    color: var(--fg-quiet);
  }

  .limits { margin-top: 2rem; border-top: 1px solid var(--rule); padding-top: 1rem; color: var(--fg-quiet); }
  .limits summary { color: var(--fg); font-weight: 500; cursor: pointer; }
  .limits p { margin-top: .75rem; max-width: var(--measure); }
  @media (max-width: 65rem) {
    .tape-row { grid-template-columns: 3.5rem minmax(0, 1fr) auto; row-gap: .25rem; }
    .counts { grid-column: 2; }
    .read { grid-column: 3; grid-row: 1 / 3; }
  }
  @media (max-width: 40rem) {
    .tape-row {
      grid-template-columns: 3.5rem minmax(0, 1fr);
      align-items: start;
    }
    .tape-row .counts {
      grid-column: 2;
    }
    .tape-row .read {
      grid-column: 2;
      justify-self: end;
      color: var(--signal);
    }
    .rubric tr {
      display: grid;
      grid-template-columns: 1fr auto;
      padding: var(--s-3) 0;
    }
    .rubric th,
    .rubric td {
      padding: 0;
      white-space: normal;
    }
    .rubric th {
      align-self: center;
    }
    .ticks {
      width: auto;
      justify-self: end;
      align-self: center;
    }
  }
</style>
