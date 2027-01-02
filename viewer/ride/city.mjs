// Turns one packed tile (KRT1) into drawable arrays. No drawing and no page here, so it runs in a worker and in tests.
// Outlines and roads are mapped; window patterns, shops, signs, tanks and roadside trees are illustrative.
export const STEP = 0.02, SIDE = 480, WIDE = 12;
export const LAYER = { roof: 16, asphalt: 26, paving: 27, brick: 29, shop: 30, sign: 34, plain: 63 };
const SHUT = new Set([2, 7, 12]);
const rgb = (r, g, b) => { const v = (Math.round(r * 31) << 11) | (Math.round(g * 63) << 5) | Math.round(b * 31); return v > 32767 ? v - 65536 : v || 1; };
const AWNING = [[0.62, 0.16, 0.12], [0.1, 0.33, 0.5], [0.13, 0.4, 0.24], [0.78, 0.56, 0.16], [0.5, 0.2, 0.36], [0.72, 0.68, 0.6], [0.76, 0.36, 0.14], [0.24, 0.27, 0.33]].map((c) => rgb(...c));
const CONCRETE = rgb(0.6, 0.57, 0.52), TIMBER = rgb(0.24, 0.13, 0.08), IRON = rgb(0.12, 0.13, 0.15), PAINT = rgb(0.87, 0.85, 0.77);
export const noise = (a, b = 0) => { const s = Math.sin(a * 12.9898 + b * 78.233) * 43758.5453; return s - Math.floor(s); };

export function read(buffer) {
  const v = new DataView(buffer);
  if (v.getUint32(0, true) !== 0x3154524b) throw new Error("A city tile is damaged.");
  const n = v.getUint32(4, true), parts = {};
  let at = 8 + 12 * n;
  for (let i = 0; i < n; i++) {
    const p = 8 + 12 * i, name = String.fromCharCode(...new Uint8Array(buffer, p, 4)).replace(/[\0 ]/g, "");
    const wide = v.getUint8(p + 4) === 104, cols = v.getUint16(p + 6, true), rows = v.getUint32(p + 8, true), size = cols * rows;
    parts[name] = { rows, cols, data: wide ? new Int16Array(buffer, at, size) : new Uint8Array(buffer, at, size) };
    at += Math.ceil((size * (wide ? 2 : 1)) / 4) * 4;
  }
  return parts;
}

/** Each road quad is stored as steps from the end of the one before it. */
function quads(part) {
  const { rows: n, data: d } = part, out = new Int16Array(8 * n);
  for (let c = 0; c < 4; c++) for (let r = 0, end = 0; r < n; r++) {
    const a = (end + d[c * n + r]) << 16 >> 16;
    out[8 * r + c] = a;
    out[8 * r + c + 4] = end = (a + d[(c + 4) * n + r]) << 16 >> 16;
  }
  return out;
}

