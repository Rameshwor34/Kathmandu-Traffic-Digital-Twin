// Movement of vehicles, people and pigeons in the walkable squares. No drawing here, so it can be tested on its own.
// Everything is illustrative: invented people, and SUMO traffic that only slows or waits when a visitor is in the way.

const SIZE = [{ long: 2, half: 0.42 }, { long: 4.2, half: 0.91 }, { long: 10, half: 1.28 }]; // motorcycle, car, bus
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));

/** Distance from a point to a vehicle's rectangle; negative inside. The position of a vehicle is its front bumper. */
export function gap(body, x, z) {
  const ax = x - body.x, az = z - body.z, along = ax * body.dx + az * body.dz, side = Math.abs(ax * body.dz - az * body.dx);
  return Math.max(side - body.half, along, -along - body.long);
}

/** Replays vehicle paths. Each vehicle has its own clock, which slows when the visitor or a waiting vehicle is ahead. */
export class Traffic {
  constructor(ways, seconds) {
    this.ways = ways.map((w, id) => ({ ...w, id, lag: 0, rate: 1, wait: 0, seen: false }));
    this.seconds = seconds - 1;
    this.time = 0;
    this.bodies = [];
    this.held = 0;
  }
  place(w, time) {
    const f = time - w.from, i = Math.floor(f), last = w.at.length / 3 - 1;
    if (f < 0 || i >= last) return null;
    const a = w.at, k = 3 * i, s = f - i, mx = a[k + 3] - a[k], mz = a[k + 4] - a[k + 1], speed = Math.hypot(mx, mz);
    if (speed > 45) return null;
    const yaw = a[k + 2] + wrap(a[k + 5] - a[k + 2]) * s;
    return { id: w.id, type: w.type, look: w.look, x: a[k] + mx * s, z: a[k + 1] + mz * s, yaw, dx: -Math.sin(yaw), dz: -Math.cos(yaw),
      speed, half: SIZE[w.type].half, long: SIZE[w.type].long, lag: w.lag };
  }
  /** Share of normal speed at which this vehicle can still stop before a point with some room round it. */
  static limit(car, x, z, room) {
    const ax = x - car.x, az = z - car.z, ahead = ax * car.dx + az * car.dz, side = Math.abs(ax * car.dz - az * car.dx);
    if (ahead < -0.15 || side > car.half + room) return 1;
    return clamp(Math.sqrt(7 * Math.max(0, ahead - room - 0.9)) / Math.max(1, car.speed), 0, 1);
  }
  /** The same along the recorded path, for a visitor round a bend. */
  bend(w, car, x, z, room) {
    if ((car.x - x) ** 2 + (car.z - z) ** 2 > 1600 || gap(car, x, z) < room) return 1;
    let far = 0, last = car;
    for (let t = 0.2; t <= 3.2; t += 0.2) {
      const next = this.place(w, this.time - w.lag + t);
      if (!next) break;
      far += Math.hypot(next.x - last.x, next.z - last.z);
      last = next;
      if (gap(next, x, z) < room) return clamp(Math.sqrt(7 * Math.max(0, far - 1.2)) / Math.max(1, car.speed), 0, 1);
    }
    return 1;
  }
  /** Move by dt seconds. `visitor` is a list of points [x, z, radius] that vehicles must not touch. */
  step(dt, visitor = []) {
    this.time += dt;
    if (this.time >= this.seconds) {
      this.time %= this.seconds;
      for (const w of this.ways) { w.lag = 0; w.rate = 1; w.seen = false; }
    }
    const before = this.bodies, now = [];
    this.held = 0;
    for (const w of this.ways) {
      const car = this.place(w, this.time - w.lag);
      if (!car) continue;
      if (!w.seen && visitor.some(([x, z]) => gap(car, x, z) < 7)) { w.lag += dt; continue; } // never appear beside the visitor
      w.seen = true;
      let free = 1, byVisitor = false, blocked = false;
      for (const [x, z, r] of visitor) {
        const l = Math.min(Traffic.limit(car, x, z, r), this.bend(w, car, x, z, r));
        if (l < free) { free = l; byVisitor = true; }
      }
      // The recorded traffic already keeps its own distances, so only look around once someone has been held up.
      for (const o of before) {
        if (o.id === w.id || !(w.lag > 0.05 || o.lag > 0.05)) continue;
        const same = o.dx * car.dx + o.dz * car.dz;
        if (same < -0.5 || (o.x - car.x) ** 2 + (o.z - car.z) ** 2 > 1600) continue;
        let l = 1;
        for (const s of [0, 0.5, 1]) l = Math.min(l, Traffic.limit(car, o.x - o.dx * o.long * s, o.z - o.dz * o.long * s, same > 0.75 ? o.half : 1.1));
        if (l >= free) continue;
        // Two crossing vehicles must not wait for each other for ever.
        if (same <= 0.75 && (w.wait > 4 || (o.wait > 0.5 && w.id < o.id))) continue;
        free = l; byVisitor = false; blocked = same <= 0.75;
      }
      w.wait = blocked && free < 0.1 ? w.wait + dt : 0;
      const want = free < 1 ? free : w.lag > 0.01 ? 1.15 : 1;
      w.rate = want < w.rate ? want : Math.min(want, w.rate + 0.7 * dt);
      w.lag = Math.max(0, w.lag + dt * (1 - w.rate));
      if (byVisitor && free < 0.15) this.held++;
      const moved = this.place(w, this.time - w.lag) ?? car;
      moved.wait = w.wait;
      now.push(moved);
    }
    return (this.bodies = now);
  }
}

