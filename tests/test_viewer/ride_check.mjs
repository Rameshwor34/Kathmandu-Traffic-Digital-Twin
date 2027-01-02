// Checks of the browser ride without a page: tile format, lanes, traffic, motorcycle and jobs.
import assert from "node:assert/strict";
import { LAYER, WIDE, build, clear, outdoors, read } from "../../viewer/ride/city.mjs";
import { Bridges } from "../../viewer/ride/bridges.mjs";
import { Race, RACES, limits } from "../../viewer/ride/races.mjs";
import { Land } from "../../viewer/ride/land.mjs";
import { BIKES, Moto } from "../../viewer/ride/moto.mjs";
import { Book, Errand, JOBS, TOURS, invent, price } from "../../viewer/ride/jobs.mjs";
import { Roads, SORTS, Traffic, follow } from "../../viewer/ride/roads.mjs";

function file(parts) { // the KRT1 layout that scripts/pack_ride_web.py writes
  const names = Object.keys(parts), head = new DataView(new ArrayBuffer(8 + 12 * names.length)), body = [];
  head.setUint32(0, 0x3154524b, true); head.setUint32(4, names.length, true);
  names.forEach((name, i) => {
    const rows = parts[name], wide = !["look", "tile", "dye", "sty"].includes(name), cols = rows[0].length, data = wide ? new Int16Array(rows.length * cols) : new Uint8Array(rows.length * cols);
    rows.forEach((row, r) => row.forEach((v, c) => { data[c * rows.length + r] = v; }));
    [...name.padEnd(4, " ")].forEach((ch, k) => head.setUint8(8 + 12 * i + k, ch.charCodeAt(0)));
    head.setUint8(12 + 12 * i, wide ? 104 : 66); head.setUint16(14 + 12 * i, cols, true); head.setUint32(16 + 12 * i, rows.length, true);
    const raw = new Uint8Array(Math.ceil(data.byteLength / 4) * 4); raw.set(new Uint8Array(data.buffer)); body.push(raw);
  });
  return new Blob([head.buffer, ...body]).arrayBuffer();
}

// Flat land: a 30 m grid and a 120 m one, both at 10 m.
const landFile = new ArrayBuffer(52 + 4 * (21 * 21 + 4)), v = new DataView(landFile);
v.setUint32(0, 0x314c524b, true);
[21, 21, 30, 0].forEach((n, i) => v.setInt32(4 + 4 * i, n, true));
[-300, 300, 10].forEach((n, i) => v.setFloat32(20 + 4 * i, n, true));
v.setInt32(32, 2, true); v.setInt32(36, 2, true);
[120, -300, 300].forEach((n, i) => v.setFloat32(40 + 4 * i, n, true));
const land = new Land(landFile);
assert.equal(land.at(12, -40), 10);

// A 10 m wide, 9 m high house wall facing south (+z) with a road in front of it.
const house = { base: [[10]], wall: [[-250, 0, 250, 0, 0, 450], [-250, -500, 250, -500, 0, 450]], look: [[3], [3 + 32]], road: [[-1000, 100, -1000, 400, 2000, 0, 2000, 0]], roof: [[-250, 0, 250, 0, 250, -500, 450]], tile: [[1]] };
const tile = build(read(await file(house)), land, 0, 0, 1, []);
const layers = new Set();
for (let i = 0; i < tile.near.v.length; i += WIDE) layers.add(tile.near.v[i + 10]);
assert.ok(layers.has(LAYER.asphalt) && layers.has(3) && layers.has(LAYER.sign), "road, front and shop sign");
assert.ok([...tile.near.i].every((k) => k < tile.near.v.length / WIDE));
for (let i = 0; i < tile.near.v.length; i += WIDE) if (tile.near.v[i + 10] === 3) assert.ok(tile.near.v[i + 6] > 32000 && tile.near.v[i + 1] > 0, "the wall faces south and stands above its shops or passage");
assert.equal(clear(tile, 0, 0.2, 0.35), false, "a wall stops a wheel");
assert.equal(clear(tile, 0, -10, 0.35), true, "a passage under a house does not");
assert.equal(clear(tile, 0, 3, 0.35), true);
assert.notEqual(outdoors([170, 211, 223]), outdoors([40, 90, 30]));

