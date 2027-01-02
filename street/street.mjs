// Draws the places written by Core120Export.cs (KTS1 files): the Unity models with simpler lighting.
import * as THREE from "three";
import { Crowd, Flock, Ride, Traffic, gap } from "./life.mjs";
import { Sound } from "./sound.mjs";

const PLACES = {
  basantapur: { title: "Basantapur", note: "Kathmandu Durbar Square", at: [20, 62], yaw: 20, wander: 42 },
  patan: { title: "Patan", note: "Patan Durbar Square", at: [-8, 55], yaw: 25, wander: 38 },
  boudha: { title: "Boudhanath", note: "Walk the kora, turn the wheels", at: [-55, -21], yaw: 100, tilt: 0.16, wander: 14 },
  swayambhu: { title: "Swayambhu", note: "The stupa on the hill", at: [17, -16], yaw: 228, tilt: 0.2, wander: 10 },
  tridevi: { title: "Main road", note: "Ride among traffic", at: [-6, 20], yaw: 12, wander: 0 },
};
const LINES = ["नमस्ते!", "नमस्कार!", "नमस्ते, कता जाने?", "चिया खानु भयो?", "स्वागत छ!", "आज मौसम राम्रो छ!"];
const HELP = "Drag to look. W A S D or arrow keys to walk, Shift to run. N to greet, R to ride.";
const $ = (id) => document.getElementById(id);
const canvas = $("view");
let renderer, scene, camera, sun, sky, hemi, place, data, evening = false, yaw = 0, pitch = 0, last = 0, stride = 0, tiny = false;
const keys = new Set(), glowing = [];
const sound = new Sound();
let cast, life, ride = null, doing = null, said = null, honked = -9, heldFor = 0, tally = { greeted: 0, turned: 0, lit: 0 };
try { Object.assign(tally, JSON.parse(localStorage.getItem("ktdt.street") ?? "{}")); } catch { /* private mode */ }

