<script module>
  let playing;
</script>

<script>
  import Icon from '$lib/Icon.svelte';
  let { src } = $props();
  let audio = $state();
  let bars = $state([]);
  let player;
  let duration = $state(0);
  let at = $state(0);
  let paused = $state(true);
  let failed = $state(false);
  const clock = s => Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');

  $effect(() => {
    const url = src;
    const controller = new AbortController();
    bars = [];
    failed = false;
    at = duration = 0;
    // Long transcripts should decode only the recordings near the viewport.
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      observer.disconnect();
      load(url, controller.signal);
    }, { rootMargin: '150px' });
    observer.observe(player);
    return () => {
      observer.disconnect();
      controller.abort();
    };
  });

  function started(event) {
    if (playing !== event.currentTarget) playing?.pause();
    playing = event.currentTarget;
  }

  function detach(node) {
    return {
      destroy() {
        node.pause();
        if (playing === node) playing = null;
      }
    };
  }

  async function load(url, signal) {
    try {
      const response = await fetch(url, { signal });
      if (!response.ok) throw new Error('Recording unavailable');
      const data = await response.arrayBuffer();
      if (signal.aborted) return;
      const context = new OfflineAudioContext(1, 1, 16000);
      const decoded = await context.decodeAudioData(data);
      if (signal.aborted) return;
      const samples = decoded.getChannelData(0);
      const step = samples.length / 104;
      const peaks = Array.from({ length: 104 }, (_, i) => {
        let peak = 0;
        for (let j = Math.floor(i * step); j < Math.floor((i + 1) * step); j++)
          peak = Math.max(peak, Math.abs(samples[j]));
        return peak;
      });
      const max = Math.max(.001, ...peaks);
      bars = peaks.map(peak => Math.max(2, peak / max * 40));
      duration = decoded.duration;
    } catch {
      if (!signal.aborted) failed = true;
    }
  }

  async function toggle() {
    if (!audio.paused) return audio.pause();
    try {
      await audio.play();
    } catch {
      failed = true;
    }
  }
</script>

<div class="clip" bind:this={player}>
  {#if failed}
    <audio controls {src} preload="none" use:detach onplay={started} aria-label="Recorded answer"></audio>
  {:else if bars.length}
    <audio bind:this={audio} {src} preload="metadata" use:detach onplay={started}
      bind:currentTime={at} bind:paused onerror={() => (failed = true)}></audio>
    <div class="player">
      <button aria-label={paused ? 'Play answer' : 'Pause answer'} onclick={toggle}>
        <Icon name={paused ? 'play' : 'pause'} size={20} />
      </button>
      <div class="track" style:--played={100 * (at || 0) / duration + '%'}>
        <svg aria-hidden="true" viewBox="0 0 624 44" preserveAspectRatio="none">
          {#each bars as size, i}
            <rect x={i * 6} y={22 - size / 2} width="3.4" height={size} rx="1" />
          {/each}
        </svg>
        <input aria-label="Seek within recorded answer" type="range" min="0" max={duration}
          value={at || 0} step="0.1" oninput={e => (audio.currentTime = e.currentTarget.valueAsNumber)} />
      </div>
      <span class="num">{clock(at || 0)} / {clock(duration)}</span>
    </div>
  {:else}
    <div class="loading" role="status">Loading recording…</div>
  {/if}
</div>

<style>
  .clip { min-height: 44px; margin-block: .9rem; }
  .loading { font-size: .8125rem; line-height: 44px; color: var(--fg-quiet); }
  audio[controls] { width: 100%; }
  .player { display: flex; align-items: center; gap: 1rem; font-size: .75rem; }
  button {
    display: grid;
    place-items: center;
    width: 44px;
    height: 44px;
    border: 0;
    border-radius: 50%;
    background: var(--signal-fill);
    color: var(--signal-fill-ink);
    cursor: pointer;
  }
  button :global(svg) { fill: currentColor; }
  button:hover { background: var(--signal-fill-hover); }
  .track { flex: 1; height: 44px; position: relative; background: linear-gradient(to right, var(--selection) var(--played), transparent var(--played)); }
  .track::after { content: ''; position: absolute; inset: 0 auto 0 var(--played); width: 2px; background: var(--signal); }
  .track:focus-within { outline: 2px solid var(--signal); outline-offset: 3px; }
  svg, input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; }
  svg { fill: var(--signal); opacity: .75; }
  input { opacity: 0; cursor: pointer; z-index: 1; }
</style>
