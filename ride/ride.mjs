// Ride the mapped valley: streams city tiles, runs the motorcycle, people, traffic, jobs and the map.
import * as THREE from "three";
import { Crowd, Flock, gap } from "../street/life.mjs";
import { Sound } from "../street/sound.mjs";
import { Land, fetchGz, DATA } from "./land.mjs";
import { SIDE, WIDE, clear, noise, outdoors } from "./city.mjs";
import { Roads, SORTS, Traffic, follow } from "./roads.mjs";
import { BIKES, Moto, POSES } from "./moto.mjs";
import { Book, Errand, JOBS, TOURS, UPGRADES, invent, price } from "./jobs.mjs";
import { Animals } from "./animals.mjs";
import { MASKS, PRIZE, mask, warmth } from "./hunt.mjs";
import { Radio, STATIONS } from "./music.mjs";
import { HOURS, between, cityMaterial, fronts, landMaterial, shared, skyDome, stack, windows } from "./paint.mjs";
import { Models, Square } from "./square.mjs";
import { Bridges } from "./bridges.mjs";
import { Race, RACES, MEDALS, clockText, limits } from "./races.mjs";
import { LANDMARKS as SIGHTLINES, court, raise, within } from "./landmarks.mjs";

const $ = (id) => document.getElementById(id), clamp = (v, a, b) => Math.min(b, Math.max(a, v)), wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));
const touch = matchMedia("(pointer: coarse)").matches, canvas = $("view"), asked = new URLSearchParams(location.search);
const store = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem(k) ?? "null"); localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode */ } return null; };
const set = Object.assign({ bike: "bullet", rider: 0, view: "behind", hour: "morning", rain: false, steer: "buttons", start: "Basantapur Durbar" }, store("ktdt.ride.set"));
if (!BIKES[set.bike]) set.bike = "bullet";
if (!HOURS[set.hour] && set.hour !== "passing") set.hour = "morning";
const book = new Book(store("ktdt.ride.book") ?? {});
const save = () => { store("ktdt.ride.book", book); store("ktdt.ride.set", set); };
const SQUARES = { basantapur: [-1420, 1075], patan: [318, 4500], boudha: [4031, -778], swayambhu: [-3036, -152], tridevi: [-600, 146] };
const MOVES = ["stand", "free", "namaste", "foot", "left", "right", "tuck"]; // the order of the rider's poses
const OLD = 260, sound = new Sound(), keys = new Set(), SAY = ["नमस्ते!", "नमस्कार!", "नमस्ते, कता जाने?", "चिया खानु भयो?", "स्वागत छ!", "आज मौसम राम्रो छ!"], SHOUT = ["ओई! बिस्तारै!", "बाटो हेर न!", "ए दाइ, सम्हालेर!"], CHEER = ["वाह!", "क्या बात!", "फेरि एक चोटि!"];
let animals = null, hidden = null, kites = null, beacon = null, intro = 0, time = 0.1, now_ = null, call = null, ring = 30;
const radio = new Radio(sound), DAY = 900; // seconds for a passing day
/** The light of this moment: one fixed hour, or a mixture while the day passes. */
const hour = () => (set.hour === "passing" ? (now_ ??= between(time)) : HOURS[set.hour]);
const NEAR = 1, FAR = touch ? 2 : 3;

let renderer, scene, camera, sun, hemi, sky, land, roads, traffic, places, tile, bike, city, head, hero, trees, lampGlow, cast, crowd, kit, rain, smoke, headlight, arrow, ready = false;
let walk = null, playing = false, look = { yaw: 0, pitch: 0, idle: 9 }, way = null, along = 0, target = null, errand = null, race = null, doing = null, bubble = null, photo = false, place = "", last = 0, honk = 0, shake = 0, ratio = 1, slow = 0, clock = 0, toastAt = 0, fov = 62;
const tiles = new Map(), wanted = new Map(), squares = new Map(), fetching = new Set(), close = { things: [], lamps: [], stalls: [], at: [1e9, 1e9] };

/* ---------- starting ---------- */
async function load() {
  const total = 21e6;
  let got = 0;
  const tell = (n) => { got += n; $("progress").value = Math.min(0.98, got / total); };
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance", preserveDrawingBuffer: false });
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  ratio = Math.min(devicePixelRatio, touch ? 1.1 : 1.5);
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(62, 1, 0.15, 16000);
  camera.rotation.order = "YXZ";
  sun = new THREE.DirectionalLight(0xffffff, 3);
  sun.castShadow = true;
  sun.shadow.mapSize.set(touch ? 1024 : 2560, touch ? 1024 : 2560);
  Object.assign(sun.shadow.camera, { left: -70, right: 70, top: 70, bottom: -70, near: 1, far: 420 });
  sun.shadow.bias = -0.0005;
  sun.shadow.normalBias = 0.07;
  hemi = new THREE.HemisphereLight(0xffffff, 0xffffff, 1);
  sky = skyDome();
  scene.add(sky, hemi, sun, sun.target);
  scene.fog = new THREE.Fog(0xffffff, 200, 2400);
  const size = touch ? 512 : 1024, art = fronts(touch), art2 = windows;
  const [landData, placeData, laneData, modelData, heroData, bridgeData, pictures, glow, aerial, far] = await Promise.all([
    fetchGz("land.bin.gz", tell), fetchGz("places.json.gz", tell), fetchGz("lanes.bin.gz", tell), fetchGz("models.bin.gz", tell), fetchGz("hero.bin.gz", tell), fetchGz("bridges.bin.gz", tell),
    stack(art, size, () => tell(1.6e5)), stack(art2, touch ? 256 : 512, () => tell(4e4)),
    new THREE.TextureLoader().loadAsync(`ground.webp?v=${DATA}`), new THREE.TextureLoader().loadAsync("far.webp"),
  ]);
  land = new Land(landData.slice(0));
  head = JSON.parse(new TextDecoder().decode(placeData));
  places = head.places.map(([name, ne, kind, x, z, more]) => ({ name, ne, kind, x, z, more }));
  for (const l of SIGHTLINES) if (!places.some((p) => p.name === l.name || p.name === l.place)) places.unshift({ name: l.name, ne: "", kind: "Landmark", x: l.x, z: l.z, more: "" });
  tile = head.tile;
  roads = new Roads(laneData);
  bridges = new Bridges(bridgeData);
  roads.shut = new Set(await (await fetch(`shut.json?v=${DATA}`)).json());
  for (const t of [aerial, far]) { t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; }
  city = cityMaterial(pictures, glow);
  const g = land.inner, edge = [g.x + 30, g.x + 30 * (g.n - 2), g.z + 30, g.z + 30 * (g.m - 2)];
  ground(land.inner, landMaterial(aerial, pictures, null), true);
  ground(land.outer, landMaterial(far, pictures, edge), false);
  const palette = head.colours.map(outdoors);
  for (let i = 0; i < (touch ? 2 : 3); i++) { const w = new Worker("worker.mjs", { type: "module" }); w.postMessage({ land: landData, palette }); w.busy = 0; w.onmessage = ({ data }) => arrive(w, data); workers.push(w); }
  await models(modelData, heroData);
  cast = [...await people("people"), ...await people("children")];
  for (const who of cast) scene.add(who.many);
  crowd = new Crowd({ open: (x, z) => !blocked(x, z, 0.3) && !onRoad(x, z) });
  traffic = new Traffic(roads, touch ? 34 : 80);
  traffic.blocked = (x, z) => [...squares.values()].some((s) => s.world && s.has(x, z) && s.shut(x, z));
  extras();
  living();
  const at = spot(places.find((p) => p.name === asked.get("place")) ?? places.find((p) => p.name === set.start) ?? places[0]);
  bike = new Moto(at.x, at.z, at.yaw, set.bike);
  bike.tuned = book.tuned;
  light();
  ready = true;
  renderer.setAnimationLoop((t) => { if (!byHand) tick(t); });
  // Wait for the streets round the start before the first ride.
  await settled();
  $("progress").value = 1;
}

function ground(g, material, near) {
  const geo = new THREE.BufferGeometry(), p = new Float32Array(3 * g.n * g.m), uv = new Float32Array(2 * g.n * g.m), idx = new Uint32Array(6 * (g.n - 1) * (g.m - 1));
  for (let j = 0, k = 0; j < g.m; j++) for (let i = 0; i < g.n; i++, k++) { p[3 * k] = g.x + i * g.step; p[3 * k + 1] = g.h[k] - (near ? 0 : 1.5); p[3 * k + 2] = g.z + j * g.step; uv[2 * k] = i / (g.n - 1); uv[2 * k + 1] = 1 - j / (g.m - 1); }
  for (let j = 0, k = 0; j < g.m - 1; j++) for (let i = 0; i < g.n - 1; i++) { const a = j * g.n + i; idx.set([a, a + g.n, a + 1, a + 1, a + g.n, a + g.n + 1], k); k += 6; }
  geo.setAttribute("position", new THREE.BufferAttribute(p, 3));
  geo.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  geo.setIndex(new THREE.BufferAttribute(idx, 1));
  geo.computeVertexNormals();
  const mesh = new THREE.Mesh(geo, material);
  mesh.receiveShadow = near;
  mesh.frustumCulled = false;
  scene.add(mesh);
}

/* ---------- city tiles ---------- */
const workers = [], tileAt = (x, z) => { const c = Math.round((x - tile.west) / SIDE), r = Math.round((z - tile.north) / SIDE); return c < 0 || r < 0 || c >= tile.columns || r >= tile.rows ? -1 : r * tile.columns + c; };
const centre = (id) => [tile.west + SIDE * (id % tile.columns), tile.north + SIDE * Math.floor(id / tile.columns)];
function plan(x, z) {
  const c0 = Math.round((x - tile.west) / SIDE), r0 = Math.round((z - tile.north) / SIDE);
  wanted.clear();
  for (let r = r0 - FAR; r <= r0 + FAR; r++) for (let c = c0 - FAR; c <= c0 + FAR; c++) {
    if (c < 0 || r < 0 || c >= tile.columns || r >= tile.rows) continue;
    const id = r * tile.columns + c, [cx, cz] = centre(id), d = Math.hypot(cx - x, cz - z);
    wanted.set(id, { d, detail: Math.max(Math.abs(cx - x), Math.abs(cz - z)) < SIDE * (NEAR + 0.25) ? 1 : 0 });
  }
  for (const [id, t] of tiles) if (!wanted.has(id)) { const [cx, cz] = centre(id); if (Math.max(Math.abs(cx - x), Math.abs(cz - z)) > SIDE * (FAR + 1)) { drop(t); tiles.delete(id); } }
  const order = [...wanted].filter(([id, w]) => !fetching.has(id) && !tiles.get(id)?.empty && (tiles.get(id)?.detail ?? -1) < w.detail).sort((a, b) => a[1].d - b[1].d);
  for (const w of workers) while (w.busy < 2 && order.length) {
    const [id, { detail }] = order.shift(), [cx, cz] = centre(id);
    fetching.add(id); w.busy++;
    w.postMessage({ id, cx, cz, detail });
  }
  for (const [id, t] of tiles) if (t.trim) t.trim.visible = wanted.get(id)?.detail === 1;
}
function solid({ v, i }, t) {
  const g = new THREE.BufferGeometry(), b = new THREE.InterleavedBuffer(v, WIDE);
  g.setAttribute("position", new THREE.InterleavedBufferAttribute(b, 3, 0));
  g.setAttribute("shade", new THREE.InterleavedBufferAttribute(b, 1, 3));
  g.setAttribute("normal", new THREE.InterleavedBufferAttribute(b, 3, 4, true));
  g.setAttribute("tex", new THREE.InterleavedBufferAttribute(b, 4, 8));
  g.setIndex(new THREE.BufferAttribute(i, 1));
  g.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 1000, 0), 20500);
  const m = new THREE.Mesh(g, city);
  m.scale.setScalar(0.02);
  m.position.set(t.cx, t.base, t.cz);
  m.receiveShadow = true;
  m.castShadow = t.detail === 1;
  m.updateMatrixWorld();
  m.matrixAutoUpdate = false;
  scene.add(m);
  return m;
}
const landed = [];
function arrive(w, data) { w.busy--; landed.push(data); }
/** Only one tile goes to the graphics card in a frame, so that new streets do not make the ride stutter. */
function unload() {
  const { id, out, error } = landed.shift();
  fetching.delete(id);
  if (error) { console.warn(error); tiles.set(id, { ...tiles.get(id), failed: (tiles.get(id)?.failed ?? 0) + 1, detail: tiles.get(id)?.detail ?? -1, empty: (tiles.get(id)?.failed ?? 0) > 2 }); return; }
  const old = tiles.get(id);
  if (old) drop(old);
  const t = { ...out, near: null, trim: null };
  if (out.near.i.length) t.near = solid(out.near, out);
  if (out.detail && out.trim.i.length) t.trim = solid(out.trim, out);
  tiles.set(id, t);
  close.at = [1e9, 1e9];
}
const drop = (t) => { for (const m of [t.near, t.trim]) if (m) { scene.remove(m); m.geometry.dispose(); } };