function start() {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  tiny = matchMedia("(pointer: coarse)").matches;
  renderer.setPixelRatio(Math.min(devicePixelRatio, tiny ? 1.25 : 1.75));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(64, 1, 0.08, 6000);
  camera.rotation.order = "YXZ";
  sun = new THREE.DirectionalLight(0xffffff, 3);
  sun.castShadow = true;
  sun.shadow.mapSize.set(tiny ? 1024 : 3072, tiny ? 1024 : 3072);
  Object.assign(sun.shadow.camera, { left: -75, right: 75, top: 75, bottom: -75, near: 1, far: 420 });
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.06;
  hemi = new THREE.HemisphereLight(0xffffff, 0xffffff, 1);
  sky = new THREE.Mesh(new THREE.SphereGeometry(5000, 48, 24), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: { zenith: { value: new THREE.Color() }, facing: { value: new THREE.Color() }, behind: { value: new THREE.Color() },
      halo: { value: new THREE.Color() }, way: { value: new THREE.Vector3() }, cover: { value: 0.5 } },
    vertexShader: "varying vec3 d; void main(){ d = position; gl_Position = projectionMatrix * vec4(mat3(modelViewMatrix) * position, 1.); gl_Position.z = gl_Position.w * .99999; }",
    fragmentShader: `varying vec3 d; uniform vec3 zenith, facing, behind, halo, way; uniform float cover;
      float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);
        return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y); }
      float cloud(vec2 p){ float s = 0., a = .5; for(int i = 0; i < 5; i++){ s += a * noise(p); p = p * 2.03 + 17.; a *= .5; } return s; }
      void main(){ vec3 n = normalize(d); float up = max(n.y, 0.);
        float near = .5 + .5 * dot(normalize(n.xz + 1e-5), normalize(way.xz));
        vec3 rim = mix(behind, facing, near * near), c = mix(zenith, rim, pow(1. - up, 4.2));
        float angle = acos(clamp(dot(n, normalize(way)), -1., 1.)); c += halo * exp(-angle * 3.6) * .5;
        if(n.y > .02){ vec2 p = n.xz / (n.y + .12) * 1.15; float k = smoothstep(cover, cover + .26, cloud(p + 3.)) * smoothstep(.02, .16, n.y);
          c = mix(c, rim * 1.25 + halo * .22 * near, k * .82); }
        gl_FragColor = vec4(c, 1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  }));
  sky.frustumCulled = false;
  sky.renderOrder = -1;
  scene.add(hemi, sun, sun.target, sky);
  scene.fog = new THREE.Fog(0xffffff, 60, 900);
  renderer.setAnimationLoop(tick);
}

function light() {
  const u = sky.material.uniforms;
  const angle = evening ? [-1.0, 0.13, 0.36] : [0.62, 0.72, 0.42];
  sun.userData.way = new THREE.Vector3(...angle).normalize();
  u.way.value.copy(sun.userData.way);
  const set = (key, day, dusk) => u[key].value.setRGB(...(evening ? dusk : day), THREE.LinearSRGBColorSpace);
  set("zenith", [0.16, 0.34, 0.74], [0.07, 0.12, 0.34]);
  set("facing", [0.86, 0.9, 0.94], [1.15, 0.46, 0.17]);
  set("behind", [0.62, 0.74, 0.9], [0.42, 0.29, 0.44]);
  set("halo", [0.5, 0.46, 0.38], [1.25, 0.5, 0.16]);
  u.cover.value = evening ? 0.47 : 0.52;
  sun.color.set(evening ? 0xff8a4a : 0xfff1dc);
  sun.intensity = evening ? 2.3 : 3.9;
  hemi.color.set(evening ? 0xa9a6dc : 0xe6eeff);
  hemi.groundColor.set(evening ? 0x94705f : 0xc9b095);
  hemi.intensity = evening ? 2.7 : 3.1;
  scene.fog.color.set(evening ? 0x9a6a62 : 0xc4cdd4);
  renderer.toneMappingExposure = evening ? 1.02 : 0.92;
  for (const m of glowing) m.emissiveIntensity = evening ? m.userData.glow : 0;
  if (data?.glow) data.glow.visible = evening;
  $("time").textContent = evening ? "Morning" : "Evening";
}

async function unpack(url, tell) {
  const reply = await fetch(url);
  if (!reply.ok) throw new Error(`The place could not be downloaded (${reply.status}). Try again.`);
  const size = +reply.headers.get("content-length") || 9e6;
  let got = 0;
  const count = new TransformStream({ transform(part, out) { got += part.length; tell(Math.min(1, got / size)); out.enqueue(part); } });
  return new Response(reply.body.pipeThrough(count).pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
}

async function open(key) {
  const loader = new THREE.TextureLoader(), images = new Map();
  const picture = (name, clamp) => {
    if (!images.has(name)) {
      images.set(name, new Promise((done) => loader.load(`art/${name}.webp`, (t) => {
        t.colorSpace = THREE.SRGBColorSpace;
        t.wrapS = t.wrapT = clamp ? THREE.ClampToEdgeWrapping : THREE.RepeatWrapping;
        t.anisotropy = tiny ? 4 : 8;
        done(t);
      }, undefined, () => done(null))));
    }
    return images.get(name);
  };
  const buffer = await unpack(`${key}.kts.gz`, (f) => { $("progress").value = f * 0.8; });
  const view = new DataView(buffer), long = view.getInt32(4, true);
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 8, long)));
  const base = Math.ceil((8 + long) / 4) * 4;
  const slice = (Type, [at, n]) => new Type(buffer, base + at, n);
  let done = 0;
  const paints = await Promise.all(head.materials.map(async (m) => {
    const map = m.map ? await picture(m.map, m.clamp) : null;
    $("progress").value = 0.8 + 0.2 * ++done / head.materials.length;
    const out = new THREE.MeshStandardMaterial({ map, roughness: 1 - 0.72 * m.smooth, metalness: 0, side: THREE.DoubleSide, alphaTest: m.cut });
    out.color.setRGB(...m.color, THREE.SRGBColorSpace);
    if (/^(front\d+|shops)$/.test(m.map)) {
      out.emissiveMap = m.map === "shops" ? map : await picture(`${m.map}_e`);
      out.emissive.set(m.map === "shops" ? 0xffc080 : 0xffcf98);
      out.userData.glow = m.map === "shops" ? 0.75 : 1.5;
      if (out.emissiveMap) glowing.push(out);
    }
    return out;
  }));
  const shape = (p) => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(slice(Float32Array, p.p), 3));
    g.setAttribute("normal", new THREE.InterleavedBufferAttribute(new THREE.InterleavedBuffer(slice(Int8Array, p.n), 4), 3, 0, true));
    g.setAttribute("uv", new THREE.BufferAttribute(slice(Float32Array, p.uv), 2));
    g.setIndex(new THREE.BufferAttribute(slice(Uint32Array, p.i), 1));
    return g;
  };
  const world = new THREE.Group();
  const stone = await picture(head.kora ? "paving" : "asphalt");
  for (const m of head.meshes) {
    const mesh = new THREE.Mesh(shape(m), paints[m.m]);
    // The land comes from a wide aerial colour map. Close to the visitor it gets the grain of stone or asphalt.
    mesh.geometry.computeBoundingSphere();
    if (mesh.geometry.boundingSphere.radius > head.reach * 1.3 && head.materials[m.m].map.startsWith(`${key}_t`)) grain(mesh.material, stone, head.kora ? 76 : 1e4);
    mesh.castShadow = mesh.receiveShadow = true;
    world.add(mesh);
  }
  const spot = new THREE.Object3D();
  const walls = slice(Uint8Array, head.walls), roads = slice(Uint8Array, head.roads), birds = [];
  let feathers;
  const cell = (x, z) => Math.floor((z + head.reach) * 2) * head.cells + Math.floor((x + head.reach) * 2);
  const fill = (x, z, r) => {
    for (let a = -r; a <= r; a += 0.4) for (let b = -r; b <= r; b += 0.4) {
      if (a * a + b * b > r * r || Math.abs(x + a) >= head.reach || Math.abs(z + b) >= head.reach) continue;
      const k = cell(x + a, z + b);
      walls[k >> 3] |= 1 << (k & 7);
    }
  };
  for (const model of head.models) {
    const at = slice(Float32Array, model.at), n = at.length / 7;
    if (model.kind === 21) {
      for (let i = 0; i < n; i++) birds.push([at[7 * i], at[7 * i + 1], at[7 * i + 2], at[7 * i + 3], at[7 * i + 4]]);
      feathers ??= model.parts;
      continue;
    }
    // Stalls, carts and parked vehicles block the way; the files only hold walls of houses and temples.
    const wide = { 8: 1.15, 9: 1.1, 10: 0.6, 11: 1, 12: 0.8, 13: 0.7, 14: 0.7, 15: 0.7, 20: 0.9 }[model.kind] ?? (model.kind < 6 ? 0.35 : 0);
    if (wide) for (let i = 0; i < n; i++) fill(at[7 * i], at[7 * i + 2], wide);
    for (const part of model.parts) {
      const many = new THREE.InstancedMesh(shape(part), paints[part.m], n);
      for (let i = 0; i < n; i++) {
        spot.position.set(at[7 * i], at[7 * i + 1], at[7 * i + 2]);
        spot.rotation.y = at[7 * i + 3];
        spot.scale.set(at[7 * i + 4], at[7 * i + 5], at[7 * i + 6]);
        spot.updateMatrix();
        many.setMatrixAt(i, spot.matrix);
      }
      many.receiveShadow = true;
      many.castShadow = n < 160; // small repeated parts would double the work for little gain
      many.computeBoundingSphere();
      world.add(many);
    }
  }
  // Traffic: one instanced mesh for each vehicle type, colour and material.
  const fleet = head.fleet.map((looks) => looks.map((parts) => parts.map((part) => {
    const many = new THREE.InstancedMesh(shape(part), paints[part.m], 70);
    many.count = 0;
    many.castShadow = many.receiveShadow = true;
    many.frustumCulled = false;
    world.add(many);
    return many;
  })));
  const ways = head.ways.map(([type, id, from, at]) => ({ type, look: id % 4, from, at: slice(Float32Array, at) }));
  const out = { world, fleet, traffic: new Traffic(ways, head.seconds), paints, head, ground: slice(Float32Array, head.ground), walls, roads, cell };
  if (feathers && birds.length) {
    out.flock = new Flock(birds);
    out.feathers = feathers.map((part) => {
      const many = new THREE.InstancedMesh(shape(part), paints[part.m], birds.length);
      many.frustumCulled = false;
      many.castShadow = true;
      world.add(many);
      return many;
    });
  }
  const turning = (list, geometry, material, kind) => {
    const many = new kind(geometry, material, list.length);
    world.add(many);
    return many;
  };
  if (head.wheels.length) {
    const drum = new THREE.LatheGeometry([[0, -0.44], [0.05, -0.44], [0.05, -0.31], [0.17, -0.31], [0.187, -0.29], [0.187, -0.22], [0.16, -0.215], [0.16, 0.215], [0.187, 0.22], [0.187, 0.29], [0.17, 0.31], [0.05, 0.37], [0.03, 0.48], [0, 0.48]].map(([x, y]) => new THREE.Vector2(x, y)), 22);
    const gold = new THREE.MeshStandardMaterial({ color: 0xb9812f, roughness: 0.42, metalness: 0.35 });
    const body = new THREE.CylinderGeometry(0.176, 0.176, 0.44, 22, 1, true);
    const words = new THREE.MeshStandardMaterial({ map: mantra(), roughness: 0.5 });
    out.wheels = { list: head.wheels.map(([x, y, z]) => ({ x, y, z, turn: x * 7 + z, speed: 0 })), parts: [turning(head.wheels, drum, gold, THREE.InstancedMesh), turning(head.wheels, body, words, THREE.InstancedMesh)] };
    paints.push(gold, words);
  }
  if (head.lamps.length) {
    const cup = turning(head.lamps, new THREE.CylinderGeometry(0.06, 0.04, 0.06, 10), new THREE.MeshStandardMaterial({ color: 0xc08a34, roughness: 0.4, metalness: 0.3 }), THREE.InstancedMesh);
    const flame = turning(head.lamps, new THREE.ConeGeometry(0.017, 0.085, 7), new THREE.MeshBasicMaterial({ color: new THREE.Color(3.2, 1.7, 0.5) }), THREE.InstancedMesh);
    const mid = head.lamps.reduce((a, l) => a.map((v, i) => v + l[i] / head.lamps.length), [0, 0, 0]);
    out.lamps = { list: head.lamps.map(([x, y, z, lit]) => ({ x, y, z, lit: !!lit })), cup, flame };
    out.glow = new THREE.PointLight(0xff9a48, 14, 11, 1.8);
    out.glow.position.set(mid[0], mid[1] + 0.5, mid[2]);
    out.glow.visible = evening;
    world.add(out.glow);
    paints.push(cup.material, flame.material);
    head.lamps.forEach(([x, y, z], i) => { spot.rotation.y = 0; spot.scale.setScalar(1); spot.position.set(x, y + 0.03, z); spot.updateMatrix(); cup.setMatrixAt(i, spot.matrix); });
    fill(mid[0], mid[2], 0.9);
  }
  return out;
}

function grain(material, map, reach) {
  material.onBeforeCompile = (shader) => {
    shader.uniforms.stone = { value: map };
    shader.vertexShader = shader.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 floorAt;").replace("#include <begin_vertex>", "#include <begin_vertex>\nfloorAt = position;");
    shader.fragmentShader = shader.fragmentShader.replace("#include <common>", "#include <common>\nvarying vec3 floorAt; uniform sampler2D stone;")
      .replace("#include <map_fragment>", `#include <map_fragment>
        float closeBy = (1. - smoothstep(60., 130., length(floorAt - cameraPosition))) * (1. - smoothstep(${reach - 8}., ${reach}., length(floorAt.xz)));
        vec3 rock = texture2D(stone, floorAt.xz / 4.2).rgb;
        diffuseColor.rgb *= mix(vec3(1.), rock / max(.05, textureLod(stone, vec2(.5), 9.).g) * vec3(1., .97, .92), closeBy * .8);`);
  };
  material.customProgramCacheKey = () => `grain${reach}`;
}

// Gold lettering for the prayer wheels: om mani padme hum.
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
  t.anisotropy = 4;
  return t;
}

// The animated people: one draw call for each of twelve figures, joints moved on the graphics card.
async function people() {
  if (cast) return cast;
  const reply = await fetch("people.ktp.gz");
  if (!reply.ok) throw new Error(`The people could not be downloaded (${reply.status}). Try again.`);
  const buffer = await new Response(reply.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
  const long = new DataView(buffer).getInt32(4, true), base = Math.ceil((8 + long) / 4) * 4;
  const slice = (Type, [at, n]) => new Type(buffer, base + at, n);
  const loader = new THREE.TextureLoader(), room = tiny ? 14 : 36;
  cast = await Promise.all(JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 8, long))).people.map(async (who) => {
    const map = await loader.loadAsync(`art/${who.name}.webp`);
    map.colorSpace = THREE.SRGBColorSpace;
    map.anisotropy = 4;
    const moves = new THREE.DataTexture(slice(Uint16Array, who.move), who.joints * 3, who.rows, THREE.RGBAFormat, THREE.HalfFloatType);
    moves.needsUpdate = true;
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(slice(Float32Array, who.p), 3));
    g.setAttribute("normal", new THREE.InterleavedBufferAttribute(new THREE.InterleavedBuffer(slice(Int8Array, who.n), 4), 3, 0, true));
    g.setAttribute("uv", new THREE.BufferAttribute(slice(Float32Array, who.uv), 2));
    g.setAttribute("bone", new THREE.BufferAttribute(slice(Uint8Array, who.bone), 4));
    g.setAttribute("weight", new THREE.BufferAttribute(slice(Uint8Array, who.weight), 4, true));
    g.setIndex(new THREE.BufferAttribute(slice(Uint16Array, who.i), 1));
    const beat = new THREE.InstancedBufferAttribute(new Float32Array(room * 3), 3);
    g.setAttribute("beat", beat);
    const move = (lit) => (shader) => {
      shader.uniforms.moves = { value: moves };
      shader.vertexShader = shader.vertexShader.replace("#include <common>", `#include <common>
        attribute vec4 bone; attribute vec4 weight; attribute vec3 beat; uniform highp sampler2D moves;
        mat3x4 jointAt(float j, float row) { int x = int(j + .5) * 3, y = int(row + .5);
          return mat3x4(texelFetch(moves, ivec2(x, y), 0), texelFetch(moves, ivec2(x + 1, y), 0), texelFetch(moves, ivec2(x + 2, y), 0)); }
        mat3x4 pose() { mat3x4 m = mat3x4(0.);
          for (int i = 0; i < 4; i++) if (weight[i] > .004) m += weight[i] * (jointAt(bone[i], beat.x) * (1. - beat.z) + jointAt(bone[i], beat.y) * beat.z);
          return m; }`)
        .replace(lit ? "#include <beginnormal_vertex>" : "no normals", "#include <beginnormal_vertex>\n mat3x4 posed = pose(); objectNormal = vec4(objectNormal, 0.) * posed;")
        .replace("#include <begin_vertex>", `#include <begin_vertex>\n ${lit ? "" : "mat3x4 posed = pose();"} transformed = vec4(transformed, 1.) * posed;`);
    };
    const paint = new THREE.MeshStandardMaterial({ map, roughness: 0.82, alphaTest: 0.42, side: THREE.DoubleSide });
    const shade = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, map, alphaTest: 0.42 });
    paint.onBeforeCompile = move(true);
    shade.onBeforeCompile = move(false);
    paint.customProgramCacheKey = () => "people";
    shade.customProgramCacheKey = () => "people in shadow";
    const many = new THREE.InstancedMesh(g, paint, room);
    many.customDepthMaterial = shade;
    many.castShadow = many.receiveShadow = true;
    many.frustumCulled = false;
    return { ...who, many, beat, room };
  }));
  return cast;
}