/** People who stand, stroll between two points, walk round a stupa, or wander over open ground. */
export class Crowd {
  /** open(x, z) says whether a person can stand there. */
  constructor({ roles = [], kora = null, wanderers = 0, centre = [0, 0], span = 45, open = () => true, random = Math.random }) {
    this.open = open;
    this.random = random;
    this.centre = centre;
    this.span = span;
    this.kora = kora;
    this.people = [];
    for (const [act, who, x, y, z, yaw, tx, tz] of roles) {
      this.people.push(act === 0 && tx !== undefined
        ? { kind: "stroll", who, x, z, a: [x, z], b: [tx, tz], way: 0, along: random(), pace: 1.05 + random() * 0.4, yaw: 0, act: 0, beat: random() * 9 }
        : { kind: "stand", who, x, z, home: yaw, yaw, act: act || 1, beat: random() * 8 });
    }
    if (kora) {
      for (let i = 0; i < kora.people; i++) {
        this.people.push({ kind: "kora", who: (i * 7 + 3) % 12, turn: (i * Math.PI * 2) / kora.people + (i % 3) * 0.04, out: 2.1 + (i % 4) * 0.5,
          pace: 0.85 + (i % 7) * 0.05, x: 0, z: 0, yaw: 0, act: 0, beat: i * 0.37 });
      }
    }
    for (let i = 0; i < wanderers; i++) {
      const at = this.spot(centre, 2, span);
      if (at) this.people.push({ kind: "wander", who: (i * 5 + 1) % 12, x: at[0], z: at[1], yaw: random() * 6.28, act: 0, pace: 0.95 + random() * 0.45, rest: random() * 4, beat: random() * 9, goal: null });
    }
    this.step(0, 1e6, 1e6);
  }
  spot([x, z], near, far) {
    for (let i = 0; i < 40; i++) {
      const a = this.random() * Math.PI * 2, r = near + (far - near) * Math.sqrt(this.random()), px = x + Math.cos(a) * r, pz = z + Math.sin(a) * r;
      if (this.open(px, pz)) return [px, pz];
    }
    return null;
  }
  clear(x, z, tx, tz) {
    const n = Math.ceil(Math.hypot(tx - x, tz - z) / 0.35);
    for (let i = 1; i <= n; i++) if (!this.open(x + ((tx - x) * i) / n, z + ((tz - z) * i) / n)) return false;
    return true;
  }
  /** Radius of the outer wall of the stupa in one compass direction (radians, clockwise from north). */
  wall(turn) {
    const list = this.kora.wall, f = ((turn / (Math.PI * 2)) % 1 + 1) % 1 * list.length, i = Math.floor(f) % list.length;
    return list[i] + (list[(i + 1) % list.length] - list[i]) * (f % 1);
  }
  step(dt, px, pz) {
    for (const p of this.people) {
      const near = (p.x - px) ** 2 + (p.z - pz) ** 2;
      if (p.greet > 0) {
        p.greet -= dt;
        p.act = 2;
        this.face(p, Math.atan2(p.x - px, p.z - pz), dt);
        p.beat += dt;
        continue;
      }
      if (p.kind === "stand") {
        p.act = p.act === 2 && p.was ? p.was : p.act;
        this.face(p, near < 11 ? Math.atan2(p.x - px, p.z - pz) : p.home, dt); // turn towards a visitor who stops beside them
        p.beat += dt;
        continue;
      }
      if (p.kind === "wander" && !p.goal) {
        p.rest -= dt;
        p.act = 1;
        p.beat += dt;
        if (p.rest > 0) continue;
        for (let i = 0; i < 6 && !p.goal; i++) {
          const g = this.spot([p.x, p.z], 5, 24);
          if (g && Math.hypot(g[0] - this.centre[0], g[1] - this.centre[1]) < this.span && this.clear(p.x, p.z, ...g)) p.goal = g;
        }
        p.rest = 1;
        if (!p.goal) continue;
      }
      let x, z;
      const go = p.pace * dt;
      if (p.kind === "stroll") {
        const from = p.way ? p.b : p.a, to = p.way ? p.a : p.b, long = Math.max(0.1, Math.hypot(to[0] - from[0], to[1] - from[1]));
        const next = p.along + go / long;
        if (next >= 1) { p.way ^= 1; p.along = 0; continue; }
        x = from[0] + (to[0] - from[0]) * next;
        z = from[1] + (to[1] - from[1]) * next;
        if (!this.meets(p, x, z, px, pz)) p.along = next; else { x = p.x; z = p.z; }
        this.face(p, Math.atan2(from[0] - to[0], from[1] - to[1]), dt || 9);
      } else if (p.kind === "kora") {
        const k = this.kora, next = p.turn + go / (this.wall(p.turn) + p.out), r = this.wall(next) + p.out;
        x = k.x + Math.sin(next) * r;
        z = k.z - Math.cos(next) * r;
        if (dt && this.meets(p, x, z, px, pz)) { x = p.x; z = p.z; } else p.turn = next;
        this.face(p, -p.turn - Math.PI / 2, dt || 9); // clockwise, the stupa on the right
      } else {
        const dx = p.goal[0] - p.x, dz = p.goal[1] - p.z, left = Math.hypot(dx, dz);
        if (left < 0.25) { p.goal = null; p.rest = this.random() < 0.45 ? 0 : 1.5 + this.random() * 6; continue; }
        this.face(p, Math.atan2(-dx, -dz), dt);
        x = p.x + (dx / left) * go;
        z = p.z + (dz / left) * go;
        if (this.meets(p, x, z, px, pz)) { x = p.x; z = p.z; p.stuck = (p.stuck ?? 0) + dt; if (p.stuck > 1.5) { p.goal = null; p.rest = 0; p.stuck = 0; } }
      }
      const walked = Math.hypot(x - p.x, z - p.z);
      p.act = dt && walked < go * 0.3 ? 1 : 0;
      p.beat += p.act ? dt : walked < 1 ? walked : 0; // walking is timed by distance so that feet do not slide
      p.x = x;
      p.z = z;
    }
    return this.people;
  }
  /** Would this step bring the person closer into the visitor's space? */
  meets(p, x, z, px, pz) {
    const d = (x - px) ** 2 + (z - pz) ** 2;
    return d < 0.72 && d < (p.x - px) ** 2 + (p.z - pz) ** 2;
  }
  face(p, yaw, dt) { p.yaw += clamp(wrap(yaw - p.yaw), -3.2 * dt, 3.2 * dt); }
  /** The closest person in front of the visitor, within a few steps. */
  nearest(px, pz, lx, lz, reach = 3.2) {
    let best = null, least = reach * reach;
    for (const p of this.people) {
      const dx = p.x - px, dz = p.z - pz, d = dx * dx + dz * dz;
      if (d < least && dx * lx + dz * lz > 0) { least = d; best = p; }
    }
    return best;
  }
  greet(p) {
    if (p.kind === "stand" && p.act !== 2) p.was = p.act;
    p.greet = 4;
  }
}