async function square(key) {
  const s = { key };
  squares.set(key, s);
  try {
    const made = new Square(key, await fetchGz(`../street/${key}.kts.gz`));
    await made.build();
    made.night(hour().night);
    scene.add(made.world);
    if (renderer.compileAsync) await renderer.compileAsync(made.world, camera, scene).catch(() => {});
    squares.set(key, made);
    const i = Object.keys(SQUARES).indexOf(key);
    shared.holes.value[i].set(made.x, made.z, made.edge);
    close.at = [1e9, 1e9];
    settle(made);
  } catch (e) { console.warn(e.message); squares.delete(key); }
}
/** People, prayer wheels, lamps and pigeons of a square that has just appeared. */
function settle(s) {
  const { head: h, x, z } = s;
  for (const [act, who, px, , pz, yaw, tx, tz] of h.people) {
    if (Math.hypot(px, pz) > s.edge) continue;
    crowd.people.push(act === 0 && tx !== undefined ? { square: s.key, kind: "stroll", who, x: px + x, z: pz + z, a: [px + x, pz + z], b: [tx + x, tz + z], way: 0, along: Math.random(), pace: 1.05 + Math.random() * 0.4, yaw: 0, act: 0, beat: Math.random() * 9 }
      : { square: s.key, kind: "stand", who, x: px + x, z: pz + z, home: yaw, yaw, act: act || 1, beat: Math.random() * 8 });
  }
  const make = (geo, mat, n) => { const m = new THREE.InstancedMesh(geo, mat, n); m.frustumCulled = false; s.world.add(m); return m; };
  if (h.wheels.length) {
    const drum = new THREE.LatheGeometry([[0, -0.44], [0.05, -0.44], [0.05, -0.31], [0.17, -0.31], [0.187, -0.29], [0.187, -0.22], [0.16, -0.215], [0.16, 0.215], [0.187, 0.22], [0.187, 0.29], [0.17, 0.31], [0.05, 0.37], [0.03, 0.48], [0, 0.48]].map(([a, b]) => new THREE.Vector2(a, b)), 18);
    s.wheels = h.wheels.map(([wx, y, wz]) => ({ x: wx + x, y, z: wz + z, lx: wx, lz: wz, turn: wx * 7 + wz, speed: 0 }));
    s.drums = [make(drum, new THREE.MeshStandardMaterial({ color: 0xb9812f, roughness: 0.42, metalness: 0.35 }), h.wheels.length), make(new THREE.CylinderGeometry(0.176, 0.176, 0.44, 18, 1, true), new THREE.MeshStandardMaterial({ map: mantra(), roughness: 0.5 }), h.wheels.length)];
  }
  if (h.lamps.length) {
    const cup = make(new THREE.CylinderGeometry(0.06, 0.04, 0.06, 10), new THREE.MeshStandardMaterial({ color: 0xc08a34, roughness: 0.4, metalness: 0.3 }), h.lamps.length);
    s.flame = make(new THREE.ConeGeometry(0.017, 0.085, 7), new THREE.MeshBasicMaterial({ color: new THREE.Color(3.2, 1.7, 0.5) }), h.lamps.length);
    s.lamps = h.lamps.map(([lx, y, lz, lit], i) => { body.position.set(lx, y + 0.03, lz); body.rotation.set(0, 0, 0); body.scale.setScalar(1); body.updateMatrix(); cup.setMatrixAt(i, body.matrix); return { x: lx + x, y, z: lz + z, lx, lz, lit: !!lit }; });
  }
  if (h.kora) for (let i = 0; i < h.kora.people; i++) crowd.people.push({ square: s.key, kind: "round", at: s, who: (i * 7 + 3) % 12, turn: (i * Math.PI * 2) / h.kora.people, out: 2.1 + (i % 4) * 0.5, pace: 0.85 + (i % 7) * 0.05, x: 1e6, z: 1e6, yaw: 0, act: 0, beat: i * 0.37 });
  if (s.birds.length) {
    s.flock = new Flock(s.birds);
    s.wings = s.feathers.map((p) => make(s.models.shape(p), s.models.paints[p.m].clone(), s.birds.length));
  }
}
function mantra() {
  const c = document.createElement("canvas"), g = c.getContext("2d");
  c.width = 1024; c.height = 128;
  g.fillStyle = "#7c1610"; g.fillRect(0, 0, 1024, 128);
  g.fillStyle = "#c79237"; g.fillRect(0, 56, 1024, 10);
  g.font = "600 44px 'Noto Sans Devanagari', 'Nirmala UI', 'Kohinoor Devanagari', serif";
  g.textBaseline = "middle";
  for (const y of [28, 98]) for (let i = 0; i < 3; i++) g.fillText("ॐ मणिपद्मे हूँ", 20 + i * 341, y);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

/* ---------- repeated models ---------- */
// How far each kind is drawn: nearer model, farther model, and the room that it takes on the ground.
const RANGE = { 0: [45, 230, 0.3], 1: [45, 230, 0.3], 2: [45, 230, 0.25], 4: [45, 230, 0.25], 5: [45, 230, 0.3], 6: [0, 380], 7: [0, 260], 8: [0, 170, 1.2], 9: [0, 170, 1.1], 12: [0, 110, 0.7], 13: [0, 130, 0.6], 14: [0, 130, 0.6], 15: [0, 130, 0.6], 19: [0, 90, 0.35], 20: [0, 160, 0.9], 22: [0, 900], 23: [0, 900], 24: [0, 900], 26: [0, 900], 27: [0, 700], 28: [0, 700], 52: [0, 260, 0.16] };
const ROOM = { near: touch ? 40 : 110, far: touch ? 260 : 900, card: touch ? 700 : 2600 };
async function models(data, heroData) {
  kit = new Models(data);
  await kit.paint((m, d) => { if (/trees/.test(d.map)) m.userData.tree = true; });
  kit.kinds = {};
  for (const m of kit.head.models) {
    const levels = m.lods.length === 2 ? m.lods : [null, m.lods[0]];
    kit.kinds[m.kind] = { ...m, sets: levels.map((l, far) => l && l.map((p) => { const big = m.kind > 21 && m.kind < 30, many = new THREE.InstancedMesh(kit.shape(p), kit.paints[p.m], big ? 60 : far ? ROOM.far : ROOM.near); many.count = 0; many.frustumCulled = false; many.receiveShadow = true; many.castShadow = !far || (m.kind > 7 && m.kind < 52); scene.add(many); return many; })) };
  }
  kit.fleet = kit.head.fleet.map((looks) => looks.map((parts) => parts.map((p) => { const many = new THREE.InstancedMesh(kit.shape(p), kit.paints[p.m], 60); many.count = 0; many.castShadow = many.receiveShadow = true; many.frustumCulled = false; scene.add(many); return many; })));
  cards();
  temples();
  // The rider's own motorcycle, in three paints, with a helmet that follows either head.
  const own = new Models(heroData), { parts, places: seats, wheels } = own.head, tex = new THREE.TextureLoader();
  const pic = async (n) => { const t = await tex.loadAsync(`../street/art/${n}.webp`); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; };
  const [p0, p1, p2, him, her] = await Promise.all([pic("bike_0"), pic("bike_2"), pic("bike_4"), pic("Male_Adult_06"), pic("Female_Adult_05")]), paints = { 0: p0, 2: p1, 4: p2 };
  hero = { group: new THREE.Group(), tilt: new THREE.Group(), paints, metal: new THREE.MeshStandardMaterial({ roughness: 0.38, metalness: 0.15 }), riders: [], extras: {}, now: [0, 0, 0, 0, 0, 0, 0] };
  const mesh = (key, m) => { const o = new THREE.Mesh(own.shape(parts[key]), m); o.castShadow = o.receiveShadow = true; hero.tilt.add(o); return o; };
  hero.bike = mesh("bike", hero.metal);
  const names = ["Male_Adult_06", "Female_Adult_05"], skins = [him, her].map((map) => new THREE.MeshStandardMaterial({ map, roughness: 0.82, alphaTest: 0.42, side: THREE.DoubleSide }));
  // Each pose is kept as its difference from the seated rider, so that one flows into another.
  hero.riders = names.map((n, i) => {
    const o = mesh(n, skins[i]), g = o.geometry, still = (Type, at, by) => { const a = own.slice(Type, at), out = new Float32Array(a.length); for (let k = 0; k < a.length; k++) out[k] = a[k] / by; return new THREE.BufferAttribute(out, 3); };
    g.morphTargetsRelative = true;
    g.morphAttributes.position = MOVES.map((k) => still(Int16Array, parts[`${n} ${k}`].p, 8192));
    g.morphAttributes.normal = MOVES.map((k) => still(Int8Array, parts[`${n} ${k}`].n, 63));
    o.updateMorphTargets();
    o.frustumCulled = false;
    return o;
  });
  const vec = (v) => new THREE.Vector3(...v), turn = (v) => new THREE.Quaternion(...v), base = seats[names[0]];
  hero.worn = names.map((n) => Object.fromEntries(["ride", ...MOVES].map((k) => { const q = seats[k === "ride" ? n : `${n} ${k}`]; return [k, { head: vec(q.head), back: vec(q.back), headTurn: turn(q.headTurn).multiply(turn(base.headTurn).invert()), backTurn: turn(q.backTurn).multiply(turn(base.backTurn).invert()) }]; })));
  hero.from = { head: vec(base.head), back: vec(base.back) };
  hero.helmet = mesh("helmet", hero.metal);
  hero.bag = mesh("bag", hero.metal);
  hero.wheels = Object.entries(wheels).map(([k, [z, y]]) => { const o = mesh(k, hero.metal); o.geometry.translate(0, -y, -z); o.position.set(0, y, z); o.userData.radius = y; return o; });
  // The best earlier ride, as a pale shape.
  const pale = new THREE.MeshBasicMaterial({ color: 0x7fd4ff, transparent: true, opacity: 0.34, depthWrite: false });
  hero.ghost = new THREE.Group();
  for (const o of [hero.bike, hero.riders[0], ...hero.wheels]) { const g = new THREE.BufferGeometry(); g.setAttribute("position", o.geometry.attributes.position); g.setIndex(o.geometry.index); const c = new THREE.Mesh(g, pale); c.position.copy(o.position); hero.ghost.add(c); }
  hero.ghost.visible = false;
  scene.add(hero.ghost);
  // Each machine gets its own fittings.
  const dark = new THREE.MeshStandardMaterial({ color: 0x17191c, roughness: 0.6 }), steel = new THREE.MeshStandardMaterial({ color: 0xa8adb2, roughness: 0.3, metalness: 0.7 }), tin = new THREE.MeshStandardMaterial({ color: 0x8d9296, roughness: 0.45, metalness: 0.2 }), glass = new THREE.MeshStandardMaterial({ color: 0x30383f, roughness: 0.08, transparent: true, opacity: 0.55 });
  const add = (kind, geo, m, x, y, z, rx = 0, ry = 0, rz = 0) => { const o = new THREE.Mesh(geo, m); o.position.set(x, y, z); o.rotation.set(rx, ry, rz); o.castShadow = true; (hero.extras[kind] ??= []).push(o); hero.tilt.add(o); };
  const box = (w, h, d) => new THREE.BoxGeometry(w, h, d);
  for (const s of [-1, 1]) {
    add("trail", box(0.15, 0.27, 0.36), tin, s * 0.31, 0.72, 1.66);
    add("trail", box(0.16, 0.035, 0.37), dark, s * 0.31, 0.865, 1.66);
    add("bullet", new THREE.TorusGeometry(0.24, 0.016, 6, 20, Math.PI), steel, s * 0.17, 0.62, 0.62, 0, s * 0.35, s * 0.5);
  }
  add("trail", box(0.3, 0.2, 0.26), dark, 0, 1.08, 1.9);
  add("trail", new THREE.CylinderGeometry(0.17, 0.22, 0.3, 18, 1, true, -0.9, 1.8), glass, 0, 1.3, 0.52, -0.35, Math.PI, 0);
  add("street", new THREE.CylinderGeometry(0.15, 0.24, 0.26, 20, 1, true, -1, 2), glass, 0, 1.2, 0.5, -0.5, Math.PI, 0);
  add("street", box(0.16, 0.12, 0.42), dark, 0, 0.98, 1.9, 0.35);
  hero.group.add(hero.tilt);
  scene.add(hero.group);
  dress();
}
function dress() {
  hero.metal.map = hero.paints[BIKES[set.bike].paint];
  hero.metal.needsUpdate = true;
  for (const [k, list] of Object.entries(hero.extras)) for (const o of list) o.visible = k === set.bike;
}
/** Flat pictures of the trees for the distance, painted here from the models themselves. */
function cards() {
  const kinds = [0, 1, 2, 4, 5], size = 256, target = new THREE.WebGLRenderTarget(size * kinds.length, size, { colorSpace: THREE.NoColorSpace, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter });
  const s = new THREE.Scene(), cam = new THREE.OrthographicCamera(-0.62, 0.62, 1.2, -0.04, -5, 5), map = renderer.toneMapping;
  s.add(new THREE.HemisphereLight(0xffffff, 0x8a8a7a, 3));
  renderer.toneMapping = THREE.NoToneMapping;
  renderer.setRenderTarget(target);
  renderer.setClearColor(0x3b4a22, 0);
  renderer.clear();
  renderer.autoClear = false;
  kinds.forEach((k, i) => { const m = new THREE.Mesh(kit.kinds[k].sets[0][0].geometry, kit.kinds[k].sets[0][0].material); s.add(m); target.viewport.set(i * size, 0, size, size); renderer.render(s, cam); s.remove(m); });
  renderer.autoClear = true;
  renderer.setRenderTarget(null);
  renderer.toneMapping = map;
  const g = new THREE.BufferGeometry(), p = [], uv = [], n = [];
  for (const [x, z] of [[0.62, 0], [0, 0.62], [0.44, 0.44]]) { p.push(-x, -0.04, -z, x, -0.04, z, x, 1.2, z, -x, -0.04, -z, x, 1.2, z, -x, 1.2, -z); uv.push(0, 0, 1, 0, 1, 1, 0, 0, 1, 1, 0, 1); for (let i = 0; i < 6; i++) n.push(0, 1, 0); }
  g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setAttribute("normal", new THREE.Float32BufferAttribute(n, 3));
  const m = new THREE.MeshStandardMaterial({ map: target.texture, alphaTest: 0.35, side: THREE.DoubleSide, roughness: 0.95 });
  m.onBeforeCompile = (sh) => {
    sh.vertexShader = sh.vertexShader.replace("#include <common>", "#include <common>\nattribute float slot;").replace("#include <uv_vertex>", "#include <uv_vertex>\nvMapUv = vec2((uv.x * .98 + .01 + slot) / 5., uv.y);");
  };
  trees = new THREE.InstancedMesh(g, m, ROOM.card);
  trees.slot = new THREE.InstancedBufferAttribute(new Float32Array(ROOM.card), 1);
  g.setAttribute("slot", trees.slot);
  trees.kinds = kinds;
  trees.count = 0;
  trees.frustumCulled = false;
  scene.add(trees);
}
const shrines = [], landmarks = [];
function temples() {
  for (const [x, z, w, d, yaw, levels, area] of head.temples) {
    if (SIGHTLINES.some((l) => Math.hypot(l.x - x, l.z - z) < 7) || within(x, z)) continue;
    const p = noise(x, z), kind = area > 70 && levels > 2 ? 23 : area > 34 ? (p < 0.16 ? 26 : 22) : area > 12 ? (p < 0.25 ? 26 : 22) : p < 0.25 ? 28 : 27, k = Math.min(w, d) / 10;
    shrines.push({ kind, x, z, yaw: (-yaw * Math.PI) / 180, w: w / 10, d: d / 10, h: clamp(k * 1.05, 0.26, 1.7), r: Math.min(w, d) / 2 });
  }
}
const body = new THREE.Object3D();
/** Choose what to draw round the rider; done again only after some metres. */
function furnish(x, z) {
  if (Math.hypot(x - close.at[0], z - close.at[1]) < 9) return;
  close.at = [x, z];
  close.things = [];
  close.lamps = [];
  close.stalls = [];
  for (const k of Object.values(kit.kinds)) for (const s of k.sets) if (s) for (const m of s) m.count = 0;
  trees.count = 0;
  const live = [...squares.values()].filter((s) => s.world), put = (kind, level, px, py, pz, yaw, sx, sy, sz) => {
    const set_ = kit.kinds[kind].sets[level];
    if (!set_ || set_[0].count >= set_[0].instanceMatrix.count) return;
    body.position.set(px, py, pz); body.rotation.set(0, yaw, 0); body.scale.set(sx, sy, sz); body.updateMatrix();
    for (const m of set_) m.setMatrixAt(m.count++, body.matrix);
  };
  const cards_ = [];
  for (const t of tiles.values()) {
    const a = t.things;
    if (!a || Math.max(Math.abs(t.cx - x), Math.abs(t.cz - z)) > 1000) continue;
    for (let i = 0; i < a.length; i += 6) {
      const kind = a[i], d = Math.hypot(a[i + 1] - x, a[i + 3] - z), r = RANGE[kind];
      if (!r || live.some((s) => s.has(a[i + 1], a[i + 3]))) continue;
      if (kind < 6 ? d > 760 : d > r[1]) continue;
      if (kind < 6 && d > (touch ? 110 : r[1])) { cards_.push([d, kind, a[i + 1], a[i + 2], a[i + 3], a[i + 4], a[i + 5]]); continue; }
      put(kind, d < r[0] && !touch ? 0 : 1, a[i + 1], a[i + 2], a[i + 3], a[i + 4], a[i + 5], a[i + 5], a[i + 5]);
      if (kind === 8 || kind === 9) close.stalls.push({ x: a[i + 1], z: a[i + 3] });
      if (r[2] && d < 60) close.things.push([a[i + 1], a[i + 3], r[2]]);
      if (kind === 52 && d < 260) close.lamps.push([a[i + 1] + Math.sin(a[i + 4]) * 1.5, a[i + 2] + 6.6, a[i + 3] + Math.cos(a[i + 4]) * 1.5]);
    }
  }
  cards_.sort((a, b) => a[0] - b[0]);
  for (const [, kind, px, py, pz, yaw, s] of cards_.slice(0, ROOM.card)) { body.position.set(px, py, pz); body.rotation.set(0, yaw, 0); body.scale.setScalar(s); body.updateMatrix(); trees.slot.setX(trees.count, trees.kinds.indexOf(kind)); trees.setMatrixAt(trees.count++, body.matrix); }
  for (const t of shrines) {
    const d = Math.hypot(t.x - x, t.z - z);
    if (d > 850 || live.some((s) => s.has(t.x, t.z))) continue;
    put(t.kind, 1, t.x, land.at(t.x, t.z) + 0.5 * t.h, t.z, t.yaw, t.w, t.h, t.d);
    if (d < 70) close.things.push([t.x, t.z, t.r]);
  }
  for (const k of Object.values(kit.kinds)) for (const s of k.sets) if (s) for (const m of s) m.instanceMatrix.needsUpdate = true;
  trees.instanceMatrix.needsUpdate = trees.slot.needsUpdate = true;
  for (const l of landmarks) { const d = Math.hypot(l.x - x, l.z - z); l.group.visible = d < 2600 && !(l.square && squares.get(l.square)?.world); }
  for (const [key, [sx, sz]] of Object.entries(SQUARES)) {
    const d = Math.hypot(sx - x, sz - z), s = squares.get(key);
    if (d < 720 && !s) square(key);
    else if (d > 1500 && s?.world) { shared.holes.value[Object.keys(SQUARES).indexOf(key)].set(0, 0, 0); s.dispose(); squares.delete(key); crowd.people = crowd.people.filter((p) => p.square !== key); close.at = [1e9, 1e9]; }
  }
  peopleNear(x, z, live);
}
/** Twelve grown-ups and four children; about one in five is a child. */
const anybody = () => (Math.random() < 0.2 ? 12 + Math.floor(Math.random() * 4) : Math.floor(Math.random() * 12));
/** Invented passers-by along the footpaths, added and removed as the rider moves. */
function peopleNear(x, z, live) {
  crowd.people = crowd.people.filter((p) => p.square || (p.x - x) ** 2 + (p.z - z) ** 2 < 120 * 120);
  const most = touch ? 26 : 74, spots = [];
  let now = crowd.people.filter((p) => !p.square).length;
  for (const t of tiles.values()) {
    if (!t.sides || Math.max(Math.abs(t.cx - x), Math.abs(t.cz - z)) > 400) continue;
    for (let i = 0; i < t.sides.length; i += 4) { const d = Math.hypot(t.sides[i] - x, t.sides[i + 1] - z); if (d > 14 && d < 105) spots.push(t.sides.subarray(i, i + 4)); }
  }
  for (let tries = 0; now < most && tries < 24; tries++) { // along lanes too small to have a footpath
    const g = Math.random() * 6.283, far = 16 + Math.random() * 80, at = roads.near(x + Math.sin(g) * far, z + Math.cos(g) * far, { reach: 20, test: (i) => !(roads.kind[i] & 2) });
    if (at) { const s = Math.random() < 0.5 ? 1 : -1, off = s * (1.5 + Math.random() * 1.2); spots.push([at.x + Math.cos(at.yaw) * off, at.z - Math.sin(at.yaw) * off, Math.cos(at.yaw) * s, -Math.sin(at.yaw) * s]); }
  }
  for (let tries = 0; now < most && spots.length && tries < 60; tries++) {
    const [px, pz, dx, dz] = spots[Math.floor(Math.random() * spots.length)], l = Math.hypot(dx, dz) || 1, tx = dz / l, tz = -dx / l, side = Math.random() * 0.8 - 0.4, wx = px + (dx / l) * side, wz = pz + (dz / l) * side;
    if (live.some((s) => s.has(wx, wz)) || !crowd.open(wx, wz)) continue;
    const a = 5 + Math.random() * 12, b = 5 + Math.random() * 12, A = [wx - tx * a, wz - tz * a], B = [wx + tx * b, wz + tz * b];
    if (Math.random() < 0.72 && crowd.clear(wx, wz, ...A) && crowd.clear(wx, wz, ...B)) crowd.people.push({ kind: "stroll", who: anybody(), x: wx, z: wz, a: A, b: B, way: Math.random() < 0.5 ? 1 : 0, along: 0.4, pace: 1 + Math.random() * 0.5, yaw: 0, act: 0, beat: Math.random() * 9 });
    else { const yaw = Math.atan2(-dx, -dz) + Math.PI * (Math.random() < 0.5); crowd.people.push({ kind: "stand", who: anybody(), x: wx, z: wz, home: yaw, yaw, act: 1 + Math.floor(Math.random() * 4), beat: Math.random() * 8 }); }
    now++;
  }
}

/* ---------- what is solid ---------- */
function onRoad(x, z) {
  for (const s of squares.values()) if (s.world && s.has(x, z)) { const k = s.cell(x - s.x, z - s.z); return (s.roads[k >> 3] >> (k & 7) & 1) === 1; }
  const t = tiles.get(tileAt(x, z));
  if (!t?.road) return false;
  return (t.road[(clamp(Math.floor((z - t.cz + 256) / 2), 0, 255) << 8) | clamp(Math.floor((x - t.cx + 256) / 2), 0, 255)] & 1) > 0;
}
/** What lies there: 1 road, 2 footpath, 4 water, added together. */
const ground_ = (t, x, z) => t.road[(clamp(Math.floor((z - t.cz + 256) / 2), 0, 255) << 8) | clamp(Math.floor((x - t.cx + 256) / 2), 0, 255)];
function blocked(x, z, r = 0.35) {
  for (const s of squares.values()) if (s.world && s.has(x, z)) return s.shut(x, z);
  if (within(x, z, r)) return true;
  const t = tiles.get(tileAt(x, z));
  if (t?.seg && !clear(t, x, z, r)) return true;
  if (t?.road && ground_(t, x, z) === 4 && level < height(x, z) + 0.9 && !roads.near(x, z, { reach: 4 })) return true;
  for (const [a, b, size] of close.things) if ((a - x) ** 2 + (b - z) ** 2 < (size + r * 0.6) ** 2) return true;
  const g = land.inner;
  return x < g.x + 90 || z < g.z + 90 || x > g.x + 30 * (g.n - 4) || z > g.z + 30 * (g.m - 4);
}
let lift = 0.1, bumped = 0, byHand = false;
const height = (x, z) => Math.max(land.at(x, z) + (onRoad(x, z) ? 0.22 : 0.06), court(x, z));

/** What the rider stands on: the ground, or a bridge that they have ridden or stepped onto. */
let level = 0, bridges;
const floor = (x, z) => Math.max(height(x, z), bridges.from(x, z, level));
const bridged = (x, z, yaw) => Math.max(height(x, z), bridges.along(x, z, yaw));
/** A bridge has rails: no way off its side. */
const overEdge = (x, z) => level > height(x, z) + 0.9 && floor(x, z) < level - 0.9;

/** A place on the road near somewhere, facing along it. */
const SIGHTS = { Boudhanath: ["boudha", -54.5, -21, 48], "Basantapur Durbar": ["basantapur", 20, 62, 20], "Patan Durbar Square": ["patan", -8, 55, 25], Swayambhunath: ["swayambhu", 17, -16, 228] };
function spot(p) {
  if (p.yaw !== undefined) return { x: p.x, z: p.z, yaw: p.yaw };
  const see = SIGHTS[p.name];
  if (see) return { x: SQUARES[see[0]][0] + see[1], z: SQUARES[see[0]][1] + see[2], yaw: (-see[3] * Math.PI) / 180 };
  const clear_ = SIGHTLINES.find((l) => l.view && (l.name === p.name || l.place === p.name))?.view;
  if (clear_) return { x: clear_[0], z: clear_[1], yaw: (-clear_[2] * Math.PI) / 180 };
  const main = roads.near(p.x, p.z, { reach: 170, test: (i) => (roads.kind[i] & 2) > 0 && roads.length[i] > 12 });
  if (main) return { x: main.x, z: main.z, yaw: main.yaw };
  const a = roads.near(p.x, p.z, { reach: 700, test: (i) => roads.length[i] > 6 });
  return a ? { x: a.x, z: a.z, yaw: a.yaw } : { x: p.x, z: p.z, yaw: 0 };
}

/* ---------- people ---------- */
async function people(file) {
  const buffer = await fetchGz(`../street/${file}.ktp.gz`), long = new DataView(buffer).getInt32(4, true), base = Math.ceil((8 + long) / 4) * 4;
  const slice = (Type, [at, n]) => new Type(buffer, base + at, n), loader = new THREE.TextureLoader(), room = touch ? 14 : 34;
  return Promise.all(JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 8, long))).people.map(async (who) => {
    const map = await loader.loadAsync(`../street/art/${who.name}.webp`);
    map.colorSpace = THREE.SRGBColorSpace;
    const moves = new THREE.DataTexture(slice(Uint16Array, who.move), who.joints * 3, who.rows, THREE.RGBAFormat, THREE.HalfFloatType);
    moves.needsUpdate = true;
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(slice(Float32Array, who.p), 3));
    g.setAttribute("normal", new THREE.InterleavedBufferAttribute(new THREE.InterleavedBuffer(slice(Int8Array, who.n), 4), 3, 0, true));
    g.setAttribute("uv", new THREE.BufferAttribute(slice(Float32Array, who.uv), 2));
    g.setAttribute("bone", new THREE.BufferAttribute(slice(Uint8Array, who.bone), 4));
    g.setAttribute("weight", new THREE.BufferAttribute(slice(Uint8Array, who.weight), 4, true));
    g.setIndex(new THREE.BufferAttribute(slice(Uint16Array, who.i), 1));
    const beat = new THREE.InstancedBufferAttribute(new Float32Array(room * 3), 3), was = new THREE.InstancedBufferAttribute(new Float32Array(room * 4), 4);
    g.setAttribute("beat", beat); g.setAttribute("was", was);
    const move = (lit) => (sh) => {
      sh.uniforms.moves = { value: moves };
      sh.vertexShader = sh.vertexShader.replace("#include <common>", `#include <common>
        attribute vec4 bone; attribute vec4 weight; attribute vec3 beat; attribute vec4 was; uniform highp sampler2D moves;
        mat3x4 jointAt(float j, float row) { int x = int(j + .5) * 3, y = int(row + .5); return mat3x4(texelFetch(moves, ivec2(x, y), 0), texelFetch(moves, ivec2(x + 1, y), 0), texelFetch(moves, ivec2(x + 2, y), 0)); }
        mat3x4 atBeat(vec3 b) { mat3x4 m = mat3x4(0.); for (int i = 0; i < 4; i++) if (weight[i] > .004) m += weight[i] * (jointAt(bone[i], b.x) * (1. - b.z) + jointAt(bone[i], b.y) * b.z); return m; }
        mat3x4 pose() { mat3x4 m = atBeat(beat); return was.w > .01 ? m * (1. - was.w) + atBeat(was.xyz) * was.w : m; }`)
        .replace(lit ? "#include <beginnormal_vertex>" : "no normals", "#include <beginnormal_vertex>\n mat3x4 posed = pose(); objectNormal = vec4(objectNormal, 0.) * posed;")
        .replace("#include <begin_vertex>", `#include <begin_vertex>\n ${lit ? "" : "mat3x4 posed = pose();"} transformed = vec4(transformed, 1.) * posed;`);
    };
    const paint = new THREE.MeshStandardMaterial({ map, roughness: 0.82, alphaTest: 0.42, side: THREE.DoubleSide }), shade = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, map, alphaTest: 0.42 });
    paint.onBeforeCompile = move(true); shade.onBeforeCompile = move(false);
    paint.customProgramCacheKey = () => "people"; shade.customProgramCacheKey = () => "people in shadow";
    const many = new THREE.InstancedMesh(g, paint, room);
    many.customDepthMaterial = shade; many.castShadow = many.receiveShadow = true; many.frustumCulled = false;
    return { ...who, many, beat, was, room };
  }));
}
/** Write one person's moment, and let the last movement fade out when another begins. */
function blend(q, who, n, act, a, b, mix, dt) {
  const l = (q.look ??= { act, now: [a, b, mix], old: [a, b, mix], fade: 0 });
  if (l.act !== act) { l.old = l.now; l.act = act; l.fade = 1; }
  l.fade = Math.max(0, l.fade - dt / 0.32);
  l.now = [a, b, mix];
  who.beat.setXYZ(n, a, b, mix);
  who.was.setXYZW(n, l.old[0], l.old[1], l.old[2], l.fade * l.fade * (3 - 2 * l.fade));
}
function drawPeople(dt, me) {
  const p = camera.position, far = touch ? 45 : 100, ahead = [-Math.sin(camera.rotation.y), -Math.cos(camera.rotation.y)];
  for (const who of cast) who.many.count = 0;
  for (const q of crowd.people) if (q.kind === "round") { // round the stupa, clockwise
    const k = q.at.head.kora, n = k.wall.length, r = k.wall[Math.floor((((q.turn / 6.2832) % 1) + 1) % 1 * n) % n] + q.out, next = q.turn + (q.pace * dt) / r, x = q.at.x + k.x + Math.sin(next) * r, z = q.at.z + k.z - Math.cos(next) * r;
    if ((x - me.x) ** 2 + (z - me.z) ** 2 < 0.8) { q.act = 1; q.beat += dt; continue; }
    q.turn = next; q.x = x; q.z = z; q.yaw = -next - Math.PI / 2; q.act = 0; q.beat += q.pace * dt;
  }
  const list = crowd.people.filter((q) => q.kind !== "round" && (q.x - p.x) ** 2 + (q.z - p.z) ** 2 < 130 * 130), all = crowd.people;
  crowd.people = list;
  crowd.step(dt, me.x, me.z);
  crowd.people = all;
  const fast = walk ? 0 : Math.abs(bike.speed), fx = -Math.sin(bike.yaw), fz = -Math.cos(bike.yaw);
  for (const q of all) {
    const ex = q.x - me.x, ez = q.z - me.z, d = Math.hypot(ex, ez);
    if (fast > 2.5 && d < 3 + fast * 0.9 && q.kind !== "round") { // step out of a motorcycle's way
      const fore = ex * fx + ez * fz, side = ex * fz - ez * fx;
      if (fore > -0.5 && Math.abs(side) < 1.4) {
        const s = side >= 0 ? 1 : -1, nx = q.x + fz * s * 3.2 * dt, nz = q.z - fx * s * 3.2 * dt;
        if (!blocked(nx, nz, 0.3)) { const mx = nx - q.x, mz = nz - q.z; q.x = nx; q.z = nz; if (q.a) { q.a = [q.a[0] + mx, q.a[1] + mz]; q.b = [q.b[0] + mx, q.b[1] + mz]; } }
        if (d < 2.6 && fast > 6 && Math.random() < dt * 2) speak(q, SHOUT);
      }
      if (d < 0.75 && fast > 3 && !(q.hit > clock)) { q.hit = clock + 4; book.money = Math.max(0, book.money - 20); bike.speed *= 0.5; speak(q, SHOUT); toast("Too close to people. Rs 20 fine.", true); errand?.knock(8); sound.bump(); }
    }
    if (bike.trick && d < 22 && bike.trick.name !== "Burnout") {
      if (bike.pose === "namaste") { if (!(q.met > clock)) { q.met = clock + 40; if (Math.random() < 0.6) { q.greet = 2.5; book.greeted++; speak(q, SAY); } } }
      else if (Math.random() < dt * (q.who > 11 ? 1.8 : 0.5)) { q.greet = 2; speak(q, CHEER); }
    }
    const dx = q.x - p.x, dz = q.z - p.z, seen = Math.hypot(dx, dz);
    if (seen > far || (seen > 12 && dx * ahead[0] + dz * ahead[1] < -4)) continue;
    const who = cast[q.who % cast.length], n = who.many.count;
    if (n >= who.room) continue;
    const [first, frames, rate, stride] = who.clips[q.act];
    let f = q.act === 0 ? ((q.beat * frames) / stride) % frames : q.beat * rate;
    if (q.act) { const loop = 2 * (frames - 1); f %= loop; if (f > frames - 1) f = loop - f; }
    const a = Math.min(frames - 1, Math.floor(f));
    blend(q, who, n, q.act, first + a, first + ((a + 1) % frames), f - a, dt);
    const turn = wrap(q.yaw - (q.faced ?? q.yaw)); q.faced = (q.faced ?? q.yaw) + turn * Math.min(1, dt * 7); // people turn, they do not snap round
    q.tall ??= q.who > 11 ? 1 : 0.95 + Math.random() * 0.1;
    body.position.set(q.x, bridged(q.x, q.z, q.yaw), q.z); body.rotation.set(0, q.faced, 0); body.scale.setScalar(q.tall); body.updateMatrix();
    who.many.setMatrixAt(n, body.matrix);
    who.many.count = n + 1;
  }
  if (walk && set.view === "behind" && !photo) { // the rider on foot
    const who = cast[set.rider ? 1 : 2], n = who.many.count;
    if (n < who.room) {
      const act = walk.wave > 0 ? 2 : walk.pace > 0.2 ? 0 : 1, [first, frames, rate, stride] = who.clips[act];
      let f = walk.pace > 0.2 ? ((walk.stride * frames) / stride) % frames : (clock * rate) % frames;
      const a = Math.min(frames - 1, Math.floor(f));
      blend(walk, who, n, act, first + a, first + ((a + 1) % frames), f - a, dt);
      body.position.set(walk.x, floor(walk.x, walk.z), walk.z); body.rotation.set(0, walk.yaw, 0); body.scale.setScalar(1); body.updateMatrix();
      who.many.setMatrixAt(n, body.matrix); who.many.count = n + 1;
    }
  }
  for (const who of cast) { who.many.instanceMatrix.needsUpdate = true; who.beat.needsUpdate = who.was.needsUpdate = true; }
}
const speak = (who, list) => { if (!bubble || clock > bubble.until - 1.5) bubble = { who, text: list[Math.floor(Math.random() * list.length)], until: clock + 3 }; };

