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
    roof(m, eaves, eaves * d, next ? next[1] * 1.04 : 0.5, next ? next[1] * d * 1.04 : 0.5 * d, y + tall, rise, wall, wall * d, cover);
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
  /** Far views of the two great stupas; the walkable models take their place close by. */
  boudha(m) {
    for (const [w, y] of [[74, 0], [60, 4], [48, 8]]) m.box("white", w, 4, w, 0, y, 0, { turn: 0 });
    m.lathe("white", [[19, 12], [18.6, 18], [16, 23.5], [10.5, 27.6], [4, 29], [0, 29]], 0, 0, 0, 40); m.box("gold", 7, 5, 7, 0, 29, 0); m.lathe("gold", [[3.6, 34], [0.8, 44], [1.6, 44.6], [0, 47.5]], 0, 0, 0, 4);
  },
  swayambhu(m) { m.lathe("white", [[10.5, 0], [10.3, 3.4], [8.6, 7.4], [5.2, 10], [2.4, 10.7], [0, 10.7]], 0, 0, 0, 36); m.box("gold", 4.4, 3.4, 4.4, 0, 10.6, 0); m.lathe("gold", [[2.2, 14], [0.7, 21.4], [1.2, 21.8], [0, 24]], 0, 0, 0, 20); },
};

// x runs east and z south, in metres from the project's origin; yaw in degrees; r is the room that it takes, h its
// height and floor half the width of a court that wheels and feet stand on.
export const LANDMARKS = [
  { name: "Nyatapola Temple", build: "nyatapola", h: 31, x: 10606, z: 4853.5, yaw: -20.8, r: 12.6 },
  { name: "Pashupatinath", build: "pashupati", h: 22, floor: 15, x: 2702.9, z: 422.4, yaw: -38.1, r: 9.8 },
  { name: "Dharahara", build: "dharahara", h: 71, x: -911, z: 1472.7, yaw: 0, r: 6.4 },
  { name: "Ghantaghar", build: "clock", h: 33, x: -440, z: 711.7, yaw: 8, r: 5 },
  { name: "Boudhanath", build: "boudha", h: 36, x: 4031, z: -778.5, yaw: 0, r: 0, square: "boudha" },
  { name: "Swayambhunath", build: "swayambhu", h: 25, x: -3036.6, z: -151.7, yaw: 0, r: 0, square: "swayambhu" },
];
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
