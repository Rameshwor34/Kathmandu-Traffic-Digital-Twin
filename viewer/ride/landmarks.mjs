// Landmarks with models of their own. Places and outlines are mapped; heights are published round figures where known,
// and the carving is simplified and illustrative.
import * as THREE from "three";

const ART = "../street/art/", loader = new THREE.TextureLoader(), cache = {};
function paint(name) {
  if (cache[name]) return cache[name];
  const flat = { gold: [0xd39a35, 0.36, 0.55], timber: [0x3b2014, 0.8, 0], stone: [0x8f8a80, 0.9, 0], white: [0xebe6da, 0.75, 0], dark: [0x221c1a, 0.8, 0], silver: [0xc9ccd0, 0.3, 0.7], red: [0x8c2a1c, 0.7, 0], cream: [0xe6d6ae, 0.8, 0] }[name];
  const m = (cache[name] = new THREE.MeshStandardMaterial(flat ? { color: flat[0], roughness: flat[1], metalness: flat[2] } : { roughness: 0.88 }));
  m.side = THREE.DoubleSide;
  if (!flat) loader.load(`${ART}${name}.webp`, (t) => { t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; m.map = t; m.needsUpdate = true; });
  return m;
}

/** Collects shapes by material, so that a landmark is a handful of draw calls. */
class Maker {
  constructor() { this.sets = {}; }
  add(name, geometry, place, scale = 0) {
    const g = geometry.index ? geometry.toNonIndexed() : geometry, set = (this.sets[name] ??= { p: [], n: [], uv: [] });
    if (place) g.applyMatrix4(place);
    const p = g.attributes.position.array, n = g.attributes.normal.array, uv = g.attributes.uv.array;
    for (let i = 0; i < p.length; i++) { set.p.push(p[i]); set.n.push(n[i]); }
    for (let i = 0, k = 0; i < p.length; i += 3, k += 2) { // textures in metres where a scale is given
      if (!scale) { set.uv.push(uv[k], uv[k + 1]); continue; }
      const up = Math.abs(n[i + 1]) > 0.75, along = Math.abs(n[i]) > Math.abs(n[i + 2]);
      set.uv.push((up ? p[i] : along ? p[i + 2] : p[i]) / scale, (up ? p[i + 2] : p[i + 1] / Math.max(0.35, Math.hypot(n[i], n[i + 2]))) / scale);
    }
  }
  box(name, w, h, d, x, y, z, { turn = 0, tilt = 0, roll = 0, scale = 0 } = {}) {
    this.add(name, new THREE.BoxGeometry(w, h, d), new THREE.Matrix4().compose(new THREE.Vector3(x, y + h / 2, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(tilt, turn, roll, "YXZ")), new THREE.Vector3(1, 1, 1)), scale);
  }
  lathe(name, points, x, y, z, sides = 16) { this.add(name, new THREE.LatheGeometry(points.map(([a, b]) => new THREE.Vector2(a, b)), sides), new THREE.Matrix4().makeTranslation(x, y, z)); }
  group() {
    const out = new THREE.Group();
    for (const [name, { p, n, uv }] of Object.entries(this.sets)) {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(n, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
      const mesh = new THREE.Mesh(g, paint(name));
      mesh.castShadow = mesh.receiveShadow = true;
      out.add(mesh);
    }
    return out;
  }
}

/** One sloping roof: w x d at the eaves, rising to a smaller top, with lifted corners, a rim, rafters and struts. */
function roof(m, w, d, topW, topD, y, rise, wallW, wallD, cover) {
  const half = [w / 2, d / 2], top = [topW / 2, topD / 2], lift = 0.05 * Math.min(w, d), N = 8, p = [], uv = [];
  const corner = (side, t) => { // along the eaves of one side, -1..1
    const up = lift * Math.abs(t) ** 5, out = 1 + 0.02 * Math.abs(t) ** 6;
    return side % 2 ? [half[0] * (side === 1 ? 1 : -1) * out, y + up, half[1] * t * (side === 1 ? -1 : 1) * out] : [half[0] * t * (side === 0 ? 1 : -1) * out, y + up, half[1] * (side === 0 ? 1 : -1) * out];
  };
  const inner = (side, t) => (side % 2 ? [top[0] * (side === 1 ? 1 : -1), y + rise, top[1] * t * (side === 1 ? -1 : 1)] : [top[0] * t * (side === 0 ? 1 : -1), y + rise, top[1] * (side === 0 ? 1 : -1)]);
  const quad = (a, b, c, e, r) => { p.push(...a, ...b, ...c, ...a, ...c, ...e); uv.push(...r.flat()); };
  for (let side = 0; side < 4; side++) for (let i = 0; i < N; i++) {
    const t0 = (i / N) * 2 - 1, t1 = ((i + 1) / N) * 2 - 1, a = corner(side, t0), b = corner(side, t1), c = inner(side, t1), e = inner(side, t0), L = (side % 2 ? d : w) / 2, s = Math.hypot(rise, half[side % 2 ? 0 : 1] - top[side % 2 ? 0 : 1]);
    quad(a, b, c, e, [[t0 * L / 3, 0], [t1 * L / 3, 0], [t1 * L / 3, s / 3], [t0 * L / 3, 0], [t1 * L / 3, s / 3], [t0 * L / 3, s / 3]]);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.computeVertexNormals();
  m.add(cover, g);
  const under = []; // the boarded underside back to the wall
  for (let side = 0; side < 4; side++) for (let i = 0; i < N; i++) {
    const t0 = (i / N) * 2 - 1, t1 = ((i + 1) / N) * 2 - 1, a = corner(side, t0), b = corner(side, t1), k = (q) => [(q[0] * wallW) / w, y + 0.32 * rise, (q[2] * wallD) / d];
    for (const v of [a, b]) v[1] -= 0.16;
    const c = k(b), e = k(a);
    under.push(...b, ...a, ...c, ...a, ...e, ...c);
    for (const v of [a, b]) v[1] += 0.16;
    under.push(a[0], a[1] - 0.16, a[2], b[0], b[1] - 0.16, b[2], ...b, a[0], a[1] - 0.16, a[2], ...b, ...a); // rim
  }
  const u = new THREE.BufferGeometry();
  u.setAttribute("position", new THREE.Float32BufferAttribute(under, 3)); u.setAttribute("uv", new THREE.Float32BufferAttribute(new Float32Array((under.length / 3) * 2), 2)); u.computeVertexNormals();
  m.add("timber", u);
  // Ridge tiles at the four corners and carved struts below.
  for (const [sx, sz] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) {
    const a = new THREE.Vector3(half[0] * sx * 1.02, y + lift + 0.06, half[1] * sz * 1.02), b = new THREE.Vector3(top[0] * sx, y + rise + 0.05, top[1] * sz), l = a.distanceTo(b), at = new THREE.Matrix4().lookAt(a, b, new THREE.Vector3(0, 1, 0)).setPosition(a.clone().add(b).multiplyScalar(0.5));
    m.add(cover === "gold" ? "gold" : "red", new THREE.BoxGeometry(0.16, 0.12, l), at);
  }
  const reachX = (w - wallW) / 2, reachZ = (d - wallD) / 2, drop = 0.62 * Math.min(reachX, reachZ) + 0.5;
  for (let side = 0; side < 4; side++) {
    const L = side % 2 ? wallD : wallW, n = Math.max(3, Math.round(L / 1.5)), reach = (side % 2 ? reachX : reachZ) * 0.72, slope = Math.atan2(reach, drop), turn = (side * Math.PI) / 2;
    for (let i = 0; i <= n; i++) {
      const t = -L / 2 + (L * i) / n, out = (side % 2 ? wallW : wallD) / 2 + reach / 2, q = new THREE.Vector3(t, y + 0.1 - drop / 2, out).applyAxisAngle(new THREE.Vector3(0, 1, 0), turn);
      m.add("timber", new THREE.BoxGeometry(0.14, Math.hypot(reach, drop), 0.1), new THREE.Matrix4().compose(q, new THREE.Quaternion().setFromEuler(new THREE.Euler(slope, turn, 0, "YXZ")), new THREE.Vector3(1, 1, 1)));
    }
  }
}
const pinnacle = (m, y, k = 1) => m.lathe("gold", [[0, 0], [0.55, 0], [0.62, 0.12], [0.34, 0.3], [0.3, 0.55], [0.5, 0.85], [0.42, 1.15], [0.16, 1.35], [0.24, 1.55], [0.1, 1.8], [0.04, 2.5], [0, 2.6]].map(([a, b]) => [a * k, b * k]), 0, y, 0);

/** A tiered Newar temple. tiers: [eaves width, wall width, height of the wall under the roof, rise of the roof] from below. */
function pagoda(m, base, tiers, ratio, cover) {
  let y = base;
  tiers.forEach(([eaves, wall, tall, rise], i) => {
    const d = ratio, next = tiers[i + 1];
    m.box("brick", wall, tall + rise * 0.5, wall * d, 0, y, 0, { scale: 2.2 });
    for (let s = 0; s < 4; s++) { // a carved door or windows on every side
      const turn = (s * Math.PI) / 2, out = ((s % 2 ? wall : wall * d) / 2) + 0.06, wide = s % 2 ? wall * d : wall;
      const put = (name, w, h, t, h0) => { const q = new THREE.Vector3(t, 0, out).applyAxisAngle(new THREE.Vector3(0, 1, 0), turn); m.box(name, w, h, 0.16, q.x, y + h0, q.z, { turn }); };
      if (i === 0) { put("timber", 2.5, 2.9, 0, 0); put("gold", 1.3, 2.3, 0, 0.05); put("timber", wide, 0.22, 0, tall * 0.82); for (const t of [-0.34, 0.34]) { put("timber", 1.15, 1.5, wide * t, 1); put("dark", 0.75, 1, wide * t, 1.25); } }
      else if (tall > 1) { const n = Math.max(1, Math.round(wide / 2.4)); for (let k = 0; k < n; k++) { const t = wide * ((k + 0.5) / n - 0.5); put("timber", 1, tall * 0.62, t, tall * 0.1); put("dark", 0.6, tall * 0.38, t, tall * 0.2); } }
    }
    roof(m, eaves, eaves * d, next ? next[1] * 1.04 : 0.5, next ? next[1] * d * 1.04 : 0.5 * d, y + tall, rise, wall, wall * d, Array.isArray(cover) ? cover[i] : cover);
    y += tall + (next ? rise * 0.86 : rise);
  });
  pinnacle(m, y - 0.1, 1.15);
  return y;
}

/** A seated or standing guardian, kept very plain. */
function guardian(m, x, y, z, turn, k, beast) {
  const c = Math.cos(turn), s = Math.sin(turn), at = (a, b) => [x + a * c + b * s, z - a * s + b * c];
  m.box("stone", 1.5 * k, 0.35, 1.9 * k, x, y, z, { turn });
  y += 0.35;
  if (beast) {
    m.lathe("stone", [[0, 0], [0.5 * k, 0], [0.55 * k, 0.5 * k], [0.42 * k, 1.25 * k], [0.2 * k, 1.5 * k], [0, 1.5 * k]], ...[at(0, -0.2 * k)].flatMap(([a, b]) => [a, y, b]), 10);
    const [hx, hz] = at(0, 0.28 * k);
    m.add("stone", new THREE.SphereGeometry(0.42 * k, 10, 8), new THREE.Matrix4().makeTranslation(hx, y + 1.55 * k, hz));
    for (const q of [-0.26, 0.26]) { const [lx, lz] = at(q * k, 0.42 * k); m.lathe("stone", [[0.13 * k, 0], [0.12 * k, 1.1 * k], [0, 1.15 * k]], lx, y, lz, 8); }
  } else {
    for (const q of [-0.2, 0.2]) { const [lx, lz] = at(q * k, 0); m.lathe("stone", [[0.2 * k, 0], [0.17 * k, 0.9 * k], [0, 0.95 * k]], lx, y, lz, 8); }
    m.lathe("stone", [[0, 0.8 * k], [0.42 * k, 0.85 * k], [0.36 * k, 1.3 * k], [0.46 * k, 1.75 * k], [0.16 * k, 1.95 * k], [0, 1.95 * k]], x, y, z, 10);
    m.add("stone", new THREE.SphereGeometry(0.25 * k, 10, 8), new THREE.Matrix4().makeTranslation(x, y + 2.15 * k, z));
    const [ax, az] = at(0.5 * k, 0.15 * k); m.box("stone", 0.13 * k, 1.5 * k, 0.13 * k, ax, y + 0.2, az);
  }
}

const BUILD = {
  /** Five roofs on five terraces, with a stair guarded by five pairs. About 30 m in all. */
  nyatapola(m) {
    const step = 1.35, wide = (i) => 23.5 - 2.75 * i;
    for (let i = 0; i < 5; i++) { const w = wide(i); m.box("brick", w, step - 0.16, w, 0, i * step, 0, { scale: 2.2 }); m.box("stone", w + 0.24, 0.16, w + 0.24, 0, (i + 1) * step - 0.16, 0); }
    const front = wide(0) / 2, n = 30, run = (front + 1.6 - wide(4) / 2 + 0.3) / n;
    for (let i = 0; i < n; i++) m.box("stone", 4.2, (5 * step * (i + 1)) / n, run + 0.02, 0, 0, front + 1.6 - run * (i + 0.5));
    for (let i = 0; i < 5; i++) for (const s of [-1, 1]) guardian(m, s * 3.1, i === 0 ? step * 0.2 : step * i, i === 0 ? front + 0.9 : wide(i) / 2 + 0.35, 0, [1.25, 1.1, 1.05, 1, 0.95][i], i > 0 && i < 4);
    pagoda(m, 5 * step, [[11.4, 6.6, 3.9, 2.3], [9.3, 5.4, 1.5, 2], [7.4, 4.3, 1.3, 1.75], [5.6, 3.2, 1.1, 1.55], [3.9, 2.2, 0.95, 2.1]], 1, "roof6");
    for (let s = 0; s < 4; s++) for (let i = 0; i < 6; i++) { const q = new THREE.Vector3(-4.4 + 1.76 * i, 0, 4.45).applyAxisAngle(new THREE.Vector3(0, 1, 0), (s * Math.PI) / 2); m.box("timber", 0.3, 3.5, 0.3, q.x, 5 * step, q.z); }
  },
  /** Two gilded roofs over silver doors, in a paved court with a golden bull. */
  pashupati(m) {
    m.box("stone", 30, 7.5, 30, 0, -7, 0); m.box("stone", 20.5, 0.7, 20.5, 0, 0.5, 0);
    for (let i = 0; i < 16; i++) m.box("stone", 9, 3.2, 0.36, 0, 0.3 - 0.19 * i - 3.2, 15.15 + 0.34 * i);
    for (const s of [-1, 1]) m.box("stone", 0.6, 7.9, 6, s * 4.8, -7.2, 17.6);
    const top = pagoda(m, 1.2, [[17.4, 10.8, 6.2, 4.1], [10.6, 6.2, 3, 4.6]], 1, "gold");
    for (let s = 0; s < 4; s++) { const q = new THREE.Vector3(0, 0, 5.55).applyAxisAngle(new THREE.Vector3(0, 1, 0), (s * Math.PI) / 2), turn = (s * Math.PI) / 2; m.box("silver", 3.4, 4, 0.2, q.x, 1.2, q.z, { turn }); m.box("dark", 1.4, 2.7, 0.24, q.x, 1.25, q.z, { turn }); m.box("gold", 2, 1.1, 0.26, q.x, 4, q.z, { turn }); }
    m.box("stone", 2.6, 1.3, 4.2, 0, 0.5, 12.6); // the bull Nandi
    m.add("gold", new THREE.SphereGeometry(1, 14, 10), new THREE.Matrix4().compose(new THREE.Vector3(0, 2.75, 12.9), new THREE.Quaternion(), new THREE.Vector3(0.95, 0.95, 1.75)));
    m.add("gold", new THREE.SphereGeometry(0.55, 12, 9), new THREE.Matrix4().compose(new THREE.Vector3(0, 3.55, 11.2), new THREE.Quaternion(), new THREE.Vector3(0.9, 0.95, 1.25)));
    m.add("gold", new THREE.SphereGeometry(0.45, 10, 8), new THREE.Matrix4().makeTranslation(0, 3.7, 12.2));
    for (const s of [-1, 1]) m.box("gold", 0.1, 0.62, 0.1, s * 0.32, 3.85, 11.3, { roll: -s * 0.4 });
    for (const [x, z] of [[-12.5, 12.5], [12.5, 12.5], [-12.5, -12.5], [12.5, -12.5]]) { m.box("brick", 2.6, 2.6, 2.6, x, 0.5, z, { scale: 2.2 }); m.lathe("white", [[1.5, 0], [1.3, 1.2], [0.8, 2.3], [0.25, 3.1], [0, 3.2]], x, 3.1, z, 12); }
    return top;
  },
  /** Dharahara, the white tower rebuilt after the 2015 earthquake. */
  dharahara(m) {
    m.lathe("white", [[6.2, 0], [6.2, 1.4], [5.1, 1.6], [4.6, 8], [4.05, 30], [3.5, 52], [4.5, 52.6], [4.5, 53.6], [3.3, 53.8], [3.1, 60], [3.8, 60.4], [3.6, 61], [2.9, 63.2], [1.2, 65.6], [0.25, 66.2]], 0, 0, 0, 30);
    m.lathe("gold", [[0.4, 66], [0.3, 67.4], [0.12, 71], [0, 71.4]], 0, 0, 0);
    for (let y = 6; y < 50; y += 6.2) for (let a = 0; a < 4; a++) { const t = a * 1.571 + y, r = 4.68 - y * 0.0222; m.box("dark", 0.75, 1.6, 0.3, Math.sin(t) * r, y, Math.cos(t) * r, { turn: t }); }
    for (let a = 0; a < 16; a++) m.box("dark", 0.5, 2.4, 0.2, Math.sin(a * 0.3927) * 3.22, 55.4, Math.cos(a * 0.3927) * 3.22, { turn: a * 0.3927 });
  },
  /** Ghantaghar, the clock tower beside Rani Pokhari. */
  clock(m) {
    m.box("cream", 8, 9, 8, 0, 0, 0); m.box("white", 8.5, 0.5, 8.5, 0, 9, 0); m.box("cream", 5.6, 13, 5.6, 0, 9.5, 0); m.box("white", 6.3, 0.5, 6.3, 0, 22.5, 0); m.box("cream", 5, 4.6, 5, 0, 23, 0); m.box("white", 5.8, 0.45, 5.8, 0, 27.6, 0);
    m.lathe("red", [[3.4, 28], [1.6, 30.4], [0.2, 32.6], [0, 32.7]], 0, 0, 0, 4);
    for (let s = 0; s < 4; s++) {
      const turn = (s * Math.PI) / 2, at = (x, out) => new THREE.Vector3(x, 0, out).applyAxisAngle(new THREE.Vector3(0, 1, 0), turn), face = at(0, 2.84);
      m.add("white", new THREE.CircleGeometry(1.75, 28), new THREE.Matrix4().compose(new THREE.Vector3(face.x, 19.2, face.z), new THREE.Quaternion().setFromEuler(new THREE.Euler(0, turn, 0)), new THREE.Vector3(1, 1, 1)));
      const hand = at(0, 2.9); m.box("dark", 0.14, 1.4, 0.04, hand.x, 19.2, hand.z, { turn, roll: 0 }); m.box("dark", 0.2, 0.95, 0.04, hand.x, 19.1, hand.z, { turn, roll: 1.9 });
      for (const [x, y, out] of [[0, 1, 4.02], [-2.4, 5, 4.02], [0, 5, 4.02], [2.4, 5, 4.02], [0, 11, 2.82], [0, 15, 2.82], [-1.2, 24, 2.52], [1.2, 24, 2.52]]) { const q = at(x, out); m.box("dark", 1.2, 2.5, 0.1, q.x, y, q.z, { turn }); }
    }
  },
  /** The palace of 55 windows with the Golden Gate at its middle. */
  palace(m) {
    m.box("stone", 82, 5.5, 18.5, 0, -5, 0); m.box("brick", 80, 9.6, 14.5, 0, 0.5, 0, { scale: 2.2 });
    const hole = (x, y, w, h, z = 7.25) => { m.box("timber", w + 0.5, h + 0.45, 0.2, x, y - 0.2, z + 0.06); m.box("timber", w + 1, 0.16, 0.34, x, y + h + 0.2, z + 0.1); m.box("dark", w, h, 0.24, x, y, z + 0.08); for (let i = 1; i < 3; i++) m.box("timber", 0.05, h, 0.27, x - w / 2 + (i * w) / 3, y, z + 0.08); };
    for (let x = -37; x <= 37; x += 3.7) if (Math.abs(x) > 4.4) { hole(x, 1.5, 1, 1.1); hole(x, 4.5, 1.25, 1.5); }
    for (const x of [-22, 22]) { m.box("timber", 2.6, 3.1, 0.3, x, 0.5, 7.35); m.box("dark", 1.4, 2.4, 0.34, x, 0.5, 7.38); }
    for (const [from, count] of [[5.6, 55], [-38.2, 11]]) { // the long carved row under the roof
      const long = count === 55 ? 32.6 : 32.6, step = long / count;
      m.box("timber", long + 0.6, 2.3, 0.5, from + long / 2, 7.15, 7.5);
      for (let i = 0; i < count; i++) { m.box("dark", step * 0.62, 1.35, 0.1, from + step * (i + 0.5), 7.6, 7.74); m.box("gold", step * 0.5, 0.05, 0.12, from + step * (i + 0.5), 9.02, 7.75); }
    }
    roof(m, 84, 20, 76, 0.5, 10.1, 3.8, 80, 14.5, "roof6");
    for (let x = -30; x <= 30; x += 12) m.lathe("gold", [[0, 0], [0.24, 0.1], [0.12, 0.5], [0.05, 1.1], [0, 1.15]], x, 13.8, 0, 10);
    // Sun Dhoka, the Golden Gate
    m.box("white", 8.4, 8.2, 3, 0, 0.5, 7.2); m.box("brick", 7.2, 7.6, 0.4, 0, 0.5, 8.75, { scale: 2.2 });
    m.box("gold", 4.4, 5.2, 0.4, 0, 0.5, 9); m.box("dark", 1.9, 3.3, 0.44, 0, 0.5, 9.03); for (const q of [-1, 1]) { m.box("gold", 0.36, 4.2, 0.66, q * 1.4, 0.5, 9.1); m.box("gold", 0.86, 3.2, 0.1, q * 0.48, 0.55, 9.28, { turn: q * 0.25 }); }
    m.add("gold", new THREE.CylinderGeometry(2.2, 2.2, 0.34, 28, 1, false, -Math.PI / 2, Math.PI), new THREE.Matrix4().makeRotationX(Math.PI / 2).setPosition(0, 5, 9.16));
    m.box("gold", 0.8, 1.2, 0.3, 0, 5.1, 9.4);
    const g = new Maker(); roof(g, 7.6, 4.4, 4.6, 0.4, 0, 1.7, 5.2, 2, "gold");
    for (const [name, part] of Object.entries(g.sets)) { const set = (m.sets[name] ??= { p: [], n: [], uv: [] }); for (let i = 0; i < part.p.length; i += 3) set.p.push(part.p[i], part.p[i + 1] + 8.5, part.p[i + 2] + 7.9); for (const v of part.n) set.n.push(v); for (const v of part.uv) set.uv.push(v); }
    for (const x of [-1.4, 0, 1.4]) m.lathe("gold", [[0, 0], [0.22, 0.1], [0.1, 0.5], [0.04, 1], [0, 1.05]], x, 10.1, 7.9, 10);
  },
  /** Bhairavnath: a long plan under three roofs, facing the square. */
  bhairav(m) {
    m.box("stone", 18.4, 3.9, 16, 0, -3, 0); pagoda(m, 0.9, [[19, 14, 6.4, 2.9], [14.4, 10.4, 2.9, 2.5], [10.2, 7, 2.2, 3.1]], 0.66, ["roof6", "roof6", "gold"]);
    for (const x of [-4, 0, 4]) { m.box("timber", 3, 2.2, 0.4, x, 5, 4.8); m.box("dark", 2.3, 1.5, 0.44, x, 5.3, 4.82); }
    for (const x of [-3.4, 3.4]) { m.lathe("gold", [[0, 0], [0.5, 0], [0.55, 0.5], [0.35, 1.2], [0.42, 1.5], [0, 1.9]], x, 0.9, 6.9, 12); m.box("stone", 1.4, 0.5, 1.4, x, 0.5, 6.9); }
  },
  /** Dattatreya: three roofs and a porch in front, with two wrestlers and a column. */
  datta(m) {
    m.box("stone", 16, 3.6, 16, 0, -3, 0); m.box("brick", 14, 0.9, 14, 0, 0.6, 0, { scale: 2.2 });
    pagoda(m, 1.5, [[15.6, 10, 5.4, 2.9], [11.2, 7.2, 2.3, 2.6], [7.4, 4.4, 1.9, 2.9]], 1, "roof6");
    m.box("brick", 6.2, 4.6, 3.4, 0, 1.5, 6.4, { scale: 2.2 }); m.box("timber", 6.8, 2, 3.9, 0, 4, 6.5); for (let x = -2.6; x <= 2.7; x += 0.87) m.box("dark", 0.55, 1.2, 4, x, 4.4, 6.5); m.box("red", 7.8, 0.22, 5, 0, 6, 6.6); m.box("dark", 1.5, 2.3, 0.1, 0, 1.5, 8.15);
    for (const x of [-2.6, 2.6]) guardian(m, x, 0, 9.6, 0, 1.2, false);
    m.box("stone", 1.5, 0.7, 1.5, 0, 0, 14); m.lathe("stone", [[0.3, 0.7], [0.24, 7], [0.5, 7.2], [0.5, 7.5], [0, 7.5]], 0, 0, 14, 12); m.add("gold", new THREE.SphereGeometry(0.42, 12, 9), new THREE.Matrix4().compose(new THREE.Vector3(0, 8, 14), new THREE.Quaternion(), new THREE.Vector3(0.8, 1.2, 0.8)));
  },
  /** Changu Narayan: two roofs, the upper gilded, with pairs of beasts at its doors. */
  changu(m) {
    m.box("stone", 15, 3.5, 15, 0, -3, 0); m.box("brick", 12.6, 0.8, 12.6, 0, 0.5, 0, { scale: 2.2 });
    pagoda(m, 1.3, [[14.2, 8.8, 5, 3.3], [8.8, 5, 2.4, 3.7]], 1, ["roof6", "gold"]);
    for (let s = 0; s < 4; s++) for (const q of [-1, 1]) { const at = new THREE.Vector3(q * 1.9, 0, 6.6).applyAxisAngle(new THREE.Vector3(0, 1, 0), (s * Math.PI) / 2); guardian(m, at.x, 0.5, at.z, -(s * Math.PI) / 2, 0.85, true); }
    m.box("gold", 2.6, 3.4, 0.3, 0, 1.3, 4.5); m.box("dark", 1.2, 2.3, 0.34, 0, 1.3, 4.52);
    for (const x of [-3.6, 3.6]) { m.lathe("stone", [[0.5, 0], [0.5, 0.5], [0.2, 0.6], [0.18, 4.6], [0.42, 4.8], [0, 5]], x, 0, 10, 12); m.lathe("gold", [[0, 5], [0.34, 5.1], [0.3, 5.6], [0, 6]], x, 0, 10, 10); }
  },
  /** Singha Durbar: a white front of columns with wings round a court. */
  singha(m) {
    const wing = (w, d, x, z, h) => { m.box("white", w, h + 9, d, x, -9, z); m.box("cream", w + 0.9, 0.5, d + 0.9, x, h * 0.48, z); m.box("white", w + 1.2, 0.7, d + 1.2, x, h, z); };
    wing(104, 15, 0, 34, 13.4); wing(13, 54, -45.5, 0, 12.6); wing(13, 54, 45.5, 0, 12.6); wing(104, 13, 0, -34.5, 12.6);
    for (let x = -49.4; x <= 49.5; x += 3.8) if (Math.abs(x) > 10) for (const [y, h] of [[1, 2.7], [7.6, 3]]) { m.box("cream", 2, h + 0.5, 0.2, x, y - 0.2, 41.55); m.box("dark", 1.3, h, 0.24, x, y, 41.58); m.lathe("white", [[0.22, 0], [0.2, 5.4], [0.34, 5.6], [0, 5.6]], x + 1.9, y - 0.8, 41.9, 8); }
    for (const s of [-1, 1]) for (let z = -32; z <= 26; z += 3.9) for (const y of [1, 7.4]) m.box("dark", 0.2, 2.8, 1.3, s * 52.05, y, z);
    m.box("white", 22, 15.4, 4, 0, 0, 42.6); m.box("stone", 26, 7, 9, 0, -6, 45.6);
    for (let i = 0; i < 8; i++) m.lathe("white", [[0.85, 0], [0.85, 0.5], [0.62, 0.7], [0.54, 11.6], [0.9, 12.1], [0.9, 12.6], [0, 12.6]], -9.45 + 2.7 * i, 1, 47.6, 18);
    m.box("white", 22.4, 1.5, 6.4, 0, 13.6, 45.6);
    const ped = new THREE.Shape([new THREE.Vector2(-11.6, 0), new THREE.Vector2(11.6, 0), new THREE.Vector2(0, 3.8)]); m.add("white", new THREE.ExtrudeGeometry(ped, { depth: 6, bevelEnabled: false }), new THREE.Matrix4().makeTranslation(0, 15.1, 42.7));
    for (let x = -4; x <= 4; x += 4) { m.box("timber", 2, 4.4, 0.3, x, 1, 44.7); m.box("dark", 1.3, 3.6, 0.34, x, 8, 44.7); }
    for (let x = -49; x <= 49.5; x += 7) if (Math.abs(x) > 12) m.lathe("white", [[0.3, 0], [0.5, 0.5], [0.25, 1], [0, 1.4]], x, 14.1, 41.4, 10);
  },
  /** Shahid Gate, the memorial arch of the martyrs. */
  shahid(m) {
    for (let i = 0; i < 4; i++) m.box("stone", 13 - 1.3 * i, 0.3, 8 - 1.1 * i, 0, 0.3 * i, 0);
    for (const x of [-3.2, 3.2]) { m.box("white", 1.5, 7.6, 2.4, x, 1.2, 0); m.box("cream", 1.9, 0.5, 2.8, x, 8.8, 0); for (const z of [-1.9, 1.9]) { m.box("stone", 1.2, 1.5, 0.9, x, 1.2, z); m.lathe("dark", [[0, 0], [0.34, 0], [0.38, 0.5], [0.16, 0.72], [0.26, 0.95], [0.2, 1.3], [0, 1.36]], x, 2.7, z, 10); } }
    m.add("white", new THREE.TorusGeometry(3.1, 0.62, 10, 30, Math.PI), new THREE.Matrix4().makeTranslation(0, 7.6, 0));
    m.box("white", 9.4, 1.3, 3, 0, 10.6, 0); m.box("cream", 10.4, 0.35, 3.8, 0, 11.9, 0); m.box("white", 5.4, 1.2, 2.4, 0, 12.2, 0);
    m.lathe("dark", [[0, 0], [0.6, 0], [0.55, 1.4], [0.7, 2.2], [0.25, 2.5], [0.36, 2.9], [0, 3.3]], 0, 13.4, 0, 12);
  },
  /** The white temple in the middle of Rani Pokhari. */
  rani(m) {
    m.box("stone", 19, 4, 19, 0, -3.2, 0); for (let s = 0; s < 4; s++) { const q = new THREE.Vector3(0, 0, 9.3).applyAxisAngle(new THREE.Vector3(0, 1, 0), (s * Math.PI) / 2); m.box("white", 18.8, 0.9, 0.2, q.x, 0.8, q.z, { turn: (s * Math.PI) / 2 }); }
    m.box("white", 3.6, 3.6, 71, 0, -3.1, 45); for (const x of [-1.7, 1.7]) { m.box("white", 0.16, 0.7, 71, x, 0.5, 45); for (let z = 11; z < 80; z += 4.6) m.box("cream", 0.34, 1.05, 0.34, x, 0.5, z); }
    m.box("white", 9, 0.8, 9, 0, 0.8, 0); m.box("white", 6.2, 5, 6.2, 0, 1.6, 0);
    for (let s = 0; s < 4; s++) { const turn = (s * Math.PI) / 2, at = (x, z) => new THREE.Vector3(x, 0, z).applyAxisAngle(new THREE.Vector3(0, 1, 0), turn); let q = at(0, 3.9); m.box("white", 3.2, 4, 1.8, q.x, 1.6, q.z, { turn }); q = at(0, 4.84); m.box("dark", 1.3, 2.5, 0.1, q.x, 1.7, q.z, { turn }); q = at(0, 3.9); m.lathe("white", [[1.5, 0], [1.3, 0.9], [0.6, 1.8], [0.14, 2.2], [0, 2.9]], q.x, 5.6, q.z, 12); q = at(2.9, 2.9); m.lathe("white", [[0.8, 0], [0.76, 1.1], [0.4, 2.1], [0.08, 2.7], [0, 3.1]], q.x, 6.6, q.z, 10); }
    for (let i = 0; i < 16; i++) { const t = i / 16, w = 5.2 * (1 - 0.78 * t ** 1.9); m.box(i % 4 === 3 ? "cream" : "white", w, 0.5, w, 0, 6.6 + 0.48 * i, 0); m.box("white", w * 1.07, 0.3, w * 0.4, 0, 6.6 + 0.48 * i, 0); m.box("white", w * 0.4, 0.3, w * 1.07, 0, 6.6 + 0.48 * i, 0); }
    m.lathe("stone", [[0.9, 14.1], [1.15, 14.4], [0.9, 14.8], [0.3, 14.9]], 0, 0, 0, 18); m.lathe("gold", [[0.5, 14.8], [0.3, 15.3], [0.1, 15.8], [0, 17]], 0, 0, 0, 12);
  },
  /** Maitighar Mandala, laid out on its island. */
  mandala(m) {
    for (const [name, r, y] of [["stone", 10.5, 0.3], ["red", 9.6, 0.5], ["gold", 8.2, 0.62], ["white", 7.9, 0.72], ["dark", 6.6, 0.82], ["cream", 6.3, 0.92], ["red", 4.2, 1.1], ["gold", 2.9, 1.3]]) m.lathe(name, [[r, -1], [r, y], [0, y + 0.02]], 0, 0, 0, 40);
    for (let i = 0; i < 16; i++) { const a = (i * Math.PI) / 8; m.add(i % 2 ? "gold" : "red", new THREE.SphereGeometry(1, 10, 6), new THREE.Matrix4().compose(new THREE.Vector3(Math.sin(a) * 7.2, 0.76, Math.cos(a) * 7.2), new THREE.Quaternion().setFromEuler(new THREE.Euler(0, a, 0)), new THREE.Vector3(0.55, 0.16, 0.95))); m.add("white", new THREE.SphereGeometry(1, 10, 6), new THREE.Matrix4().compose(new THREE.Vector3(Math.sin(a) * 5.2, 0.95, Math.cos(a) * 5.2), new THREE.Quaternion().setFromEuler(new THREE.Euler(0, a, 0)), new THREE.Vector3(0.4, 0.14, 0.9))); }
    m.lathe("white", [[2, 1.3], [1.9, 1.9], [1.5, 2.6], [0.5, 3.1], [0, 3.1]], 0, 0, 0, 24); m.box("gold", 0.8, 0.6, 0.8, 0, 3, 0); m.lathe("gold", [[0.4, 3.6], [0.08, 5], [0, 5.3]], 0, 0, 0, 14);
  },
  /** Far views of the two great stupas; the walkable models take their place close by. */
  boudha(m) {
    for (const [w, y] of [[74, 0], [60, 4], [48, 8]]) m.box("white", w, 4, w, 0, y, 0, { turn: 0 });
    m.lathe("white", [[19, 12], [18.6, 18], [16, 23.5], [10.5, 27.6], [4, 29], [0, 29]], 0, 0, 0, 40); m.box("gold", 7, 5, 7, 0, 29, 0); m.lathe("gold", [[3.6, 34], [0.8, 44], [1.6, 44.6], [0, 47.5]], 0, 0, 0, 4);
  },
  swayambhu(m) { m.lathe("white", [[10.5, 0], [10.3, 3.4], [8.6, 7.4], [5.2, 10], [2.4, 10.7], [0, 10.7]], 0, 0, 0, 36); m.box("gold", 4.4, 3.4, 4.4, 0, 10.6, 0); m.lathe("gold", [[2.2, 14], [0.7, 21.4], [1.2, 21.8], [0, 24]], 0, 0, 0, 20); },
};

// x runs east and z south, in metres from the project's origin; yaw in degrees; r is the room that it takes, h its
// height, box the width and depth of a long building and floor half the width of a court that wheels and feet stand on.
// view is a clear spot in front of it: x, z and a compass direction.
export const LANDMARKS = [
  { name: "Nyatapola Temple", build: "nyatapola", h: 31, x: 10606, z: 4853.5, yaw: -20.8, r: 12.6, view: [10592, 4891, 20] },
  { name: "Pashupatinath", build: "pashupati", h: 22, floor: 15, x: 2702.9, z: 422.4, yaw: -38.1, r: 9.8, view: [2681.5, 448, 40] },
  { name: "Dharahara", build: "dharahara", h: 71, x: -911, z: 1472.7, yaw: 0, r: 6.4, view: [-861.2, 1431, 230] },
  { name: "Ghantaghar", build: "clock", h: 33, x: -440, z: 711.7, yaw: 8, r: 5, view: [-451.2, 764.5, 13] },
  { name: "55 Window Palace", build: "palace", h: 15, x: 10502.2, z: 4757.4, yaw: -6.1, r: 0, box: [81, 18], view: [10499.4, 4783.3, 6], place: "Bhaktapur Durbar Square" },
  { name: "Bhairavnath Temple", build: "bhairav", h: 19, x: 10615.2, z: 4888.6, yaw: -101.9, r: 7.6, view: [10579.4, 4881.1, 102] },
  { name: "Dattatreya Temple", build: "datta", h: 21, x: 11241, z: 4443, yaw: -64.1, r: 7.8, view: [11223.6, 4450, 69], place: "Dattatreya Square" },
  { name: "Changu Narayan", build: "changu", h: 17, x: 10523.9, z: -127.1, yaw: -105.2, r: 7.3, view: [10507.3, -101.7, 26] },
  { name: "Singha Durbar", build: "singha", h: 19, x: 279.9, z: 1776.1, yaw: -103.4, r: 0, box: [105, 86], view: [189, 1797, 77] },
  { name: "Shahid Gate", build: "shahid", h: 17, x: -666.7, z: 1575.2, yaw: 0, r: 4.6, view: [-666.7, 1604.8, 0] },
  { name: "Rani Pokhari", build: "rani", h: 17, x: -588.5, z: 672.8, yaw: -92.4, r: 9, view: [-678, 666, 88] },
  { name: "Maitighar Mandala", build: "mandala", h: 5, x: -113, z: 2153, yaw: 0, r: 9.5 },
  { name: "Boudhanath", build: "boudha", h: 36, x: 4031, z: -778.5, yaw: 0, r: 0, square: "boudha" },
  { name: "Swayambhunath", build: "swayambhu", h: 25, x: -3036.6, z: -151.7, yaw: 0, r: 0, square: "swayambhu" },
];
/** Whether a point is inside one of the long buildings. */
export function within(x, z, r = 0) {
  for (const l of LANDMARKS) {
    if (!l.box || Math.abs(x - l.x) > 90 || Math.abs(z - l.z) > 90) continue;
    const a = (l.yaw * Math.PI) / 180, dx = x - l.x, dz = z - l.z;
    if (Math.abs(dx * Math.cos(a) - dz * Math.sin(a)) < l.box[0] / 2 + r && Math.abs(dx * Math.sin(a) + dz * Math.cos(a)) < l.box[1] / 2 + r) return true;
  }
  return false;
}
/** Height of a landmark's court above the land, where there is one under this point. */
export function court(x, z) {
  for (const l of LANDMARKS) {
    if (!l.floor || l.base === undefined) continue;
    const a = (l.yaw * Math.PI) / 180, dx = x - l.x, dz = z - l.z;
    if (Math.max(Math.abs(dx * Math.cos(a) - dz * Math.sin(a)), Math.abs(dx * Math.sin(a) + dz * Math.cos(a))) < l.floor) return l.base;
  }
  return -Infinity;
}
export function raise({ build, x, z, yaw }, y) {
  const m = new Maker();
  BUILD[build](m);
  const g = m.group();
  g.position.set(x, y - 0.15, z);
  g.rotation.y = (yaw * Math.PI) / 180;
  return g;
}
