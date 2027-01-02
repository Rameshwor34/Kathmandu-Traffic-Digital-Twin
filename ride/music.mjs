// The phone's radio. Every note is made here while it plays: no recordings and no existing tunes.
export const STATIONS = { flute: "Flute in the evening", drum: "Madal beat", night: "Night ride" };
const SCALE = [0, 2, 4, 7, 9, 12, 14, 16], note = (n, base = 293.66) => base * 2 ** (n / 12);
export class Radio {
  constructor(sound) { this.sound = sound; this.on = null; }
  play(key) {
    clearInterval(this.timer);
    this.bus?.gain.setTargetAtTime(0, this.bus.context.currentTime, 0.2);
    this.bus = null;
    this.on = key && key !== this.on ? key : null;
    if (!this.on) return null;
    this.sound.wake();
    const c = this.sound.ctx;
    if (!c) return (this.on = null);
    this.bus = c.createGain(); this.bus.gain.value = 0.5;
    const echo = c.createDelay(1), back = c.createGain(); echo.delayTime.value = 0.31; back.gain.value = 0.32;
    this.bus.connect(this.sound.out); this.bus.connect(echo); echo.connect(back).connect(echo); back.connect(this.sound.out);
    this.beat = 0; this.at = c.currentTime + 0.1; this.degree = 3;
    this.timer = setInterval(() => this.more(), 120);
    return this.on;
  }
  voice(f, t, long, gain, { type = "sine", attack = 0.01, glide = 0, wobble = 0, low = 0 } = {}) {
    const c = this.sound.ctx, o = c.createOscillator(), g = c.createGain();
    o.type = type; o.frequency.setValueAtTime(glide || f, t); if (glide) o.frequency.exponentialRampToValueAtTime(f, t + 0.09);
    g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(gain, t + attack); g.gain.setValueAtTime(gain, t + Math.max(attack, long * 0.6)); g.gain.exponentialRampToValueAtTime(0.0001, t + long);
    if (wobble) { const l = c.createOscillator(), d = c.createGain(); l.frequency.value = 5.2; d.gain.setValueAtTime(0, t); d.gain.linearRampToValueAtTime(f * wobble, t + long * 0.5); l.connect(d).connect(o.frequency); l.start(t); l.stop(t + long); }
    let end = o; if (low) { const q = c.createBiquadFilter(); q.type = "lowpass"; q.frequency.value = low; end = o.connect(q); }
    end.connect(g).connect(this.bus); o.start(t); o.stop(t + long + 0.05);
  }
  skin(t, deep, loud) {
    const c = this.sound.ctx, o = c.createOscillator(), g = c.createGain(); o.frequency.setValueAtTime(deep ? 150 : 420, t); o.frequency.exponentialRampToValueAtTime(deep ? 72 : 300, t + 0.09);
    g.gain.setValueAtTime(loud, t); g.gain.exponentialRampToValueAtTime(0.0001, t + (deep ? 0.34 : 0.1)); o.connect(g).connect(this.bus); o.start(t); o.stop(t + 0.4);
  }
  /** Write the next beats a little ahead of time. */
  more() {
    const c = this.sound.ctx;
    if (!this.bus || c.state !== "running") { this.at = Math.max(this.at, c.currentTime + 0.05); return; }
    const step = { flute: 0.36, drum: 0.17, night: 0.145 }[this.on];
    while (this.at < c.currentTime + 0.5) {
      const t = this.at, b = this.beat++, wander = () => (this.degree = Math.max(0, Math.min(SCALE.length - 1, this.degree + Math.round(Math.random() * 3.4 - 1.7))));
      if (this.on === "flute") {
        if (b % 16 === 0) { for (const [n, g] of [[-24, 0.07], [-17, 0.045], [-12, 0.04]]) this.voice(note(n), t, step * 17, g, { type: "sawtooth", attack: 1.4, low: 420 }); }
        if (b % 16 < 13 && Math.random() < 0.55) { const last = note(SCALE[this.degree]), f = note(SCALE[wander()]), long = step * (1 + Math.floor(Math.random() * 3)); this.voice(f, t, long + 0.15, 0.17, { type: "triangle", attack: 0.06, glide: last, wobble: 0.012, low: 2600 }); }
        if (b % 8 === 0) this.skin(t, true, 0.16);
      } else if (this.on === "drum") {
        const p = b % 12; if ([0, 5, 6].includes(p)) this.skin(t, true, 0.42); if ([2, 3, 8, 9, 11].includes(p)) this.skin(t, false, p === 3 ? 0.14 : 0.24);
        if (p % 2 === 0 && Math.random() < 0.7) this.voice(note(SCALE[wander()] - 12), t, 0.3, 0.13, { type: "sawtooth", low: 1700 });
        if (p === 0) this.voice(note([-24, -24, -19, -17][Math.floor(b / 12) % 4]), t, 0.5, 0.2, { type: "triangle" });
      } else {
        const root = [0, -4, 5, 2][Math.floor(b / 32) % 4] - 24, chord = [0, 7, 12, 16, 19, 16, 12, 7];
        this.voice(note(root + 12 + chord[b % 8]), t, 0.2, 0.07, { type: "sawtooth", low: 900 + 700 * Math.sin(b / 23) });
        if (b % 4 === 0) this.skin(t, true, 0.36); if (b % 8 === 4) { const g = this.sound; if (g.on) g.hiss(0.035, 0.1, 5200); }
        if (b % 8 === 0) this.voice(note(root), t, 0.9, 0.16, { type: "triangle" }); if (b % 16 === 0 && Math.random() < 0.7) this.voice(note(SCALE[wander()]), t, 1.9, 0.06, { type: "triangle", attack: 0.2, wobble: 0.006 });
      }
      this.at += step;
    }
  }
}