function height(x, z) {
  const { reach, grid } = data.head, g = data.ground;
  const u = Math.min(grid - 1.001, Math.max(0, (x / reach + 1) / 2 * (grid - 1))), v = Math.min(grid - 1.001, Math.max(0, (z / reach + 1) / 2 * (grid - 1)));
  const i = Math.floor(u), j = Math.floor(v), a = u - i, b = v - j, k = j * grid + i;
  return (g[k] * (1 - a) + g[k + 1] * a) * (1 - b) + (g[k + grid] * (1 - a) + g[k + grid + 1] * a) * b;
}
const car = new THREE.Object3D();
function drive(dt) {
  const visitor = ride ? [[ride.x, ride.z, 0.5], [ride.x + Math.sin(ride.yaw) * 1.8, ride.z + Math.cos(ride.yaw) * 1.8, 0.5]] : [[camera.position.x, camera.position.z, 0.45]];
  for (const type of data.fleet) for (const look of type) for (const part of look) part.count = 0;
  for (const v of data.traffic.step(dt, visitor)) {
    car.position.set(v.x, height(v.x, v.z) + 0.07, v.z);
    car.rotation.set(0, v.yaw, 0);
    car.updateMatrix();
    for (const part of data.fleet[v.type][v.look]) if (part.count < 70) part.setMatrixAt(part.count++, car.matrix);
  }
  if (ride) {
    car.position.set(ride.x, height(ride.x, ride.z) + 0.07, ride.z);
    car.rotation.set(0, ride.yaw, ride.lean, "YXZ");
    car.updateMatrix();
    for (const part of data.fleet[0][1]) part.setMatrixAt(part.count++, car.matrix);
  }
  for (const type of data.fleet) for (const look of type) for (const part of look) part.instanceMatrix.needsUpdate = true;
  heldFor = data.traffic.held ? heldFor + dt : 0;
  if (heldFor > 2.2 && data.traffic.time - honked > 6 || data.traffic.time < honked) { honked = data.traffic.time; if (heldFor > 2.2) sound.horn(); }
}