class Mesh {
  constructor() { this.v = new Int16Array(WIDE * 4096); this.n = 0; this.i = new Uint32Array(8192); this.m = 0; }
  point(x, y, z, shade, nx, ny, nz, u, v, layer, tint) {
    if ((this.n + 1) * WIDE > this.v.length) { const b = new Int16Array(this.v.length * 2); b.set(this.v); this.v = b; }
    const k = this.n * WIDE, a = this.v;
    a[k] = x; a[k + 1] = y; a[k + 2] = z; a[k + 3] = shade; a[k + 4] = nx; a[k + 5] = ny; a[k + 6] = nz; a[k + 8] = u; a[k + 9] = v; a[k + 10] = layer; a[k + 11] = tint;
    return this.n++;
  }
  tri(a, b, c) {
    if (this.m + 3 > this.i.length) { const b2 = new Uint32Array(this.i.length * 2); b2.set(this.i); this.i = b2; }
    this.i[this.m++] = a; this.i[this.m++] = b; this.i[this.m++] = c;
  }
  /** Corner p, edges e and f (in steps); the normal is e x f. */
  quad(p, e, f, layer, tint = 0, uv = [0, 0, 0, 0], shade = 1000, low = shade) {
    let nx = e[1] * f[2] - e[2] * f[1], ny = e[2] * f[0] - e[0] * f[2], nz = e[0] * f[1] - e[1] * f[0];
    const l = 32767 / (Math.hypot(nx, ny, nz) || 1);
    nx *= l; ny *= l; nz *= l;
    const a = this.point(p[0], p[1], p[2], low, nx, ny, nz, uv[0], uv[3], layer, tint);
    this.point(p[0] + e[0], p[1] + e[1], p[2] + e[2], low, nx, ny, nz, uv[2], uv[3], layer, tint);
    this.point(p[0] + f[0], p[1] + f[1], p[2] + f[2], shade, nx, ny, nz, uv[0], uv[1], layer, tint);
    this.point(p[0] + e[0] + f[0], p[1] + e[1] + f[1], p[2] + e[2] + f[2], shade, nx, ny, nz, uv[2], uv[1], layer, tint);
    this.tri(a, a + 1, a + 2);
    this.tri(a + 2, a + 1, a + 3);
  }
  done() { return { v: this.v.slice(0, this.n * WIDE), i: this.i.slice(0, this.m) }; }
}

/**
 * parts: from read(); land: Land; cx, cz: centre of the tile.
 * detail 1 adds shops, ledges, balconies, people's walks and things on roofs; 0 is for tiles further away.
 */
