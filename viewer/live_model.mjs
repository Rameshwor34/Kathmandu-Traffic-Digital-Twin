// Microscopic traffic model for the live page. No DOM, so it also runs in Node.
// Vehicles follow the car ahead (Intelligent Driver Model) on the valley's main roads and turn at random,
// favouring larger roads. Demand is synthetic: see data/live_demand.json. It is not SUMO.

export const TYPES = {  // length m (motorcycles ride two abreast), standstill gap m, headway s, top speed m/s
  motorcycle: {length: 1.1, drawn: 2, width: .8, gap: .6, headway: .8, top: 16},
  car: {length: 4.3, drawn: 4.3, width: 1.8, gap: 1.5, headway: 1.2, top: 16},
  van: {length: 5.5, drawn: 5.5, width: 2, gap: 1.5, headway: 1.3, top: 14},
  tempo: {length: 3.2, drawn: 3.2, width: 1.5, gap: 1.2, headway: 1.2, top: 11},
  heavy: {length: 10, drawn: 10, width: 2.5, gap: 2, headway: 1.6, top: 12},
};
export const TYPE_NAMES = Object.keys(TYPES);
const PARAMS = TYPE_NAMES.map(name => TYPES[name]);
const CLASS_WEIGHT = [5, 4, 3.5, 2.5, 1];
const ACCEL = 1.4, BRAKE = 2.2, HARD_BRAKE = 7;
const CYCLE = 80, BETWEEN = 4;      // assumed signals: equal stages, 4 s between greens
const TRIP_M = 5000;                // assumed mean trip on these roads
const STUCK_S = 180;                // a vehicle that cannot move for this long is taken off and counted
const KATHMANDU_OFFSET_S = (5 * 60 + 45) * 60;

/** Seconds since midnight and weekday (0 = Sunday) in Kathmandu for a Unix time in milliseconds. */
export function kathmanduClock(ms) {
  const local = Math.floor(ms / 1000) + KATHMANDU_OFFSET_S;
  return {second: ((local % 86400) + 86400) % 86400, weekday: (Math.floor(local / 86400) + 4) % 7};
}

export function checkDemand(demand) {
  const hours = demand.hourly_percent, mix = Object.values(demand.mix);
  const sum = list => list.reduce((a, b) => a + b, 0);
  if (hours.length !== 24 || hours.some(x => !(x >= 0)) || Math.abs(sum(hours) - 100) > .5) throw Error('hourly_percent must hold 24 shares that add up to 100');
  if (Object.keys(demand.mix).some(name => !TYPES[name]) || Math.abs(sum(mix) - 1) > .005) throw Error('mix must share 1 among the known vehicle types');
  if (!['assumed', 'observed'].includes(demand.basis)) throw Error('basis must be assumed or observed');
  if (demand.basis === 'observed' && !demand.sources?.length) throw Error('observed demand needs a source');
  if (!(demand.peak_vehicles > 0 && demand.saturday_factor >= 0)) throw Error('peak_vehicles and saturday_factor are needed');
  return demand;
}

/** Vehicles wanted on the roads: hourly shares placed at half past and joined by straight lines. */
export function targetVehicles(demand, second, weekday) {
  const h = second / 3600 - .5, i = Math.floor(h), f = h - i;
  const share = k => demand.hourly_percent[(k + 24) % 24];
  const now = share(i) * (1 - f) + share(i + 1) * f;
  return Math.round(demand.peak_vehicles * now / Math.max(...demand.hourly_percent) * (weekday === 6 ? demand.saturday_factor : 1));
}