// A pitched roof: one slope and one brick end.
const roofed = build(read(await file({ base: [[10]], rid: [[0, 0, 100, 400, 0, 100, 400, 200, 200], [0, 0, 100, 0, 400, 100, 0, 200, 200]], sty: [[3, 4], [3, 4]] })), land, 0, 0, 1, []);
const faces = [...Array(roofed.near.v.length / WIDE).keys()].map((i) => roofed.near.v.subarray(i * WIDE, i * WIDE + WIDE));
assert.ok(faces.some((p) => p[10] === LAYER.roof + 4 && p[5] > 20000), "the slope faces up and is tiled");
assert.ok(faces.some((p) => p[10] === LAYER.brick && Math.abs(p[5]) < 400), "the end is a brick wall");

// A bridge along x, 6 m up, that a road passes under.
{
  const b = new ArrayBuffer(8 + 12 + 36), w = new DataView(b);
  w.setUint32(0, 0x3142524b, true); w.setInt32(4, 1, true); w.setInt32(8, 3, true); w.setFloat32(12, 4, true); w.setInt32(16, 0, true);
  [0, 10, 0, 50, 16, 0, 100, 10, 0].forEach((n, i) => w.setFloat32(20 + 4 * i, n, true));
  const bridges = new Bridges(b);
  assert.equal(bridges.along(50, 0, -Math.PI / 2), 16, "traffic along it is on the deck");
  assert.equal(bridges.along(50, 0, 0), -Infinity, "traffic across stays below");
  assert.equal(bridges.from(50, 0, 10), -Infinity, "nobody jumps up six metres");
  let level = 10;
  for (let x = 0; x <= 50; x += 0.5) level = Math.max(10, bridges.from(x, 1, level));
  assert.equal(level, 16, "a rider who comes from its end goes up");
  assert.equal(bridges.from(50, 4.5, 16), -Infinity, "the deck ends at its side");
}

// A race: count down, two checkpoints, and the same ride again as a ghost.
{
  const stops = [{ x: 0, z: 0, name: "a" }, { x: 200, z: 0, name: "b" }, { x: 400, z: 0, name: "c" }], race = { id: "t", title: "t", stops: [], pace: 10 };
  const ride = (speed, ghost) => {
    const r = new Race(race, stops, 400, ghost), seen = [];
    for (let t = 0; t < 200 && seen.at(-1) !== "done"; t += 0.05) { const e = r.step(0.05, { x: r.time * speed, z: 0, yaw: -1.57, lean: 0 }); if (e) seen.push(e); }
    return [r, seen];
  };
  const [slow, seen] = ride(8);
  assert.deepEqual(seen, ["go", "next", "done"]);
  assert.ok(Math.abs(slow.time - 380 / 8) < 0.2 && slow.medal === "silver" && slow.gap === null);
  const [fast] = ride(12, JSON.parse(JSON.stringify(slow.record())));
  assert.equal(fast.medal, "gold");
  assert.ok(fast.gap < -14 && fast.best, "ahead of the ghost");
  assert.ok(Math.abs(fast.rival(20).x - 160) < 2, "the ghost is where the first ride was");
  assert.ok(RACES.every((r) => { const l = limits(r, 5000).map((v) => v[1]); return l[0] < l[1] && l[1] < l[2]; }));
}

// Hands off the bars: only while rolling, and the brake ends it.
{
  const m = new Moto(0, 0, 0);
  m.pose = "namaste"; m.step(0.016, {});
  assert.equal(m.pose, null);
  m.speed = 9; m.pose = "free";
  let done = null;
  for (let i = 0; i < 120; i++) done ??= m.step(0.016, { gas: 0.5 }).done;
  assert.equal(m.trick.name, "Hands free");
  for (let i = 0; i < 5; i++) done ??= m.step(0.016, { brake: 1 }).done;
  assert.ok(done?.metres > 10 && m.pose === null);
}