export function build(parts, land, cx, cz, detail, palette) {
  const base = parts.base.data[0];
  const near = new Mesh(), trim = new Mesh(), M = 1 / STEP, things = [], sides = [], glows = [];
  const road = new Uint8Array(256 * 256), cell = (x, z) => (Math.min(255, Math.max(0, Math.floor((z * STEP + 256) / 2))) << 8) | Math.min(255, Math.max(0, Math.floor((x * STEP + 256) / 2)));
  const high = (x, z) => (land.at(cx + x * STEP, cz + z * STEP) - base) * M;

  for (const [name, layer, lift, tint] of [["road", LAYER.asphalt, 0.21, 0], ["path", LAYER.paving, 0.34, 0], ["line", LAYER.plain, 0.245, PAINT]]) {
    if (!parts[name] || (name === "line" && !detail)) continue;
    const q = quads(parts[name]);
    for (let k = 0; k < q.length; k += 8) {
      const flip = (q[k + 2] - q[k]) * (q[k + 5] - q[k + 1]) - (q[k + 3] - q[k + 1]) * (q[k + 4] - q[k]) > 0;
      const a = near.n;
      for (let c = 0; c < 4; c++) near.point(q[k + 2 * c], high(q[k + 2 * c], q[k + 2 * c + 1]) + lift * M, q[k + 2 * c + 1], 1000, 0, 32767, 0, 0, 0, layer, tint);
      if (flip) { near.tri(a, a + 2, a + 1); near.tri(a + 3, a + 1, a + 2); } else { near.tri(a, a + 1, a + 2); near.tri(a + 3, a + 2, a + 1); }
      if (name === "line") continue;
      const wide = Math.hypot(q[k + 2] - q[k], q[k + 3] - q[k + 1]), long = Math.hypot(q[k + 4] - q[k], q[k + 5] - q[k + 1]), e = Math.ceil(wide / 80), f = Math.ceil(long / 80);
      for (let i = 0; i <= e; i++) for (let j = 0; j <= f; j++) {
        const u = i / e, w = j / f, x = (q[k] * (1 - u) + q[k + 2] * u) * (1 - w) + (q[k + 4] * (1 - u) + q[k + 6] * u) * w, z = (q[k + 1] * (1 - u) + q[k + 3] * u) * (1 - w) + (q[k + 5] * (1 - u) + q[k + 7] * u) * w;
        road[cell(x, z)] |= name === "road" ? 1 : 2;
      }
    }
  }

  const walls = parts.wall, count = walls?.rows ?? 0, W = walls?.data, seg = new Int16Array(4 * count), passes = new Map();
  // Where a house stands over a lane, a passage leads under it: 3.5 m clear above the highest ground that it crosses.
  for (let r = 0; r < count; r++) if (parts.look.data[r] > 31) {
    const top = W[5 * count + r], ground = Math.max(W[4 * count + r] - 30, high(W[r], W[count + r]), high(W[2 * count + r], W[3 * count + r]));
    passes.set(top, Math.max(passes.get(top) ?? -1e9, Math.round(ground + 3.5 * M)));
  }
  for (let r = 0; r < count; r++) {
    const ax = W[r], az = W[count + r], bx = W[2 * count + r], bz = W[3 * count + r], over = parts.look.data[r] > 31, top = W[5 * count + r], look = parts.look.data[r] & 31, foot = W[4 * count + r] - 30;
    if (over && top - passes.get(top) < 1.6 * M) continue;
    const low = over ? passes.get(top) : foot;
    if (!over) seg.set([ax, az, bx, bz], 4 * r);
    const ex = bx - ax, ez = bz - az, run = Math.hypot(ex, ez), width = run * STEP, tall = (top - low) * STEP - 0.6, nx = -ez / run, nz = ex / run;
    const bays = Math.max(1, Math.round(width / 3)), floors = Math.max(1, Math.round((tall - 0.45) / 3)), storey = (top - low - 30) / (floors + 0.15);
    const pick = noise(ax + cx, az + cz), u = Math.floor(pick * 4) * 256, v = Math.floor(noise(top, look) * 4) * 256, old = look === 5 || look === 13;
    const out = (d) => [nx * d * M, nz * d * M], mx = (ax + bx) / 2, mz = (az + bz) / 2;
    let street = false;
    if (!(top - passes.get(top) < 1.6 * M) && !over && width >= 3.2 && width < 60 && tall > 3.2) for (const d of [3, 6, 9]) street ||= (road[cell(mx + nx * d * M, mz + nz * d * M)] & 3) > 0;
    const shops = street ? Math.min(Math.round(3.3 * M) + 30, top - low - 20) : 0;
    near.quad([ax, low + shops, az], [ex, 0, ez], [0, top - low - shops, 0], look, 0, [u, v, u + bays * 256, v + Math.round(((top - low - shops) / storey) * 256)], 1000, shops || over ? 940 : 560);
    if (shops) {
      const n = Math.max(1, Math.round(width / 3.6));
      for (let i = 0; i < n; i++) {
        const c = Math.floor(noise(ax + i * 31, az + top) * 16), s = (c >> 1) & 1 ? 512 : 0, t = (c >> 3) & 1 ? 512 : 0, layer = LAYER.shop + ((c >> 2) & 1) * 2 + (c & 1);
        const p = [ax + (ex * i) / n, low, az + (ez * i) / n], e = [ex / n, 0, ez / n];
        near.quad(p, e, [0, Math.round(2.75 * M) + 30, 0], layer, 0, [s + 6, t + 6, s + 506, t + 506], 860, 520);
        const sign = Math.floor(noise(az + i * 17, ax) * 8), [ox, oz] = out(0.16), y = low + 30 + 2.72 * M;
        near.quad([p[0] + ox, y, p[2] + oz], e, [0, 0.58 * M, 0], LAYER.sign, 0, [0, sign * 128 + 2, 1024, sign * 128 + 126]);
        if (!detail) continue;
        if (!SHUT.has(c) && (i & 1) === 0) { const [gx, gz] = out(1.3); glows.push(cx + (p[0] + e[0] / 2 + gx) * STEP, base + (low + 2.3 * M) * STEP, cz + (p[2] + e[2] / 2 + gz) * STEP); }
        trim.quad([p[0], y + 0.58 * M, p[2]], [ox, 0, oz], e, LAYER.plain, CONCRETE);
        if (SHUT.has(c) && pick > 0.5) continue;
        const reach = 0.8 + 0.5 * noise(i, ax), [qx, qz] = out(0.1 + reach), drop = reach * 0.38 * M, tone = AWNING[Math.floor(noise(ax, i + az) * 8)], y0 = low + 30 + 2.66 * M;
        if (noise(top, i) < 0.72) {
          trim.quad([p[0] + qx, y0 - drop, p[2] + qz], e, [-qx, drop, -qz], LAYER.plain, tone);
          trim.quad([p[0] + e[0], y0 - 2, p[2] + e[2]], [-e[0], 0, -e[2]], [qx, -drop, qz], LAYER.plain, tone, undefined, 600);
          trim.quad([p[0] + qx, y0 - drop - 9, p[2] + qz], e, [0, 9, 0], LAYER.plain, tone, undefined, 820);
        }
      }
    }
    if (width < 1.6) continue;
    // A projecting roof edge, and ledges at each floor on streets.
    const ledge = (mesh, y, deep, thick, tint) => {
      const [ox, oz] = out(deep);
      mesh.quad([ax + ox, y - thick, az + oz], [ex, 0, ez], [0, thick, 0], LAYER.plain, tint);
      mesh.quad([ax, y - thick, az], [ex, 0, ez], [ox, 0, oz], LAYER.plain, tint, undefined, 560);
      mesh.quad([ax + ox, y, az + oz], [ex, 0, ez], [-ox, 0, -oz], LAYER.plain, tint);
    };
    ledge(detail ? near : trim, top + 4, old ? 0.55 : 0.28, 0.24 * M, old ? TIMBER : CONCRETE);
    if (!detail) continue;
    for (let f = 1; f < floors && f < 7; f++) {
      const y = top - f * storey;
      if (y < low + shops + 20) break;
      ledge(trim, y, old ? 0.2 : 0.12, 0.13 * M, old ? TIMBER : CONCRETE);
      if (!street || old || width < 3) continue;
      for (let i = 0; i < bays; i++) {
        if (noise(ax + i * 7, f * 13 + look) > 0.3) continue;
        // An illustrative balcony with an iron rail.
        const a = (i + 0.08) / bays, s = 0.84 / bays, p = [ax + ex * a, y, az + ez * a], e = [ex * s, 0, ez * s], [ox, oz] = out(0.85), slab = 0.14 * M, rail = 0.95 * M;
        trim.quad([p[0] + ox, y - slab, p[2] + oz], e, [0, slab, 0], LAYER.plain, CONCRETE);
        trim.quad([p[0], y - slab, p[2]], e, [ox, 0, oz], LAYER.plain, CONCRETE, undefined, 520);
        trim.quad([p[0] + ox, y, p[2] + oz], e, [-ox, 0, -oz], LAYER.plain, CONCRETE);
        for (const t of [0.5, 0.95]) trim.quad([p[0] + ox, y + rail * t, p[2] + oz], e, [0, 2, 0], LAYER.plain, IRON);
        const bars = Math.max(3, Math.round((run * s * STEP) / 0.35));
        for (let b = 0; b <= bars; b++) trim.quad([p[0] + ox + (e[0] * b) / bars, y, p[2] + oz + (e[2] * b) / bars], [(ex / run) * 1.6, 0, (ez / run) * 1.6], [0, rail, 0], LAYER.plain, IRON);
      }
    }
  }

  const roofs = parts.roof, rn = roofs?.rows ?? 0, R = roofs?.data, tops = new Map();
  for (let r = 0; r < rn; r++) {
    const style = parts.tile.data[r], y = R[6 * rn + r], a = near.n, c = [];
    for (let i = 0; i < 3; i++) { c.push(R[2 * i * rn + r], R[(2 * i + 1) * rn + r]); near.point(c[2 * i], y, c[2 * i + 1], 1000, 0, 32767, 0, 0, 0, LAYER.roof + (style % 10), 0); }
    near.tri(a, a + 1, a + 2);
    if (passes.has(y) && detail && y - passes.get(y) >= 1.6 * M) { // the ceiling over the lane
      const b = near.n, h = passes.get(y);
      for (let i = 0; i < 3; i++) near.point(c[2 * i], h, c[2 * i + 1], 420, 0, -32767, 0, 0, 0, LAYER.plain, CONCRETE);
      near.tri(b, b + 2, b + 1);
    }
    if (!detail) continue;
    const size = Math.abs((c[2] - c[0]) * (c[5] - c[1]) - (c[3] - c[1]) * (c[4] - c[0])) * 0.0002, best = tops.get(y);
    if (!best || size > best[0]) tops.set(y, [size, (c[0] + c[2] + c[4]) / 3, (c[1] + c[3] + c[5]) / 3, Math.atan2(c[2] - c[0], c[3] - c[1])]);
  }
  for (const [y, [size, x, z, yaw]] of tops) {
    const p = noise(x + cx, z + cz);
    if (size > 7 && y - high(x, z) > 250 && p < 0.72) things.push(p < 0.5 ? 6 : 7, cx + x * STEP, base + y * STEP, cz + z * STEP, yaw, 1);
  }

  const rid = parts.rid;
  for (let r = 0; r < (rid?.rows ?? 0); r++) { // pitched roofs and the brick triangles at their ends
    const n = rid.rows, d = rid.data, p = [];
    for (let k = 0; k < 9; k++) p.push(d[k * n + r]);
    const e = [p[3] - p[0], p[5] - p[2], p[4] - p[1]], f = [p[6] - p[0], p[8] - p[2], p[7] - p[1]];
    let nx = e[1] * f[2] - e[2] * f[1], ny = e[2] * f[0] - e[0] * f[2], nz = e[0] * f[1] - e[1] * f[0];
    const l = (ny < 0 ? -32767 : 32767) / (Math.hypot(nx, ny, nz) || 1), end = Math.abs(ny * l) < 400, a = near.n, along = Math.abs(nx) > Math.abs(nz) ? 1 : 0;
    nx *= l; ny *= l; nz *= l;
    const layer = end ? LAYER.brick : LAYER.roof + (parts.sty.data[n + r] % 10);
    for (let i = 0; i < 3; i++) near.point(p[3 * i], p[3 * i + 2], p[3 * i + 1], 1000, nx, ny, nz, p[3 * i + along] * 3, -p[3 * i + 2] * 3, layer, end ? 1 : 0);
    near.tri(a, a + 1, a + 2);
  }

  const obj = parts.obj;
  if (obj) {
    const n = obj.rows, O = obj.data, D = parts.dye.data;
    for (let r = 0; r < n; r++) {
      const p = []; for (let k = 0; k < 9; k++) p.push(O[k * n + r]);
      const e = [p[3] - p[0], p[5] - p[2], p[4] - p[1]], f = [p[6] - p[0], p[8] - p[2], p[7] - p[1]]; // stored as x, z, height
      if (D[n + r]) { // water: wheels and feet keep out of it
        const w = Math.ceil(Math.hypot(e[0], e[2]) / 70) + 1, h = Math.ceil(Math.hypot(f[0], f[2]) / 70) + 1;
        for (let i = 0; i <= w; i++) for (let j = 0; j <= h; j++) { const u = i / w, v = j / h; if (u + v <= 1) road[cell(p[0] + e[0] * u + f[0] * v, p[1] + e[2] * u + f[2] * v)] |= 4; }
      }
      let nx = e[1] * f[2] - e[2] * f[1], ny = e[2] * f[0] - e[0] * f[2], nz = e[0] * f[1] - e[1] * f[0];
      const l = 32767 / (Math.hypot(nx, ny, nz) || 1), c = palette[D[r]], a = near.n, t = D[n + r] ? LAYER.plain - 1 : LAYER.plain;
      for (let i = 0; i < 3; i++) near.point(p[3 * i], p[3 * i + 2], p[3 * i + 1], 1000, nx * l, ny * l, nz * l, 0, 0, t, c);
      near.tri(a, a + 1, a + 2);
    }
  }

  const green = parts.tree;
  for (let r = 0; r < (green?.rows ?? 0); r++) {
    const n = green.rows, d = green.data, p = noise(d[r], d[n + r]);
    things.push([0, 1, 5, 0, 4, 1][Math.floor(p * 6)], cx + d[r] * STEP, base + d[2 * n + r] * STEP, cz + d[n + r] * STEP, p * 40, d[3 * n + r] * STEP);
  }
  const side = parts.side;
  // Invented electricity poles with their bundles of cables, which every street in the valley has.
  for (let r = 0, last = null; detail && r < (side?.rows ?? 0); r += 3) {
    const n = side.rows, d = side.data, x = d[r], z = d[n + r], l = Math.hypot(d[2 * n + r], d[3 * n + r]) || 1, px = d[2 * n + r] / l, pz = d[3 * n + r] / l, far = last ? Math.hypot(x - last[0], z - last[1]) * STEP : 1e9;
    if (far < 17) continue;
    if (road[cell(x, z)] & 1) { last = null; continue; }
    const y = high(x, z), top = y + 7.6 * M, w = 0.11 * M;
    for (const [ex, ez, ox, oz] of [[1, 0, -1, 1], [0, -1, 1, 1], [-1, 0, 1, -1], [0, 1, -1, -1]]) trim.quad([x + ox * w, y, z + oz * w], [ex * 2 * w, 0, ez * 2 * w], [0, top - y, 0], LAYER.plain, CONCRETE);
    for (const f of [0.35, 0.8]) trim.quad([x - px * 0.75 * M, top - f * M, z - pz * 0.75 * M], [px * 1.5 * M, 0, pz * 1.5 * M], [0, 5, 0], LAYER.plain, IRON);
    if (far < 52 && px * last[3] + pz * last[4] > 0.8) {
      for (let k = 0; k < 7; k++) {
        const o = (k % 4) * 0.42 - 0.63, drop = (k < 4 ? 0.3 : 0.8 + (k - 4) * 0.22) * M, sag = (0.35 + 0.5 * noise(k, x) + (k > 3 ? 0.35 : 0)) * M, a = [last[0] + last[3] * o * M, last[2] - drop, last[1] + last[4] * o * M], b = [x + px * o * M, top - drop, z + pz * o * M], at = (t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t - sag * 4 * t * (1 - t), a[2] + (b[2] - a[2]) * t];
        for (let i = 0; i < 6; i++) { const p = at(i / 6), q = at((i + 1) / 6), e = [q[0] - p[0], q[1] - p[1], q[2] - p[2]]; trim.quad(p, e, [0, k > 3 ? 3 : 1.6, 0], LAYER.plain, IRON); trim.quad(p, e, [-e[2] / (8 * M / 2) , 0, e[0] / (8 * M / 2)], LAYER.plain, IRON); }
      }
    }
    last = [x, z, top, px, pz];
  }
  for (let r = 0; r < (side?.rows ?? 0); r++) {
    const n = side.rows, d = side.data, x = d[r], z = d[n + r], dx = d[2 * n + r] * STEP / 100, dz = d[3 * n + r] * STEP / 100, p = noise(x + cx, z + cz), wx = cx + x * STEP, wz = cz + z * STEP;
    sides.push(wx, wz, dx, dz);
    if (d[4 * n + r] !== 0 || road[cell(x, z)] & 1) continue;
    const other = noise(z * 3, x), face = Math.atan2(dx, dz);
    if (detail && other < 0.2) { // parked motorcycles, stalls, goods and animals in place of some trees
      const kind = other < 0.1 ? 13 + Math.floor(other * 30) : other < 0.13 ? 8 : other < 0.15 ? 9 : other < 0.185 ? 12 : other < 0.195 ? 19 : 20;
      things.push(kind, wx, land.at(wx, wz) + 0.05, wz, face + (kind < 13 ? 0 : 1.2 * p), 1);
      if (kind > 12 && kind < 16) { const l = Math.hypot(dx, dz) || 1; things.push(13 + ((kind + 1) % 3), wx + (dz / l) * 0.85, land.at(wx, wz) + 0.05, wz - (dx / l) * 0.85, face + 1.2 * p, 1); }
      continue;
    }
    things.push([0, 1, 5, 2, 4, 1][Math.floor(p * 6)], wx, land.at(wx, wz), wz, p * 50, 4.2 + 4.4 * noise(z, x));
    if (r % 3 === 0) {
      const l = Math.hypot(dx, dz) || 1, lx = wx + (dz / l) * 3.4, lz = wz - (dx / l) * 3.4;
      things.push(52, lx, land.at(lx, lz) + 0.1, lz, Math.atan2(dx, dz), 1);
    }
  }

  // Walls by 16 m squares, so that a rider's surroundings can be looked up at once.
  const start = new Uint32Array(1025), at = (v) => Math.min(31, Math.max(0, Math.floor((v * STEP + 256) / 16))), hits = [];
  for (let r = 0; r < count; r++) {
    const [a, b, c, d] = seg.subarray(4 * r, 4 * r + 4);
    if (!(a || b || c || d)) continue;
    for (let j = at(Math.min(b, d) - 60); j <= at(Math.max(b, d) + 60); j++) for (let i = at(Math.min(a, c) - 60); i <= at(Math.max(a, c) + 60); i++) { hits.push(32 * j + i, r); start[32 * j + i + 1]++; }
  }
  for (let i = 0; i < 1024; i++) start[i + 1] += start[i];
  const fill = start.slice(), ids = new Uint16Array(hits.length / 2);
  for (let i = 0; i < hits.length; i += 2) ids[fill[hits[i]]++] = hits[i + 1];
  return { near: near.done(), trim: trim.done(), seg, start, ids, road, things: new Float32Array(things), sides: new Float32Array(sides), glows: new Float32Array(glows), cx, cz, base, detail };
}

