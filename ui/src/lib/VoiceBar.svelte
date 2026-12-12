<script>
  import ActionMenu from '$lib/ActionMenu.svelte';
  import Dropdown from '$lib/Dropdown.svelte';
  import SignalWave from '$lib/SignalWave.svelte';
  import Icon from '$lib/Icon.svelte';
  import {
    voice,
    LABELS,
    speechLevel,
    PAUSES,
    enable,
    toggleTalking,
    toggleCaptions,
    setLive,
    setPause
  } from '$lib/audio/voice.svelte.js';

  let { busy = false, pending, transcript, keyboard } = $props();
  let asking = $state(false);
  let elapsed = $state(0);
  const talking = $derived(voice.phase === 'listening' || voice.phase === 'tail');

  const active = $derived(talking || voice.phase === 'speaking');

  $effect(() => {
    if (!talking && !voice.thinkingSince) return;
    const began = voice.thinkingSince || Date.now();
    const tick = () => (elapsed = Math.floor((Date.now() - began) / 1000));
    tick();
    const id = setInterval(tick, 250);
    return () => clearInterval(id);
  });

  async function turnOn() {
    asking = true;
    try {
      await enable();
    } finally {
      asking = false;
    }
  }
</script>

<div class="monitor" data-phase={voice.phase}>
  <div class="art">
    <SignalWave speaker={talking ? 'candidate' : 'interviewer'} sample={active ? speechLevel : undefined} />
  </div>
  <div class="status">
    <span class:talking={active} aria-live="polite">{LABELS[voice.phase]}</span>
    {#if talking || voice.thinkingSince}
      <span class="num">{Math.floor(elapsed / 60)}:{String(elapsed % 60).padStart(2, '0')}</span>
    {/if}
  </div>
  {#if voice.phase === 'off'}
    <p class="privacy">Voice uses your microphone and saves recordings with your answers.</p>
  {:else}
    {#if voice.captionsOn && (voice.interrupted || (voice.caption && voice.caption.trim() !== pending?.trim()))}
      <p class="caption" aria-live="polite">
        {#if voice.interrupted}
          {voice.interrupted.heard}{' '}<span class="unsaid">{voice.interrupted.unheard}</span>
          <span class="marker">(interrupted)</span>
        {:else}
          {voice.caption}
        {/if}
      </p>
    {/if}

    {#if voice.partial && (talking || voice.phase === 'reading')}
      <p class="heard" class:settling={voice.phase === 'reading'}>{voice.partial}</p>
    {/if}

    {#if voice.recorded && !voice.asrReady}
      <p class="recorded">
        No transcript for this {voice.recorded.seconds.toFixed(1)} s recording{voice.asrWhy ? ' (' + voice.asrWhy + ')' : ''}. Type your answer for scoring.
      </p>
    {/if}

    {#if voice.notice}
      <p class="recorded" role="status">{voice.notice}</p>
    {/if}
  {/if}
  {#if voice.error}<p class="err" role="alert">{voice.error}</p>{/if}
</div>

<div class="dock">
  {@render transcript()}
  <div class="controls">
    {#if voice.phase === 'off'}
      <button class="go" onclick={turnOn} disabled={asking || busy}>
        <Icon name="mic" size={18} />
        {asking ? 'Requesting access' : 'Turn on voice'}
      </button>
    {:else}
      <button class="go" onclick={toggleTalking} disabled={busy}>
        {#if talking}<span class="stop"></span>{:else}<Icon name="mic" size={16} />{/if}
        {talking ? 'Finish answer' : 'Tap to answer'}
      </button>
      <ActionMenu label="Voice settings">
        {#snippet trigger()}<Icon name="sliders" size={20} />{/snippet}
        {#snippet children()}
          <div class="preferences">
            <div class="turns" role="group" aria-label="How an answer ends">
              <button class="mode" aria-pressed={!voice.live} onclick={() => setLive(false)}>Tap</button>
              <button class="mode" aria-pressed={voice.live} onclick={() => setLive(true)}
                disabled={!voice.liveReady} title={voice.liveReady ? 'Hands-free' : voice.liveWhy}>
                Live
              </button>
            </div>
            {#if voice.live}
              <div class="pause">
                <label id="pause-label" for="pause">Send after</label>
                <Dropdown id="pause" compact value={voice.pause} onchange={setPause}
                  options={PAUSES.map(value => ({ value, label: value + ' s quiet' }))} />
              </div>
            {/if}
            <button class="cc" onclick={toggleCaptions} aria-pressed={voice.captionsOn}
              title="Captions for the interviewer's speech">
              <Icon name="sound" size={14} />
              Captions {voice.captionsOn ? 'on' : 'off'}
            </button>
            <p class="keyhint"><b>Space</b> {voice.live ? 'finishes early' : 'to talk'} · <b>Esc</b> stops speech</p>
            {#if !voice.liveReady && voice.liveWhy}<p class="keyhint">{voice.liveWhy}</p>{/if}
          </div>
        {/snippet}
      </ActionMenu>
    {/if}
  </div>
  {@render keyboard()}
  {#if voice.phase !== 'off' && voice.live}
    <p class="live-note">Live · Sends after {voice.pause} s of silence</p>
  {/if}
</div>

<style>
  .monitor {
    grid-column: 2;
    display: grid;
    align-content: center;
    gap: .75rem;
    min-width: 0;
    padding: 1rem 0;
    overflow-wrap: anywhere;
  }
  .art {
    height: clamp(10rem, 49vh, 36rem);
    margin-right: -5vw;
    mask-image: linear-gradient(to right, transparent, black 18%);
  }
  .status { display: flex; justify-content: center; gap: .875rem; font-size: .9375rem; }
  .monitor[data-phase='speaking'] { --speaker-colour: var(--interviewer-rose-gold); }
  .talking::before { content: ''; display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--speaker-colour, var(--signal)); margin-right: .6rem; }
  .num, .privacy { color: var(--fg-quiet); }
  .privacy { text-align: center; font-size: .8125rem; max-width: 48ch; justify-self: center; }
  .monitor:has(.caption, .heard, .recorded, .err) .art { height: 30vh; }
  .dock {
    grid-column: 1 / -1;
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    align-items: center;
    gap: .8rem;
    padding: clamp(1rem, 3.1vh, 2rem) 0;
    border-top: 1px solid var(--rule);
  }
  .controls { display: flex; align-items: center; justify-content: center; gap: .75rem; flex-wrap: wrap; }
  .preferences { display: grid; gap: 1rem; padding: .75rem; }
  .preferences .mode { flex: 1; }
  .preferences .cc { width: 100%; }
  .controls :global(button[popovertarget]) { order: -1; min-height: 52px; min-width: 52px; }
  .cc, .go {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: .65rem;
    padding: .65rem .9rem;
    min-height: 44px;
    border-radius: var(--r-1);
    font-size: .875rem;
    font-weight: 500;
    border: 1px solid var(--rule-strong);
    background: transparent;
    cursor: pointer;
  }
  .cc[aria-pressed='true'] { color: var(--signal); }
  .cc:hover { border-color: var(--fg-quiet); }
  .go {
    padding: .75rem 1.5rem;
    min-height: 52px;
    background: var(--signal-fill);
    border-color: var(--signal-fill);
    color: var(--signal-fill-ink);
    font-weight: 600;
  }
  .stop { width: .7rem; height: .7rem; border-radius: 2px; background: currentColor; }
  .go:hover:not(:disabled) { background: var(--signal-fill-hover); }
  .go:disabled { opacity: .55; cursor: default; }
  .turns {
    display: inline-flex;
  }

  .mode {
    min-height: 44px;
    font: inherit;
    font-family: var(--font-structure);
    font-size: var(--step--1);
    border: 1px solid var(--rule-strong);
    background: transparent;
    color: var(--fg-quiet);
    padding: var(--s-2) var(--s-3);
    cursor: pointer;
  }

  .mode:first-child { border-radius: var(--r-1) 0 0 var(--r-1); }
  .mode:last-child { border-radius: 0 var(--r-1) var(--r-1) 0; }
  .mode + .mode {
    border-left: none;
  }

  .mode[aria-pressed='true'] {
    border-color: var(--signal);
    color: var(--signal);
  }

  /* The pressed half draws its full border; the shared edge would otherwise stay grey. */
  .mode[aria-pressed='true'] + .mode,
  .mode + .mode[aria-pressed='true'] {
    border-left: 1px solid var(--signal);
  }

  .mode:hover:not(:disabled):not([aria-pressed='true']) {
    color: var(--fg);
  }

  .mode:disabled {
    opacity: 0.5;
    cursor: default;
  }

  .pause {
    --dropdown-width: 8rem;
    display: inline-flex;
    align-items: center;
    gap: var(--s-2);
    font-size: var(--step--1);
    color: var(--fg-quiet);
  }

  .live-note {
    grid-column: 1 / -1;
    margin: 0 auto;
    max-width: var(--measure);
    font-size: .8125rem;
    color: var(--fg-quiet);
  }

  .keyhint {
    font-size: .8125rem;
    color: var(--fg-faint);
  }

  .keyhint b {
    font-family: var(--font-data);
    font-weight: 500;
    color: var(--fg-quiet);
  }

  .caption {
    margin: 0;
    font-size: var(--step--1);
    line-height: 1.55;
    color: var(--fg-quiet);
    border-left: 2px solid var(--rule-strong);
    padding-left: var(--s-3);
  }

  .unsaid {
    text-decoration: line-through;
    opacity: 0.55;
  }

  .marker {
    font-family: var(--font-data);
    font-size: var(--step--2);
    color: var(--signal);
    margin-left: var(--s-2);
  }

  .heard {
    margin: 0;
    font-size: var(--step--1);
    line-height: 1.6;
    color: var(--fg-quiet);
    max-width: var(--measure);
  }

  .heard.settling::after {
    content: ' …';
    color: var(--signal);
  }

  .recorded,
  .err {
    margin: 0;
    font-size: var(--step--1);
    color: var(--fg-quiet);
  }

  .err {
    color: var(--signal);
  }
  @media (max-width: 62rem) {
    .dock { grid-template-columns: 1fr 1fr; }
    .controls { grid-column: 1 / -1; grid-row: 1; }
  }
  @media (max-width: 48rem) {
    .monitor { grid-column: 1; }
    .art, .monitor:has(.caption, .heard, .recorded, .err) .art { height: 23vh; }
  }
</style>