function random(seed) {  // mulberry32
  let a = seed >>> 0;
  return () => {
    a = a + 0x6D2B79F5 | 0;
    let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}

function pick(weights, total, r) {
  let x = r * total;
  for (let i = 0; i < weights.length; i++) if ((x -= weights[i]) < 0) return i;
  return weights.length - 1;
}

export function buildLinks(data) {
  const links = data.roads.map(([name, kind, lanes, kmh, signal, stage, flat], id) => {
    const xy = [], at = [0];
    let x = 0, y = 0;
    for (let i = 0; i < flat.length; i += 2) {
      x += flat[i] * data.meta.unit_m; y += flat[i + 1] * data.meta.unit_m;
      if (xy.length) at.push(at.at(-1) + Math.hypot(x - xy.at(-2), y - xy.at(-1)));
      xy.push(x, y);
    }
    const n = xy.length;
    return {id, name: data.names[name], kind, lanes, speed: kmh / 3.6, signal, stage, xy, at, length: Math.max(at.at(-1), 1),
      into: Math.atan2(xy[3] - xy[1], xy[2] - xy[0]), out: Math.atan2(xy[n - 1] - xy[n - 3], xy[n - 2] - xy[n - 4]),
      queues: Array.from({length: lanes}, () => []), next: [], from: []};
  });
  data.next.forEach((ids, a) => {
    const link = links[a];
    link.next = ids.map(b => {
      let turn = Math.abs(links[b].into - link.out) % (2 * Math.PI);
      turn = Math.min(turn, 2 * Math.PI - turn);
      return {to: links[b], corner: turn < .5 ? 99 : turn < 1.2 ? 8 : 5,
        weight: CLASS_WEIGHT[links[b].kind] * links[b].lanes * Math.exp(-turn)};
    });
    for (const b of ids) links[b].from.push(link);
  });
  // A signal whose main-road approaches all share one stage gives the rest of its cycle, a quarter, to side roads.
  const stages = new Map();
  for (const link of links) if (link.signal >= 0) stages.set(link.signal, (stages.get(link.signal) || new Set()).add(link.stage));
  for (const link of links) if (link.signal >= 0) {
    const two = stages.get(link.signal).size > 1;
    link.greenFrom = two ? link.stage * CYCLE / 2 : 0;
    link.greenTo = (two ? link.greenFrom + CYCLE / 2 : CYCLE * .75) - BETWEEN;
  }
  return links;
}

export class LiveModel {
  constructor(data, demand, seed = 1) {
    this.demand = checkDemand(demand);
    this.links = buildLinks(data);
    this.random = random(seed);
    this.vehicles = [];
    this.time = 0;
    this.finished = this.removed = 0;
    this.mix = TYPE_NAMES.map(name => demand.mix[name] || 0);
    const [mx, my] = [334402 - data.meta.origin[0], 3066000 - data.meta.origin[1]];  // near Narayanhiti
    this.starts = this.links.map(link => {
      const half = link.xy.length / 4 | 0, r = Math.hypot(link.xy[2 * half] - mx, link.xy[2 * half + 1] - my);
      return link.length < 12 ? 0 : link.length * link.lanes * CLASS_WEIGHT[link.kind] * (.12 + Math.exp(-r / 4000));
    });
    this.startTotal = this.starts.reduce((a, b) => a + b, 0);
  }

  /** Empty the roads, place the vehicles for this time of day and let the queues form. */
  reset(second, weekday, settle = 240) {
    for (const link of this.links) link.queues.forEach(queue => queue.length = 0);
    this.vehicles.length = 0;
    this.time = second - settle;
    this.weekday = weekday;
    for (let tries = 0; tries < 8 && this.vehicles.length < this.target(); tries++) this.fill(Infinity);
    for (let t = 0; t < settle; t++) this.step(1);
    this.finished = this.removed = 0;
  }

  target() {
    const day = Math.floor(this.time / 86400);
    return targetVehicles(this.demand, this.time - day * 86400, (this.weekday + day + 7) % 7);
  }

  fill(most) {
    for (let i = Math.min(most, this.target() - this.vehicles.length); i > 0; i--) this.enter();
  }

  enter() {
    const link = this.links[pick(this.starts, this.startTotal, this.random())];
    const lane = this.random() * link.lanes | 0, queue = link.queues[lane], pos = this.random() * link.length;
    const type = pick(this.mix, 1, this.random()), p = PARAMS[type];
    let i = 0;
    while (i < queue.length && queue[i].pos > pos) i++;
    const ahead = queue[i - 1], behind = queue[i];
    if (ahead && ahead.pos - PARAMS[ahead.type].length - p.gap < pos || behind && pos - p.length - 2 < behind.pos) return;
    const v = {type, link, lane, pos, speed: ahead ? Math.min(ahead.speed, link.speed) : link.speed * .6, wait: 0,
      left: -Math.log(1 - this.random()) * TRIP_M, turn: null, moved: 0, side: this.random() - .5};
    v.turn = this.choose(link);
    queue.splice(i, 0, v);
    this.vehicles.push(v);
  }

  /** Next road at random: larger and straighter ones are likelier, full ones less so. */
  choose(link) {
    if (link.next.length === 1) return link.next[0];
    let total = 0;
    const weights = link.next.map(({to, weight}) => {
      let count = 0;
      for (const queue of to.queues) count += queue.length;
      const w = weight * Math.max(.02, 1 - 6 * count / (to.length * to.lanes)) ** 2;
      total += w;
      return w;
    });
    return link.next[pick(weights, total, this.random())];
  }

  green(link) {
    if (link.signal < 0) return true;
    const t = (this.time + link.signal * 17) % CYCLE;
    return t >= link.greenFrom && t < link.greenTo;
  }

  /** At a junction without signals, wait for a vehicle on a larger road that is about to take the same exit. */
  mustYield(vehicle) {
    if (vehicle.link.signal >= 0 || vehicle.wait > 15) return false;
    for (const other of vehicle.turn.to.from) {
      if (other.kind >= vehicle.link.kind || !this.green(other)) continue;
      for (const queue of other.queues) {
        const first = queue[0];
        if (first && first.turn.to === vehicle.turn.to && other.length - first.pos < first.speed * 2.5 + 3) return true;
      }
    }
    return false;
  }

  step(dt) {
    this.time += dt;
    this.tick = (this.tick || 0) + 1;
    const gone = [];
    for (const link of this.links) for (let lane = 0; lane < link.lanes; lane++) {
      const queue = link.queues[lane];
      let ahead = null, front = 0, leaves = false;  // front: where the leader is, measured along this road
      for (let i = 0; i < queue.length; i++) {
        const v = queue[i];
        if (v.moved === this.tick) { ahead = v; front = v.pos; continue; }
        v.moved = this.tick;
        const p = PARAMS[v.type], toEnd = link.length - v.pos;
        let limit = Math.min(link.speed, p.top), space = Infinity, closing = 0, open = true, exit = null;
        if (ahead) {
          space = front - PARAMS[ahead.type].length - v.pos;
          closing = v.speed - ahead.speed;
        } else if (v.left > 0) {
          open = this.green(link) && !(toEnd < 25 && this.mustYield(v));
          if (open) {
            exit = this.exitLane(v);
            const last = exit.queue.at(-1);
            if (last) {
              space = toEnd + last.pos - PARAMS[last.type].length;
              closing = v.speed - last.speed;
            }
            limit = Math.min(limit, Math.sqrt(v.turn.corner ** 2 + 2 * BRAKE * Math.max(0, toEnd)));
          }
          if (!open) { space = toEnd + p.gap; closing = v.speed; }
        }
        const wanted = p.gap + Math.max(0, v.speed * p.headway + v.speed * closing / (2 * Math.sqrt(ACCEL * BRAKE)));
        const a = ACCEL * (1 - (v.speed / limit) ** 4 - (space === Infinity ? 0 : (wanted / Math.max(space, .1)) ** 2));
        const before = v.pos;
        v.speed = Math.max(0, v.speed + Math.max(-HARD_BRAKE, a) * dt);
        v.pos += v.speed * dt;
        if (ahead) v.pos = Math.min(v.pos, link.length, Math.max(before, front - PARAMS[ahead.type].length - .3));
        else if (!open) v.pos = Math.min(v.pos, link.length);
        else if (space < Infinity) v.pos = Math.min(v.pos, Math.max(before, before + space - .3));
        if (space < Infinity) v.speed = Math.min(v.speed, (v.pos - before) / dt);
        v.left -= v.pos - before;
        front = v.pos;
        v.wait = v.speed < .3 ? v.wait + dt : 0;
        if (v.wait > STUCK_S) { gone.push(v); this.removed++; }
        else if (!ahead && v.pos >= link.length && open) {
          if (exit) {
            leaves = true;
            v.pos = Math.min(v.pos - link.length, v.turn.to.length);
            front = link.length + v.pos;
            v.link = v.turn.to; v.lane = exit.lane; v.turn = this.choose(v.link);
            exit.queue.push(v);
          } else { gone.push(v); this.finished++; }
        }
        ahead = v;
      }
      if (leaves) queue.shift();
    }
    if (gone.length) {
      const out = new Set(gone);
      for (const v of gone) { const queue = v.link.queues[v.lane]; queue.splice(queue.indexOf(v), 1); }
      this.vehicles = this.vehicles.filter(v => !out.has(v));
    }
    this.fill(Math.ceil(400 * dt));
  }

  /** The exit lane with most room, keeping to the own lane on a tie. */
  exitLane(v) {
    let best = null;
    const room = queue => queue.length ? queue.at(-1).pos : Infinity;
    v.turn.to.queues.forEach((queue, lane) => {
      const score = room(queue);
      if (!best || score > best.score || score === best.score && lane === v.lane) best = {queue, lane, score};
    });
    return best;
  }

  summary() {
    let speed = 0, slow = 0;
    for (const v of this.vehicles) { speed += v.speed; slow += v.speed < 5 / 3.6; }
    const n = this.vehicles.length || 1;
    return {vehicles: this.vehicles.length, kmh: speed / n * 3.6, crawling: slow / n};
  }
}

/** Point and direction at a distance along a link, offset to the vehicle's lane. */
export function place(link, pos, lane = (link.lanes - 1) / 2, side = 0) {
  const {xy, at} = link;
  let i = 1;
  while (i < at.length - 1 && at[i] < pos) i++;
  const span = at[i] - at[i - 1] || 1, f = Math.min(1, (pos - at[i - 1]) / span);
  const dx = (xy[2 * i] - xy[2 * i - 2]) / span, dy = (xy[2 * i + 1] - xy[2 * i - 1]) / span;
  const off = ((link.lanes - 1) / 2 - lane) * 3.1 + side;  // lane 0 is the left kerb
  return [xy[2 * i - 2] + dx * span * f - dy * off, xy[2 * i - 1] + dy * span * f + dx * off, Math.atan2(dy, dx)];
}