/* ---------- lamps, smoke, rain, guide line ---------- */
function soft(size = 64) {
  const c = document.createElement("canvas"), g = c.getContext("2d"), f = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  c.width = c.height = size;
  f.addColorStop(0, "#fff"); f.addColorStop(0.18, "#fffc"); f.addColorStop(0.5, "#fff3"); f.addColorStop(1, "#fff0");
  g.fillStyle = f; g.fillRect(0, 0, size, size);
  return new THREE.CanvasTexture(c);
}
function extras() {
  const dot = soft(), points = (n, m) => { const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(3 * n), 3)); g.setAttribute("color", new THREE.BufferAttribute(new Float32Array(3 * n), 3)); g.setDrawRange(0, 0); const o = new THREE.Points(g, m); o.frustumCulled = false; scene.add(o); return o; };
  lampGlow = points(900, new THREE.PointsMaterial({ map: dot, size: 2.1, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, vertexColors: true, fog: false }));
  smoke = points(90, new THREE.PointsMaterial({ map: dot, size: 1.3, transparent: true, opacity: 0.34, depthWrite: false, vertexColors: true }));
  smoke.puffs = [];
  const g = new THREE.BufferGeometry(), n = touch ? 900 : 2600, p = new Float32Array(6 * n);
  for (let i = 0; i < n; i++) { const x = Math.random() * 36 - 18, y = Math.random() * 20, z = Math.random() * 36 - 18; p.set([x, y, z, x + 0.03, y + 0.5, z], 6 * i); }
  g.setAttribute("position", new THREE.BufferAttribute(p, 3));
  rain = new THREE.LineSegments(g, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { clock: shared.clock, eye: { value: new THREE.Vector3() } },
    vertexShader: "uniform float clock; uniform vec3 eye; varying float a; void main(){ vec3 p = position; float top = mod(floor(p.y * 2.) * .5, 1.); p.y -= clock * 15.; vec3 q = mod(p - eye + vec3(18., 10., 18.), vec3(36., 20., 36.)) - vec3(18., 10., 18.); a = .34 * smoothstep(18., 6., length(q.xz)); gl_Position = projectionMatrix * viewMatrix * vec4(eye + q, 1.); }",
    fragmentShader: "varying float a; void main(){ gl_FragColor = vec4(.78, .84, .9, a); }" }));
  rain.frustumCulled = false; rain.visible = false;
  scene.add(rain);
  headlight = new THREE.SpotLight(0xffe2b0, 0, 70, 0.5, 0.65, 1.3);
  scene.add(headlight, headlight.target);
  // The guide line: a ribbon just over the road.
  const r = new THREE.BufferGeometry();
  r.setAttribute("position", new THREE.BufferAttribute(new Float32Array(3 * 2 * 400), 3)); r.setAttribute("run", new THREE.BufferAttribute(new Float32Array(2 * 400), 1));
  const idx = []; for (let i = 0; i < 399; i++) idx.push(2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 2, 2 * i + 1, 2 * i + 3);
  r.setIndex(idx);
  arrow = new THREE.Mesh(r, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide, uniforms: { clock: shared.clock, from: { value: 0 } },
    vertexShader: "attribute float run; varying float s, e; void main(){ s = run; e = float(gl_VertexID % 2) * 2. - 1.; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }",
    fragmentShader: "varying float s, e; uniform float clock, from; void main(){ float c = fract((s - clock * 5. + abs(e) * 1.4) / 7.); float a = smoothstep(.0, .05, c) * smoothstep(.5, .45, c); float f = s - from; a = max(a * .95, .42) * smoothstep(1., 6., f) * smoothstep(230., 90., f) * smoothstep(1., .8, abs(e)); gl_FragColor = vec4(vec3(.1, .55, 1.) * 1.3, a); }" }));
  arrow.frustumCulled = false; arrow.visible = false; arrow.renderOrder = 3;
  scene.add(arrow);
  const ground_ = (x, z) => land.at(x, z);
  for (const l of SIGHTLINES) {
    let y = ground_(l.x, l.z);
    if (l.floor) { for (const a of [0, 1, 2, 3, 4, 5, 6, 7]) y = Math.max(y, ground_(l.x + Math.sin(a * 0.785) * l.floor, l.z + Math.cos(a * 0.785) * l.floor)); l.base = y + 0.36; }
    const g = raise(l, y); scene.add(g); landmarks.push({ ...l, group: g }); shrines.push({ kind: 99, x: l.x, z: l.z, r: l.r, w: 0, d: 0, h: 0, yaw: 0 }); }
  kit.kinds[99] = { sets: [null, null] };
}
const KITES = [[2703, 422], [-1420, 1075], [-700, 700], [318, 4500], [10490, 4790], [4031, -778]];
/** Kites over the old towns, the marker at a goal, the mask and the animals. */
function living() {
  animals = new Animals(scene, touch);
  hidden = mask(); scene.add(hidden);
  const sail = new THREE.BufferGeometry(), v = [0, 0.62, 0, -0.5, 0.05, 0.04, 0, 0, 0.1, 0.5, 0.05, 0.04, 0, -0.62, 0, 0, -1.5, 0.15, 0.1, -1.5, 0.15];
  sail.setAttribute("position", new THREE.Float32BufferAttribute(v, 3)); sail.setIndex([0, 1, 2, 0, 2, 3, 1, 4, 2, 2, 4, 3, 4, 5, 6]); sail.computeVertexNormals();
  kites = new THREE.InstancedMesh(sail, new THREE.MeshLambertMaterial({ side: THREE.DoubleSide }), 24);
  kites.frustumCulled = false;
  for (let i = 0; i < 24; i++) kites.setColorAt(i, new THREE.Color([0xe23b2e, 0xf6c21c, 0x1f7ed0, 0x19a06d, 0xf27ab0, 0xffffff][i % 6]));
  scene.add(kites);
  beacon = new THREE.Mesh(new THREE.CylinderGeometry(3.2, 3.2, 14, 40, 1, true).translate(0, 7, 0), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, uniforms: { clock: shared.clock },
    vertexShader: "varying float h; void main(){ h = position.y / 14.; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }",
    fragmentShader: "varying float h; uniform float clock; void main(){ float a = pow(1. - h, 3.) * (.42 + .2 * sin(h * 40. - clock * 5.)); gl_FragColor = vec4(vec3(.2, .62, 1.) * a, a); }" }));
  beacon.visible = false; scene.add(beacon);
}
function lively(dt, me) {
  animals.fill(me.x, me.z, (x, z) => roads.near(x, z, { reach: 20, test: (i) => !(roads.kind[i] & 2) }), (x, z) => !blocked(x, z, 0.5));
  animals.step(dt, me, walk ? 0 : Math.abs(bike.speed), (x, z) => !blocked(x, z, 0.35), (x, z) => bridged(x, z, 0));
  const q = walk ? null : animals.at_(bike.x, bike.z);
  if (q && Math.abs(bike.speed) > 2 && !(q.met > clock)) { q.met = clock + 3; if (q.kind === "cow") { bike.speed *= 0.25; book.money = Math.max(0, book.money - 50); toast("Mind the cow. Rs 50 fine.", true); errand?.knock(12); sound.bump(); } }
  const old = KITES.find(([x, z]) => Math.hypot(x - me.x, z - me.z) < 1500);
  kites.visible = !!old && hour().night < 0.6 && !set.rain;
  if (kites.visible) {
    for (let i = 0; i < 24; i++) { const a = i * 2.399, r = 60 + 15 * i, s = clock * (0.25 + (i % 5) * 0.05) + i * 9; const x = old[0] + Math.cos(a) * r + Math.sin(s) * 14, z = old[1] + Math.sin(a) * r + Math.cos(s * 0.7) * 9; body.position.set(x, land.at(old[0], old[1]) + 42 + (i * 17) % 46 + Math.sin(s * 1.7) * 5, z); body.rotation.set(-0.6 + 0.2 * Math.sin(s * 2), a, 0.5 * Math.sin(s * 1.3)); body.scale.setScalar(1.25); body.updateMatrix(); kites.setMatrixAt(i, body.matrix); }
    kites.instanceMatrix.needsUpdate = true;
  }
  const g = errand?.goal ?? (race ? race.goal : target);
  beacon.visible = !!g && !photo && Math.hypot(g.x - me.x, g.z - me.z) < 420;
  if (beacon.visible) beacon.position.set(g.x, land.at(g.x, g.z) + 0.1, g.z);
  // The nearest mask that is still hidden.
  let near = null, least = 1e9;
  for (const m of MASKS) { if (book.masks[m.id]) continue; const p = places.find((k) => k.name === m.place); if (!p) continue; const d = Math.hypot(p.x + m.dx - me.x, p.z + m.dz - me.z); if (d < least) { least = d; near = [m, p]; } }
  hidden.visible = !!near && least < 260;
  lively.heat = near && least < 200 ? warmth(least) : null;
  if (hidden.visible) {
    const [m, p] = near;
    if (!m.at && least < 150) { // beside a lane that can be ridden, so that every mask can be reached
      const l = roads.near(p.x + m.dx, p.z + m.dz, { reach: 90, test: (i) => !roads.shut.has(i) });
      if (l) m.at = [2.4, -2.4, 1.2, -1.2, 0].map((o) => [l.x + Math.cos(l.yaw) * o, l.z - Math.sin(l.yaw) * o]).find(([x, z]) => !blocked(x, z, 0.7)) ?? [l.x, l.z];
      else for (let k = 0; k < 90 && !m.at; k++) { const a = k * 2.399, r = 2.2 * Math.sqrt(k), x = p.x + m.dx + Math.cos(a) * r, z = p.z + m.dz + Math.sin(a) * r; if (!blocked(x, z, 0.9)) m.at = [x, z]; } // a hilltop without lanes, reached on foot
    }
    const [x, z] = m.at ?? [p.x + m.dx, p.z + m.dz];
    hidden.visible = !!m.at; hidden.position.set(x, bridged(x, z, 0) + 1.5 + 0.12 * Math.sin(clock * 2), z); hidden.rotation.y = clock * 1.1;
    if (m.at && playing && Math.hypot(x - me.x, z - me.z) < 2.4) {
      book.masks[m.id] = 1; const n = Object.keys(book.masks).length, all = n === MASKS.length;
      book.money += all ? PRIZE : 100; sound.bell(1); sound.bell(0.6); save(); toast(all ? `All ${n} masks found! Rs ${PRIZE}` : `Lakhe mask found at ${m.place}. ${n} of ${MASKS.length}, Rs 100`); drawPhone();
    }
  }
}
function guide() {
  arrow.visible = false;
  if (!way) return;
  const p = arrow.geometry.attributes.position, r = arrow.geometry.attributes.run;
  let n = 0, k = 1;
  for (let s = along; s < Math.min(way.length, along + 240) && n < 200; s += 1.6) {
    while (k < way.s.length - 1 && way.s[k] < s) k++;
    const [ax, az] = way.p[k - 1], [bx, bz] = way.p[k], l = way.s[k] - way.s[k - 1] || 1, f = clamp((s - way.s[k - 1]) / l, 0, 1), x = ax + (bx - ax) * f, z = az + (bz - az) * f, nx = (-(bz - az) / l) * 0.42, nz = ((bx - ax) / l) * 0.42, y = land.at(x, z) + 0.36;
    p.setXYZ(2 * n, x - nx, y, z - nz); p.setXYZ(2 * n + 1, x + nx, y, z + nz); r.setX(2 * n, s); r.setX(2 * n + 1, s); n++;
  }
  if (n < 2) return;
  arrow.geometry.setDrawRange(0, 6 * (n - 1));
  p.needsUpdate = r.needsUpdate = true;
  arrow.material.uniforms.from.value = along;
  arrow.visible = !photo;
}