/** Colours of mapped things, calmed from map colours to outdoor ones. */
export function outdoors([r, g, b]) {
  r /= 255; g /= 255; b /= 255;
  const most = Math.max(r, g, b), least = Math.min(r, g, b), d = most - least;
  let h = d ? (most === r ? ((g - b) / d + 6) % 6 : most === g ? (b - r) / d + 2 : (r - g) / d + 4) / 6 : 0, s = most ? d / most : 0, v = most;
  const lawn = h > 0.17 && h < 0.45;
  if (h >= 0.45 && h < 0.68) { h = 0.17; s *= 0.52; v *= 0.62; } // the valley's rivers run grey-brown
  if (lawn) h += (0.225 - h) * 0.8;
  s *= lawn ? 0.56 : 0.66; v *= lawn ? 0.5 : 0.8;
  const f = (n) => { const k = (n + h * 6) % 6; return v - v * s * Math.max(0, Math.min(k, 4 - k, 1)); };
  return rgb(f(5), f(3), f(1));
}

/** Is a circle clear of the walls of these tiles? */
export function clear(tile, x, z, r) {
  const px = x - tile.cx, pz = z - tile.cz;
  if (Math.abs(px) > 256 || Math.abs(pz) > 256) return true;
  const k = Math.floor((pz + 256) / 16) * 32 + Math.floor((px + 256) / 16);
  for (let i = tile.start[k]; i < tile.start[k + 1]; i++) {
    const s = 4 * tile.ids[i], ax = tile.seg[s] * STEP, az = tile.seg[s + 1] * STEP, ex = tile.seg[s + 2] * STEP - ax, ez = tile.seg[s + 3] * STEP - az;
    const t = Math.min(1, Math.max(0, ((px - ax) * ex + (pz - az) * ez) / (ex * ex + ez * ez || 1)));
    if ((ax + ex * t - px) ** 2 + (az + ez * t - pz) ** 2 < r * r) return false;
  }
  return true;
}
