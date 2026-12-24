// Run by test_live_model.py. Prints one JSON object of checks on the browser traffic model.
import {readFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {LiveModel, checkDemand, kathmanduClock, targetVehicles, place, buildLinks} from '../../viewer/live_model.mjs';

const file = name => readFileSync(new URL(`../../viewer/data/${name}`, import.meta.url));
const net = JSON.parse(gunzipSync(file('live_network.json.gz'))), demand = JSON.parse(file('live_demand.json'));
const faults = model => {
  let bad = 0, held = 0;
  for (const link of model.links) for (const queue of link.queues) queue.forEach((v, i) => {
    held++;
    bad += v.link !== link || !(v.pos >= 0 && v.pos <= link.length + 1e-6) || !(v.speed >= 0) || i > 0 && v.pos > queue[i - 1].pos;
  });
  return bad + Math.abs(held - model.vehicles.length);
};
const run = (seed, hour, minutes) => {
  const model = new LiveModel(net, demand, seed);
  model.reset(hour * 3600, 2);
  let bad = faults(model);
  for (let i = 0; i < minutes * 120; i++) { model.step(.5); if (i % 60 === 0) bad += faults(model); }
  return {...model.summary(), wanted: model.target(), removed: model.removed, finished: model.finished, bad};
};
const refused = change => { try { checkDemand({...demand, ...change}); return false; } catch { return true; } };

// A red light must hold every vehicle back.
const model = new LiveModel(net, demand, 5);
model.reset(10 * 3600, 2);
let crossedOnRed = 0;
for (let i = 0; i < 400; i++) {
  const red = new Set(model.links.filter(l => l.signal >= 0).map(l => l.id));
  const before = new Map(model.vehicles.map(v => [v, v.link]));
  model.step(.5);
  for (const link of model.links) if (link.signal >= 0 && model.green(link)) red.delete(link.id);
  for (const v of model.vehicles) { const was = before.get(v); if (was && was !== v.link && red.has(was.id)) crossedOnRed++; }
}
const links = buildLinks(net), wide = links.find(l => l.lanes === 2 && l.length > 100);
const [ax, ay, angle] = place(wide, 50, 0), [bx, by] = place(wide, 50, 1);
console.log(JSON.stringify({
  clock: kathmanduClock(Date.UTC(2026, 11, 24, 18, 30)), epoch: kathmanduClock(0),
  peak: run(1, 10, 20), night: run(1, 2, 20), again: run(1, 2, 20), other: run(2, 2, 20),
  saturday: targetVehicles(demand, 10.5 * 3600, 6), weekday: targetVehicles(demand, 10.5 * 3600, 2), crossedOnRed,
  laneZeroOnLeft: (ax - bx) * -Math.sin(angle) + (ay - by) * Math.cos(angle) > 0,
  refused: [refused({hourly_percent: [1]}), refused({basis: 'live'}), refused({basis: 'observed', sources: []}), refused({mix: {rocket: 1}})],
}));
