<script>
  let { speaker = '', sample } = $props();
  let canvas;
  const candidate = ['wave-shadow', 'wave-red', 'wave-peach', 'wave-coral', 'wave-light'];
  const interviewer = ['interviewer-shadow', 'interviewer-rose', 'interviewer-rose-gold', 'interviewer-blush', 'interviewer-light'];

  function draw(colours, offset, amplitude, energy) {
    const scale = Math.min(devicePixelRatio, 2);
    const w = Math.ceil(canvas.clientWidth * scale);
    const h = Math.ceil(canvas.clientHeight * scale);
    if (!w || !h) return;
    if (canvas.width !== w) canvas.width = w;
    if (canvas.height !== h) canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, w, h);
    const gradient = ctx.createLinearGradient(0, h * .8, w, h * .15);
    const style = getComputedStyle(canvas);
    colours.forEach((name, i) => gradient.addColorStop(i / 4, style.getPropertyValue('--' + name).trim()));
    ctx.strokeStyle = gradient;
    ctx.lineWidth = Math.max(.72, w / 1060);
    const drift = (.13 + energy * .5) * Math.sin(offset);
    const bend = (.23 + energy * .4) * Math.cos(offset);
    for (let j = 0; j < 110; j++) {
      const u = j / 109;
      const a = u * Math.PI;
      ctx.globalAlpha = .15 + .7 * Math.pow(Math.sin(a), .57);
      ctx.beginPath();
      for (let i = 0; i <= 230; i++) {
        const x = i / 230;
        const d = (x - .53) ** 2;
        const swell = .32 * Math.sin(8.2 * x - .32 + a * 1.58 + drift)
          + .105 * Math.cos(15.8 * x + a * 2.24 + bend);
        const ripple = .055 * Math.sin(17 * x + a * 3.8 + drift * 2.4);
        const y = .54 - .055 * Math.sin(x * 6.25) - .065 * x + .069 * (u - .5)
          + amplitude * (swell * Math.exp(-d * 6.5) * (.72 + .2 * Math.sin(a + .6)) + ripple * Math.exp(-d * 4));
        ctx.lineTo(x * w, y * h);
      }
      ctx.stroke();
    }
  }

  let amplitude = 1;
  let phase = 0;
  let energy = 0;

  $effect(() => {
    const active = !!sample;
    const colours = speaker === 'interviewer' ? interviewer : candidate;
    const reduce = matchMedia('(prefers-reduced-motion: reduce)');
    let frame, last = 0;
    function animate(now) {
      const delta = Math.min(now - last, 80);
      if (delta >= 30) {
        last = now;
        const db = 20 * Math.log10(Math.max(.0001, sample()));
        const target = Math.max(0, Math.min(1, (db + 52) / 40));
        // Fast attack follows syllables. A slower release smooths brief gaps.
        energy += (target - energy) * (1 - Math.exp(-delta / (target > energy ? 35 : 145)));
        amplitude += (.36 + energy * .76 - amplitude) * (1 - Math.exp(-delta / 55));
        phase += delta * energy * .006;
        draw(colours, phase, amplitude, energy);
      }
      frame = requestAnimationFrame(animate);
    }
    function refresh() {
      cancelAnimationFrame(frame);
      if (active && !reduce.matches) {
        frame = requestAnimationFrame(animate);
      } else {
        amplitude = 1;
        phase = energy = 0;
        draw(colours, 0, 1, 0);
      }
    }
    const observer = new ResizeObserver(refresh);
    observer.observe(canvas);
    reduce.addEventListener('change', refresh);
    return () => {
      observer.disconnect();
      reduce.removeEventListener('change', refresh);
      cancelAnimationFrame(frame);
    };
  });
</script>

<canvas bind:this={canvas} aria-hidden="true"></canvas>

<style>
  canvas { display: block; width: 100%; height: 100%; }
</style>
