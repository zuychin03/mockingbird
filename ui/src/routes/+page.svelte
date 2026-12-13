<script>
  import ActionMenu from '$lib/ActionMenu.svelte';
  import { tick, untrack } from 'svelte';
  import Dropdown from '$lib/Dropdown.svelte';
  import Hint from '$lib/Hint.svelte';
  import Icon from '$lib/Icon.svelte';
  import SignalWave from '$lib/SignalWave.svelte';
  import { beforeNavigate, goto } from '$app/navigation';
  import { live } from '$lib/live.svelte.js';

  import Problem from '$lib/Problem.svelte';
  import { refused, unreachable } from '$lib/problem.js';

  let plan = $state(null);
  // Fields and their standard plans, from config/fields.json through the API.
  let fieldList = $state([]);
  let stockField = $state('software');
  let problem = $state(null);
  let busy = $state(false);
  // Only "nothing here yet" is an expected refusal; everything else is worth showing.
  let lastStatus = 0;
  let jd = $state('');
  let minutes = $state('');
  let editing = $state(null);
  let adding = $state(null);
  let saved = $state(false);
  let sourceOpen = $state(false);
  // "Add from the bank": one round's panel at a time, with its filters (V1.3 P4).
  let banking = $state(null);
  // "Save to library": the name being saved under, while the form is open.
  let shelving = $state(null);
  let shelved = $state('');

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

  const send = (path, body, method = 'POST') =>
    call(path, { method, body: JSON.stringify(body) });

  function show(got) {
    plan = got;
    fieldList = got.fields;
    stockField = got.field;
  }

  async function load() {
    const got = await call('/api/plan');
    if (got) show(got);
    else if (lastStatus === 404) {
      problem = null;
      const fields = await call('/api/fields');
      if (fields) fieldList = fields;
    }
  }

  async function apply(promise) {
    leaving = null;
    const got = await promise;
    if (got) {
      show(got);
      saved = false;
      shelved = '';
      sourceOpen = false;
    }
  }

  const bankPath = (phase) => `/api/bank?phase=${encodeURIComponent(phase)}`;

  async function openBank(phase) {
    adding = null;
    const got = await call(bankPath(phase));
    if (got) banking = { ...got, competency: '', level: '', search: '' };
  }

  async function addFromBank(q) {
    const got = await send(`/api/plan/${banking.phase}/from-bank`, { question_id: q.id });
    if (!got) return;
    plan = got;
    const again = await call(bankPath(banking.phase));
    if (again && banking) banking = { ...banking, questions: again.questions };
  }

  // The filters narrow what the server listed; they decide nothing about what may be added.
  const bankRows = $derived.by(() => {
    if (!banking) return [];
    const words = banking.search.trim().toLowerCase();
    const cap = banking.level ? banking.levels.indexOf(banking.level) : -1;
    return banking.questions.filter(
      (q) =>
        (!banking.competency || q.competencies.includes(banking.competency)) &&
        (cap < 0 || banking.levels.indexOf(q.level) <= cap) &&
        (!words || q.text.toLowerCase().includes(words))
    );
  });

  const today = () => {
    const d = new Date();
    const two = (n) => String(n).padStart(2, '0');
    return `${two(d.getDate())}/${two(d.getMonth() + 1)}/${d.getFullYear()}`;
  };

  // The role the description was read as and today's date, or a standard plan's label.
  function shelfName() {
    if (plan.library) return plan.library.name;
    const role = plan.job_description?.role;
    return role ? `${role} ${today()}` : plan.label;
  }

  async function shelve(mode) {
    if (!(await flushNotes())) return;
    const got = await send('/api/library', { name: shelving.name, mode });
    if (!got) return;
    show(got);
    shelved =
      mode === 'update'
        ? `Updated ${got.library.name} in the library.`
        : `Saved to the library as ${got.library.name}.`;
    shelving = null;
  }

  // Role notes (V1.3 P5): the box keeps its own text and saves it on request. It follows the
  // server's notes only while it holds no edits of its own.
  let notesText = $state('');
  let notesBase = '';
  let notesNote = $state('');
  let notesPicker = $state(null);
  let notesDrop = $state(false);
  const tidyNotes = (t) => t.replace(/\r\n?/g, '\n').trim();
  const notesWords = $derived(tidyNotes(notesText) ? tidyNotes(notesText).split(/\s+/).length : 0);
  const notesCap = $derived(plan?.notes_cap ?? { words: 1000, chars: 12000 });
  const notesOver = $derived(
    notesWords > notesCap.words || tidyNotes(notesText).length > notesCap.chars
  );
  const notesDirty = $derived(!!plan && tidyNotes(notesText) !== (plan.role_notes ?? ''));

  $effect(() => {
    const server = plan?.role_notes ?? '';
    untrack(() => {
      if (tidyNotes(notesText) === notesBase) notesText = server;
      notesBase = server;
    });
  });

  async function saveNotes() {
    notesRefused = false;
    const got = await send('/api/plan/notes', { text: notesText }, 'PUT');
    if (!got) return false;
    plan = got;
    notesText = got.role_notes ?? '';
    saved = false;
    notesNote = got.role_notes ? 'Notes saved.' : 'Notes removed.';
    return true;
  }

  // Saving or starting the plan keeps the notes as they are in the box.
  const flushNotes = () => (notesDirty ? saveNotes() : true);

  // A file that can't be read is answered beside the box, where the user is looking, not in
  // the page's problem banner, whose "Try again" reloads the plan.
  let notesRefused = $state(false);
  const sentence = (t) => (t ? t[0].toUpperCase() + t.slice(1) + (/[.!?]$/.test(t) ? '' : '.') : '');

  async function addNotesFile(file) {
    if (!file || busy) return;
    notesNote = '';
    notesRefused = false;
    busy = true;
    let got = null;
    try {
      const res = await fetch(`/api/notes/extract?name=${encodeURIComponent(file.name)}`, {
        method: 'POST',
        headers: { 'content-type': 'application/octet-stream' },
        body: await file.arrayBuffer()
      });
      const body = await res.json().catch(() => ({}));
      if (res.ok) got = body;
      else notesNote = sentence(typeof body.detail === 'string' ? body.detail : `That file couldn't be read (${res.status})`);
    } catch {
      notesNote = "Mockingbird couldn't be reached, so the file wasn't read.";
    } finally {
      busy = false;
    }
    if (!got) {
      notesRefused = true;
      return;
    }
    const before = notesText.trimEnd();
    // Its own heading, so text added below a "[cannot answer]" section is not declined with it.
    const heading = `# From ${file.name.replace(/\.[^.]+$/, '')}`;
    notesText = before ? `${before}\n\n${heading}\n\n${got.text}` : got.text;
    notesNote = `Added ${got.words.toLocaleString()} ${got.words === 1 ? 'word' : 'words'} from ${file.name}. Check them, then save.`;
  }

  function pickNotesFile(e) {
    const input = e.currentTarget;
    const file = input.files?.[0];
    input.value = '';
    addNotesFile(file);
  }

  function dropNotesFile(e) {
    e.preventDefault();
    notesDrop = false;
    addNotesFile(e.dataTransfer?.files?.[0]);
  }

  beforeNavigate(({ cancel, willUnload }) => {
    if (!notesDirty) return;
    // A reload or closing the tab gets the browser's own prompt from `beforeunload`.
    if (willUnload) return;
    if (!confirm('Your role notes have changes that are not saved. Leave without saving them?')) {
      cancel();
    }
  });

  $effect(() => {
    const warn = (e) => {
      if (notesDirty) e.preventDefault();
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  });

  const fieldOptions = $derived(fieldList.map(f => ({ value: f.id, label: f.label })));
  const fieldLabel = (id) => fieldList.find((f) => f.id === id)?.label ?? id;
  const kinds = $derived(fieldList.find((f) => f.id === stockField)?.kinds ?? []);

  // Detection failed and nobody has chosen since: the switch shows no field chosen.
  const undecided = $derived(
    plan?.job_description && !plan.library && !plan.detected?.field && plan.field === 'general'
  );

  function switchField(field) {
    if (field) apply(send('/api/plan/field', { field, minutes: nMinutes() }));
  }

  const slot = (q) => (q.generated == null ? null : plan.generated[q.generated]);

  // The description as pasted, with the evidence of each kept competency and the duty of each
  // generated slot marked. Quotes are grounded, so a whitespace-tolerant exact match is the
  // common case; anything that still does not match is listed under the text instead.
  const escape = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const description = $derived.by(() => {
    const jd = plan?.job_description;
    if (!jd) return null;
    const used = new Set((plan.generated ?? []).map((g) => g.duty));
    // An imported plan may carry the text alone.
    const wanted = [
      ...(jd.requirements ?? []).map((r) => ({ quote: r.evidence, why: r.name.replace(/_/g, ' ') })),
      ...(jd.duties ?? [])
        .filter((d) => used.has(d.quote))
        .map((d) => ({ quote: d.quote, why: 'a generated question' }))
    ];
    const spans = [];
    const loose = [];
    for (const w of wanted) {
      const words = w.quote.trim().split(/\s+/).filter(Boolean);
      if (!words.length) continue;
      const m = new RegExp(words.map(escape).join('\\s+'), 'i').exec(jd.text);
      if (m) spans.push([m.index, m.index + m[0].length, w.why]);
      else loose.push(w);
    }
    spans.sort((a, b) => a[0] - b[0]);
    const parts = [];
    let at = 0;
    for (const [start, end, why] of spans) {
      if (end <= at) continue;
      const from = Math.max(start, at);
      if (from > at) parts.push({ text: jd.text.slice(at, from) });
      parts.push({ text: jd.text.slice(from, end), why });
      at = end;
    }
    if (at < jd.text.length) parts.push({ text: jd.text.slice(at) });
    return { parts, loose };
  });

  const nMinutes = () => (minutes.trim() === '' ? null : Number(minutes));

  async function commitEdit() {
    const { phase, index, text } = editing;
    const got = await send(`/api/plan/${phase}/questions/${index}`, { text }, 'PUT');
    if (got) {
      plan = got;
      editing = null;
    }
  }

  async function commitAdd() {
    const { phase, text } = adding;
    const got = await send(`/api/plan/${phase}/questions`, { text });
    if (got) {
      plan = got;
      adding = null;
    }
  }

  // Replacing an unfinished interview takes a second press.
  let leaving = $state(null);
  let goButton = $state(null);

  async function unfinished() {
    try {
      const res = await fetch('/api/session');
      const live = res.ok ? await res.json() : null;
      return live && !live.done ? live : null;
    } catch {
      return null;
    }
  }

  const PLAN_PATH = 'data/interview_reviewed.json';

  async function save(thenRun) {
    // Read at the press, before anything awaits. The save disables this button, a disabled
    // button loses focus, and the blur used to disarm it -- so every second press arrived as a
    // first one and armed it again.
    const confirmed = leaving !== null;
    if (!(await flushNotes())) return;
    // This endpoint answers with a receipt, not a plan. Assigning it to `plan` threw on the
    // next read of `plan.gaps` and froze the page mid-render.
    const got = await send('/api/plan/save', { path: PLAN_PATH });
    if (!got) return;
    saved = true;
    if (!thenRun) {
      leaving = null;
      return;
    }
    if (!confirmed) {
      const live = await unfinished();
      if (live) {
        leaving = live;
        // Focus went with the disabling. Without it back, the button can never blur, and it
        // would stay armed however far away the next click lands.
        await tick();
        goButton?.focus();
        return;
      }
    }
    // A refusal here -- the model not loaded, say -- stays on this page with the server's own
    // sentence, rather than arriving at an interview page with nothing on it.
    if (!(await send('/api/session/start', { plan_path: PLAN_PATH }))) return;
    leaving = null;
    goto('/session');
  }

  const day = (iso) =>
    iso ? new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : '';

  function clock(secs) {
    const m = Math.floor(secs / 60);
    const s = Math.round(secs % 60);
    return `${m}:${String(s).padStart(2, '0')}`;
  }

  // The planned start of a question is cumulative across rounds.
  const rows = $derived.by(() => {
    if (!plan) return [];
    const out = [];
    let n = 0;
    let at = 0;
    for (const phase of plan.phases) {
      for (let i = 0; i < phase.questions.length; i++) {
        out.push({ n: ++n, at, phase, index: i, q: phase.questions[i] });
        at += phase.secs;
      }
    }
    return out;
  });

  const total = $derived(rows.reduce((t, r) => t + r.phase.secs, 0));
  const proposals = $derived(plan?.proposals ?? []);

  // Only what a phase actually declares. The plan's rubric block lists more than any one
  // interview applies, and showing those would promise a judgement that never happens.
  const scoring = $derived(plan?.rubric ?? []);
  const unscoredPhases = $derived(
    (plan?.phases ?? []).filter((p) => !p.criteria?.length).map((p) => p.id.replace(/_/g, ' '))
  );

  const list = (xs) =>
    xs.length < 2 ? (xs[0] ?? '') : `${xs.slice(0, -1).join(', ')} and ${xs.at(-1)}`;

  $effect(() => {
    load();
  });

  async function addQuestion(phase, bank) {
    if (bank) await openBank(phase);
    else {
      banking = null;
      adding = { phase, text: '' };
    }
    await tick();
    const panel = document.getElementById('add-' + phase);
    panel?.scrollIntoView({ block: 'center' });
    panel?.querySelector('textarea, [role="combobox"]')?.focus({ preventScroll: true });
  }
</script>

<main>
  <aside data-surface="plum">
    <div class="summary">
      <div class="tools">
        <a href="/library"><Icon name="folder" /> Plan library</a>
        {#if plan}
          <div class="plan-tools">
          <button class="ghost" disabled={busy} aria-label="Save only" title="Save without starting" onclick={() => save(false)}>
            <Icon name="save" size={18} />
          </button>
          <button class="ghost" aria-label={sourceOpen ? 'Close' : 'New plan'} title={sourceOpen ? 'Close' : 'New plan'} aria-expanded={sourceOpen} onclick={() => {
            sourceOpen = !sourceOpen;
            if (sourceOpen) window.scrollTo(0, 0);
          }}>
            <Icon name={sourceOpen ? 'close' : 'add'} size={18} />
          </button>
          </div>
        {/if}
      </div>
      <h1 class:long={plan?.label?.length > 30}>{plan?.label || 'Build an interview'}</h1>
      {#if plan}
        <p class="meta">
          {rows.length} {rows.length === 1 ? 'question' : 'questions'}
          <span>·</span> <Icon name="clock" /> About {Math.round(total / 60)} min
        </p>
        {#if plan.written}<p class="meta">{plan.written}</p>{/if}
      {:else}
        <p class="meta">Start with a job description or choose a standard plan.</p>
      {/if}
      <div class="wave"><SignalWave /></div>
      <section class="finish">
        <h2>Before you start</h2>
        {#if plan}
          <p class="note" role={leaving ? 'alert' : undefined}>
            {#if leaving}
              Starting ends the interview from {day(leaving.started_at)} at question {leaving.question_number} of {leaving.question_total}. Answers stay in History.
            {:else if saved}
              Plan saved.
            {:else}
              Check the questions and timing. Starting saves this plan.
            {/if}
          </p>
          <div class="finish-row">
            <button
              class="go"
              class:armed={leaving}
              disabled={busy}
              bind:this={goButton}
              onclick={() => save(true)}
              onblur={() => {
                if (!busy) leaving = null;
              }}
            >
              {leaving ? 'Leave it and start this one' : 'Approve & start'} <Icon name="next" size={14} />
            </button>
            <button
              disabled={busy}
              title="Save to library" aria-label="Save to library"
              aria-expanded={!!shelving}
              onclick={() => {
                shelved = '';
                shelving = shelving ? null : { name: shelfName() };
              }}
            >
              <Icon name="bookmark" />
            </button>
          </div>
          {#if shelving}
            <div class="shelf-form">
              <label for="shelf-name">Name in the library</label>
              <input id="shelf-name" bind:value={shelving.name} maxlength="80" />
              <div class="ops">
                {#if plan.library}
                  <button class="go small" disabled={busy || !shelving.name.trim()} onclick={() => shelve('update')}>
                    Update {plan.library.name}
                  </button>
                  <button class="small" disabled={busy || !shelving.name.trim()} onclick={() => shelve('new')}>
                    Save as new
                  </button>
                {:else}
                  <button class="go small" disabled={busy || !shelving.name.trim()} onclick={() => shelve('new')}>
                    Save to library
                  </button>
                {/if}
                <button class="ghost small" onclick={() => (shelving = null)}>Cancel</button>
              </div>
              {#if plan.generated.length}
                <p class="note">
                  Saved questions stay the same across interviews.
                </p>
              {/if}
            </div>
          {/if}
          {#if shelved}
            <p class="note" role="status">{shelved} <a href="/library">Open the library</a></p>
          {/if}
        {:else}
          <p class="note">You can edit questions and timing before you start.</p>
        {/if}
      </section>
    </div>
  </aside>

  <div class="sheet">
    <Problem {problem} onretry={load} />

    {#if busy}
      <p class="working" role="status">
        <span class="sweep"><span></span></span>
        Preparing your plan…
      </p>
    {/if}

    {#if !plan || sourceOpen}
      <section class="source">
        <div class="col">
          <label for="jd">From a job description</label>
          <textarea
            id="jd"
            bind:value={jd}
            rows="6"
            placeholder="Paste the job description (at least 100 characters)."
          ></textarea>
          <button
            class="go"
            disabled={busy || jd.trim().length < 100}
            onclick={() =>
              apply(send('/api/plan/from-description', { text: jd, minutes: nMinutes() }))}
          >
            Create plan
          </button>
          {#if jd.trim().length > 0 && jd.trim().length < 100}
            <p class="hint">{100 - jd.trim().length} more characters needed.</p>
          {/if}
        </div>

        <div class="col">
          <label id="stock-field-label" for="stock-field">From a standard plan</label>
          <Dropdown id="stock-field" options={fieldOptions} value={stockField} disabled={busy}
            onchange={field => (stockField = field)} />
          <div class="kinds">
            {#each kinds as k}
              <button
                class="kind" title={k.note}
                disabled={busy}
                onclick={() =>
                  apply(send('/api/plan/from-stock', { kind: k.id, field: stockField, minutes: nMinutes() }))}
              >
                <span class="kind-name">{k.label}</span>
                <Icon name="next" />
              </button>
            {/each}
          </div>

          <label for="mins" class="spaced">Target length</label>
          <div class="mins">
            <input id="mins" bind:value={minutes} inputmode="numeric" placeholder="e.g. 40" />
            <span class="unit">minutes</span>
          </div>
          <p class="hint">Leave blank for the full plan.</p>
        </div>
      </section>
    {/if}

    {#if plan}
      {#if plan.job_description}
        <div class="read-as">
          <label id="plan-field-label" for="plan-field">Interview field</label>
          <Dropdown id="plan-field" options={fieldOptions} value={undecided ? '' : plan.field}
            placeholder="Choose a field" disabled={busy} onchange={switchField} />
          {#if undecided}
            <span class="read-line">No match found. Using {fieldLabel(plan.field)}.</span>
          {:else if plan.detected?.field}
            <Hint label="Why this field">
              Matched {fieldLabel(plan.detected.field)}{plan.detected.evidence ? ' from “' + plan.detected.evidence + '”' : ''}.
              Changing the field rebuilds the plan.
            </Hint>
          {/if}
        </div>
      {/if}
      {#if plan.library}
        <p class="read-line from-library">
          Library · <a href="/library">{plan.library.name}</a>
        </p>
      {/if}
      <section class="questions">
        <div class="order-head">
          <h2>Interview plan</h2>
          {#if plan.phases.some(p => p.editable && p.questions.length)}
            <ActionMenu label="Add question" quiet disabled={busy}>
              {#snippet trigger()}<span class="add-trigger"><Icon name="add" /> Add question</span>{/snippet}
              {#snippet children(close)}
                {#each plan.phases.filter(p => p.editable && p.questions.length) as phase (phase.id)}
                  <div class="add-options">
                    <span class="phase">{phase.id.replace(/_/g, ' ')}</span>
                    <button onclick={() => { close(); addQuestion(phase.id, false); }}>Write question</button>
                    <button onclick={() => { close(); addQuestion(phase.id, true); }}>From bank</button>
                  </div>
                {/each}
              {/snippet}
            </ActionMenu>
          {/if}
        </div>

        <ol class="order">
          {#each rows as row (row.phase.id + ':' + row.index)}
            <li class="row" class:editing={editing?.phase === row.phase.id && editing?.index === row.index}>
              <span class="num n">{String(row.n).padStart(2, '0')}</span>
              <span class="num at" title="Starts at {clock(row.at)}">{row.phase.secs % 60 ? clock(row.phase.secs) : row.phase.secs / 60 + ' min'}</span>

              <div class="body">
                <div class="phase">
                  {row.phase.id === 'warmup' ? 'Warm-up' : row.phase.id.replace(/_/g, ' ')}
                  {#if slot(row.q) || row.q.source === 'generated'}
                    <span class="origin">{slot(row.q) ? 'From job description' : 'Generated'}</span>
                  {/if}
                </div>
                {#if editing && editing.phase === row.phase.id && editing.index === row.index}
                  <textarea
                    bind:value={editing.text}
                    rows="3"
                    aria-label="Edit question {row.n}"
                  ></textarea>
                  <div class="ops">
                    <button class="go small" disabled={busy} onclick={commitEdit}>Save question</button>
                    <button class="ghost small" onclick={() => (editing = null)}>Cancel</button>
                  </div>
                {:else}
                  <p class="q">
                    {row.q.text}
                  </p>
                  {#if row.q.edited_from}
                    <p class="was">Edited <Hint label="Original question">{row.q.edited_from}</Hint></p>
                  {/if}
                  {#if slot(row.q)}
                    {@const g = slot(row.q)}
                    <details class="source-detail">
                    <summary>Source and options</summary>
                    <p class="from"><span class="evidence">{g.duty}</span></p>
                    <div class="slot-ops">
                      {#if g.frozen}
                        <span class="frozen">Saved in the library as written</span>
                      {:else}
                        <button class="op text" disabled={busy} onclick={() => apply(send(`/api/plan/generated/${g.n}/replace`, {}))}>
                          Replace
                        </button>
                        <button class="op text" disabled={busy} onclick={() => apply(send(`/api/plan/generated/${g.n}/bank`, {}))}>
                          Use a bank question
                        </button>
                      {/if}
                      {#if g.kept}
                        <span class="kept">Kept</span>
                      {:else}
                        <button class="op text" disabled={busy} onclick={() => apply(send(`/api/plan/generated/${g.n}/keep`, {}))}>
                          Keep for future plans
                        </button>
                      {/if}
                    </div>
                    </details>
                  {/if}
                {/if}
              </div>

              {#if row.phase.editable && editing?.phase !== row.phase.id}
                <ActionMenu label="Question {row.n} actions" quiet disabled={busy}>
                  {#snippet trigger()}<Icon name="more" size={19} />{/snippet}
                  {#snippet children(close)}
                    <div class="row-actions">
                      <button aria-label="Edit question {row.n}" onclick={async () => {
                        close();
                        editing = { phase: row.phase.id, index: row.index, text: row.q.text };
                        await tick();
                        document.querySelector('.row.editing textarea')?.focus();
                      }}><Icon name="edit" /> Edit question</button>
                      <button disabled={busy || row.index === 0}
                        onclick={() => { close(); apply(send(`/api/plan/${row.phase.id}/questions/${row.index}/move`, { to: row.index - 1 })); }}>
                        <Icon name="up" /> Move earlier
                      </button>
                      <button disabled={busy || row.index === row.phase.questions.length - 1}
                        onclick={() => { close(); apply(send(`/api/plan/${row.phase.id}/questions/${row.index}/move`, { to: row.index + 1 })); }}>
                        <Icon name="down" /> Move later
                      </button>
                      <button class="danger" aria-label="Remove question {row.n}" disabled={busy}
                        onclick={() => { close(); apply(call(`/api/plan/${row.phase.id}/questions/${row.index}`, { method: 'DELETE' })); }}>
                        <Icon name="remove" /> Remove
                      </button>
                    </div>
                  {/snippet}
                </ActionMenu>
              {/if}
            </li>

            {#if row.index === row.phase.questions.length - 1 && row.phase.editable && (adding?.phase === row.phase.id || banking?.phase === row.phase.id)}
              <li class="add" id="add-{row.phase.id}">
                {#if adding && adding.phase === row.phase.id}
                  <textarea
                    bind:value={adding.text}
                    rows="3"
                    aria-label="Add a question to {row.phase.id.replace(/_/g, ' ')}"
                    placeholder="Write your question"
                  ></textarea>
                  <div class="ops">
                    <button class="go small" disabled={busy || !adding.text.trim()} onclick={commitAdd}>Add to {row.phase.id.replace(/_/g, ' ')}</button>
                    <button class="ghost small" onclick={() => (adding = null)}>Cancel</button>
                  </div>
                {:else if banking && banking.phase === row.phase.id}
                  {@const round = row.phase.id.replace(/_/g, ' ')}
                  <div class="bank" role="region" aria-label="Bank questions for {round}">
                    <div class="bank-head">
                      <h3>Bank questions for {round}</h3>
                      <button class="ghost small" onclick={() => (banking = null)}>Close</button>
                    </div>
                    <div class="bank-filters">
                      <div class="filter">
                        <label id="bank-competency-label" for="bank-competency">Competency</label>
                        <Dropdown id="bank-competency" compact value={banking.competency}
                          options={[{ value: '', label: 'All' }, ...Object.entries(banking.competencies).map(
                            ([value, title]) => ({ value, label: value.replaceAll('_', ' '), title })
                          )]}
                          onchange={value => (banking.competency = value)} />
                      </div>
                      <div class="filter">
                        <label id="bank-level-label" for="bank-level">Fair to ask</label>
                        <Dropdown id="bank-level" compact value={banking.level}
                          options={[{ value: '', label: 'Any level' }, ...banking.levels.map(
                            value => ({ value, label: 'A ' + value + ' candidate' })
                          )]}
                          onchange={value => (banking.level = value)} />
                      </div>
                      <label class="grow">
                        Search
                        <input type="search" bind:value={banking.search} placeholder="Words in the question" />
                      </label>
                    </div>
                    <p class="note">
                      {bankRows.length} of {banking.questions.length} bank questions for this round.
                    </p>
                    <ul class="bank-list">
                      {#each bankRows as q (q.id)}
                        <li class:off={!q.askable || q.in_plan}>
                          <div>
                            <p class="bank-q">{q.text}</p>
                            <p class="bank-meta">
                              {q.competencies.map((c) => c.replace(/_/g, ' ')).join(', ')}
                              <span class="sep">·</span> {q.level} and up
                              {#if q.source === 'generated' && q.askable}<span class="sep">·</span> approved from a description{/if}
                              {#if q.in_plan}<span class="sep">·</span> <b>in this plan</b>{/if}
                            </p>
                            {#if q.reason}<p class="bank-meta">{q.reason}</p>{/if}
                          </div>
                          <button
                            class="op text"
                            disabled={busy || !q.askable || q.in_plan}
                            aria-label="Add to {round}: {q.text}"
                            onclick={() => addFromBank(q)}
                          >
                            <Icon name="add" size={13} /> Add
                          </button>
                        </li>
                      {:else}
                        <li class="none">No bank question matches these filters.</li>
                      {/each}
                    </ul>
                  </div>
                {/if}
              </li>
            {/if}
          {/each}
        </ol>
      </section>

      <section
        class="block notes"
        class:dropping={notesDrop}
        aria-labelledby="notes-title"
        ondragover={(e) => {
          if (e.dataTransfer?.types?.includes('Files')) {
            e.preventDefault();
            notesDrop = true;
          }
        }}
        ondragleave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) notesDrop = false;
        }}
        ondrop={dropNotesFile}
      >
        <div class="order-head">
          <h2 id="notes-title">Role notes
            <Hint label="How to write role notes">
              Start a section with a heading line, such as “# The team”. End a heading with
              [cannot answer] for things the interviewer should decline, such as
              “## Salary [cannot answer]”.
            </Hint>
          </h2>
          <button class="quiet-action" disabled={busy} onclick={() => notesPicker?.click()}>
            <Icon name="add" /> Add a file
          </button>
          <input
            bind:this={notesPicker}
            type="file"
            accept=".pdf,.docx,.txt,.md,.markdown"
            class="picker"
            tabindex="-1"
            aria-hidden="true"
            onchange={pickNotesFile}
          />
        </div>
        <p class="note lead">
          What you know about the job. When you ask about the role at the end of the interview,
          the interviewer answers by quoting these notes, and declines what they don't cover.
        </p>
        <textarea
          id="role-notes"
          aria-label="Role notes"
          bind:value={notesText}
          rows="8"
          placeholder={'# The team\nFive engineers build the payments API.\n\n## Salary [cannot answer]'}
          aria-describedby="notes-count"
        ></textarea>
        <div class="notes-row">
          <span id="notes-count" class="count" class:over={notesOver}>
            {notesWords.toLocaleString()} of {notesCap.words.toLocaleString()} words{#if notesOver}. Shorten them to save{/if}
          </span>
          <button class="go small" disabled={busy || !notesDirty || notesOver} onclick={saveNotes}>
            Save notes
          </button>
        </div>
        {#if notesNote}
          <p class="note" class:warn={notesRefused} role={notesRefused ? 'alert' : 'status'}>{notesNote}</p>
        {:else}
          <p class="note">Add a PDF, a Word .docx or a text file, or drop one here.</p>
        {/if}
        {#if live.mode === 'cloud'}
          <p class="note">
            In cloud mode the notes go to your provider when you ask about the job. Recordings stay
            on this computer.
          </p>
        {/if}
      </section>

      {#if plan.spec}
        <section class="block">
          <h2>Job requirements</h2>
          <ul class="reqs">
            {#each plan.spec.requirements as r}
              <li>
                <span class="req-name">{r.name}</span>
                <span class="evidence">{r.evidence}</span>
              </li>
            {/each}
          </ul>
          {#if plan.spec.dropped.length}
            <p class="note">
              Excluded without supporting text
              {plan.spec.dropped.map((r) => r.name).join(', ')}.
            </p>
          {/if}
        </section>
      {/if}

      {#if plan.gaps.length}
        <section class="block gaps">
          <h2>Not covered by this plan</h2>
          <div class="gap-row">
            {#each plan.gaps as g}
              <button class="gap" disabled={busy} onclick={() => apply(send('/api/proposals', { competency: g }))}>
                <Icon name="add" size={13} />
                {g}
              </button>
            {/each}
          </div>
          <p class="note">
            Select a skill to draft a question for approval.
          </p>
        </section>
      {/if}

      {#if description}
        <section class="block">
          <details class="jd">
            <summary>Job description</summary>
            <p class="jd-text">
              {#each description.parts as part}{#if part.why}<mark title={part.why}>{part.text}</mark>{:else}{part.text}{/if}{/each}
            </p>
            {#if description.loose.length}
              <p class="note">No exact match</p>
              <ul class="reqs">
                {#each description.loose as w}
                  <li>
                    <span class="req-name">{w.why}</span>
                    <span class="evidence">{w.quote}</span>
                  </li>
                {/each}
              </ul>
            {/if}
          </details>
        </section>
      {/if}

      {#if proposals.length}
        <section class="block proposals">
          <h2>Awaiting your approval</h2>
          <p class="note">
            Approved questions also go into your question bank.
          </p>
          {#each proposals as p}
            <div class="proposal">
              <p>{p.text}</p>
              <button class="go small" disabled={busy} onclick={() => apply(send(`/api/proposals/${p.id}/approve`, {}))}>
                <Icon name="check" size={13} /> Approve
              </button>
            </div>
          {/each}
        </section>
      {/if}

      {#if scoring.length}
        <section class="block scoring">
          <h2>Scoring criteria
            <Hint label="About scoring">Open the report to see the evidence for each criterion.</Hint>
          </h2>
          {#if unscoredPhases.length}
            <p class="note">Unscored · {list(unscoredPhases)}</p>
          {/if}
          <dl class="criteria">
            {#each scoring as c}
              <div>
                <dt>{c.label}</dt>
                <dd>{c.description}</dd>
                <dd class="where">{list(c.phases.map((p) => p.replace(/_/g, ' ')))}</dd>
              </div>
            {/each}
          </dl>
        </section>
      {/if}
    {/if}
  </div>
</main>

<style>
  main {
    display: grid;
    grid-template-columns: 38% minmax(0, 1fr);
  }
  aside {
    --pad: clamp(1.5rem, 5vw, 6rem);
    position: sticky;
    top: var(--strip-h);
    height: calc(100dvh - var(--strip-h));
    align-self: start;
    overflow: auto;
    display: flex;
    padding: 2rem var(--pad);
  }
  .summary { margin: auto 0; width: 100%; }
  .tools, .tools a, .tools button, .meta, .finish-row button {
    display: flex;
    align-items: center;
    gap: .6rem;
    font-size: .875rem;
  }
  .plan-tools { display: flex; }
  .plan-tools .ghost { width: 44px; justify-content: center; padding: 0; }
  .tools, .meta { color: var(--fg-quiet); }
  .tools { justify-content: space-between; flex-wrap: wrap; margin-bottom: 1.25rem; }
  .tools a { color: inherit; text-decoration: none; min-height: 44px; }
  .tools a:hover { color: var(--fg); }
  h1 { font-size: clamp(2.5rem, 4.35vw, 5.5rem); line-height: 1.07; overflow-wrap: anywhere; }
  h1.long { font-size: clamp(2rem, 3.3vw, 4rem); }
  .meta { margin-top: 1rem; flex-wrap: wrap; }
  .wave { height: clamp(8rem, 22vh, 19rem); margin-inline: calc(-1 * var(--pad)); }
  .finish { padding-top: 1.25rem; margin-top: 1em; border-top: 1px solid var(--rule); }
  .finish h2 { font-size: 1.0625rem; }
  .finish .note { font-size: .875rem; margin-top: .5rem; }
  .finish-row { margin-top: 1.5rem; }
  .sheet { padding: clamp(2rem, 3.35vw, 5rem) 4vw 5rem; min-width: 0; overflow-wrap: anywhere; }
  .source { display: grid; gap: var(--s-6); margin-bottom: var(--s-7); }
  .col { display: flex; flex-direction: column; align-items: flex-start; }
  .col + .col { border-top: 1px solid var(--rule); padding-top: var(--s-6); }
  .col > label:not(.spaced) { color: var(--fg); font-size: var(--step-2); text-transform: none; letter-spacing: -.035em; }
  label {
    font-family: var(--font-structure);
    font-size: 1.125rem;
    font-weight: 600;
    letter-spacing: -.02em;
    color: var(--fg-quiet);
    margin-bottom: var(--s-3);
  }
  label.spaced {
    margin-top: var(--s-5);
  }
  .kinds {
    margin-top: var(--s-2);
    display: grid;
    gap: var(--s-2);
    width: 100%;
  }
  .kind {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    border-radius: 0;
    text-align: left;
    padding: var(--s-3) 0;
    background: transparent;
    border-width: 0 0 1px;
    border-color: var(--rule);
  }
  .kind:hover:not(:disabled) {
    border-color: var(--signal);
  }
  .kind-name {
    font-size: 1.0625rem;
    font-family: var(--font-structure);
    font-weight: 600;
    color: var(--fg);
  }
  .mins {
    display: flex;
    align-items: baseline;
    gap: var(--s-3);
  }
  .mins input {
    width: 5.5rem;
    font-family: var(--font-data);
  }
  .unit {
    color: var(--fg-quiet);
    font-size: var(--step--1);
  }
  .hint {
    color: var(--fg-faint);
    font-size: var(--step--1);
    margin-top: var(--s-2);
  }

  .working {
    display: flex;
    align-items: center;
    gap: var(--s-3);
    color: var(--fg-quiet);
    font-size: var(--step--1);
    margin-bottom: var(--s-5);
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

  button {
    font-family: var(--font-structure);
    font-size: var(--step--1);
    font-weight: 500;
    background: transparent;
    color: var(--fg);
    border: 1px solid var(--rule-strong);
    border-radius: var(--r-1);
    padding: 10px 15px;
    min-height: 44px;
    cursor: pointer;
    transition: border-color 140ms var(--ease), background 140ms var(--ease), color 140ms var(--ease);
  }
  button:hover:not(:disabled) {
    border-color: var(--fg-quiet);
  }
  button:disabled {
    opacity: 0.4;
    cursor: not-allowed;
  }

  .go {
    background: var(--signal-fill);
    border-color: var(--signal-fill);
    color: var(--signal-fill-ink);
    font-weight: 600;
    letter-spacing: 0.02em;
    margin-top: var(--s-4);
  }
  .go:hover:not(:disabled) {
    background: var(--signal-fill-hover);
    border-color: var(--signal-fill-hover);
  }
  .go.small {
    margin-top: 0;
  }
  .ghost {
    border-color: transparent;
    color: var(--fg-quiet);
  }
  .ghost:hover:not(:disabled) {
    color: var(--fg);
    border-color: var(--rule-strong);
  }
  .ghost.small {
    font-size: var(--step--1);
  }

  .read-as {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: .5rem .75rem;
    margin-bottom: 1.75rem;
  }
  .read-line {
    color: var(--fg-quiet);
    font-size: var(--step--1);
    max-width: var(--measure);
  }
  .read-as label { margin: 0; font-size: .9375rem; }
  .from {
    color: var(--fg-faint);
    font-size: var(--step--1);
    margin-top: var(--s-2);
  }
  .slot-ops {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--s-1) var(--s-3);
  }
  .op.text {
    padding: 0 var(--s-2);
    font-size: var(--step--1);
  }
  .kept {
    color: var(--pending);
    font-family: var(--font-structure);
    font-size: var(--step--1);
    font-weight: 600;
    padding: 0 var(--s-2);
  }
  .frozen {
    color: var(--fg-faint);
    font-size: var(--step--1);
    padding: 0 var(--s-2) 0 0;
  }

  .jd summary {
    cursor: pointer;
    font-family: var(--font-structure);
    font-size: 1rem;
    font-weight: 600;
    color: var(--review-heading);
    min-height: 44px;
    display: flex;
    align-items: center;
    gap: var(--s-2);
    list-style: none;
  }
  .jd summary::-webkit-details-marker {
    display: none;
  }
  .jd summary::before {
    content: '';
    border-left: 5px solid currentColor;
    border-top: 4px solid transparent;
    border-bottom: 4px solid transparent;
    transition: transform 140ms var(--ease);
  }
  .jd[open] summary::before {
    transform: rotate(90deg);
  }
  .jd-text {
    white-space: pre-wrap;
    max-width: var(--measure);
    font-size: var(--step--1);
    line-height: 1.6;
    color: var(--fg-quiet);
    margin-top: var(--s-3);
  }
  .jd-text mark {
    background: var(--cue-paper);
    color: var(--fg);
    padding: 0 1px;
  }
  .sep {
    padding: 0 var(--s-1);
    color: var(--fg-faint);
  }

  .block {
    margin-top: var(--s-7);
  }
  .block h2 {
    font-size: var(--step-2);
    color: var(--review-heading);
    margin-bottom: var(--s-4);
  }
  .note {
    color: var(--fg-quiet);
    font-size: var(--step--1);
    max-width: var(--measure);
    margin-top: var(--s-3);
  }

  .criteria {
    margin: var(--s-4) 0 0;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr));
    gap: var(--s-4) var(--s-5);
  }
  .criteria > div {
    border-top: 1px solid var(--rule);
    padding-top: var(--s-2);
  }
  .criteria dt {
    font-family: var(--font-structure);
    font-size: var(--step--1);
    font-weight: 500;
  }
  .criteria dd {
    margin: 2px 0 0;
    font-size: var(--step--1);
    color: var(--fg-quiet);
    line-height: 1.5;
  }
  .criteria .where {
    font-family: var(--font-data);
    font-size: var(--step--2);
    letter-spacing: 0.04em;
    color: var(--fg-faint);
  }

  .reqs {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: var(--s-3);
  }
  .reqs li {
    display: grid;
    grid-template-columns: 12rem 1fr;
    gap: var(--s-4);
    padding: var(--s-3) 0;
    border-bottom: 1px solid var(--rule);
  }
  .req-name {
    font-family: var(--font-structure);
    font-weight: 600;
    font-size: var(--step--1);
  }
  .evidence {
    color: var(--fg-quiet);
    font-size: var(--step--1);
    font-style: italic;
  }
  .evidence::before {
    content: '“';
  }
  .evidence::after {
    content: '”';
  }

  .gap-row {
    display: flex;
    gap: var(--s-2);
    flex-wrap: wrap;
  }
  .gap {
    display: inline-flex;
    align-items: center;
    gap: var(--s-2);
    border-style: dashed;
    border-color: color-mix(in srgb, var(--cue-ink) 45%, transparent);
    color: var(--pending);
  }
  .gap:hover:not(:disabled) {
    border-color: var(--pending);
    border-style: solid;
  }

  .notes textarea {
    width: 100%;
    min-height: 12rem;
    resize: vertical;
    font: var(--step--1) / 1.55 var(--font-prose);
  }
  .notes.dropping textarea {
    outline: 2px dashed var(--signal);
    outline-offset: 2px;
  }
  .notes .lead { margin: 0 0 var(--s-3); }
  .notes-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--s-3);
    margin-top: var(--s-2);
  }
  .count {
    font-family: var(--font-structure);
    font-size: var(--step--1);
    color: var(--fg-quiet);
    font-variant-numeric: tabular-nums;
  }
  .count.over, .notes .note.warn { color: var(--signal); }
  .quiet-action {
    display: inline-flex;
    align-items: center;
    gap: .6rem;
    border: none;
    background: none;
    color: var(--signal);
    font: 500 .875rem var(--font-prose);
  }
  .picker { display: none; }

  .order-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--s-4);
    flex-wrap: wrap;
    margin-bottom: .65rem;
  }
  .row-actions { display: grid; }
  .row-actions button, .add-options button {
    display: flex;
    gap: .6rem;
    justify-content: flex-start;
    align-items: center;
    border: none;
    font: 500 .875rem var(--font-prose);
  }
  .row-actions button:hover:not(:disabled), .add-options button:hover:not(:disabled) { background: var(--bg-sunk); }
  .row-actions button.danger, .add-trigger { color: var(--signal); }
  .add-trigger { display: inline-flex; align-items: center; gap: .6rem; }
  .add-options { display: grid; grid-template-columns: 1fr auto; }
  .add-options + .add-options { border-top: 1px solid var(--rule); }
  .add-options .phase { grid-column: 1 / -1; padding: .6rem .85rem 0; }
  .origin { margin-left: .5rem; border-radius: 3px; padding: .15rem .35rem; font-size: .75rem; background: var(--cue-paper); color: var(--cue-ink); }
  .source-detail summary { color: var(--fg-quiet); font-size: .8125rem; cursor: pointer; margin-top: .4rem; }
  .order {
    list-style: none;
    margin: 0;
    padding: 0;
    border-top: 1px solid var(--fg);
  }
  .phase { color: var(--fg-quiet); font-size: .8125rem; margin-bottom: .2rem; }
  .phase::first-letter { text-transform: uppercase; }
  .row {
    display: grid;
    grid-template-columns: 2.5rem minmax(0, 1fr) auto 44px;
    justify-content: start;
    gap: var(--s-3);
    padding: 1.25rem 0;
    border-bottom: 1px solid var(--rule);
    align-items: center;
    transition: background 140ms var(--ease);
  }
  .row:hover,
  .row:focus-within {
    background: color-mix(in srgb, var(--review-tint) 6%, transparent);
  }
  .row .n {
    font-size: var(--step--1);
    font-weight: 500;
    color: var(--fg-quiet);
  }
  .row .at {
    grid-column: 3;
    grid-row: 1;
    font: 400 .8125rem var(--font-prose);
    font-variant-numeric: tabular-nums;
    color: var(--fg-quiet);
  }
  .q {
    font-size: var(--step-1);
    line-height: 1.45;
    max-width: 54ch;
  }
  .was {
    color: var(--fg-faint);
    font-size: var(--step--1);
    margin-top: var(--s-2);
  }

  .ops {
    display: flex;
    gap: var(--s-1);
    flex-wrap: wrap;
    margin-top: var(--s-2);
  }
  .op {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 5px;
    border-color: transparent;
    color: var(--fg-faint);
    padding: 0;
    min-width: 34px;
    min-height: 36px;
    font-size: var(--step--2);
  }
  .op:hover:not(:disabled) {
    color: var(--fg);
    border-color: var(--rule-strong);
  }
  .add {
    padding: var(--s-2) var(--s-3) var(--s-2) calc(2.5rem + var(--s-3));
    border-bottom: 1px solid var(--rule);
  }

  .proposal {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: var(--s-4);
    padding: var(--s-4) 0;
    border-bottom: 1px solid var(--rule);
  }
  .proposal p {
    font-size: var(--step-1);
    max-width: 54ch;
  }
  .proposals {
    border-left: 1px solid var(--pending);
    padding-left: var(--s-4);
  }

  .from-library {
    margin-bottom: var(--s-2);
  }
  .from-library a {
    color: var(--signal);
  }

  .bank {
    margin: var(--s-2) 0 var(--s-3);
    padding: var(--s-4);
    border: 1px solid var(--rule-strong);
    border-left: 3px solid var(--review-tint);
    background: var(--bg-raised);
  }
  .bank-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--s-3);
  }
  .bank-head h3 {
    font-size: var(--step-0);
  }
  .bank-filters {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-2) var(--s-4);
    margin-top: var(--s-3);
  }
  .bank-filters .filter { --dropdown-width: 13rem; max-width: 100%; }
  .bank-filters .filter, .bank-filters label {
    display: grid;
    gap: var(--s-1);
    margin: 0;
  }
  .bank-filters label.grow {
    flex: 1 1 14rem;
  }
  .bank-filters input {
    margin: 0;
    min-height: 44px;
    text-transform: none;
    letter-spacing: normal;
    font-weight: 400;
    font-size: var(--step--1);
  }
  .bank-list {
    list-style: none;
    padding: 0;
    margin-top: var(--s-2);
    max-height: 26rem;
    overflow-y: auto;
    border-top: 1px solid var(--rule);
  }
  .bank-list li {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: var(--s-3);
    padding: var(--s-3) 0;
    border-bottom: 1px solid var(--rule);
  }
  .bank-list li.off .bank-q {
    color: var(--fg-quiet);
  }
  .bank-list li.none {
    color: var(--fg-faint);
    font-size: var(--step--1);
  }
  .bank-q {
    max-width: 54ch;
  }
  .bank-meta {
    color: var(--fg-faint);
    font-size: var(--step--1);
    margin-top: var(--s-1);
  }
  .bank-meta b {
    color: var(--fg-quiet);
    font-weight: 600;
  }
  .bank-list .op.text {
    flex: none;
    padding: 0 var(--s-2);
  }

  .shelf-form {
    margin-top: var(--s-4);
    max-width: 32rem;
  }
  .shelf-form label {
    display: block;
    margin-bottom: var(--s-2);
  }
  .shelf-form input {
    width: 100%;
    min-height: 44px;
  }
  .small {
    padding: 7px 12px;
  }
  .note a {
    color: var(--signal);
  }

  .finish-row {
    display: flex;
    gap: var(--s-3);
    flex-wrap: wrap;
    align-items: center;
  }
  .finish-row .go {
    margin-top: 0;
  }
  .finish-row .go.armed {
    background: transparent;
    color: var(--signal);
    border-color: var(--signal);
  }
  .finish-row .go.armed:hover:not(:disabled) {
    background: transparent;
    border-color: var(--signal-fill-hover);
  }
  @media (max-width: 60rem) {
    main { grid-template-columns: minmax(0, 1fr); }
    aside { position: static; height: auto; }
    .wave { height: 8rem; }
    .reqs li {
      grid-template-columns: 1fr;
      gap: var(--s-1);
    }
  }
  @media (max-width: 40rem) {
    .row {
      grid-template-columns: 2rem minmax(0, 1fr);
      column-gap: var(--s-2);
    }
    .row .at {
      grid-row: 1;
      grid-column: 2;
      justify-self: end;
    }
    .row .body {
      grid-column: 1 / -1;
      margin-top: var(--s-1);
    }
    .add {
      padding-left: 0;
    }
  }
</style>
