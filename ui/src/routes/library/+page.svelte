<script>
  import ActionMenu from '$lib/ActionMenu.svelte';
  import Hint from '$lib/Hint.svelte';
  import { goto } from '$app/navigation';

  import Icon from '$lib/Icon.svelte';
  import Problem from '$lib/Problem.svelte';
  import { refused, unreachable } from '$lib/problem.js';

  let plans = $state([]);
  // What opening a plan would replace on the Plan page: {label, library, unsaved}, or null.
  let draft = $state(null);
  let loaded = $state(false);
  let problem = $state(null);
  let busy = $state(false);
  // A plan just made by a duplicate or an import, marked until the next change.
  let fresh = $state('');
  let renaming = $state(null);
  let exporting = $state(null);
  // `open:<id>`, `start:<id>` or `delete:<id>`: armed by the first press, done by the second.
  // Any other action clears it, so an armed button is never left under a later click.
  let arming = $state('');
  let leaving = $state(null);
  let picker = $state(null);

  async function call(path, init = {}) {
    busy = true;
    problem = null;
    try {
      const res = await fetch(path, init);
      const body = await res.json();
      if (!res.ok) {
        problem = refused(res.status, body.detail);
        return null;
      }
      return body;
    } catch (e) {
      problem = unreachable(e);
      return null;
    } finally {
      busy = false;
    }
  }

  const send = (path, body = {}, method = 'POST') =>
    call(path, { method, headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });

  function show(got) {
    plans = got.plans;
    draft = got.draft;
    fresh = got.id ?? '';
  }

  async function load() {
    const got = await call('/api/library');
    if (got) show(got);
    loaded = true;
  }

  function reset() {
    arming = '';
    leaving = null;
  }

  async function unfinished() {
    try {
      const res = await fetch('/api/session');
      const live = res.ok ? await res.json() : null;
      return live && !live.done ? live : null;
    } catch {
      return null;
    }
  }

  // The same second press as the Plan page: an unfinished interview is replaced, not resumed.
  async function start(p) {
    const key = `start:${p.id}`;
    if (arming !== key) {
      reset();
      const live = await unfinished();
      if (live) {
        arming = key;
        leaving = live;
        return;
      }
    }
    const used = await send(`/api/library/${p.id}/use`);
    if (!used) return;
    if (!(await send('/api/session/start', { plan_path: used.plan_path }))) return;
    reset();
    goto('/session');
  }

  async function open(p) {
    const key = `open:${p.id}`;
    if (draft?.unsaved && arming !== key) {
      reset();
      arming = key;
      return;
    }
    if (await send(`/api/library/${p.id}/open`)) goto('/');
  }

  async function remove(p) {
    const key = `delete:${p.id}`;
    if (arming !== key) return;
    reset();
    const got = await call(`/api/library/${p.id}`, { method: 'DELETE' });
    if (got) show(got);
  }

  async function duplicate(p) {
    reset();
    const got = await send(`/api/library/${p.id}/duplicate`);
    if (got) show(got);
  }

  async function commitRename() {
    const got = await send(`/api/library/${renaming.id}`, { name: renaming.name }, 'PUT');
    if (got) {
      show(got);
      renaming = null;
    }
  }

  function startExport(p) {
    reset();
    renaming = null;
    exporting = exporting?.id === p.id ? null : { id: p.id, description: p.description, notes: p.notes };
  }

  // D10: the questions always go; the description and the notes only when ticked.
  function holds(p, x) {
    const parts = ['the questions'];
    if (p.description && x.description) parts.push('the job description');
    if (p.notes && x.notes) parts.push('the role notes');
    const what = parts.length < 2 ? parts[0] : `${parts.slice(0, -1).join(', ')} and ${parts.at(-1)}`;
    return `The file holds ${what}. Anyone you give it to can import it into their own Mockingbird.`;
  }

  const exportHref = (x) =>
    `/api/library/${x.id}/export?description=${x.description ? 1 : 0}&notes=${x.notes ? 1 : 0}`;

  async function importFile(e) {
    const input = e.currentTarget;
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;
    reset();
    const got = await call('/api/library/import', {
      method: 'POST',
      headers: { 'content-type': 'application/octet-stream' },
      body: await file.arrayBuffer()
    });
    if (got) show(got);
  }

  const date = (iso) =>
    iso
      ? new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
      : '';

  const day = (iso) =>
    iso ? new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : '';

  $effect(() => {
    load();
  });
</script>