/* ---------- light ---------- */
function light() {
  const h = hour(), wet = set.rain ? 1 : 0, grey = (c) => (wet ? c.map((v) => v * 0.45 + (0.3 - 0.16 * h.night) * 0.55) : c);
  shared.wet.value = wet; shared.night.value = Math.max(h.night, wet * 0.35);
  for (const k of ["zenith", "facing", "behind"]) shared[k].value.setRGB(...grey(h[k]), THREE.LinearSRGBColorSpace);
  shared.sunWay.value.set(...h.way).normalize();
  sky.material.uniforms.halo.value.setRGB(...h.halo.map((v) => v * (wet ? 0.1 : 1)), THREE.LinearSRGBColorSpace);
  sky.material.uniforms.cover.value = h.cover;
  sun.color.set(h.sun[0]); sun.intensity = h.sun[1] * (wet ? 0.22 : 1);
  hemi.color.set(h.sky[0]); hemi.groundColor.set(h.sky[1]); hemi.intensity = h.sky[2] * (wet ? 1.05 : 1);
  scene.fog.color.set(h.fog); if (wet) scene.fog.color.lerp(new THREE.Color(0x8b9299).multiplyScalar(1 - 0.6 * h.night), 0.6);
  scene.fog.near = wet ? 60 : 170; scene.fog.far = wet ? 900 : 2600;
  renderer.toneMappingExposure = h.expose;
  if (Math.abs((light.lit ?? 9) - h.night) > 0.04) { light.lit = h.night; for (const s of squares.values()) s.night?.(h.night); }
  rain.visible = !!wet;
  headlight.intensity = h.night > 0.5 ? 260 : h.night > 0 ? 40 : 0;
  sound.weather?.(wet);
}