const body = new THREE.Object3D();
function crowd(dt) {
  const p = camera.position, far = tiny ? 42 : 85;
  for (const who of cast) who.many.count = 0;
  const list = life.step(dt, p.x, p.z), ahead = [-Math.sin(yaw), -Math.cos(yaw)];
  for (const one of list) {
    const dx = one.x - p.x, dz = one.z - p.z, d = Math.hypot(dx, dz);
    if (d > far || d > 12 && dx * ahead[0] + dz * ahead[1] < -4) continue;
    const who = cast[one.who % cast.length], n = who.many.count;
    if (n >= who.room) continue;
    const [first, frames, rate, stride] = who.clips[one.act];
    let f = one.act === 0 ? (one.beat * frames / stride) % frames : one.beat * rate;
    if (one.act) { const loop = 2 * (frames - 1); f %= loop; if (f > frames - 1) f = loop - f; } // idle clips play forwards and back
    const a = Math.min(frames - 1, Math.floor(f));
    who.beat.setXYZ(n, first + a, first + (a + 1) % frames, f - a);
    body.position.set(one.x, height(one.x, one.z) + 0.02, one.z);
    body.rotation.y = one.yaw;
    body.updateMatrix();
    who.many.setMatrixAt(n, body.matrix);
    who.many.count = n + 1;
  }
  for (const who of cast) { who.many.instanceMatrix.needsUpdate = true; who.beat.needsUpdate = true; }
}

