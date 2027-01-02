// Lanes that nobody can ride through, because a wall of a hand-made square or a landmark stands on them.
//     node scripts/ride_shut_lanes.mjs <site/ride>      writes shut.json for the route finder
import fs from "node:fs";
import zlib from "node:zlib";
import { Roads } from "../viewer/ride/roads.mjs";

const out = process.argv[2], open = (f) => { const b = zlib.gunzipSync(fs.readFileSync(`${out}/${f}`)); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
const text = fs.readFileSync(new URL("../viewer/ride/landmarks.mjs", import.meta.url), "utf8"), list = text.slice(text.indexOf("export const LANDMARKS = [") + 25);
const landmarks = Function(`return ${list.slice(0, list.indexOf("\n];") + 2)}`)().filter((l) => !l.square);
const SQUARES = { basantapur: [-1420, 1075], patan: [318, 4500], boudha: [4031, -778], swayambhu: [-3036, -152], tridevi: [-600, 146] };
const roads = new Roads(open("lanes.bin.gz")), walls = [];
for (const [key, [sx, sz]] of Object.entries(SQUARES)) {
  const b = open(`../street/${key}.kts.gz`), long = new DataView(b).getInt32(4, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 8, long)));
  const grid = new Uint8Array(b, Math.ceil((8 + long) / 4) * 4 + head.walls[0], head.walls[1]), { reach, cells, kora } = head;
  walls.push([sx, sz, reach - 14, (x, z) => {
    if (kora) { const dx = x - kora.x, dz = z - kora.z, n = kora.wall.length, t = ((Math.atan2(dx, -dz) / (Math.PI * 2) + 1) % 1) * n; if (Math.hypot(dx, dz) < kora.wall[Math.floor(t) % n] + 0.75) return true; }
    const k = Math.floor((z + reach) * 2) * cells + Math.floor((x + reach) * 2);
    return (grid[k >> 3] >> (k & 7) & 1) === 1;
  }]);
}
for (const l of landmarks) {
  const a = (l.yaw * Math.PI) / 180;
  walls.push([l.x, l.z, 90, (x, z) => (l.box ? Math.abs(x * Math.cos(a) - z * Math.sin(a)) < l.box[0] / 2 && Math.abs(x * Math.sin(a) + z * Math.cos(a)) < l.box[1] / 2 : Math.hypot(x, z) < l.r)]);
}
const shut = new Set();
for (const [x0, z0, far, solid] of walls) for (const i of new Set(roads.around(x0, z0, far))) {
  let run = 0, worst = 0;
  for (let k = roads.first[i] + 1; k < roads.first[i + 1]; k++) {
    const ax = roads.x[k - 1] - x0, az = roads.z[k - 1] - z0, dx = roads.x[k] - x0 - ax, dz = roads.z[k] - z0 - az, l = Math.hypot(dx, dz);
    for (let d = 0; d < l; d += 0.25) {
      const x = ax + (dx * d) / l, z = az + (dz * d) / l, px = dz / l, pz = -dx / l;
      // Blocked only if a rider cannot pass within 1.5 m to either side.
      const hit = Math.hypot(x, z) < far && [0, 0.75, -0.75, 1.5, -1.5].every((s) => solid(x + px * s, z + pz * s));
      run = hit ? run + 0.25 : 0;
      worst = Math.max(worst, run);
    }
  }
  if (worst > 0.5) shut.add(i);
}
fs.writeFileSync(`${out}/shut.json`, JSON.stringify([...shut].sort((a, b) => a - b)));
roads.shut = shut;
const places = JSON.parse(Buffer.from(open("places.json.gz"))).places.filter((p) => p[2] !== "Street"), from = places.find((p) => p[0] === "Ratna Park"), at = (p) => ({ x: p[3], z: p[4] });
const lost = places.filter((p) => !roads.way(at(from), at(p)) || !roads.way(at(p), at(from)));
console.log("lanes shut", shut.size, "of", roads.n, "places out of reach", lost.map((p) => p[0]));
for (const p of places) { const w = roads.way(at(from), at(p)); if (w && Math.hypot(w.end[0] - p[3], w.end[1] - p[4]) > 90) console.log("ends far from", p[0], Math.round(Math.hypot(w.end[0] - p[3], w.end[1] - p[4]))); }
