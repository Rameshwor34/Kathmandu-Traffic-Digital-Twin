// The valley's directed lanes (KRN1): what street is this, the way to a place, and live traffic that follows the lanes.
// The traffic is simulated here in the browser and is not measured. x runs east and z south, in metres.
const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

export class Roads {
  constructor(buffer) {
    const v = new DataView(buffer), long = v.getUint32(4, true);
    if (v.getUint32(0, true) !== 0x314e524b) throw new Error("The road file is damaged.");
    const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 8, long))), n = (this.n = head.lanes), m = head.points;
    let at = 8 + long;
    const counts = new Uint16Array(buffer, at, 2 * n); at += 4 * n;
    this.name = new Uint16Array(buffer, at, n); at += 2 * n;
    at = Math.ceil((at - 8 - long) / 4) * 4 + 8 + long;
    const delta = new Int32Array(buffer, at, 2 * m); at += 8 * m;
    const links = new Int32Array(buffer, at, head.links); at += 4 * head.links;
    this.kind = new Uint8Array(buffer, at, n); // 1: inside a junction, 2: a road with lane markings
    this.names = ["", ...head.names];
    this.first = new Uint32Array(n + 1);
    this.out = new Uint32Array(n + 1);
    for (let i = 0; i < n; i++) { this.first[i + 1] = this.first[i] + counts[i]; this.out[i + 1] = this.out[i] + counts[n + i]; }
    this.x = new Float32Array(m);
    this.z = new Float32Array(m);
    for (let i = 0, a = 0, b = 0; i < m; i++) { this.x[i] = (a += delta[i]) * 0.05; this.z[i] = (b += delta[m + i]) * 0.05; }
    this.next = new Uint32Array(links.length);
    for (let i = 0; i < n; i++) for (let k = this.out[i]; k < this.out[i + 1]; k++) this.next[k] = i + links[k];
    this.length = new Float32Array(n);
    for (let i = 0; i < n; i++) for (let k = this.first[i] + 1; k < this.first[i + 1]; k++) this.length[i] += Math.hypot(this.x[k] - this.x[k - 1], this.z[k] - this.z[k - 1]);
    // Lanes by 48 m squares.
    this.side = 48; this.wide = 412; this.west = -6700; this.north = -4200;
    const size = this.wide * 260, start = new Uint32Array(size + 1), hits = [];
    for (let i = 0; i < n; i++) {
      let last = -1;
      for (let k = this.first[i] + 1; k < this.first[i + 1]; k++) {
        const c0 = this.cell(this.x[k - 1], this.z[k - 1]), c1 = this.cell(this.x[k], this.z[k]);
        for (let r = Math.min(c0[1], c1[1]); r <= Math.max(c0[1], c1[1]); r++) for (let c = Math.min(c0[0], c1[0]); c <= Math.max(c0[0], c1[0]); c++) {
          const id = r * this.wide + c;
          if (id === last) continue;
          hits.push(id, i); start[id + 1]++; last = id;
        }
      }
    }
    for (let i = 0; i < size; i++) start[i + 1] += start[i];
    const fill = start.slice();
    this.start = start;
    this.ids = new Uint32Array(hits.length / 2);
    for (let i = 0; i < hits.length; i += 2) this.ids[fill[hits[i]]++] = hits[i + 1];
  }
  cell(x, z) { return [clamp(Math.floor((x - this.west) / this.side), 0, this.wide - 1), clamp(Math.floor((z - this.north) / this.side), 0, 259)]; }
  *around(x, z, r) {
    const [a, b] = this.cell(x - r, z - r), [c, d] = this.cell(x + r, z + r);
    for (let j = b; j <= d; j++) for (let i = a; i <= c; i++) for (let k = this.start[j * this.wide + i]; k < this.start[j * this.wide + i + 1]; k++) yield this.ids[k];
  }
  /** The closest lane; `yaw` (0 is north, anticlockwise) prefers lanes that run the same way. */
  near(x, z, { yaw = null, reach = 60, junctions = false, test = null } = {}) {
    for (let r = Math.min(24, reach); ; r = Math.min(reach, r * 3)) {
      let best = null, least = r * r;
      for (const i of this.around(x, z, r)) {
        if ((!junctions && this.kind[i] & 1) || (test && !test(i))) continue;
        let along = 0;
        for (let k = this.first[i] + 1; k < this.first[i + 1]; k++) {
          const ax = this.x[k - 1], az = this.z[k - 1], dx = this.x[k] - ax, dz = this.z[k] - az, l2 = dx * dx + dz * dz || 1e-9, l = Math.sqrt(l2);
          const t = clamp(((x - ax) * dx + (z - az) * dz) / l2, 0, 1), px = ax + dx * t, pz = az + dz * t;
          let d = (px - x) ** 2 + (pz - z) ** 2;
          if (yaw !== null && -Math.sin(yaw) * dx - Math.cos(yaw) * dz < 0) d = (Math.sqrt(d) + 7) ** 2;
          if (d < least) { least = d; best = { lane: i, k, t, x: px, z: pz, along: along + t * l, off: Math.sqrt((px - x) ** 2 + (pz - z) ** 2), yaw: Math.atan2(-dx, -dz) }; }
          along += l;
        }
      }
      if (best || r >= reach) return best;
    }
  }
  /** The shortest legal way over the directed lanes, or null. Lanes in `shut` lead through a wall and are left out. */
  way(from, to, yaw = null) {
    const open = (i) => !this.shut?.has(i), a = this.near(from.x, from.z, { yaw, reach: 400, test: open }); let b = this.near(to.x, to.z, { reach: 600, test: open });
    if (!a || !b) return null;
    const cost = (this.cost ??= new Float64Array(this.n)), back = (this.back ??= new Int32Array(this.n)), heap = [];
    cost.fill(Infinity);
    const push = (id, c, prior) => {
      if (c >= cost[id] || this.shut?.has(id)) return;
      cost[id] = c; back[id] = prior;
      const e = [c + Math.hypot(this.x[this.first[id]] - b.x, this.z[this.first[id]] - b.z), id, c];
      let k = heap.length;
      while (k) { const j = (k - 1) >> 1; if (heap[j][0] <= e[0]) break; heap[k] = heap[j]; k = j; }
      heap[k] = e;
    };
    const pop = () => {
      const root = heap[0], tail = heap.pop();
      if (heap.length) {
        let k = 0;
        while (2 * k + 1 < heap.length) { let j = 2 * k + 1; if (j + 1 < heap.length && heap[j + 1][0] < heap[j][0]) j++; if (heap[j][0] >= tail[0]) break; heap[k] = heap[j]; k = j; }
        heap[k] = tail;
      }
      return root;
    };
    const path = [];
    if (!(a.lane === b.lane && b.along >= a.along)) {
      for (let k = this.out[a.lane]; k < this.out[a.lane + 1]; k++) push(this.next[k], 0, -1);
      let found = false;
      while (heap.length) {
        const [, id, c] = pop();
        if (c !== cost[id]) continue;
        if (id === b.lane) { found = true; break; }
        for (let k = this.out[id]; k < this.out[id + 1]; k++) push(this.next[k], c + this.length[id], id);
      }
      if (!found) { // one-way streets or walls keep the nearest lane out of reach: take the nearest that can be reached
        b = this.near(to.x, to.z, { reach: 300, test: (i) => cost[i] < Infinity });
        if (!b) return null;
      }
      for (let i = b.lane; i !== -1; i = back[i]) path.push(i);
      path.reverse();
    }
    const p = [], s = [], lanes = [];
    let total = 0;
    const add = (x, z, lane) => {
      const n = p.length;
      if (n) { const d = Math.hypot(x - p[n - 1][0], z - p[n - 1][1]); if (d < 0.01) return; total += d; }
      p.push([x, z]); s.push(total); lanes.push(lane);
    };
    add(a.x, a.z, a.lane);
    if (!path.length) for (let k = a.k; k < b.k; k++) add(this.x[k], this.z[k], a.lane);
    else {
      for (let k = a.k; k < this.first[a.lane + 1]; k++) add(this.x[k], this.z[k], a.lane);
      for (const i of path.slice(0, -1)) for (let k = this.first[i]; k < this.first[i + 1]; k++) add(this.x[k], this.z[k], i);
      for (let k = this.first[b.lane]; k < b.k; k++) add(this.x[k], this.z[k], b.lane);
    }
    add(b.x, b.z, b.lane);
    return { p, s, lanes, length: total, turns: this.turns(p, s, lanes), end: [b.x, b.z] };
  }
  /** Turns worth telling a rider about, each with its place along the way and the street that it leads into. */
  turns(p, s, lanes) {
    const out = [], n = p.length;
    for (let i = 1; i < n; i++) {
      if (!(this.kind[lanes[i]] & 1) || this.kind[lanes[i - 1]] & 1) continue;
      let j = i;
      while (j < n - 1 && this.kind[lanes[j]] & 1) j++;
      const at = (d, from, step) => { let k = from; while (k > 0 && k < n - 1 && Math.abs(s[k] - s[from]) < d) k += step; return p[k]; };
      const a = at(9, i - 1, -1), b = p[i - 1], c = p[j - 1], d = at(6, j - 1, 1); // the junction's last point is where the next lane begins
      const bend = wrap(Math.atan2(d[0] - c[0], c[1] - d[1]) - Math.atan2(b[0] - a[0], a[1] - b[1])), name = this.names[this.name[lanes[Math.min(n - 1, j + 1)]]], big = Math.abs(bend);
      if (big > 0.6) {
        const last = out.at(-1), way = big > 2.6 ? "Turn round" : `${big < 1.05 ? "Bear" : big > 2.1 ? "Turn sharp" : "Turn"} ${bend > 0 ? "right" : "left"}`;
        if (!last || s[i - 1] - last.at > 6) out.push({ at: s[i - 1], way, side: big > 2.6 ? 2 : Math.sign(bend), name });
      }
      i = j;
    }
    return out;
  }
  street(x, z) { const l = this.near(x, z, { reach: 40, test: (i) => this.name[i] > 0 }); return l ? this.names[this.name[l.lane]] : ""; }
}