/* ---------- each frame ---------- */
const held = (...names) => (names.some((n) => keys.has(n)) ? 1 : 0), stick = { x: 0, y: 0 };
/** A game controller: left stick steers, the triggers are throttle and brake. */
const pad = { turn: 0, gas: 0, brake: 0, hard: false, lift: false, last: [] };
function gamepad() {
  const g = navigator.getGamepads?.().find?.((q) => q?.connected && q.mapping === "standard");
  if (!g) { if (pad.last.length) Object.assign(pad, { turn: 0, gas: 0, brake: 0, hard: false, lift: false, last: [] }); return; }
  const down = g.buttons.map((b) => b.pressed), once = (i) => down[i] && !pad.last[i], stick_ = (v) => (Math.abs(v) < 0.12 ? 0 : v);
  Object.assign(pad, { turn: stick_(g.axes[0]) + (down[15] ? 1 : 0) - (down[14] ? 1 : 0), gas: g.buttons[7].value, brake: g.buttons[6].value, hard: down[0], lift: down[2] });
  if (playing && !$("sheet").open && !photo) {
    if (Math.abs(g.axes[2]) > 0.15 || Math.abs(g.axes[3]) > 0.15) { look.yaw -= g.axes[2] * 0.035; look.pitch = clamp(look.pitch + g.axes[3] * 0.02 * (walk ? -1 : 1), -0.9, 0.7); look.idle = 0; }
    if (once(1)) horn();
    if (once(3)) PRESS.KeyV();
    if (once(4)) $("pose").onclick();
    if (once(5)) doing?.[1]();
    if (once(8)) mount(!!walk);
    if (once(9)) open_("map");
  } else if (once(9) && $("sheet").open) shut();
  if (down.some(Boolean)) sound.wake();
  pad.last = down;
}
function controls() {
  if (intro > 0.12) { if (keys.size || stick.x || stick.y || pad.gas) skip(); return { turn: 0, gas: 0, brake: 0, hard: false, lift: false }; }
  const turn = clamp(held("KeyD", "ArrowRight", "right") - held("KeyA", "ArrowLeft", "left") + stick.x + pad.turn, -1, 1);
  if (race?.wait > 0) return { turn: 0, gas: 0, brake: 1, hard: false, lift: false };
  return { turn, gas: Math.max(pad.gas, held("KeyW", "ArrowUp", "go")), brake: Math.max(pad.brake, held("KeyS", "ArrowDown", "stop")), hard: pad.hard || !!held("Space", "slide"), lift: pad.lift || !!held("KeyF", "trick") };
}
function tick(now) {
  const dt = clamp((now - last) / 1000, 0.001, 0.06);
  last = now;
  if (!ready) return;
  clock += dt;
  shared.clock.value = clock;
  const w = innerWidth, h = innerHeight, s = renderer.getSize(new THREE.Vector2());
  if (s.x !== w || s.y !== h || renderer.getPixelRatio() !== ratio) { renderer.setPixelRatio(ratio); renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); }
  pace(dt);
  if (set.hour === "passing") { if (playing && !$("sheet").open && !photo) time = (time + dt / DAY) % 1; if (!((tick.lit += dt) < 0.2)) { tick.lit = 0; now_ = between(time); light(); } }
  gamepad();
  const paused = !playing || $("sheet").open || !$("wait").hidden;
  const me = walk ?? bike, before = bike.speed;
  if (!paused && !photo) walk ? foot(dt) : ridden(dt);
  plan(me.x, me.z);
  while (landed.length) { unload(); if (!$("wait").hidden) continue; break; }
  furnish(me.x, me.z);
  if (!paused || !playing) { cars(dt, me); drawPeople(dt, me); rites(dt, me); lively(dt, me); }
  puffs(dt);
  view(dt, me);
  pose();
  lamps();
  sky.position.copy(camera.position);
  rain.material.uniforms.eye.value.copy(camera.position);
  const step = 4, a = camera.rotation.y, fx = Math.round((camera.position.x - Math.sin(a) * 34) / step) * step, fz = Math.round((camera.position.z - Math.cos(a) * 34) / step) * step;
  sun.target.position.set(fx, land.at(fx, fz), fz);
  sun.position.copy(sun.target.position).addScaledVector(shared.sunWay.value, 210);
  if (!paused) progress(dt, me, before);
  renderer.render(scene, camera);
  talk();
  if (photo === "save") { photo = true; keepPhoto(); canvas.toBlob((b) => { const u = URL.createObjectURL(b), l = document.createElement("a"); l.href = u; l.download = `kathmandu-${place || "ride"}.png`.replace(/[^\w.-]+/g, "-"); l.click(); setTimeout(() => URL.revokeObjectURL(u), 5000); }); }
}
/** Lower or raise the picture's sharpness to keep the ride smooth. */
function pace(dt) {
  slow += (dt - slow) * 0.04;
  if (clock - (pace.at ?? 0) < 1.6 || document.hidden) return;
  const most = Math.min(devicePixelRatio, touch ? 1.4 : 2), least = touch ? 0.6 : 0.7;
  if (slow > 0.0215 && ratio > least) { ratio = Math.max(least, ratio * 0.87); pace.at = clock; }
  else if (slow < 0.0135 && ratio < most) { ratio = Math.min(most, ratio * 1.06); pace.at = clock; }
}
const carNear = (x, z, room) => { for (const c of traffic.cars) if ((c.x - x) ** 2 + (c.z - z) ** 2 < 180 && gap({ x: c.x, z: c.z, dx: c.dx, dz: c.dz, ...SORTS[c.sort] }, x, z) < room) return c; return null; };
function ridden(dt) {
  const road = onRoad(bike.x, bike.z), inSquare = [...squares.values()].some((s) => s.world && s.has(bike.x, bike.z)), way_ = controls();
  const free = (x, z) => {
    const bx = x + Math.sin(bike.yaw) * 1.5, bz = z + Math.cos(bike.yaw) * 1.5;
    if (overEdge(x, z)) return false;
    if (blocked(x, z) && !blocked(bike.x, bike.z)) return false;
    if (blocked(bx, bz, 0.25) && !blocked(bike.x + Math.sin(bike.yaw) * 1.5, bike.z + Math.cos(bike.yaw) * 1.5, 0.25)) return false;
    const c = carNear(x, z, 0.38);
    return !c || gap({ ...c, ...SORTS[c.sort] }, x, z) > gap({ ...c, ...SORTS[c.sort] }, bike.x, bike.z);
  };
  const n = Math.max(1, Math.ceil(dt / 0.017));
  for (let i = 0; i < n; i++) {
    const out = bike.step(dt / n, way_, { free, grip: set.rain ? 0.72 : 1, rough: !road && !inSquare && level < height(bike.x, bike.z) + 0.3 });
    if (out.hit > 2.5 && clock > bumped) { bumped = clock + 0.5; sound.bump(); shake = Math.min(1, out.hit / 9); errand?.knock(out.hit * 2.2); }
    if (out.fell) { sound.bump(); shake = 1; errand?.knock(35); toast(`${out.fell} Up you get.`, true); }
    if (out.done) { const r = book.trick(out.done); toast(`${out.done.name} ${r.text}${r.pay ? `, Rs ${r.pay}` : ""}${r.record ? ". Your best yet!" : ""}`); save(); }
  }
  if (bike.trick) $("trick").textContent = `${bike.trick.name} ${bike.trick.name === "Burnout" ? bike.trick.time.toFixed(1) + " s" : Math.round(bike.trick.metres) + " m"}`;
  $("trick").hidden = !bike.trick || bike.trick.time < 0.35;
  sound.engine(Math.abs(bike.speed) * 0.62 + (way_.gas && way_.hard ? 8 : 0));
  book.metres += Math.abs(bike.speed) * dt;
}
function foot(dt) {
  const way_ = controls(), ahead = way_.gas - way_.brake + clamp(-stick.y, -1, 1), want = ahead || way_.turn ? (held("ShiftLeft", "ShiftRight") ? 5 : 2.2) : 0;
  walk.pace += (want - walk.pace) * Math.min(1, dt * 9);
  walk.wave = Math.max(0, (walk.wave ?? 0) - dt);
  if (want) {
    const a = look.yaw + Math.atan2(-way_.turn, ahead || 0.0001), dx = -Math.sin(a) * walk.pace * dt, dz = -Math.cos(a) * walk.pace * dt;
    walk.yaw += clamp(wrap(a - walk.yaw), -9 * dt, 9 * dt);
    const can = (x, z) => !overEdge(x, z) && (!blocked(x, z, 0.28) || blocked(walk.x, walk.z, 0.28)) && !carNear(x, z, 0.35);
    if (can(walk.x + dx, walk.z + dz)) { walk.x += dx; walk.z += dz; } else if (can(walk.x + dx, walk.z)) walk.x += dx; else if (can(walk.x, walk.z + dz)) walk.z += dz;
    walk.stride += walk.pace * dt;
    sound.steps(walk.pace, dt);
  }
}
function cars(dt, me) {
  const things = [[me.x, me.z, 0.45, walk ? 0 : -Math.sin(bike.yaw) * bike.speed, walk ? 0 : -Math.cos(bike.yaw) * bike.speed]];
  things.push([bike.x + Math.sin(bike.yaw) * 1.6, bike.z + Math.cos(bike.yaw) * 1.6, 0.4, ...things[0].slice(3)]);
  for (const q of crowd.people) if ((q.x - me.x) ** 2 + (q.z - me.z) ** 2 < 90 * 90 && onRoad(q.x, q.z)) things.push([q.x, q.z, 0.3, 0, 0]);
  traffic.step(dt, me.x, me.z, things, clock < 4 ? 25 : touch ? 90 : 150, touch ? 200 : 330);
  for (const type of kit.fleet) for (const l of type) for (const p of l) p.count = 0;
  for (const c of traffic.cars) {
    const back = SORTS[c.sort].long, y = bridged(c.x, c.z, c.yaw) - 0.22, y2 = bridged(c.x - c.dx * back, c.z - c.dz * back, c.yaw) - 0.22;
    body.position.set(c.x, y + 0.22, c.z); body.rotation.set(Math.atan2(y - y2, back), c.yaw, 0, "YXZ"); body.scale.setScalar(1); body.updateMatrix();
    kit.fleet[c.sort][c.look].forEach((p, i, all) => {
      if (p.count >= p.instanceMatrix.count) return;
      const list = TINTS[c.sort];
      p.setColorAt(p.count, tint.set(c.sort === 1 && c.look === 3 || (c.sort === 0 && !i && all.length > 1) ? 0xffffff : list[c.id % list.length]));
      p.setMatrixAt(p.count++, body.matrix);
    });
  }
  for (const type of kit.fleet) for (const l of type) for (const p of l) { p.instanceMatrix.needsUpdate = true; if (p.instanceColor) p.instanceColor.needsUpdate = true; }
  honk += traffic.held ? dt : -honk;
  if (honk > 2.6) { honk = -5; sound.horn(); }
}
const TINTS = { 0: [0xffffff, 0xb9c6e8, 0x9fbf9f, 0xd8c9a0, 0x8d93a0, 0xe0b0b8], 1: [0xffffff, 0xe8e8e4, 0xb8bec6, 0xc2605a, 0x6f8fc0, 0x54585e, 0xd9c88a], 2: [0xffffff] }, tint = new THREE.Color();
const turnBy = new THREE.Object3D();
function rites(dt, me) {
  for (const s of squares.values()) {
    if (!s.world || Math.hypot(s.x - me.x, s.z - me.z) > 260) continue;
    if (s.flock) {
      s.flock.step(dt, me.x - s.x, me.z - s.z).forEach((b, i) => { turnBy.position.set(b.x, b.y, b.z); turnBy.rotation.set(b.air > 0 ? 0.25 : 0, b.yaw, b.air > 0 ? Math.sin(clock * 45 + i) * 0.55 : 0, "YXZ"); turnBy.scale.set(b.size * (b.air > 0 ? 1.5 : 1), b.size, b.size); turnBy.updateMatrix(); for (const p of s.wings) p.setMatrixAt(i, turnBy.matrix); });
      for (const p of s.wings) p.instanceMatrix.needsUpdate = true;
      if (s.flock.scared > 2) sound.wings();
    }
    turnBy.scale.setScalar(1);
    if (s.wheels) { s.wheels.forEach((q, i) => { q.speed *= Math.exp(-0.28 * dt); q.turn += q.speed * dt; turnBy.position.set(q.lx, q.y, q.lz); turnBy.rotation.set(0, q.turn, 0); turnBy.updateMatrix(); for (const p of s.drums) p.setMatrixAt(i, turnBy.matrix); }); for (const p of s.drums) p.instanceMatrix.needsUpdate = true; }
    if (s.lamps) { s.lamps.forEach((q, i) => { turnBy.position.set(q.lx, q.y + 0.1, q.lz); turnBy.rotation.set(0, 0, 0); turnBy.scale.setScalar(q.lit ? 1 : 0); if (q.lit) turnBy.scale.y = 0.9 + 0.25 * Math.sin(clock * 11 + i * 2.3); turnBy.updateMatrix(); s.flame.setMatrixAt(i, turnBy.matrix); }); s.flame.instanceMatrix.needsUpdate = true; }
  }
}
function puffs(dt) {
  if (bike.smoke > 0.15 && bike.down <= 0 && smoke.puffs.length < 90) { const x = bike.x + Math.sin(bike.yaw) * 1.7, z = bike.z + Math.cos(bike.yaw) * 1.7; for (let i = 0; i < 2; i++) smoke.puffs.push({ x: x + Math.random() * 0.4 - 0.2, y: height(x, z) + 0.15, z: z + Math.random() * 0.4 - 0.2, t: 0 }); }
  smoke.puffs = smoke.puffs.filter((p) => (p.t += dt) < 1.5);
  const a = smoke.geometry.attributes;
  smoke.puffs.slice(0, 90).forEach((p, i) => { p.y += dt * 0.9; a.position.setXYZ(i, p.x, p.y, p.z); const c = 0.75 * (1 - p.t / 1.5); a.color.setXYZ(i, c, c, c); });
  smoke.geometry.setDrawRange(0, Math.min(90, smoke.puffs.length));
  a.position.needsUpdate = a.color.needsUpdate = true;
}
function lamps() {
  const night = hour().night, a = lampGlow.geometry.attributes;
  let n = 0;
  lampGlow.visible = night > 0.5;
  if (lampGlow.visible) { // the sixteen nearest street lamps and shop fronts light the road
    const me = walk ?? bike, near = [], ahead = camera.rotation.y, ox = me.x - Math.sin(ahead) * 9, oz = me.z - Math.cos(ahead) * 9;
    for (const [x, y, z] of close.lamps) near.push([(x - ox) ** 2 + (z - oz) ** 2, x, y, z, 15]);
    for (const t of tiles.values()) if (t.glows) for (let i = 0; i < t.glows.length; i += 3) { const d = (t.glows[i] - ox) ** 2 + (t.glows[i + 2] - oz) ** 2; if (d < 4200) near.push([d, t.glows[i], t.glows[i + 1], t.glows[i + 2], 3.4]); }
    near.sort((p, q) => p[0] - q[0]);
    shared.lights.value.forEach((v, i) => { const q = near[i]; q ? v.set(q[1], q[2], q[3], q[4] * Math.min(1, Math.max(0, (4200 - q[0]) / 1500))) : v.set(0, 0, 0, 0); });
  }
  if (!lampGlow.visible) return;
  const put = (x, y, z, r, g, b) => { if (n < 900) { a.position.setXYZ(n, x, y, z); a.color.setXYZ(n++, r, g, b); } };
  for (const [x, y, z] of close.lamps) put(x, y, z, 1, 0.72, 0.36);
  for (const c of traffic.cars) {
    const s = SORTS[c.sort], y = land.at(c.x, c.z) + 0.95, w = c.sort ? s.half * 0.75 : 0, b = s.long;
    for (const k of c.sort ? [-1, 1] : [0]) { put(c.x - c.dz * w * k, y, c.z + c.dx * w * k, 0.95, 0.88, 0.7); const red = c.brake ? 0.95 : 0.34; put(c.x - c.dx * b - c.dz * w * k, y, c.z - c.dz * b + c.dx * w * k, red, 0.03, 0.02); }
  }
  lampGlow.geometry.setDrawRange(0, n);
  a.position.needsUpdate = a.color.needsUpdate = true;
}
function pose() {
  const first = set.view === "eyes" && !walk && !photo && playing, y = floor(bike.x, bike.z), bx = bike.x + Math.sin(bike.yaw) * 1.35, bz = bike.z + Math.cos(bike.yaw) * 1.35, y2 = floor(bx, bz);
  lift += (y - lift) * 0.35;
  hero.group.position.set(bike.x, Math.abs(y - lift) > 2 ? (lift = y) : lift, bike.z);
  hero.group.rotation.set(0, bike.yaw + bike.slide * 0.9, 0);
  // Wheelies turn about the rear wheel and stoppies about the front one.
  const pivot = bike.pitch > 0 ? 1.68 : 0.3, t = hero.tilt;
  t.rotation.set(bike.pitch + Math.atan2(y - y2, 1.35), 0, 0);
  t.position.set(0, pivot * Math.sin(bike.pitch) * (bike.pitch > 0 ? 1 : 1), pivot * (1 - Math.cos(bike.pitch)));
  hero.group.rotation.z = 0;
  hero.group.rotateZ(bike.lean);
  const shown = !walk && !first, fast = Math.abs(bike.speed), calm = bike.pose ? 0 : 1;
  const into = bike.lean + (fast < 1.5 ? 0.22 * Math.sin(clock * 0.5) * Math.sin(clock * 0.23) : 0) + bike.steer * 0.4;
  const want = { stand: bike.pose === "stand" ? 1 : bike.pitch < -0.1 ? 0.3 : 0, free: bike.pose === "free" ? 1 : 0, namaste: bike.pose === "namaste" ? 1 : 0, foot: calm && fast < 0.7 && !bike.pitch ? 1 : 0,
    left: calm * clamp(into * 1.7, 0, 1), right: calm * clamp(-into * 1.7, 0, 1), tuck: calm * clamp((fast - 17) / 9, 0, 1) * (1 - Math.min(1, Math.abs(into) * 1.7)) };
  const me = hero.riders[set.rider], worn = hero.worn[set.rider], head = hero.helmet, bag = hero.bag;
  hero.riders.forEach((o, i) => { o.visible = shown && i === set.rider; });
  head.visible = bag.visible = shown;
  head.position.set(0, 0, 0); bag.position.set(0, 0, 0);
  head.quaternion.copy(worn.ride.headTurn); bag.quaternion.copy(worn.ride.backTurn);
  MOVES.forEach((k, i) => {
    const w = (hero.now[i] += (want[k] - hero.now[i]) * 0.11);
    for (const o of hero.riders) o.morphTargetInfluences[i] = w < 0.002 ? 0 : w;
    head.position.addScaledVector(lean1.subVectors(worn[k].head, worn.ride.head), w); bag.position.addScaledVector(lean1.subVectors(worn[k].back, worn.ride.back), w);
    head.quaternion.slerp(worn[k].headTurn, Math.min(1, w)); bag.quaternion.slerp(worn[k].backTurn, Math.min(1, w));
  });
  // Somebody who asked for a lift sits behind.
  const guest = errand?.job.lift && errand.leg === 1 && shown, other = hero.riders[1 - set.rider];
  hero.riders.forEach((o) => o.position.set(0, 0, 0));
  if (guest) { other.visible = true; other.position.set(0, 0.075, 0.47); MOVES.forEach((k, i) => { other.morphTargetInfluences[i] = k === "left" || k === "right" ? hero.now[i] : 0; }); bag.visible = false; }
  // The models end at the neck, so the guest wears a helmet too, as the law asks.
  if (!hero.second) { hero.second = head.clone(); hero.second.material = head.material.clone(); hero.second.material.color.set(0x9fc4e8); head.parent.add(hero.second); }
  hero.second.visible = !!guest;
  if (guest) { const w2 = hero.worn[1 - set.rider], h2 = hero.second; h2.quaternion.copy(w2.ride.headTurn); h2.position.copy(w2.ride.head).sub(lean1.copy(hero.from.head).applyQuaternion(h2.quaternion)).add(other.position); }
  head.position.add(worn.ride.head).sub(lean1.copy(hero.from.head).applyQuaternion(head.quaternion));
  bag.position.add(worn.ride.back).sub(lean1.copy(hero.from.back).applyQuaternion(bag.quaternion));
  for (const o of hero.wheels) o.rotation.x = -(bike.travelled * Math.sign(bike.speed || 1)) / o.userData.radius;
  const rival = race?.rival();
  hero.ghost.visible = !!rival && race.wait <= 0 && Math.hypot(rival.x - bike.x, rival.z - bike.z) > 1.5;
  if (rival) { hero.ghost.position.set(rival.x, bridged(rival.x, rival.z, rival.yaw), rival.z); hero.ghost.rotation.set(0, rival.yaw, rival.lean, "YXZ"); }
  if (hour().night) { const fx = -Math.sin(bike.yaw), fz = -Math.cos(bike.yaw); headlight.position.set(bike.x - fx * 0.2, y + 1, bike.z - fz * 0.2); headlight.target.position.set(bike.x + fx * 20, y - 0.4, bike.z + fz * 20); }
}
const lean1 = new THREE.Vector3(), eye = new THREE.Vector3(), aim = new THREE.Vector3();
/** The ride opens with a flight from over the roofs down to the motorcycle. */
function view(dt, me) {
  shot(dt, me);
  if (!(intro > 0)) return;
  intro = Math.max(0, intro - dt / 6.5);
  const k = 1 - intro, e = k * k * k * (k * (6 * k - 15) + 10), a = camera.rotation.y + 0.95 * (1 - e), r = 330 * (1 - e) ** 1.5, px = camera.position.x + Math.sin(a) * r, pz = camera.position.z + Math.cos(a) * r, y = camera.position.y + 150 * (1 - e) ** 1.35;
  camera.position.set(px, Math.max(y, land.at(px, pz) + 24 * Math.min(1, r / 30)), pz);
  camera.rotation.set(camera.rotation.x * e - 0.4 * (1 - e), a, camera.rotation.z * e);
  if (!intro) { document.body.dataset.intro = 0; $("title").hidden = true; }
}
const skip = () => { if (intro > 0.12) { intro = 0.12; $("title").hidden = true; } };
function shot(dt, me) {
  shake = Math.max(0, shake - dt * 2.2);
  const jolt = shake * 0.08 * Math.sin(clock * 47), y = (level = floor(me.x, me.z));
  look.idle += dt;
  if (!playing) { // a slow flight round the starting place behind the menu
    const a = clock * 0.035 + 2.2, r = 74;
    camera.position.set(me.x + Math.sin(a) * r, y + 30, me.z + Math.cos(a) * r);
    camera.rotation.set(-0.27, a, 0);
    return;
  }
  if (photo) {
    const a = bike.yaw + Math.PI + look.yaw, r = photo === "selfie" ? 1.5 : 4.6, hy = y + 1.45 + Math.sin(look.pitch) * r * 0.8;
    const px = me.x + Math.sin(a) * r * Math.cos(look.pitch), pz = me.z + Math.cos(a) * r * Math.cos(look.pitch);
    camera.position.set(px, Math.max(hy, floor(px, pz) + 0.4), pz);
    camera.rotation.set(Math.atan2(y + 1.25 - camera.position.y, r), a, 0);
    return;
  }
  if (walk) {
    if (set.view === "eyes") { camera.position.set(walk.x, camera.position.y + (y + 1.62 - camera.position.y) * Math.min(1, dt * 12), walk.z); camera.rotation.set(look.pitch, look.yaw, 0); return; }
    let r = 3.6;
    const sx = Math.sin(look.yaw), sz = Math.cos(look.yaw);
    for (let d = 0.6; d <= 3.6; d += 0.3) if (blocked(walk.x + sx * d, walk.z + sz * d, 0.15)) { r = Math.max(0.7, d - 0.35); break; }
    camera.position.set(walk.x + sx * r, y + 1.75 - Math.sin(look.pitch) * r, walk.z + sz * r);
    camera.rotation.set(look.pitch, look.yaw, 0);
    return;
  }
  if (look.idle > 1.2) { look.yaw *= Math.exp(-dt * 2.6); look.pitch *= Math.exp(-dt * 2.6); }
  const fast = Math.abs(bike.speed), goal = 62 + Math.min(16, fast * 0.55);
  fov += (goal - fov) * Math.min(1, dt * 2);
  if (Math.abs(camera.fov - fov) > 0.05) { camera.fov = fov; camera.updateProjectionMatrix(); }
  if (set.view === "eyes") {
    const a = bike.yaw, back = 1.3, rise = 1.6 + Math.sin(bike.pitch) * 0.6;
    camera.position.set(bike.x + Math.sin(a) * back, lift + rise * Math.cos(bike.lean * 0.6) + jolt, bike.z + Math.cos(a) * back);
    camera.position.x += Math.cos(a) * -bike.lean * 0.5; camera.position.z += -Math.sin(a) * -bike.lean * 0.5;
    camera.rotation.set(look.pitch - 0.2 + bike.pitch * 0.6, a + look.yaw - bike.steer * 0.25, bike.lean * 0.55, "YXZ");
    return;
  }
  view.yaw ??= bike.yaw;
  view.yaw += wrap(bike.yaw - view.yaw) * Math.min(1, dt * (3 + fast * 0.25));
  const a = view.yaw + look.yaw, r0 = 4.9 + fast * 0.045, up = 2.05 + fast * 0.012 - look.pitch * 3;
  let r = r0;
  for (let d = 1.8; d <= r0; d += 0.4) if (blocked(bike.x + Math.sin(a) * d, bike.z + Math.cos(a) * d, 0.12) && d > 2) { r = Math.max(2.3, d - 0.3); break; }
  view.r = view.r === undefined ? r : view.r + (r - view.r) * Math.min(1, dt * (r < view.r ? 14 : 3));
  eye.set(bike.x + Math.sin(a) * view.r, 0, bike.z + Math.cos(a) * view.r);
  eye.y = Math.max(lift + up + (r0 - view.r) * 0.32, floor(eye.x, eye.z) + 0.5) + jolt;
  camera.position.copy(eye);
  aim.set(bike.x - Math.sin(a) * 2.4, lift + 1.25, bike.z - Math.cos(a) * 2.4);
  // Standing before a tall landmark, the view tilts up until its top is in the picture.
  let tilt = 0;
  if (fast < 3) for (const l of landmarks) {
    const dx = l.x - eye.x, dz = l.z - eye.z, d = Math.hypot(dx, dz);
    if (d < 90 && d > l.r && -Math.sin(a) * dx - Math.cos(a) * dz > 0.85 * d) tilt = Math.max(tilt, clamp(Math.atan2(l.group.position.y + l.h - eye.y, d) - 0.36, 0, 0.42));
  }
  view.tilt = (view.tilt ?? 0) + (tilt - (view.tilt ?? 0)) * Math.min(1, dt * 1.6);
  camera.rotation.set(Math.atan2(aim.y - eye.y, Math.hypot(aim.x - eye.x, aim.z - eye.z)) + view.tilt, a, bike.lean * 0.16);
}