<main class="workspace">
  <aside class="workspace-rail" data-surface="plum">
    <a href="/" class="rail-back"><Icon name="back" /> Plan</a>
    <h1>Plan library</h1>
    {#if loaded}
      <p class="rail-meta">{plans.length} saved {plans.length === 1 ? 'plan' : 'plans'}
        <Hint label="About saved plans">Plans stay in the Mockingbird data folder through updates and uninstalls.</Hint>
      </p>
    {/if}
    <div class="rail-end">
    <button class="toggle" disabled={busy} onclick={() => picker?.click()}>
      <Icon name="add" size={15} /> Import plan
    </button>
    <input
      bind:this={picker}
      type="file"
      accept=".json,application/json"
      class="picker"
      tabindex="-1"
      aria-hidden="true"
      onchange={importFile}
    />
    </div>
  </aside>
  <div class="workspace-main">
    <Problem {problem} onretry={load} />
    <h2 class="workspace-title">Saved plans</h2>
    {#if loaded && !plans.length}
      <p class="empty">No saved plans. <a href="/">Create a plan</a> or import a JSON file.</p>
    {/if}

    {#if plans.length}
      <ol class="shelf" aria-label="Library plans">
        {#each plans as p (p.id)}
          <li class="entry" class:fresh={fresh === p.id}>
            <div class="entry-head">
              {#if renaming?.id === p.id}
                <div class="rename">
                  <input
                    bind:value={renaming.name}
                    aria-label="New name for {p.name}"
                    maxlength="80"
                    onkeydown={(e) => {
                      if (e.key === 'Enter') commitRename();
                      if (e.key === 'Escape') renaming = null;
                    }}
                  />
                  <button class="go small" disabled={busy || !renaming.name.trim()} onclick={commitRename}>
                    Save name
                  </button>
                  <button class="ghost small" onclick={() => (renaming = null)}>Cancel</button>
                </div>
              {:else}
                <h3 class="name">
                  {p.name}
                  {#if fresh === p.id}<span class="tag">New</span>{/if}
                  {#if draft?.library?.id === p.id}<span class="tag">Open</span>{/if}
                </h3>
              {/if}
              <p class="facts">
                {p.field_label}
                <span class="dot">·</span>
                {p.questions} questions
                {#if p.description}<span class="dot">·</span> job description{/if}
                {#if p.notes}<span class="dot">·</span> role notes{/if}
                <span class="dot">·</span>
                {p.last_used ? `Last used ${date(p.last_used)}` : `Saved ${date(p.saved_at)}`}
              </p>
            </div>

            <div class="actions">
              <button
                class="go small"
                class:armed={arming === `start:${p.id}`}
                disabled={busy}
                onclick={() => start(p)}
              >
                {arming === `start:${p.id}` ? 'Leave it and start this one' : 'Start interview'}
              </button>
              <button
                class="small"
                class:armed={arming === `open:${p.id}`}
                disabled={busy}
                onclick={() => open(p)}
              >
                {arming === `open:${p.id}` ? 'Replace it' : 'Open in plan'}
              </button>
              <ActionMenu label="Actions for {p.name}" quiet disabled={busy}>
                {#snippet trigger()}<Icon name="more" size={19} />{/snippet}
                {#snippet children(close)}
                  <div class="plan-actions">
                    <button onclick={() => { close(); reset(); exporting = null; renaming = { id: p.id, name: p.name }; }}>Rename</button>
                    <button onclick={() => { close(); duplicate(p); }}>Duplicate</button>
                    <button onclick={() => { close(); startExport(p); }}>Export</button>
                    <button class="danger" onclick={() => { close(); reset(); arming = `delete:${p.id}`; }}>Delete</button>
                  </div>
                {/snippet}
              </ActionMenu>
            </div>

            {#if arming === `start:${p.id}` && leaving}
              <p class="note warn" role="alert">
                Starting this plan ends the interview from {day(leaving.started_at)} at question {leaving.question_number} of {leaving.question_total}. Answers stay in History.
              </p>
            {:else if arming === `open:${p.id}`}
              <p class="note warn" role="alert">
                This will replace the unsaved plan{draft?.label ? ` “${draft.label}”` : ''}.
              </p>
            {:else if arming === `delete:${p.id}`}
              <div class="confirm">
                <p class="note warn" role="alert">Delete this plan? Past interviews stay in History.</p>
                <button class="small danger" disabled={busy} onclick={() => remove(p)}>Confirm delete</button>
                <button class="ghost small" onclick={reset}>Cancel</button>
              </div>
            {/if}

            {#if exporting?.id === p.id}
              <div class="export">
                {#if p.description || p.notes}
                  <fieldset>
                    <legend>Include</legend>
                    {#if p.description}
                      <label class="tick">
                        <input type="checkbox" bind:checked={exporting.description} />
                        The job description
                      </label>
                    {/if}
                    {#if p.notes}
                      <label class="tick">
                        <input type="checkbox" bind:checked={exporting.notes} />
                        The role notes
                      </label>
                    {/if}
                  </fieldset>
                {/if}
                <p class="note">{holds(p, exporting)}</p>
                <div class="export-row">
                  <a class="button go small" href={exportHref(exporting)} download>Download plan</a>
                  <button class="ghost small" onclick={() => (exporting = null)}>Close</button>
                </div>
              </div>
            {/if}
          </li>
        {/each}
      </ol>
    {/if}
  </div>
</main>

<style>
  .empty {
    color: var(--fg-quiet);
    margin-top: var(--s-5);
  }
  .empty a {
    color: var(--signal);
  }
  .note {
    color: var(--fg-faint);
    font-size: var(--step--1);
    margin-top: var(--s-3);
    max-width: var(--measure);
  }
  .note.warn {
    color: var(--signal);
  }

  .picker {
    display: none;
  }

  button,
  .button {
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
    text-decoration: none;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    transition: border-color 140ms var(--ease), background 140ms var(--ease), color 140ms var(--ease);
  }
  button:hover:not(:disabled),
  .button:hover {
    border-color: var(--fg-quiet);
  }
  button:disabled {
    opacity: 0.4;
    cursor: not-allowed;
  }
  .small {
    padding: 7px 12px;
  }
  .go {
    background: var(--signal-fill);
    border-color: var(--signal-fill);
    color: var(--signal-fill-ink);
    font-weight: 600;
    letter-spacing: 0.02em;
  }
  .go:hover:not(:disabled),
  .button.go:hover {
    background: var(--signal-fill-hover);
    border-color: var(--signal-fill-hover);
  }
  .ghost {
    border-color: transparent;
    color: var(--fg-quiet);
  }
  .ghost:hover:not(:disabled) {
    color: var(--fg);
  }
  /* Armed: inverted, as the Plan page's start and History's delete are. */
  button.armed,
  .go.armed {
    background: transparent;
    color: var(--signal);
    border-color: var(--signal);
  }
  .go.armed:hover:not(:disabled) {
    background: transparent;
  }
  .plan-actions { display: grid; }
  .plan-actions button {
    text-align: left;
    border: none;
    font: 500 .875rem var(--font-prose);
    min-height: 44px;
    justify-content: flex-start;
  }
  .plan-actions button:hover { background: var(--bg-sunk); }
  .danger { color: var(--signal); }
  .confirm { display: flex; align-items: center; gap: .75rem; flex-wrap: wrap; margin-top: .75rem; }

  .toggle {
    color: var(--fg-quiet);
    padding: 9px 14px;
  }
  .toggle:hover:not(:disabled) {
    color: var(--fg);
  }

  .shelf {
    list-style: none;
    padding: 0;
    margin-top: var(--s-5);
    border-top: 1px solid var(--rule);
  }
  .entry {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: .75rem;
    padding: 1.6rem .5rem;
    border-bottom: 1px solid var(--rule);
    transition: background 140ms var(--ease);
  }
  .entry > :not(.entry-head, .actions) { grid-column: 1 / -1; }
  .entry:hover,
  .entry:focus-within {
    background: color-mix(in srgb, var(--review-tint) 6%, transparent);
  }
  .entry.fresh {
    background: color-mix(in srgb, var(--signal) 5%, transparent);
  }
  .name {
    font-size: 1.25rem;
    line-height: 1.3;
    overflow-wrap: anywhere;
  }
  .facts { color: var(--fg-quiet); margin-top: .4rem; }
  .dot {
    padding: 0 2px;
  }
  .tag { margin-left: .65rem; color: var(--signal); font: 500 .8125rem var(--font-prose); letter-spacing: normal; }

  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-2);
    align-items: center;
  }
  @media (max-width: 76rem) {
    .entry { grid-template-columns: minmax(0, 1fr); }
  }

  .rename {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-2);
    align-items: center;
  }
  .rename input {
    flex: 1 1 16rem;
    min-width: 0;
    min-height: 44px;
    font-size: var(--step-0);
  }

  .export {
    margin-top: var(--s-3);
    padding: var(--s-4);
    border: 1px solid var(--rule-strong);
    background: var(--bg-raised);
    max-width: var(--measure);
  }
  fieldset {
    border: 0;
    padding: 0;
    margin: 0;
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-2) var(--s-5);
  }
  legend {
    font-family: var(--font-structure);
    font-size: var(--step--2);
    color: var(--fg-faint);
    margin-bottom: var(--s-2);
    width: 100%;
  }
  .tick {
    display: inline-flex;
    align-items: center;
    gap: var(--s-2);
    min-height: 44px;
    cursor: pointer;
  }
  .export-row {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-2);
    margin-top: var(--s-3);
  }

  @media (max-width: 40rem) {
    .entry {
      padding: var(--s-4) 0;
    }
    .actions .go,
    .actions .small {
      flex: 1 1 auto;
      justify-content: center;
    }
  }
</style>