// A square loop of four one-way lanes with a junction lane at each corner.
function lanes() {
  const lines = [], next = [], kind = [], c = [[0, 0], [0, -200], [200, -200], [200, 0]];
  for (let i = 0; i < 4; i++) {
    const a = c[i], b = c[(i + 1) % 4], d = c[(i + 2) % 4], u = [Math.sign(b[0] - a[0]), Math.sign(b[1] - a[1])], w = [Math.sign(d[0] - b[0]), Math.sign(d[1] - b[1])];
    lines.push([[a[0] + 8 * u[0], a[1] + 8 * u[1]], [b[0] - 8 * u[0], b[1] - 8 * u[1]]], [[b[0] - 8 * u[0], b[1] - 8 * u[1]], [b[0] - 2 * u[0] + 2 * w[0], b[1] - 2 * u[1] + 2 * w[1]], [b[0] + 8 * w[0], b[1] + 8 * w[1]]]);
    next.push([2 * i + 1], [(2 * i + 2) % 8]); kind.push(2, 1);
  }
  let head = new TextEncoder().encode(JSON.stringify({ lanes: 8, points: lines.flat().length, links: 8, names: ["Test Marg"] }));
  const pad = new Uint8Array(Math.ceil(head.length / 4) * 4).fill(32); pad.set(head); head = pad;
  const p = lines.flat().map((q) => q.map((n) => Math.round(n / 0.05))), d = p.map((q, i) => (i ? [q[0] - p[i - 1][0], q[1] - p[i - 1][1]] : q));
  return new Blob([new Uint8Array(new Uint32Array([0x314e524b, head.length]).buffer), head, new Uint16Array([...lines.map((l) => l.length), ...next.map((n) => n.length)]), new Uint16Array(8).fill(1), new Int32Array([...d.map((q) => q[0]), ...d.map((q) => q[1])]), new Int32Array(next.map((n, i) => n[0] - i)), new Uint8Array(kind)]).arrayBuffer();
}
const roads = new Roads(await lanes());
assert.equal(roads.street(1, -100), "Test Marg");
const way = roads.way({ x: 0, z: -50 }, { x: 200, z: -100 });
assert.ok(Math.abs(way.length - 445) < 12, `route of ${way.length} m`);
assert.deepEqual(way.turns.map((t) => t.way), ["Turn right", "Turn right"]);
assert.ok(Math.abs(follow(way, 3, -120, 60).at - 70) < 2);
assert.ok(roads.way({ x: 0, z: -100 }, { x: 0, z: -50 }).length > 700, "lanes are one way");
roads.shut = new Set([way.lanes.at(-1)]);
const short = roads.way({ x: 0, z: -50 }, { x: 200, z: -100 });
assert.ok(!short.lanes.includes(way.lanes.at(-1)) && short.length < way.length, "a walled-up lane is left out and the way ends as near as it can");
roads.shut = undefined;

let seed = 7;
const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const traffic = new Traffic(roads, 9, random);
let moved = 0;
for (let i = 0; i < 6000; i++) {
  const cars = traffic.step(1 / 30, 100, -100, [], 20, 160);
  if (i < 300 || i % 10) continue;
  for (const a of cars) { moved += a.v > 2; for (const b of cars) if (a !== b && a.lane === b.lane && a.s > b.s) assert.ok(a.s - SORTS[a.sort].long - b.s > -0.05, "vehicles keep apart"); }
}
assert.ok(moved > 1500 && traffic.cars.length === 9, "traffic flows");
const blockers = [[0, -100, 0.4, 0, 0]];
for (let i = 0; i < 900; i++) for (const c of traffic.step(1 / 30, 100, -100, blockers, 20, 160)) if (c.sort) assert.ok(Math.hypot(c.x - 0, c.z + 100) > 0.35, "nobody is driven over");