/* ---------- the ride's progress: streets, guidance, jobs ---------- */
const HEAD = ["north", "north-west", "west", "south-west", "south", "south-east", "east", "north-east"], far = (d) => (d >= 950 ? `${(d / 1000).toFixed(1)} km` : `${Math.round(d / 10) * 10} m`);
let told = 0, lost = 0;
function progress(dt, me) {
  told += dt;
  $("speed").textContent = walk ? "" : Math.round(Math.abs(bike.speed) * 3.6);
  $("gauge").hidden = !!walk;
  if (way) {
    const f = follow(way, me.x, me.z, along);
    along = f.at;
    lost = f.off > 32 ? lost + dt : 0;
    if (lost > 1.2) { lost = 0; const again = roads.way(me, target, walk ? null : bike.yaw); if (again) { way = again; along = 0; } }
    guide();
  }
  if (race) racing(dt);
  calling(dt, me);
  offer(me);
  if (told < 0.25) return;
  told = 0;
  let near = null, least = 420;
  for (const p of places) { if (p.kind === "Street") break; const d = Math.hypot(p.x - me.x, p.z - me.z); if (d < least) { least = d; near = p; } }
  place = roads.street(me.x, me.z) || near?.name || "Kathmandu valley";
  $("street").textContent = place;
  $("area").textContent = `${near && near.name !== place ? `${near.name}, ` : ""}heading ${HEAD[Math.round((((wrap(walk ? look.yaw : bike.yaw) / (Math.PI * 2)) + 1) % 1) * 8) % 8]}`;
  if (near && least < 95 && !book.seen[near.name]) { book.seen[near.name] = 1; book.money += 15; const n = Object.keys(book.seen).length; toast(`Found: ${near.name}${near.ne ? ` ${near.ne}` : ""}. ${n} of ${LANDMARKS()} places, Rs 15`); sound.bell(0.7); save(); }
  if (way) {
    const t = way.turns.find((q) => q.at > along + 3), left = way.length - along;
    $("sign").hidden = false;
    $("arrow").dataset.way = t && t.at - along < left ? (t.side === 2 ? "back" : t.side > 0 ? "right" : t.side < 0 ? "left" : "on") : "on";
    $("turn").textContent = t ? `${far(t.at - along)}  ${t.way}${t.name ? `, ${t.name}` : ""}` : `Straight on for ${far(left)}`;
    $("goal").textContent = `${target.name}, ${far(left)}`;
    if (!errand && !race && left < 18) { toast(`You are at ${target.name}.`); aimFor(null); }
  } else $("sign").hidden = true;
  if (errand) {
    const r = errand.step(0.25, me.x, me.z, walk ? 0 : bike.speed);
    if (r === "late") { toast("Too late this time. Try the job again from the map.", true); finish(false); }
    else if (r === "next") { toast(errand.job.stops ? `${errand.leg} of ${errand.stops.length} stops. Next: ${errand.goal.name}` : errand.job.lift ? `${errand.job.who} is on. Ride gently to ${errand.goal.name}.` : `${errand.job.ask}`); sound.bell(0.5); aimFor(errand.goal); if (!errand.job.stops) errand.start(way?.length ?? 4000); }
    else if (r === "done") finish(true);
    if (errand) $("job").textContent = `${errand.job.title}: ${errand.leg || errand.job.stops ? "ride to" : errand.job.lift ? "pick up at" : "collect at"} ${errand.goal.name}${errand.clock !== null ? `, ${Math.floor(errand.clock / 60)}:${String(Math.floor(errand.clock % 60)).padStart(2, "0")} left` : ""}${errand.leg && errand.job.care > 0.3 ? `, ${errand.job.lift ? "comfort" : "parcel"} ${Math.round(errand.care)}%` : ""}`;
  }
  if (race) { const g = race.gap, m = race.limits.find(([, t]) => race.time <= t); $("job").textContent = `${race.race.title}  ${clockText(race.time)}. To ${race.goal?.name ?? "the end"}${g === null ? "" : `, ${Math.abs(g).toFixed(1)} s ${g > 0 ? "behind" : "ahead of"} your best`}${m ? `. ${m[0]} until ${clockText(m[1])}` : ""}`; }
  $("job").hidden = !errand && !race;
  $("money").textContent = `Rs ${book.money}`;
  mini(me);
}
const LANDMARKS = () => places.filter((p) => p.kind !== "Street").length;
function aimFor(p) {
  target = p; way = null; along = 0;
  if (p) { const me = walk ?? bike; way = roads.way(me, p, walk ? null : bike.yaw) ?? roads.way(me, p); if (!way) { toast("No road leads there in this map.", true); target = null; } else if (errand) [p.x, p.z] = way.end; }
  guide();
}
/** Races: start on the road facing the first stretch, count to three, and ride against the best earlier time. */
async function enter(r) {
  const stops = r.stops.map((n) => ({ ...places.find((p) => p.name === n) }));
  errand = race = null;
  let metres = 0, first = null, from = stops[0];
  for (const s of stops.slice(1)) { const w = roads.way(from, s); if (!w) { toast("No road leads there in this map.", true); return; } first ??= w; metres += w.length; [s.x, s.z] = w.end; from = s; }
  const [a, b] = first.p, yaw = Math.atan2(a[0] - b[0], a[1] - b[1]);
  aimFor(null);
  await jump({ name: "", x: a[0], z: a[1], yaw });
  let ghost = store(`ktdt.ride.race.${r.id}`);
  if (!(ghost?.time > 0)) ghost = null;
  race = new Race(r, stops, metres, ghost);
  aimFor(race.goal);
  toast(`${r.title}, ${far(metres)}. Ready?`);
}
function racing(dt) {
  if (walk) { race = null; aimFor(null); toast("You left the race."); return; }
  const before = Math.ceil(race.wait), r = race.step(dt, bike), now = Math.ceil(race.wait);
  if (now < before && now > 0) { toast(String(now)); sound.bell(0.3); }
  if (r === "go") { toast("Go!"); sound.bell(1); }
  if (r === "next") { const g = race.gap; toast(`${race.stops[race.leg - 1].name}  ${clockText(race.time)}${g === null ? "" : `, ${Math.abs(g).toFixed(1)} s ${g > 0 ? "behind" : "ahead"}`}`); sound.bell(0.5); aimFor(race.goal); }
  if (r !== "done") return;
  const { medal } = race, old = MEDALS.findIndex(([n]) => n === book.medals[race.race.id]), won = MEDALS.findIndex(([n]) => n === medal), better = won >= 0 && (old < 0 || won < old), pay = better ? MEDALS[won][2] - (old < 0 ? 0 : MEDALS[old][2]) : 0;
  if (better) book.medals[race.race.id] = medal;
  book.money += pay;
  if (race.best) store(`ktdt.ride.race.${race.race.id}`, race.record());
  toast(`${race.race.title}: ${clockText(race.time)}${medal ? `, ${medal} medal` : ""}${race.ghost && race.best ? ". Your best yet!" : ""}${pay ? ` Rs ${pay}` : ""}`);
  sound.bell(1); save();
  race = null; aimFor(null);
}
function begin(job) {
  race = null;
  errand = new Errand(job, places);
  errand.stops = errand.stops.map((s) => ({ ...s }));
  if (job.light) { set.hour = job.light; light.lit = undefined; light(); }
  aimFor(errand.goal);
  toast(job.stops ? `${job.title}. First stop: ${errand.goal.name}` : job.lift ? `${job.who} waits at ${errand.goal.name}` : `${job.title}. Collect it at ${errand.goal.name}`);
}
function finish(good) {
  const job = errand.job;
  if (good) { const pay = errand.pay() + (book.fed ? 30 : 0); book.fed = 0; book.money += pay; if (job.id === "call") book.calls++; else book.done[job.id] = (book.done[job.id] ?? 0) + 1; toast(`${job.thanks ?? "All stops seen."} Rs ${pay}`); sound.bell(1); save(); }
  errand = null;
  aimFor(null);
}
function offer(me) {
  doing = null;
  const reach = (list, r) => { let b = null, l = r; for (const q of list ?? []) { const d = Math.hypot(q.x - me.x, q.z - me.z); if (d < l) { l = d; b = q; } } return b; };
  if (walk) {
    for (const s of squares.values()) {
      const wheel = s.wheels && reach(s.wheels, 1.7), dark = s.lamps && reach(s.lamps.filter((q) => !q.lit), 3);
      if (dark) doing = ["Light a butter lamp", () => { dark.lit = true; book.lit++; sound.bell(0.4); }];
      else if (wheel) doing = ["Turn the prayer wheel", () => { wheel.speed = Math.min(15, wheel.speed + 7.5); book.turned++; sound.bell(1); }];
    }
    const stall = doing ? null : reach(close.stalls, 2.9) ?? [...squares.values()].map((s) => reach(s.stalls, 2.9)).find(Boolean);
    if (stall) { const [food, cost] = dish(stall); doing = [`Eat ${food}, Rs ${cost}`, () => eat(food, cost)]; }
    const friend = doing ? null : crowd.nearest(walk.x, walk.z, -Math.sin(look.yaw), -Math.cos(look.yaw));
    if (friend) doing = ["Say namaste", () => { crowd.greet(friend); walk.wave = 3; book.greeted++; speak(friend, SAY); bubble = { who: friend, text: SAY[Math.floor(Math.random() * SAY.length)], until: clock + 4 }; }];
  }
  $("act").hidden = !doing;
  if (doing && $("act").dataset.now !== doing[0]) { $("act").dataset.now = doing[0]; $("act").lastElementChild.textContent = doing[0]; }
}
/** Every stall sells one thing; Bhaktapur has its own curd. */
function dish({ x, z }) {
  if (x > 9500 && noise(x, z) < 0.5) return ["juju dhau", 60];
  return [["momo", 50], ["pani puri", 30], ["sel roti", 20], ["chatpate", 25], ["milk tea", 15]][Math.floor(noise(z, x) * 5)];
}
function eat(food, cost) {
  if (book.money < cost) { toast("Not enough money. Take a job first.", true); return; }
  book.money -= cost; book.eaten++; book.fed = 1; sound.bell(0.3); save();
  toast(`${food[0].toUpperCase()}${food.slice(1)}. Mitho! Your next job pays Rs 30 more.`);
}
function talk() {
  const b = $("says");
  if (!bubble || clock > bubble.until || !playing) { b.hidden = true; return; }
  const q = bubble.who, at = aim.set(q.x, bridged(q.x, q.z, q.yaw) + 2, q.z).project(camera);
  b.hidden = at.z > 1 || Math.abs(at.x) > 1;
  b.textContent = bubble.text;
  b.style.transform = `translate(${((at.x + 1) / 2) * innerWidth}px, ${((1 - at.y) / 2) * innerHeight}px) translate(-50%, -100%)`;
}
function toast(text, bad = false) { const t = $("toast"); t.textContent = text; t.classList.toggle("bad", bad); t.hidden = false; clearTimeout(toastAt); toastAt = setTimeout(() => { t.hidden = true; }, 4200); }

