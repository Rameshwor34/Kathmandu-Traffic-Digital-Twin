// Races against the clock and against your own best ride. No drawing here. The medal times are a guess at a brisk ride.
export const RACES = [
  { id: "bazaar", title: "Bazaar dash", stops: ["Thamel", "Asan Tol", "Indra Chowk", "Basantapur Durbar"], pace: 11 },
  { id: "stupa", title: "Stupa to mandala", stops: ["Boudhanath", "Chabahil", "Maitighar Mandala"], pace: 13 },
  { id: "river", title: "Over the Bagmati", stops: ["Ratna Park", "Patan Durbar Square", "Jawalakhel"], pace: 13 },
  { id: "ring", title: "Ring Road south", stops: ["Satdobato", "Balkhu", "Kalanki"], pace: 19 },
  { id: "east", title: "Road to Bhaktapur", stops: ["Tinkune", "Siddha Pokhari", "Nyatapola Temple"], pace: 17 },
];
export const MEDALS = [["gold", 1, 300], ["silver", 0.82, 180], ["bronze", 0.65, 90]];
export const clockText = (t) => `${Math.floor(t / 60)}:${(t % 60).toFixed(1).padStart(4, "0")}`;
/** Seconds allowed for each medal over a route of this length. */
export const limits = (race, metres) => MEDALS.map(([name, share]) => [name, Math.round(metres / (race.pace * share) + 4)]);

const EVERY = 0.2;
export class Race {
  constructor(race, stops, metres, ghost = null) {
    Object.assign(this, { race, stops, metres, ghost, wait: 3, time: 0, leg: 1, splits: [], track: [], limits: limits(race, metres) });
  }
  get goal() { return this.stops[this.leg]; }
  /** Returns "go", "next" or "done" at the moment that it happens, otherwise null. */
  step(dt, { x, z, yaw, lean }) {
    if (this.wait > 0) { this.wait -= dt; return this.wait <= 0 ? "go" : null; }
    this.time += dt;
    while (this.track.length / 4 * EVERY <= this.time) this.track.push(Math.round(x * 10), Math.round(z * 10), Math.round(yaw * 100), Math.round(lean * 100));
    if (Math.hypot(this.goal.x - x, this.goal.z - z) > 20) return null;
    this.splits.push(this.time);
    return ++this.leg >= this.stops.length ? "done" : "next";
  }
  /** Where the best earlier ride was at this time. */
  rival(time = this.time) {
    const t = this.ghost?.track, n = t ? t.length / 4 : 0, f = Math.min(time / EVERY, n - 1.001), i = Math.floor(f), s = f - i;
    if (n < 2 || f < 0) return null;
    const mix = (k, by) => (t[4 * i + k] + (t[4 * i + 4 + k] - t[4 * i + k]) * s) / by;
    return { x: mix(0, 10), z: mix(1, 10), yaw: mix(2, 100), lean: mix(3, 100) };
  }
  /** Seconds behind (positive) or ahead (negative) of the best ride at the last checkpoint. */
  get gap() { const i = this.splits.length - 1; return i >= 0 && this.ghost?.splits?.[i] ? this.splits[i] - this.ghost.splits[i] : null; }
  get medal() { return this.limits.find(([, t]) => this.time <= t)?.[0] ?? null; }
  get best() { return !this.ghost || this.time < this.ghost.time; }
  record() { return { time: this.time, splits: this.splits, track: this.track }; }
}