/** A flock that flies up when someone walks into it and settles again later. */
export class Flock {
  constructor(list, random = Math.random) {
    this.birds = list.map(([x, y, z, yaw, size]) => ({ x, y, z, yaw, size, home: [x, y, z], air: 0, vx: 0, vz: 0, up: 0, random: random() }));
    this.scared = 0;
  }
  step(dt, px, pz) {
    this.scared = 0;
    for (const b of this.birds) {
      if (b.air <= 0) {
        if ((b.x - px) ** 2 + (b.z - pz) ** 2 > 9 + 9 * b.random) continue;
        const a = Math.atan2(b.x - px, b.z - pz) + (b.random - 0.5) * 1.6, v = 4.5 + 3 * b.random;
        b.vx = Math.sin(a) * v;
        b.vz = Math.cos(a) * v;
        b.long = b.air = 7 + 5 * b.random;
        this.scared++;
      }
      b.air -= dt;
      const t = 1 - Math.max(0, b.air) / b.long, out = Math.sin(Math.PI * t); // out over an arc and back home
      const bend = t * 2.4 + b.random;
      const x = b.home[0] + (b.vx * Math.cos(bend) - b.vz * Math.sin(bend)) * out * 2.2, z = b.home[2] + (b.vz * Math.cos(bend) + b.vx * Math.sin(bend)) * out * 2.2;
      if (x !== b.x || z !== b.z) b.yaw = Math.atan2(b.x - x, b.z - z);
      b.x = x;
      b.z = z;
      b.y = b.home[1] + out * (4 + 3 * b.random);
      if (b.air <= 0) { [b.x, b.y, b.z] = b.home; b.long = 0; }
    }
    return this.birds;
  }
}