/* ---------- maps ---------- */
const chart = new Image(), MAP = { west: -5823.94, north: -3331.71, scale: 5 };
chart.src = `map.webp?v=${DATA}`;
const px = (x, z) => [(x - MAP.west) / MAP.scale, (z - MAP.north) / MAP.scale];
function trail(g, k) {
  if (!way) return;
  g.beginPath();
  way.p.forEach(([x, z], i) => { const [a, b] = px(x, z); i ? g.lineTo(a, b) : g.moveTo(a, b); });
  g.lineJoin = g.lineCap = "round";
  g.strokeStyle = "#fff"; g.lineWidth = 7 / k; g.stroke();
  g.strokeStyle = "#1a84f0"; g.lineWidth = 4 / k; g.stroke();
}
function mini(me) {
  const c = $("mini"), g = c.getContext("2d"), s = c.width, yaw = walk ? look.yaw : bike.yaw, k = s / 96, [x, y] = px(me.x, me.z);
  g.save();
  g.fillStyle = "#14222e"; g.fillRect(0, 0, s, s);
  g.translate(s / 2, s * 0.6); g.rotate(yaw); g.scale(k, k); g.translate(-x, -y);
  if (chart.complete && chart.naturalWidth) g.drawImage(chart, x - 95, y - 95, 190, 190, x - 95, y - 95, 190, 190);
  trail(g, k);
  for (const p of places) { if (p.kind === "Street") break; const [a, b] = px(p.x, p.z); if (Math.hypot(a - x, b - y) > 88) continue; g.fillStyle = book.seen[p.name] ? "#2fb98a" : "#f6c21c"; g.beginPath(); g.arc(a, b, 5 / k, 0, 7); g.fill(); }
  if (target) { const [a, b] = px(target.x, target.z); g.fillStyle = "#1269c7"; g.beginPath(); g.arc(a, b, 9 / k, 0, 7); g.fill(); }
  g.restore();
  g.save(); g.translate(s / 2, s * 0.6); g.fillStyle = "#10233a"; g.strokeStyle = "#fff"; g.lineWidth = 3; g.beginPath(); g.moveTo(0, -15); g.lineTo(11, 12); g.lineTo(0, 6); g.lineTo(-11, 12); g.closePath(); g.stroke(); g.fill(); g.restore();
}
const big = { x: 0, y: 0, k: 1, pick: null };
function paper() {
  const c = $("chart"), g = c.getContext("2d"), r = c.getBoundingClientRect(), d = Math.min(2, devicePixelRatio);
  if (!r.width) return;
  if (c.width !== Math.round(r.width * d)) { c.width = Math.round(r.width * d); c.height = Math.round(r.height * d); }
  const me = walk ?? bike;
  g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = "#14222e"; g.fillRect(0, 0, c.width, c.height);
  g.setTransform(big.k * d, 0, 0, big.k * d, c.width / 2 - big.x * big.k * d, c.height / 2 - big.y * big.k * d);
  if (chart.complete) g.drawImage(chart, 0, 0);
  trail(g, big.k);
  g.font = `600 ${12.5 / big.k}px system-ui, "Nirmala UI", sans-serif`; g.textBaseline = "middle";
  const shown = [];
  for (const p of places) {
    if (p.kind === "Street") break;
    const [a, b] = px(p.x, p.z), w = (g.measureText(p.name).width + 14 / big.k), box = [a, b - 8 / big.k, a + w, b + 8 / big.k], hit = shown.some((q) => box[0] < q[2] && box[2] > q[0] && box[1] < q[3] && box[3] > q[1]);
    g.fillStyle = book.seen[p.name] ? "#2fb98a" : "#f6c21c"; g.beginPath(); g.arc(a, b, 4.5 / big.k, 0, 7); g.fill(); g.strokeStyle = "#fff"; g.lineWidth = 1.5 / big.k; g.stroke();
    if (hit && p !== big.pick) continue;
    shown.push(box);
    g.lineWidth = 3.5 / big.k; g.strokeStyle = "#0d1822e6"; g.strokeText(p.name, a + 8 / big.k, b); g.fillStyle = "#fff"; g.fillText(p.name, a + 8 / big.k, b);
  }
  if (big.pick) { const [a, b] = px(big.pick.x, big.pick.z); g.strokeStyle = "#1269c7"; g.lineWidth = 3 / big.k; g.beginPath(); g.arc(a, b, 11 / big.k, 0, 7); g.stroke(); }
  const [a, b] = px(me.x, me.z);
  g.save(); g.translate(a, b); g.rotate(-(walk ? look.yaw : bike.yaw)); g.scale(1 / big.k, 1 / big.k); g.fillStyle = "#10233a"; g.strokeStyle = "#fff"; g.lineWidth = 2.5; g.beginPath(); g.moveTo(0, -13); g.lineTo(9, 10); g.lineTo(0, 5); g.lineTo(-9, 10); g.closePath(); g.stroke(); g.fill(); g.restore();
}
function choose(p) {
  big.pick = p;
  $("picked").hidden = !p;
  if (p) { const me = walk ?? bike; $("pickname").textContent = `${p.name}${p.ne ? `  ${p.ne}` : ""}`; $("picknote").textContent = `${p.kind}, ${far(Math.hypot(p.x - me.x, p.z - me.z))} away in a straight line`; [big.x, big.y] = px(p.x, p.z); big.k = Math.max(big.k, 1); }
  paper();
}
function search(text) {
  const q = text.trim().toLowerCase(), list = $("found");
  list.replaceChildren();
  const hits = q ? places.filter((p) => `${p.name} ${p.ne} ${p.more}`.toLowerCase().includes(q)).sort((a, b) => a.name.toLowerCase().indexOf(q) - b.name.toLowerCase().indexOf(q)).slice(0, 8) : [];
  for (const p of hits) { const b = document.createElement("button"); b.textContent = p.name; const s = document.createElement("small"); s.textContent = p.kind; b.append(s); b.onclick = () => { list.replaceChildren(); $("find").value = p.name; choose(p); }; list.append(b); }
}

/* ---------- menus ---------- */
function open_(name) {
  const d = $("sheet");
  for (const s of d.querySelectorAll("section")) s.hidden = s.id !== name;
  for (const b of $("tabs").children) b.setAttribute("aria-current", b.dataset.to === name);
  if (!d.open) d.showModal();
  sound.engine(-1);
  if (name === "map") { const me = walk ?? bike; [big.x, big.y] = px(me.x, me.z); big.k = Math.max(0.6, big.k); choose(null); requestAnimationFrame(paper); }
  if (name === "jobs") jobs();
  if (name === "garage") garage();
}
function shut() { $("sheet").close(); canvas.focus(); }
function row(title, note, button, act, off = false) {
  const li = document.createElement("li"), div = document.createElement("div"), h = document.createElement("h3"), p = document.createElement("p"), b = document.createElement("button");
  h.textContent = title; p.textContent = note; b.textContent = button; b.disabled = off; b.onclick = act;
  div.append(h, p); li.append(div, b);
  return li;
}
function jobs() {
  $("joblist").replaceChildren(...JOBS.map((j) => row(j.title, `${j.from} to ${j.to}. ${j.ask} Rs ${j.pay}${j.hurry ? ", against the clock" : ""}${book.done[j.id] ? `. Done ${book.done[j.id]} time${book.done[j.id] > 1 ? "s" : ""}` : ""}`, errand?.job === j ? "Give up" : "Take it", () => { if (errand?.job === j) { errand = null; aimFor(null); jobs(); } else { begin(j); shut(); } })));
  $("tourlist").replaceChildren(...TOURS.map((j) => row(j.title, `${j.stops.join(", ")}. Rs ${j.pay}`, errand?.job === j ? "Give up" : "Start", () => { if (errand?.job === j) { errand = null; aimFor(null); jobs(); } else { begin(j); shut(); } })));
  $("racelist").replaceChildren(...RACES.map((r) => { const old = store(`ktdt.ride.race.${r.id}`), medal = book.medals[r.id]; return row(r.title, `${r.stops.join(", ")}.${old?.time > 0 ? ` Your best ${clockText(old.time)}${medal ? `, ${medal}` : ""}. Your own ghost rides along.` : " Gold pays Rs 300."}`, race?.race === r ? "Give up" : "Race", () => { if (race?.race === r) { race = null; aimFor(null); jobs(); } else { shut(); enter(r); } }); }));
  const seen = Object.keys(book.seen).length, best = (n) => (book.best[n] ? Math.round(book.best[n]) : 0);
  $("record").textContent = `${seen} of ${LANDMARKS()} places found. ${(book.metres / 1000).toFixed(1)} km ridden. Longest wheelie ${best("Wheelie")} m, longest drift ${best("Drift")} m. ${book.greeted} people greeted, ${book.turned} prayer wheels turned, ${book.lit} lamps lit, ${book.eaten} snacks eaten, ${book.calls} calls answered, ${Object.keys(book.masks).length} of ${MASKS.length} masks found.`;
}
function garage() {
  $("upgrades").replaceChildren(...Object.entries(UPGRADES).map(([k, [t, n]]) => { const c = price(book.tuned[k]); return row(`${t}, level ${book.tuned[k]}`, n, c ? `Rs ${c}` : "Best fitted", () => { if (book.buy(k)) { sound.bell(0.6); save(); garage(); } }, !c || book.money < c); }));
  $("purse").textContent = `You have Rs ${book.money}. This is game money only.`;
}
/* ---------- the telephone ---------- */
/** Somebody calls now and then. The ride goes on while the telephone is open. */
function calling(dt, me) {
  if (errand || race) { call = null; return; }
  ring -= dt;
  if (!call && ring < 0) { call = invent(places, me); ring = 60; if (call) { sound.tone?.(880, 0.06, 0, 0.14); sound.tone?.(1175, 0.06, 0.17, 0.14); sound.tone?.(880, 0.06, 0.4, 0.14); toast(`${call.who} ${call.lift ? "wants a lift" : "has a parcel"}, Rs ${call.pay}. ${touch ? "Open Phone" : "Y takes it, O opens the phone"}`); drawPhone(); } }
  else if (call && ring < 0) { call = null; ring = 25; drawPhone(); }
}
function accept() { if (!call || errand) return; const job = call; call = null; ring = 40; begin(job); drawPhone(); }
function tune() { const names = Object.keys(STATIONS), next = names[names.indexOf(radio.on) + 1] ?? null; radio.play(next ?? radio.on); toast(radio.on ? `Radio: ${STATIONS[radio.on]}` : "Radio off"); drawPhone(); }
function keepPhoto() {
  const c = document.createElement("canvas"), h = 180, w = Math.round((h * innerWidth) / innerHeight); c.width = w; c.height = h;
  c.getContext("2d").drawImage(canvas, 0, 0, w, h);
  const list = store("ktdt.ride.photos") ?? []; list.unshift({ place: place || "On the road", at: Date.now(), url: c.toDataURL("image/jpeg", 0.72) });
  store("ktdt.ride.photos", list.slice(0, 12));
}
function phone(on = $("phone").hidden) { $("phone").hidden = !on; $("ring").setAttribute("aria-expanded", on); drawPhone(); canvas.focus(); }
function drawPhone() {
  $("ring").classList.toggle("calls", !!call);
  if ($("phone").hidden) return;
  const app = (phone.app ??= "calls"), box = $("screen"), add = (tag, text, cls) => { const e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; box.append(e); return e; }, press = (text, act, cls) => { const b = add("button", text, cls); b.onclick = () => { act(); canvas.focus(); }; return b; };
  for (const b of $("apps").children) b.setAttribute("aria-current", b.dataset.app === app);
  box.replaceChildren();
  if (app === "calls") {
    if (errand) { add("h3", errand.job.title); add("p", `${errand.leg || errand.job.stops ? "Ride to" : "First go to"} ${errand.goal.name}.`); press("Give up", () => { errand = null; aimFor(null); drawPhone(); }, "no"); }
    else if (call) { add("h3", call.who); add("p", call.ask, "said"); add("p", `Rs ${call.pay}${call.hurry ? ", against the clock" : ""}`); press("I am coming", accept, "yes"); press("Not now", () => { call = null; ring = 15; drawPhone(); }); }
    else { add("h3", "No calls"); add("p", "Somebody will ring soon for a lift or a parcel. Keep riding."); press("Find work now", () => { ring = -1; calling(0, walk ?? bike); drawPhone(); }, "yes"); }
  } else if (app === "radio") {
    add("h3", radio.on ? STATIONS[radio.on] : "Radio");
    for (const [k, name] of Object.entries(STATIONS)) press(radio.on === k ? `Stop ${name}` : name, () => { radio.play(k); drawPhone(); }, radio.on === k ? "yes" : "");
    add("p", "Made by this page while it plays. No recordings.");
  } else if (app === "masks") {
    const n = Object.keys(book.masks).length;
    add("h3", `Masks, ${n} of ${MASKS.length}`); add("p", lively.heat ? `${lively.heat}. One is near you.` : `Twelve Lakhe masks are hidden in the valley. Each pays Rs 100, the last Rs ${PRIZE}.`);
    const list = add("ol"); for (const m of MASKS) { const li = document.createElement("li"); li.textContent = book.masks[m.id] ? `Found at ${m.place}` : m.clue; if (book.masks[m.id]) li.className = "got"; list.append(li); }
  } else {
    const list = store("ktdt.ride.photos") ?? [];
    add("h3", "Photos"); if (!list.length) add("p", "Save a picture with C and it stays here, on this device only.");
    for (const p of list) { const f = add("figure"), i = document.createElement("img"), c = document.createElement("figcaption"); i.src = p.url; i.alt = `Picture at ${p.place}`; c.textContent = p.place; f.append(i, c); }
    press("Take a picture", () => { phone(false); snap("photo"); }, "yes");
  }
}
const choices = {
  bike: Object.entries(BIKES).map(([k, b]) => [k, b.name, b.note]), rider: [[0, "He rides", ""], [1, "She rides", ""]], view: [["behind", "Behind the bike", ""], ["eyes", "Rider's eyes", ""]],
  hour: [...Object.entries(HOURS).map(([k, h]) => [k, h.label, ""]), ["passing", "Day passes", ""]], rain: [[false, "Dry", ""], [true, "Rain", ""]], steer: [["buttons", "Left and right buttons", ""], ["stick", "Round stick", ""]],
};
function pickers() {
  for (const box of document.querySelectorAll("[data-pick]")) {
    const key = box.dataset.pick;
    box.replaceChildren(...choices[key].map(([v, label, note]) => {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = label; b.setAttribute("aria-pressed", set[key] === v);
      if (note) { const s = document.createElement("small"); s.textContent = note; b.append(s); }
      if (["bike", "rider", "hour"].includes(key)) { b.className = "card"; b.style.backgroundImage = `url(cards/${key}-${v}.webp)`; }
      b.onclick = () => { change(key, v); };
      return b;
    }));
  }
  document.body.dataset.steer = set.steer;
}
function change(key, v) {
  set[key] = v;
  if (!ready) { pickers(); save(); return; }
  if (key === "bike") { bike.kind = v; dress(); }
  if (key === "hour") { now_ = null; light.lit = undefined; }
  if (key === "hour" || key === "rain") light();
  pickers(); save();
}
function jump(p) {
  const at = spot(p);
  if (walk) mount(true);
  bike.reset(); Object.assign(bike, { x: at.x, z: at.z, yaw: at.yaw }); bike.down = 0;
  view.yaw = bike.yaw; lift = level = bridged(at.x, at.z, at.yaw); traffic.cars = []; clockFresh(); look.yaw = look.pitch = 0;
  if (way) aimFor(target);
  close.at = [1e9, 1e9];
  return settled();
}
/** A short pause while a place that was jumped to arrives. */
async function settled() {
  const at = [bike.x, bike.z], need = Object.entries(SQUARES).find(([, [x, z]]) => Math.hypot(x - at[0], z - at[1]) < 260)?.[0], t0 = performance.now();
  $("wait").hidden = false;
  const done = () => { const t = tiles.get(tileAt(...at)); return (t?.detail === 1 || t?.empty) && (!need || squares.get(need)?.world); };
  while (!done() && performance.now() - t0 < 25000) await new Promise((r) => setTimeout(r, 100));
  for (let i = 1; i < 300 && blocked(bike.x, bike.z, 0.5); i++) { const a = i * 2.4, r = 0.5 * Math.sqrt(i); bike.x = at[0] + Math.cos(a) * r; bike.z = at[1] + Math.sin(a) * r; }
  view.yaw = bike.yaw; lift = level = bridged(bike.x, bike.z, bike.yaw); traffic.cars = []; clockFresh();
  $("wait").hidden = true;
}
const clockFresh = () => { clock = 0; pace.at = 0; bubble = null; bumped = 0; };
function mount(on) {
  if (on) { if (!walk) return; walk = null; look.yaw = look.pitch = 0; view.yaw = bike.yaw; }
  else {
    if (walk || Math.abs(bike.speed) > 1.5) { if (!walk) toast("Stop first, then get off."); return; }
    bike.reset();
    const side = [1, -1].map((s) => [bike.x + Math.cos(bike.yaw) * 0.95 * s + Math.sin(bike.yaw) * 1.2, bike.z - Math.sin(bike.yaw) * 0.95 * s + Math.cos(bike.yaw) * 1.2]).find(([x, z]) => !blocked(x, z, 0.28)) ?? [bike.x, bike.z];
    walk = { x: side[0], z: side[1], yaw: bike.yaw, pace: 0, stride: 0 };
    look.yaw = bike.yaw; look.pitch = -0.05;
    sound.engine(-1);
  }
  $("off").textContent = walk ? "Get on" : "Get off";
  document.body.dataset.foot = walk ? 1 : 0;
}
function horn() {
  sound.horn();
  const me = walk ?? bike;
  for (const q of crowd.people) { const d = Math.hypot(q.x - me.x, q.z - me.z); if (d < 16 && d > 1) { const s = Math.atan2(me.x - q.x, me.z - q.z); if (q.kind === "stand") q.yaw = s + Math.PI; if (Math.random() < 0.12) speak(q, SHOUT); } }
  for (const s of squares.values()) if (s.flock && Math.hypot(s.x - me.x, s.z - me.z) < 200) s.flock.step(0.001, me.x - s.x, me.z - s.z);
}
function snap(kind) {
  photo = kind;
  document.body.dataset.photo = kind ? 1 : 0;
  look.yaw = kind === "selfie" ? 0.25 : 0.6; look.pitch = 0.12;
  if (!kind) { look.yaw = walk ? walk.yaw : 0; look.pitch = 0; }
}
function play() {
  playing = true;
  document.body.dataset.playing = 1;
  $("gate").hidden = true;
  $("hud").hidden = false;
  sound.wake(); sound.place("tridevi");
  view.yaw = bike.yaw; lift = level = bridged(bike.x, bike.z, bike.yaw);
  clockFresh();
  if (!asked.has("play") && !matchMedia("(prefers-reduced-motion: reduce)").matches) { intro = 1; document.body.dataset.intro = 1; $("town").textContent = $("where").value || "Kathmandu"; $("title").hidden = false; }
  $("money").textContent = `Rs ${book.money}`;
  if (!store("ktdt.ride.told")) { toast(touch ? "Hold Go to ride. Left and right steer." : "W goes, A and D steer, S brakes. M opens the map."); store("ktdt.ride.told", 1); }
  canvas.focus();
}