/** How far along a route a point is, searching near the last answer. */
export function follow(way, x, z, last = 0) {
  let best = Infinity, at = last;
  for (let k = 1; k < way.p.length; k++) {
    if (way.s[k] < last - 60) continue;
    if (way.s[k - 1] > last + 260) break;
    const [ax, az] = way.p[k - 1], dx = way.p[k][0] - ax, dz = way.p[k][1] - az, t = clamp(((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz || 1), 0, 1);
    const d = (ax + dx * t - x) ** 2 + (az + dz * t - z) ** 2;
    if (d < best) { best = d; at = way.s[k - 1] + t * (way.s[k] - way.s[k - 1]); }
  }
  return { at, off: Math.sqrt(best) };
}

// Motorcycle, car, bus: length, half width, usual speed (m/s), acceleration, gap kept.
export const SORTS = [{ long: 2, half: 0.42, pace: 11, pull: 2.4, room: 1.2 }, { long: 4.2, half: 0.91, pace: 9.5, pull: 1.7, room: 1.8 }, { long: 10, half: 1.28, pace: 8, pull: 1.1, room: 2.4 }];
const BRAKE = 6.5;

/** Vehicles that follow lanes round the rider, keep their distance and wait for people, the rider and crossing traffic. */
export class Traffic {
  constructor(roads, many = 60, random = Math.random) { Object.assign(this, { roads, many, random, cars: [], id: 1, held: 0, pairs: new Map(), blocked: null }); }
  spot(car, back = 0) {
    // A point `back` metres behind the front bumper, over the lanes already driven.
    const r = this.roads;
    let lane = car.lane, s = car.s - back, i = car.past.length;
    while (s < 0 && i > 0) { lane = car.past[--i]; s += r.length[lane]; }
    return this.point(lane, s);
  }
  point(lane, s) {
    const r = this.roads;
    let k = r.first[lane] + 1;
    const end = r.first[lane + 1] - 1;
    for (; k < end; k++) { const l = Math.hypot(r.x[k] - r.x[k - 1], r.z[k] - r.z[k - 1]); if (s <= l) break; s -= l; }
    const dx = r.x[k] - r.x[k - 1], dz = r.z[k] - r.z[k - 1], l = Math.hypot(dx, dz) || 1;
    return [r.x[k - 1] + (dx / l) * s, r.z[k - 1] + (dz / l) * s, dx / l, dz / l];
  }
  pose(car) {
    const a = this.spot(car), b = this.spot(car, SORTS[car.sort].long * 0.8);
    let dx = a[0] - b[0], dz = a[1] - b[1];
    const l = Math.hypot(dx, dz);
    if (l < 0.3) { dx = a[2]; dz = a[3]; } else { dx /= l; dz /= l; }
    const yaw = Math.atan2(-dx, -dz);
    if (car.yaw === undefined) car.yaw = yaw; else car.yaw += clamp(wrap(yaw - car.yaw), -0.16, 0.16);
    car.dx = -Math.sin(car.yaw); car.dz = -Math.cos(car.yaw);
    car.x = a[0] - dz * car.keep; car.z = a[1] + dx * car.keep;
  }
  choose(lane, sort) {
    const r = this.roads, a = r.out[lane], n = r.out[lane + 1] - a;
    if (!n) return -1;
    let best = r.next[a + Math.floor(this.random() * n)];
    for (let i = 0; i < n; i++) { // mostly stay on larger roads
      const c = r.next[a + i], e = r.out[c] < r.out[c + 1] ? r.next[r.out[c]] : c;
      if (r.kind[e] & 2 && this.random() < (sort ? 0.9 : 0.6)) { best = c; break; }
    }
    return r.shut?.has(best) ? -1 : best;
  }
  add(x, z, near, far) {
    const r = this.roads, turn = this.random() * 6.283, d = near + this.random() * (far - near), px = x + Math.cos(turn) * d, pz = z + Math.sin(turn) * d;
    const big = this.random() < 0.8, at = r.near(px, pz, { reach: 45, test: (i) => r.length[i] > 9 && !r.shut?.has(i) && (!big || (r.kind[i] & 2) > 0) });
    if (!at || (at.x - x) ** 2 + (at.z - z) ** 2 < near * near) return null;
    const main = r.kind[at.lane] & 2, p = this.random(), sort = !main ? (p < 0.86 ? 0 : 1) : p < 0.62 ? 0 : p < 0.92 ? 1 : 2, long = SORTS[sort].long;
    if (r.length[at.lane] < long + 2) return null;
    const s = clamp(at.along, long + 0.5, r.length[at.lane] - 0.5), car = { id: this.id++, lane: at.lane, s, v: 5, past: [], sort, look: Math.floor(this.random() * 4), pace: SORTS[sort].pace * (0.8 + 0.4 * this.random()) * (main ? 1 : 0.55), wait: 0, plan: [] };
    car.side = car.keep = sort ? 0 : (this.random() - 0.5) * 1.1;
    this.pose(car);
    for (const o of this.cars) if ((o.x - car.x) ** 2 + (o.z - car.z) ** 2 < (SORTS[o.sort].long + long + 3) ** 2) return null;
    if (this.blocked?.(car.x, car.z)) return null;
    this.cars.push(car);
    return car;
  }
  /** Do two paths inside a junction come closer than a vehicle's width? */
  cross(a, b) {
    const key = a < b ? a * 300000 + b : b * 300000 + a;
    let hit = this.pairs.get(key);
    if (hit !== undefined) return hit;
    hit = false;
    const la = this.roads.length[a], lb = this.roads.length[b];
    for (let s = 0; s <= la && !hit; s += 1.5) { const p = this.point(a, s); for (let t = 0; t <= lb; t += 1.5) { const q = this.point(b, t); if ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 < 4.8) { hit = true; break; } } }
    if (this.pairs.size > 20000) this.pairs.clear();
    this.pairs.set(key, hit);
    return hit;
  }
  /** `others`: round things in the way, [x, z, radius, speed east, speed south]. */
  step(dt, x, z, others = [], near = 130, far = 300) {
    const r = this.roads;
    this.cars = this.cars.filter((c) => !c.gone && (c.x - x) ** 2 + (c.z - z) ** 2 < (far + 60) ** 2);
    for (let i = 0; i < 3 && this.cars.length < this.many; i++) this.add(x, z, near, far);
    const on = new Map(), inside = [];
    for (const c of this.cars) {
      if (!on.has(c.lane)) on.set(c.lane, []);
      on.get(c.lane).push(c);
      if (r.kind[c.lane] & 1) inside.push(c);
      else if (c.past.length && c.s < SORTS[c.sort].long && r.kind[c.past.at(-1)] & 1) inside.push({ ...c, lane: c.past.at(-1), s: r.length[c.past.at(-1)] + c.s });
    }
    this.held = 0;
    for (const c of this.cars) {
      const sort = SORTS[c.sort], look = 6 + c.v * 2.6;
      while (c.plan.length < 4) { const n = this.choose(c.plan.at(-1) ?? c.lane, c.sort); if (n < 0) break; c.plan.push(n); }
      let gap = Infinity, lead = 0, want = c.pace, yours = false;
      const stop = (d, v, mine = false) => { if (d < gap) { gap = d; lead = v; yours = mine; } };
      // The vehicle ahead, on this lane or the next ones.
      let way = -c.s;
      for (let k = -1; k < c.plan.length && way < look; k++) {
        const lane = k < 0 ? c.lane : c.plan[k];
        for (const o of on.get(lane) ?? []) { const d = way + o.s - SORTS[o.sort].long; if (o !== c && way + o.s > 0.01 && (way + o.s > 0 || o.id < c.id)) stop(d - sort.room, o.v); }
        way += r.length[lane];
      }
      // Slow for bends and wait at a junction for anybody already crossing.
      way = r.length[c.lane] - c.s;
      for (let k = 0; k < c.plan.length && way < look; k++) {
        const lane = c.plan[k];
        if (r.kind[lane] & 1) {
          const a = this.point(lane, 0), b = this.point(lane, r.length[lane]), bend = Math.abs(wrap(Math.atan2(b[2], b[3]) - Math.atan2(a[2], a[3]))), slow = bend > 0.5 ? 4.2 : 8.5;
          want = Math.min(want, Math.sqrt(slow * slow + 2 * 1.6 * Math.max(0, way)));
          if (way > 0 && c.wait < 7) for (const o of inside) {
            if (o.id === c.id || o.lane === lane || (o.x - a[0]) ** 2 + (o.z - a[1]) ** 2 > 1600) continue;
            if (this.cross(lane, o.lane)) { stop(way - 0.7, 0); break; }
          }
          break;
        }
        way += r.length[lane];
      }
      if (r.kind[c.lane] & 1) want = Math.min(want, Math.max(4.2, c.v));
      if (r.out[c.lane] === r.out[c.lane + 1]) stop(r.length[c.lane] - c.s - 0.5, 0);
      // People, the rider and anything else in the way, tested along the path rather than straight ahead.
      let give = 0;
      for (const [ox, oz, size, vx, vz] of others) {
        if ((ox - c.x) ** 2 + (oz - c.z) ** 2 > (look + 4) ** 2) continue;
        let lane = c.lane, s = c.s, k = 0;
        for (let d = 0; d < look; d += 1) {
          while (s > r.length[lane] && k < c.plan.length) { s -= r.length[lane]; lane = c.plan[k++]; }
          const p = this.point(lane, Math.min(s, r.length[lane])), qx = p[0] - p[3] * c.keep, qz = p[1] + p[2] * c.keep;
          const side = Math.abs((ox - qx) * p[3] - (oz - qz) * p[2]), fore = (ox - qx) * p[2] + (oz - qz) * p[3];
          if (side < sort.half + size + 0.25 && Math.abs(fore) < 1) { stop(d + fore - size - 0.9, Math.max(0, vx * p[2] + vz * p[3]), true); give ||= Math.sign((oz - qz) * p[2] - (ox - qx) * p[3]) || 1; break; }
          s += 1;
        }
      }
      // A motorcycle squeezes past on the free side instead of waiting nose to nose.
      if (!c.sort) c.keep = give && gap < 7 ? clamp(c.keep - give * 0.9 * dt, -1.5, 1.5) : c.keep + clamp(c.side - c.keep, -0.5 * dt, 0.5 * dt);
      // Intelligent Driver Model (Treiber, Hennecke and Helbing, 2000).
      const free = 1 - (c.v / Math.max(0.5, want)) ** 4, close = gap < 90 ? (Math.max(0, 0.6 + c.v * 1.1 + (c.v * (c.v - lead)) / (2 * Math.sqrt(sort.pull * 3)))) / Math.max(0.15, gap) : 0;
      let push = clamp(sort.pull * (free - close * close), -BRAKE, sort.pull);
      if (gap < 0.05) push = -BRAKE * 1.6;
      c.v = Math.max(0, c.v + push * dt);
      c.brake = push < -0.8;
      c.wait = c.v < 0.3 ? c.wait + dt : 0;
      if (yours && c.v < 0.4) this.held++;
      if (c.wait > 24 && (c.x - x) ** 2 + (c.z - z) ** 2 > 70 * 70) c.gone = true;
      c.s += c.v * dt;
      while (c.s > r.length[c.lane]) {
        if (!c.plan.length) { c.s = r.length[c.lane]; c.v = 0; c.gone = true; break; }
        c.s -= r.length[c.lane];
        c.past.push(c.lane);
        if (c.past.length > 6) c.past.shift();
        c.lane = c.plan.shift();
      }
      this.pose(c);
    }
    return this.cars;
  }
}