/** A motorcycle the visitor rides: single-track steering with lean. */
export class Ride {
  constructor(x, z, yaw) { Object.assign(this, { x, z, yaw, speed: 0, steer: 0, lean: 0 }); }
  step(dt, gas, turn, free) {
    const v = this.speed;
    if (gas > 0) this.speed = Math.min(13, v + 3.4 * gas * dt * (1 - v / 15));
    else if (gas < 0) this.speed = v > 0.1 ? Math.max(0, v - 7 * dt) : Math.max(-1.2, v - 1.5 * dt);
    else this.speed = v > 0 ? Math.max(0, v - 1.1 * dt) : Math.min(0, v + 2 * dt);
    const most = 0.62 / (1 + Math.abs(v) * 0.19);
    this.steer += clamp(turn * most - this.steer, -2 * dt, 2 * dt);
    const rate = (this.speed / 1.32) * Math.tan(this.steer);
    this.yaw += rate * dt;
    this.lean += (Math.atan((this.speed * rate) / 9.81) - this.lean) * Math.min(1, dt * 7);
    const dx = -Math.sin(this.yaw) * this.speed * dt, dz = -Math.cos(this.yaw) * this.speed * dt;
    if (free(this.x + dx, this.z + dz)) { this.x += dx; this.z += dz; return false; }
    const hit = Math.abs(this.speed) > 1.5;
    this.speed *= -0.15;
    return hit;
  }
}