/* ---------- input ---------- */
/** Hands free, namaste or standing, while rolling. The same key again takes the bars. */
function strike(k) {
  if (walk) return;
  if (Math.abs(bike.speed) < 3) { toast("Ride a little faster first."); return; }
  bike.pose = bike.pose === k ? null : k;
}
const PRESS = {
  Digit1: () => strike("free"), Digit2: () => strike("namaste"), Digit3: () => strike("stand"), KeyM: () => open_("map"), KeyJ: () => open_("jobs"), KeyG: () => open_("garage"), KeyP: () => open_("options"), Escape: () => open_("options"), KeyE: () => mount(!!walk && Math.hypot(walk.x - bike.x, walk.z - bike.z) < 400), KeyN: () => doing?.[1](), KeyH: horn, KeyV: () => change("view", set.view === "eyes" ? "behind" : "eyes"), KeyC: () => snap("photo"), KeyX: () => snap("selfie"), KeyO: () => phone(), KeyR: () => tune(), KeyY: () => accept() };
addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey || !playing || $("sheet").open) { if (e.code === "KeyM" && $("sheet").open && e.target.tagName !== "INPUT") shut(); return; }
  sound.wake();
  if (photo) { if (e.code === "Enter") photo = "save"; else if (!/^Arrow/.test(e.code)) snap(false); e.preventDefault(); return; }
  if (PRESS[e.code] && !e.repeat) { PRESS[e.code](); e.preventDefault(); return; }
  if (e.target.tagName === "BUTTON" && (e.code === "Space" || e.code === "Enter")) { if (e.code === "Space") { e.target.blur(); e.preventDefault(); } else return; }
  keys.add(e.code);
  if (/^Arrow|^Space$/.test(e.code)) e.preventDefault();
});
addEventListener("keyup", (e) => keys.delete(e.code));
addEventListener("blur", () => keys.clear());
let finger = null;
canvas.addEventListener("pointerdown", (e) => { finger = e.pointerId; canvas.setPointerCapture(finger); sound.wake(); });
canvas.addEventListener("pointermove", (e) => { if (e.pointerId !== finger) return; look.yaw += e.movementX * 0.0034 * (walk ? -1 : 1); look.pitch = clamp(look.pitch + e.movementY * 0.003 * (walk ? -1 : 1), -0.9, 0.7); look.idle = 0; });
for (const t of ["pointerup", "pointercancel"]) canvas.addEventListener(t, () => { finger = null; });
for (const b of document.querySelectorAll("[data-key]")) {
  b.addEventListener("pointerdown", (e) => { keys.add(b.dataset.key); b.setPointerCapture(e.pointerId); sound.wake(); e.preventDefault(); });
  for (const t of ["pointerup", "pointercancel", "lostpointercapture"]) b.addEventListener(t, () => keys.delete(b.dataset.key));
}
{ const s = $("stick"), knob = s.firstElementChild, move = (e) => { const r = s.getBoundingClientRect(); let x = ((e.clientX - r.left) / r.width) * 2 - 1, y = ((e.clientY - r.top) / r.height) * 2 - 1; const l = Math.max(1, Math.hypot(x, y)); stick.x = x / l; stick.y = y / l; knob.style.transform = `translate(${stick.x * 34}px, ${stick.y * 34}px)`; };
  s.addEventListener("pointerdown", (e) => { s.setPointerCapture(e.pointerId); move(e); }); s.addEventListener("pointermove", (e) => { if (e.buttons) move(e); }); for (const t of ["pointerup", "pointercancel"]) s.addEventListener(t, () => { stick.x = stick.y = 0; knob.style.transform = ""; }); }
$("horn").onclick = horn;
$("ring").onclick = () => phone();
$("title").onclick = skip;
for (const b of $("apps").children) b.onclick = () => { phone.app = b.dataset.app; drawPhone(); };
$("pose").onclick = () => { const k = Object.keys(POSES), i = k.indexOf(bike.pose); i === k.length - 1 ? (bike.pose = null) : strike(k[i + 1]); };
$("act").onclick = () => { doing?.[1](); canvas.focus(); };
$("off").onclick = () => { mount(!!walk); canvas.focus(); };
$("mini").onclick = () => open_("map");
$("menu").onclick = () => open_("options");
$("camera").onclick = () => snap("photo");
$("snap").onclick = () => { photo = "save"; };
$("self").onclick = () => snap(photo === "selfie" ? "photo" : "selfie");
$("unsnap").onclick = () => snap(false);
for (const b of $("tabs").children) b.onclick = () => open_(b.dataset.to);
$("close").onclick = shut;
$("sheet").addEventListener("close", () => canvas.focus());
$("find").oninput = (e) => search(e.target.value);
$("lead").onclick = () => { const p = big.pick; errand = null; aimFor({ ...p }); shut(); };
$("go-now").onclick = () => { jump(big.pick); shut(); };
$("mute").onclick = () => { $("mute").textContent = sound.toggle() ? "Sound is on" : "Sound is off"; };
{ const c = $("chart"); let moved = 0;
  c.addEventListener("pointerdown", (e) => { c.setPointerCapture(e.pointerId); moved = 0; });
  c.addEventListener("pointermove", (e) => { if (!e.buttons) return; moved += Math.abs(e.movementX) + Math.abs(e.movementY); big.x -= e.movementX / big.k; big.y -= e.movementY / big.k; paper(); });
  c.addEventListener("pointerup", (e) => {
    if (moved > 6) return;
    const r = c.getBoundingClientRect(), x = big.x + (e.clientX - r.left - r.width / 2) / big.k, y = big.y + (e.clientY - r.top - r.height / 2) / big.k;
    let best = null, least = 16 / big.k;
    for (const p of places) { if (p.kind === "Street") break; const [a, b] = px(p.x, p.z), d = Math.hypot(a - x, b - y); if (d < least) { least = d; best = p; } }
    const wx = MAP.west + x * MAP.scale, wz = MAP.north + y * MAP.scale;
    choose(best ?? { name: roads.street(wx, wz) || "Dropped pin", ne: "", kind: "Pin", x: wx, z: wz });
  });
  c.addEventListener("wheel", (e) => { e.preventDefault(); big.k = clamp(big.k * Math.exp(-e.deltaY * 0.0016), 0.25, 5); paper(); }, { passive: false });
  $("zoom-in").onclick = () => { big.k = Math.min(5, big.k * 1.5); paper(); }; $("zoom-out").onclick = () => { big.k = Math.max(0.25, big.k / 1.5); paper(); };
}
$("start").onclick = play;
$("where").onchange = (e) => { set.start = e.target.value; save(); if (ready) { jump(places.find((p) => p.name === set.start)); } };
pickers();
load().then(() => {
  const list = places.filter((p) => p.kind !== "Street").sort((a, b) => a.name.localeCompare(b.name)), sel = $("where");
  sel.replaceChildren(...list.map((p) => { const o = document.createElement("option"); o.textContent = p.name; return o; }));
  sel.value = asked.get("place") ?? set.start;
  $("loading").hidden = true;
  $("start").disabled = false;
  if (asked.has("play")) play();
}).catch((e) => { console.error(e); $("progress").hidden = true; $("status").textContent = renderer ? e.message : "This browser cannot draw 3D graphics here. Turn on hardware acceleration, or try Chrome, Edge or Firefox on a computer."; });
// For checks.
globalThis.ktdtRide = { phone, accept, tune, MASKS, between, set intro(v) { intro = v; }, get intro() { return intro; }, set time(v) { time = v; now_ = null; }, set call(v) { call = v; }, invent: () => invent(places, walk ?? bike), radio, get animals() { return animals; }, blocked, play, jump, change, mount, snap, begin, aimFor, open: open_, shut, keys, JOBS, TOURS, RACES, enter, get state() { return { race, hero, bike, walk, errand, way, along, book, set, ratio, slow, tiles, squares, traffic, crowd, places, renderer, camera, close, place, scene, trees, kit }; }, frame: (ms = 16) => { byHand = true; tick(last + ms); }, go: () => { byHand = false; last = performance.now(); } };

/* ---------- on the device ---------- */
if ("serviceWorker" in navigator && isSecureContext) navigator.serviceWorker.register("sw.js").then(() => navigator.serviceWorker.ready).then((r) => r.active?.postMessage({ data: DATA })).catch(() => {});
let invite = null;
addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); invite = e; $("install").hidden = false; });
addEventListener("appinstalled", () => { $("install").hidden = true; });
$("install").onclick = async () => { await invite?.prompt(); invite = null; $("install").hidden = true; };
$("keep").onclick = async () => {
  const b = $("keep"), note = $("kept");
  if (!navigator.serviceWorker?.controller) { note.textContent = "Open this page once more, then try again."; return; }
  b.disabled = true;
  const list = [...tile.ids.map((i) => `tiles/${i}.bin.gz?v=${DATA}`), ...performance.getEntriesByType("resource").map((e) => e.name).filter((n) => n.startsWith(location.origin) && !n.includes("/tiles/"))];
  for (const key of Object.keys(SQUARES)) list.push(`../street/${key}.kts.gz?v=${DATA}`);
  list.push("./");
  let done = 0, failed = 0;
  await Promise.all([0, 1, 2, 3, 4, 5].map(async () => { while (list.length) { try { const r = await fetch(list.pop()); if (!r.ok) failed++; await r.arrayBuffer(); } catch { failed++; } done++; if (done % 10 === 0) note.textContent = `Keeping the valley: ${done} files, ${list.length} to go`; } }));
  note.textContent = failed ? `${failed} files did not arrive. Check the connection and try again.` : "The whole valley is on this device. You can ride without a connection.";
  b.disabled = !failed;
};