const thing = new THREE.Object3D();
function rites(dt, now) {
  const p = camera.position;
  if (data.flock) {
    data.flock.step(dt, p.x, p.z).forEach((b, i) => {
      thing.position.set(b.x, b.y, b.z);
      thing.rotation.set(b.air > 0 ? 0.25 : 0, b.yaw, b.air > 0 ? Math.sin(now * 0.045 + i) * 0.55 : 0, "YXZ");
      thing.scale.set(b.size * (b.air > 0 ? 1.5 : 1), b.size, b.size);
      thing.updateMatrix();
      for (const part of data.feathers) part.setMatrixAt(i, thing.matrix);
    });
    for (const part of data.feathers) part.instanceMatrix.needsUpdate = true;
    if (data.flock.scared > 2) sound.wings();
  }
  thing.scale.setScalar(1);
  if (data.wheels) {
    data.wheels.list.forEach((w, i) => {
      w.speed *= Math.exp(-0.28 * dt);
      w.turn += w.speed * dt;
      thing.position.set(w.x, w.y, w.z);
      thing.rotation.set(0, w.turn, 0);
      thing.updateMatrix();
      for (const part of data.wheels.parts) part.setMatrixAt(i, thing.matrix);
    });
    for (const part of data.wheels.parts) part.instanceMatrix.needsUpdate = true;
  }
  if (data.lamps) {
    data.lamps.list.forEach((l, i) => {
      thing.position.set(l.x, l.y + 0.1, l.z);
      thing.rotation.set(0, 0, 0);
      thing.scale.set(1, l.lit ? 0.9 + 0.25 * Math.sin(now * 0.011 + i * 2.3) * Math.sin(now * 0.017 + i) : 0, 1);
      if (!l.lit) thing.scale.setScalar(0);
      thing.updateMatrix();
      data.lamps.flame.setMatrixAt(i, thing.matrix);
    });
    data.lamps.flame.instanceMatrix.needsUpdate = true;
    data.glow.intensity = 13 + 2 * Math.sin(now * 0.009) * Math.sin(now * 0.021);
  }
}