for (const kind of Object.keys(BIKES)) {
  const bike = new Moto(0, 0, 0, kind);
  for (let i = 0; i < 300; i++) bike.step(1 / 60, { gas: 1 });
  assert.ok(bike.z < -20 && bike.speed > 10, `${kind} goes north`);
  for (let i = 0; i < 60; i++) bike.step(1 / 60, { gas: 0.4, turn: 1 });
  assert.ok(bike.yaw < -0.2 && bike.lean < -0.2, "right turn leans right");
  for (let i = 0; i < 600; i++) bike.step(1 / 60, { brake: bike.speed > 0.05 ? 1 : 0 });
  assert.ok(Math.abs(bike.speed) < 0.1, "brakes stop it");
}
const show = new Moto(0, 0, 0, "street");
for (let i = 0; i < 120; i++) show.step(1 / 60, { gas: 1 });
let fell = null, done = null;
for (let i = 0; i < 300 && !fell; i++) fell = show.step(1 / 60, { gas: 1, lift: true }).fell;
assert.match(fell, /front/);
for (let i = 0; i < 200; i++) show.step(1 / 60, {});
assert.ok(show.down <= 0 && show.pitch === 0, "the rider gets up again");
for (let i = 0; i < 120; i++) show.step(1 / 60, { gas: 1 });
for (let i = 0; i < 260; i++) fell = show.step(1 / 60, { gas: show.pitch < 0.5 - 0.35 * show.spinUp ? 1 : 0, lift: true }).fell ?? fell;
for (let i = 0; i < 120 && !done; i++) done = show.step(1 / 60, {}).done;
assert.equal(done.name, "Wheelie");
const wall = new Moto(0, 0, 0);
wall.speed = 12;
let hit = null;
for (let i = 0; i < 60 && !hit; i++) hit = wall.step(1 / 60, {}, { free: (x, z) => z > -3 }).fell;
assert.ok(hit && wall.z > -3);

const names = [...new Set([...JOBS.flatMap((j) => [j.from, j.to]), ...TOURS.flatMap((t) => t.stops)])], places = names.map((name, i) => ({ name, x: 100 * i, z: 0 }));
const book = new Book({ money: 400, tuned: { engine: 1 }, nonsense: 4 });
assert.equal(price(book.tuned.engine), 800);
assert.equal(book.buy("engine"), false);
assert.ok(book.buy("tyres") && book.money === 100);
for (const job of [...JOBS, ...TOURS]) {
  const e = new Errand(job, places);
  let r = null;
  while (r !== "done") { const g = e.goal; assert.equal(e.step(1, g.x, g.z, 12), null, "stop to hand over"); r = e.step(1, g.x, g.z, 0); if (r === "next" && !job.stops) e.start(4000); }
  assert.ok(e.pay() >= job.pay);
}
const late = new Errand(JOBS.find((j) => j.hurry), places);
late.start(1000);
assert.equal(late.step(1e4, 1e5, 0, 9), "late");
// Calls: always between two different known places a fair ride apart, paid by distance, and finished like any job.
const spread = Array.from({ length: 30 }, (_, i) => ({ name: `Place ${i}`, kind: i > 27 ? "Street" : "Place", x: (i % 6) * 500, z: Math.floor(i / 6) * 500 }));
for (let i = 0; i < 200; i++) {
  const call = invent(spread, { x: 900, z: 900 }), [a, b] = [call.from, call.to].map((n) => spread.find((p) => p.name === n)), d = Math.hypot(a.x - b.x, a.z - b.z);
  assert.ok(d > 700 && d < 4200 && a.kind !== "Street" && b.kind !== "Street" && call.pay >= 110, "a fair call");
  const e = new Errand(call, spread);
  assert.equal(e.step(1, a.x, a.z, 0), "next"); e.start(d); assert.equal(e.step(1, b.x, b.z, 0), "done");
}
assert.equal(invent([], { x: 0, z: 0 }), null);
// Found masks survive a save.
const kept = new Book(); kept.masks[4] = 1;
assert.deepEqual(new Book(JSON.parse(JSON.stringify(kept))).masks, { 4: 1 });
console.log("ride checks passed");
