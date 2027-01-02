// Checks of viewer/street/life.mjs, run by test_street_life.py.
import assert from "node:assert/strict";
import { Crowd, Flock, Ride, Traffic, gap } from "../../viewer/street/life.mjs";

let seed = 7;
const random = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
const line = (x, z, vx, vz, n) => Array.from({ length: n }, (_, i) => [x + vx * i, z + vz * i, Math.atan2(-vx, -vz)]).flat();

// A car drives north at 8 m/s. Without a visitor the replay is untouched.
const ways = () => [{ type: 1, look: 0, from: 0, at: line(0, 100, 0, -8, 30) }, { type: 2, look: 0, from: 3, at: line(0, 100, 0, -8, 30) }];
let plain = new Traffic(ways(), 60);
for (let i = 0; i < 200; i++) plain.step(0.05);
assert.ok(Math.abs(plain.bodies[0].z - 20) < 0.01 && plain.ways.every((w) => w.lag === 0));

// With a visitor at z = 40 both stop: the car before the visitor, the bus behind the car. They go on afterwards.
let t = new Traffic(ways(), 60), near = 99, apart = 99;
for (let i = 0; i < 300; i++) {
  for (const b of t.step(0.05, [[0, 40, 0.45]])) near = Math.min(near, gap(b, 0, 40));
  if (t.bodies.length === 2) apart = Math.min(apart, gap(t.bodies[0], t.bodies[1].x, t.bodies[1].z));
}
assert.ok(near > 0.3 && near < 3, `closest ${near}`);
assert.ok(apart > 0.3, `bumper to bumper ${apart}`);
assert.ok(t.held > 0);
const stopped = t.bodies[0].z;
for (let i = 0; i < 100; i++) t.step(0.05);
assert.ok(stopped - t.bodies[0].z > 15, "drives on");

// Somebody beside the lane holds nobody up.
t = new Traffic(ways(), 60);
for (let i = 0; i < 200; i++) t.step(0.05, [[3, 40, 0.45]]);
assert.ok(t.ways[0].lag === 0);

// Crossing traffic behind a delayed vehicle does not lock up.
t = new Traffic([{ type: 1, look: 0, from: 0, at: line(0, 60, 0, -6, 40) }, { type: 1, look: 0, from: 2, at: line(-60, 10, 6, 0, 40) }], 90);
for (let i = 0; i < 700; i++) t.step(0.05, i < 200 ? [[0, 30, 0.45]] : []);
assert.ok(t.bodies.every((b) => b.z < -5 || b.x > 20), "both get through");

// People stay on open ground, keep out of the visitor's space and do not slide.
const open = (x, z) => Math.hypot(x, z) < 40 && Math.hypot(x - 10, z) > 4;
const crowd = new Crowd({ roles: [[1, 0, 2, 0, 2, 1], [0, 3, -10, 0, -10, 0, 5, -10]], wanderers: 25, span: 38, open, random });
assert.equal(crowd.people.length, 27);
const start = crowd.people.map((p) => [p.x, p.z]);
for (let i = 0; i < 2400; i++) {
  for (const p of crowd.people) p.old = [p.x, p.z];
  crowd.step(0.05, 0, 0);
  for (const p of crowd.people) {
    assert.ok(Math.hypot(p.x - p.old[0], p.z - p.old[1]) < 0.1, "no jumps");
    if (p.kind === "wander") assert.ok(open(p.x, p.z), "inside open ground");
  }
}
assert.ok(crowd.people.filter((p, i) => p.kind === "wander" && Math.hypot(p.x - start[i][0], p.z - start[i][1]) > 1).length > 20, "they move about");
const friend = crowd.nearest(0, 0, 0.7, 0.7);
assert.ok(friend);
crowd.greet(friend);
crowd.step(0.05, 0, 0);
assert.equal(friend.act, 2);

// The kora goes clockwise outside the wall.
const kora = { x: 0, z: 0, people: 12, wall: Array(120).fill(48) };
const round = new Crowd({ kora, random });
const first = round.people.map((p) => p.turn);
for (let i = 0; i < 400; i++) round.step(0.05, 500, 500);
round.people.forEach((p, i) => { assert.ok(p.turn > first[i] + 0.2); assert.ok(Math.hypot(p.x, p.z) > 49.9); });

// Pigeons leave when approached and come home.
const flock = new Flock(Array.from({ length: 20 }, (_, i) => [i * 0.3, 0, 0, 0, 1]), random);
for (let i = 0; i < 20; i++) flock.step(0.05, 2, 0.5);
assert.ok(flock.birds.filter((b) => b.y > 0.3).length > 10);
for (let i = 0; i < 400; i++) flock.step(0.05, 60, 60);
assert.ok(flock.birds.every((b) => b.y === 0));

// The motorcycle speeds up, leans into a turn and stops at a wall.
const bike = new Ride(0, 0, 0);
for (let i = 0; i < 100; i++) bike.step(0.05, 1, 0, () => true);
assert.ok(bike.speed > 8 && bike.z < -15 && Math.abs(bike.x) < 1e-6);
for (let i = 0; i < 20; i++) bike.step(0.05, 0, 1, () => true);
assert.ok(bike.x < 0 && bike.lean > 0.1, "left turn leans left");
assert.ok(bike.step(0.05, 1, 0, () => false) && Math.abs(bike.speed) < 2);
console.log("ok");