// What the visitor can do here: light a lamp, turn a wheel or greet somebody.
function offer() {
  const p = camera.position, close = (list, reach) => {
    let best = null, least = reach;
    for (const q of list) { const d = Math.hypot(q.x - p.x, q.z - p.z); if (d < least) { least = d; best = q; } }
    return best;
  };
  doing = null;
  if (!ride) {
    const lamp = data.lamps && close(data.lamps.list, 2.2), dark = lamp && close(data.lamps.list.filter((l) => !l.lit), 3.4);
    const wheel = data.wheels && close(data.wheels.list, 1.7), friend = life.nearest(p.x, p.z, -Math.sin(yaw), -Math.cos(yaw));
    if (dark) doing = ["Light a butter lamp", () => { dark.lit = true; tally.lit++; sound.bell(0.4); }];
    else if (wheel) doing = ["Turn the prayer wheel", () => { wheel.speed = Math.min(15, wheel.speed + 7.5); tally.turned++; sound.bell(1); }];
    else if (friend) doing = ["Say namaste", () => { life.greet(friend); tally.greeted++; said = { who: friend, text: LINES[Math.floor(Math.random() * LINES.length)], until: performance.now() + 4000 }; }];
  }
  const b = $("act");
  b.hidden = !doing;
  if (doing && b.dataset.now !== doing[0]) { b.dataset.now = doing[0]; b.querySelector("span").textContent = doing[0]; }
  const bubble = $("says");
  if (!said || performance.now() > said.until) { bubble.hidden = true; return; }
  const at = new THREE.Vector3(said.who.x, height(said.who.x, said.who.z) + 2, said.who.z).project(camera);
  bubble.hidden = at.z > 1;
  bubble.textContent = said.text;
  bubble.style.transform = `translate(${((at.x + 1) / 2) * innerWidth}px, ${((1 - at.y) / 2) * innerHeight}px) translate(-50%, -100%)`;
}
function act() {
  if (!doing) return;
  sound.wake();
  doing[1]();
  doing = null;
  score();
  try { localStorage.setItem("ktdt.street", JSON.stringify(tally)); } catch { /* private mode */ }
}
function score() {
  const s = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  $("tally").textContent = [tally.greeted && s(tally.greeted, "person greeted", "people greeted"), tally.turned && s(tally.turned, "wheel turned", "wheels turned"), tally.lit && s(tally.lit, "lamp lit", "lamps lit")].filter(Boolean).join(", ");
}
function mount(on) {
  if (on === !!ride) return;
  const p = camera.position;
  if (on) { ride = new Ride(p.x, p.z, yaw); yaw = 0; pitch = 0; }
  else { yaw += ride.yaw; p.set(ride.x, p.y, ride.z); ride = null; camera.rotation.z = 0; }
  sound.engine(on ? 0 : -1);
  $("ride").textContent = on ? "Get off" : "Ride";
  $("gauge").hidden = !on;
  $("go").textContent = on ? "Go" : "Walk";
  $("help").textContent = on ? "W to go, S to brake, A and D to steer. Drag to look. R to get off." : HELP;
}
const onRoad = (x, z) => { const k = data.cell(x, z); return (data.roads[k >> 3] >> (k & 7) & 1) === 1; };
function blocked(x, z) {
  const { reach } = data.head;
  const far = Math.hypot(x, z);
  if (far > reach * 0.8) return true;
  const kora = data.head.kora;
  if (kora) {
    const dx = x - kora.x, dz = z - kora.z, n = kora.wall.length, t = ((Math.atan2(dx, -dz) / (Math.PI * 2) + 1) % 1) * n;
    if (Math.hypot(dx, dz) < kora.wall[Math.floor(t) % n] + 0.75) return true;
  }
  const k = data.cell(x, z);
  return (data.walls[k >> 3] >> (k & 7) & 1) === 1;
}

