// Small synthesised sounds: no recordings are used.
export class Sound {
  constructor() { this.on = true; this.key = null; this.walked = 0; this.last = 0; }
  /** Browsers allow sound only after a click or key press. */
  wake() {
    if (this.ctx) { if (this.on && this.ctx.state === "suspended") this.ctx.resume(); return; }
    const Ctx = globalThis.AudioContext;
    if (!Ctx) return;
    this.ctx = new Ctx();
    this.out = this.ctx.createGain();
    this.out.gain.value = this.on ? 0.8 : 0;
    this.out.connect(this.ctx.destination);
    const n = this.ctx.sampleRate * 3, data = this.ctx.createBuffer(1, n, this.ctx.sampleRate), d = data.getChannelData(0);
    for (let i = 0; i < n; i++) d[i] = Math.random() * 2 - 1;
    this.noise = data;
    this.place(this.key);
  }
  toggle() {
    this.on = !this.on;
    this.wake();
    this.out?.gain.setTargetAtTime(this.on ? 0.8 : 0, this.ctx.currentTime, 0.05);
    return this.on;
  }
  tone(freq, gain, from, long, type = "sine") {
    const o = this.ctx.createOscillator(), g = this.ctx.createGain(), t = this.ctx.currentTime + from;
    o.type = type;
    o.frequency.value = freq;
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(gain, t + 0.008);
    g.gain.exponentialRampToValueAtTime(0.0001, t + long);
    o.connect(g).connect(this.out);
    o.start(t);
    o.stop(t + long);
    return o;
  }
  hiss(gain, long, freq, from = 0, q = 1) {
    const s = this.ctx.createBufferSource(), f = this.ctx.createBiquadFilter(), g = this.ctx.createGain(), t = this.ctx.currentTime + from;
    s.buffer = this.noise;
    f.type = "bandpass";
    f.frequency.value = freq;
    f.Q.value = q;
    g.gain.setValueAtTime(gain, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + long);
    s.connect(f).connect(g).connect(this.out);
    s.start(t, Math.random() * 2, long);
  }
  bell(gain = 1) { if (this.ctx) for (const [f, g, l] of [[1046, 0.16, 2.6], [2793, 0.09, 1.6], [5650, 0.04, 0.8]]) this.tone(f, g * gain, 0, l); }
  horn() { if (this.ctx) for (const f of [349, 415]) this.tone(f, 0.05, 0, 0.45, "square"); }
  bump() { if (this.ctx) this.hiss(0.5, 0.18, 160); }
  wings() { if (this.ctx && this.ctx.currentTime - this.last > 1) { this.last = this.ctx.currentTime; for (let i = 0; i < 14; i++) this.hiss(0.1, 0.07, 900 + 60 * i, i * 0.06); } }
  steps(pace, dt) {
    if (!this.ctx || pace < 0.3) return;
    this.walked += pace * dt;
    if (this.walked < (pace > 3 ? 1.25 : 0.74)) return;
    this.walked = 0;
    this.hiss(0.11, 0.09, 420 + Math.random() * 160);
  }
  engine(speed) {
    if (!this.ctx) return;
    if (speed < 0) { this.motor?.gain.gain.setTargetAtTime(0, this.ctx.currentTime, 0.1); return; }
    if (!this.motor) {
      const o = this.ctx.createOscillator(), low = this.ctx.createBiquadFilter(), gain = this.ctx.createGain();
      o.type = "sawtooth";
      low.type = "lowpass";
      low.frequency.value = 420;
      gain.gain.value = 0;
      o.connect(low).connect(gain).connect(this.out);
      o.start();
      this.motor = { o, gain };
    }
    const gear = speed < 4 ? speed / 4 : speed < 8 ? (speed - 2) / 6 : (speed - 4) / 9;
    this.motor.o.frequency.setTargetAtTime(32 + 62 * gear, this.ctx.currentTime, 0.08);
    this.motor.gain.gain.setTargetAtTime(0.09 + 0.08 * gear, this.ctx.currentTime, 0.1);
  }
  /** A quiet background for the chosen place; null stops it. */
  place(key) {
    this.key = key;
    if (!this.ctx) return;
    this.bed?.stop();
    this.bed = null;
    clearInterval(this.birds);
    if (!key) return;
    const s = (this.bed = this.ctx.createBufferSource()), f = this.ctx.createBiquadFilter(), g = this.ctx.createGain();
    s.buffer = this.noise;
    s.loop = true;
    f.type = "lowpass";
    f.frequency.value = key === "tridevi" ? 210 : 380;
    g.gain.value = key === "tridevi" ? 0.14 : 0.035;
    s.connect(f).connect(g).connect(this.out);
    s.start();
    this.birds = setInterval(() => {
      if (!this.on || document.hidden || this.ctx.state !== "running") return;
      if (key === "boudha" || key === "swayambhu") { if (Math.random() < 0.25) this.bell(0.12); }
      if (Math.random() < 0.5) { const f0 = 2400 + Math.random() * 1400; for (let i = 0; i < 3; i++) this.tone(f0 * (1 + 0.12 * (i % 2)), 0.012, i * 0.11, 0.1); }
    }, 3200);
  }
}
