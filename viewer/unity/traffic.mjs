// Worker: runs the live page's traffic model and sends Unity the vehicles near the camera once a second.
import {LiveModel, TYPE_NAMES, place} from '../live/live_model.mjs';

export const ORIGIN = [334488.94, 3066643.29];  // Unity's zero point, EPSG:32645
const STEP = .5, REACH = 900, MOST = 700;
const GHOST = TYPE_NAMES.indexOf('car');

/** Six numbers per vehicle near a point: id, type, x, z, heading in degrees clockwise from north, speed in m/s. */
export function nearby(model, x, z, shift) {
  const found = [];
  for (const link of model.links) {
    const [x0, y0, x1, y1] = link.box ||= bounds(link);
    if (x0 - REACH > x - shift[0] || x1 + REACH < x - shift[0] || y0 - REACH > z - shift[1] || y1 + REACH < z - shift[1]) continue;
    for (const queue of link.queues) for (const v of queue) if (!v.ghost) {
      const side = TYPE_NAMES[v.type] === 'motorcycle' ? v.side * 1.6 : v.side * .3;
      const [px, py, angle] = place(link, Math.min(v.pos, link.length), v.lane, side);
      const far = Math.hypot(px + shift[0] - x, py + shift[1] - z);
      if (far > REACH) continue;
      v.id ||= model.issued = (model.issued || 0) + 1;
      found.push([far, v.id, v.type, px + shift[0], py + shift[1], 90 - angle * 180 / Math.PI, v.speed]);
    }
  }
  found.sort((a, b) => a[0] - b[0]);
  return Float32Array.from(found.slice(0, MOST).flatMap(row => row.slice(1)));
}

function bounds(link) {
  const box = [Infinity, Infinity, -Infinity, -Infinity];
  for (let i = 0; i < link.xy.length; i += 2) {
    box[0] = Math.min(box[0], link.xy[i]); box[1] = Math.min(box[1], link.xy[i + 1]);
    box[2] = Math.max(box[2], link.xy[i]); box[3] = Math.max(box[3], link.xy[i + 1]);
  }
  return box;
}

/** Put the visitor's car into the queue of the lane it is on, so that the traffic behind it brakes. */
export function insert(model, car, shift) {
  const x = car.x - shift[0], y = car.z - shift[1];
  let best = null;
  for (const link of model.links) {
    const box = link.box ||= bounds(link);
    if (x < box[0] - 12 || x > box[2] + 12 || y < box[1] - 12 || y > box[3] + 12) continue;
    for (let i = 0; i + 3 < link.xy.length; i += 2) {
      const dx = link.xy[i + 2] - link.xy[i], dy = link.xy[i + 3] - link.xy[i + 1], span = Math.hypot(dx, dy) || 1;
      const t = Math.max(0, Math.min(1, ((x - link.xy[i]) * dx + (y - link.xy[i + 1]) * dy) / span ** 2));
      const ax = x - link.xy[i] - dx * t, ay = y - link.xy[i + 1] - dy * t;
      const along = Math.cos((90 - car.yaw) * Math.PI / 180) * dx / span + Math.sin((90 - car.yaw) * Math.PI / 180) * dy / span;
      const gap = Math.hypot(ax, ay), left = (dx * ay - dy * ax) / span;
      if (along > .5 && gap < link.lanes * 1.55 + 1.5 && (!best || gap < best.gap)) best = {link, gap, left, pos: link.at[i / 2] + span * t};
    }
  }
  if (!best) return null;
  const {link, pos} = best;
  const lane = Math.max(0, Math.min(link.lanes - 1, Math.round((link.lanes - 1) / 2 - best.left / 3.1)));
  const queue = link.queues[lane];
  const ghost = {ghost: true, type: GHOST, link, lane, pos, speed: Math.max(0, car.speed), wait: 0, left: 1, turn: link.next[0] || {to: link}, side: 0};
  let i = 0;
  while (i < queue.length && queue[i].pos > pos) i++;
  queue.splice(i, 0, ghost);
  return () => queue.splice(queue.indexOf(ghost), 1);
}

export function advance(model, seconds, car, shift) {
  for (let t = 0; t < seconds; t += STEP) {
    const remove = car && insert(model, car, shift);
    if (remove) for (const v of model.links.flatMap(l => l.queues.flat()).filter(v => v.ghost)) v.moved = (model.tick || 0) + 1;
    model.step(STEP);
    remove?.();
  }
}

if (typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope) {
  let model, shift, seen = {x: 0, z: 0}, car = null, running = true;
  const unzip = async url => JSON.parse(await new Response((await fetch(url)).body.pipeThrough(new DecompressionStream('gzip'))).text());
  const send = () => {
    const rows = nearby(model, seen.x, seen.z, shift);
    postMessage({frame: rows, total: model.vehicles.length}, [rows.buffer]);
  };
  onmessage = async ({data}) => {
    if (data.start) {
      const [roads, demand] = await Promise.all([unzip('../live/data/live_network.json.gz'),
        fetch('../live/data/live_demand.json').then(r => r.json())]);
      shift = [roads.meta.origin[0] - ORIGIN[0], roads.meta.origin[1] - ORIGIN[1]];
      model = new LiveModel(roads, demand, Date.now() >>> 0);
      seen = data.start.seen;
      model.reset(data.start.second, data.start.weekday, 150);
      for (let i = 0; i < 10; i++) { advance(model, 1, null, shift); send(); }  // Unity keeps a few seconds in hand
      setInterval(() => { if (running) { advance(model, 1, car, shift); send(); } }, 1000);
    }
    if (data.seen) { seen = data.seen; car = data.car || null; }
    if (data.clock && model) model.reset(data.clock.second, data.clock.weekday, 150);
    if ('running' in data) running = data.running;
  };
}