async function enter(key) {
  for (const b of $("places").children) b.disabled = true;
  $("progress").hidden = false;
  $("status").textContent = "Opening " + PLACES[key].title;
  try {
    if (!renderer) start();
    if (data) {
      scene.remove(data.world);
      for (const who of cast) data.world.remove(who.many);
      data.world.traverse((o) => o.geometry?.dispose());
      for (const m of data.paints) { m.map?.dispose(); m.emissiveMap?.dispose(); m.dispose(); }
      glowing.length = 0;
    }
    [data] = await Promise.all([open(key), people()]);
    place = PLACES[key];
    if (ride) { ride = null; $("gauge").hidden = true; $("ride").textContent = "Ride"; }
    for (const who of cast) data.world.add(who.many);
    scene.add(data.world);
    let [x, z] = place.at;
    for (let i = 0; i < 400 && blocked(x, z); i++) {
      const a = i * 2.4, r = 0.7 * Math.sqrt(i);
      x = place.at[0] + Math.cos(a) * r;
      z = place.at[1] + Math.sin(a) * r;
    }
    life = new Crowd({ roles: data.head.people, kora: data.head.kora, wanderers: tiny ? place.wander >> 1 : place.wander, centre: [data.head.kora?.x ?? 0, data.head.kora?.z ?? 0],
      span: key === "boudha" ? 68 : key === "swayambhu" ? 34 : 62, open: (a, b) => !blocked(a, b) && !onRoad(a, b) });
    camera.position.set(x, height(x, z) + 1.72, z);
    score();
    yaw = -place.yaw * Math.PI / 180;
    pitch = place.tilt ?? 0.09;
    light();
    $("where").textContent = place.title;
    $("gate").hidden = true;
    $("hud").hidden = false;
    $("status").textContent = "";
    canvas.focus();
    sound.place(key);
  } catch (e) {
    $("status").textContent = renderer ? e.message : "This browser cannot draw 3D graphics here. Try Chrome, Edge or Firefox on a computer.";
  }
  $("progress").hidden = true;
  for (const b of $("places").children) b.disabled = false;
}

let pace = 0;
function tick(now) {
  const dt = Math.min(0.08, (now - last) / 1000);
  last = now;
  if (!data || !$("gate").hidden) return;
  const w = innerWidth, h = innerHeight, size = renderer.getSize(new THREE.Vector2());
  if (size.x !== w || size.y !== h) { renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); }
  const on = (...names) => names.some((n) => keys.has(n)) ? 1 : 0;
  const side = on("KeyD", "ArrowRight") - on("KeyA", "ArrowLeft"), ahead = on("KeyW", "ArrowUp", "go") - on("KeyS", "ArrowDown");
  const p = camera.position;
  if (ride) {
    const before = ride.speed;
    if (ride.step(dt, ahead, -side, (x, z) => !blocked(x, z) && !data.traffic.bodies.some((b) => { const g = gap(b, x, z); return g < 0.45 && g < gap(b, ride.x, ride.z); }))) sound.bump();
    if (before !== ride.speed || ride.speed) sound.engine(Math.abs(ride.speed));
    yaw *= Math.exp(-dt * (held === null ? 1.6 : 0));
    const turn = ride.yaw + yaw, x = ride.x + Math.sin(turn) * 5.2, z = ride.z + Math.cos(turn) * 5.2;
    p.set(x, Math.max(height(x, z), height(ride.x, ride.z)) + 2.25, z);
    camera.rotation.set(pitch - 0.1, turn, ride.lean * 0.25);
    $("gauge").textContent = `${Math.round(Math.abs(ride.speed) * 3.6)} km/h`;
    draw(dt, now);
    return;
  }
  const want = side || ahead ? (keys.has("ShiftLeft") || keys.has("ShiftRight") ? 5.2 : 2.1) : 0;
  pace += (want - pace) * Math.min(1, dt * 9);
  if (pace > 0.05 && want) {
    const a = yaw + Math.atan2(-side, ahead), dx = -Math.sin(a) * pace * dt, dz = -Math.cos(a) * pace * dt;
    if (data.traffic.bodies.some((b) => { const g = gap(b, p.x + dx, p.z + dz); return g < 0.35 && g < gap(b, p.x, p.z); })) pace = 0;
    else if (!blocked(p.x + dx, p.z + dz)) { p.x += dx; p.z += dz; }
    else if (!blocked(p.x + dx, p.z)) p.x += dx;
    else if (!blocked(p.x, p.z + dz)) p.z += dz;
    stride += pace * dt;
  }
  p.y += (height(p.x, p.z) + 1.72 + Math.sin(stride * 4.3) * 0.02 * Math.min(1, pace) - p.y) * Math.min(1, dt * 12);
  camera.rotation.set(pitch, yaw, 0);
  sound.steps(pace, dt);
  draw(dt, now);
}
function draw(dt, now) {
  const p = camera.position, look = camera.rotation.y;
  drive(dt);
  crowd(dt);
  rites(dt, now);
  camera.updateMatrixWorld();
  offer();
  sky.position.copy(p);
  // Move the shadow frame in whole steps so its edges do not crawl.
  const s = 4, fx = Math.round((p.x - Math.sin(look) * 38) / s) * s, fz = Math.round((p.z - Math.cos(look) * 38) / s) * s;
  sun.target.position.set(fx, p.y, fz);
  sun.position.copy(sun.target.position).addScaledVector(sun.userData.way, 200);
  renderer.render(scene, camera);
}

let held = null;
canvas.addEventListener("pointerdown", (e) => { held = e.pointerId; canvas.setPointerCapture(held); });
canvas.addEventListener("pointermove", (e) => {
  if (e.pointerId !== held) return;
  yaw += e.movementX * 0.0032;
  pitch = Math.max(-1.1, Math.min(1.2, pitch + e.movementY * 0.0032));
});
for (const t of ["pointerup", "pointercancel"]) canvas.addEventListener(t, () => { held = null; });
addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey || $("hud").hidden || /^(BUTTON|A)$/.test(e.target.tagName) && !/^Key|^Arrow/.test(e.code)) return;
  sound.wake();
  if (e.code === "KeyN" || e.code === "KeyE") { if (!e.repeat) act(); return; }
  if (e.code === "KeyR") { if (!e.repeat) mount(!ride); return; }
  keys.add(e.code);
  if (e.code.startsWith("Arrow")) e.preventDefault();
});
addEventListener("keyup", (e) => keys.delete(e.code));
addEventListener("blur", () => keys.clear());
$("go").addEventListener("pointerdown", (e) => { keys.add("go"); $("go").setPointerCapture(e.pointerId); });
for (const t of ["pointerup", "pointercancel"]) $("go").addEventListener(t, () => keys.delete("go"));
$("act").onclick = () => { act(); canvas.focus(); };
$("ride").onclick = () => { sound.wake(); mount(!ride); canvas.focus(); };
$("sound").onclick = () => { $("sound").textContent = sound.toggle() ? "Sound off" : "Sound on"; };
addEventListener("pointerdown", () => sound.wake());
$("time").onclick = () => { evening = !evening; light(); };
$("leave").onclick = () => { mount(false); sound.place(null); $("hud").hidden = true; $("gate").hidden = false; };

for (const [key, p] of Object.entries(PLACES)) {
  const b = document.createElement("button");
  b.innerHTML = `${p.title}<small>${p.note}</small>`;
  b.onclick = () => { sound.wake(); enter(key); };
  $("places").append(b);
}
// For checks: what is loaded and a way to set the view.
globalThis.ktdtStreet = { enter, act, mount, people: () => life.people, traffic: () => data.traffic, state: () => ({ place, doing: doing?.[0], tally, ride, x: camera?.position.x, z: camera?.position.z, evening, info: renderer?.info.render }),
  look: (x, z, turn, tilt, night) => { camera.position.set(x, height(x, z) + 1.72, z); yaw = -turn * Math.PI / 180; pitch = tilt; if (night !== undefined) { evening = night; light(); } } };
const asked = new URLSearchParams(location.search).get("place");
if (asked in PLACES) enter(asked);
