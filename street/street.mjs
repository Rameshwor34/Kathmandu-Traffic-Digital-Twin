// Draws the places written by Core120Export.cs (KTS1 files): the Unity models with simpler lighting.
import * as THREE from "three";

const PLACES = {
  basantapur: { title: "Basantapur", note: "Kathmandu Durbar Square", at: [20, 62], yaw: 20 },
  patan: { title: "Patan", note: "Patan Durbar Square", at: [-8, 55], yaw: 25 },
  boudha: { title: "Boudhanath", note: "The great stupa", at: [31, 45], yaw: -38, tilt: 0.3, round: 49 },
  tridevi: { title: "Main road", note: "Traffic by the Garden of Dreams", at: [-6, 20], yaw: 12 },
};
const $ = (id) => document.getElementById(id);
const canvas = $("view");
let renderer, scene, camera, sun, sky, hemi, place, data, evening = false, yaw = 0, pitch = 0, last = 0, stride = 0, tiny = false;
const keys = new Set(), glowing = [], lamps = [];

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
  for (const l of lamps) l.visible = evening;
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
  for (const m of head.meshes) {
    const mesh = new THREE.Mesh(shape(m), paints[m.m]);
    mesh.castShadow = mesh.receiveShadow = true;
    world.add(mesh);
  }
  const spot = new THREE.Object3D();
  for (const model of head.models) {
    const at = slice(Float32Array, model.at), n = at.length / 7;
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
  return { world, fleet, ways, paints, head, ground: slice(Float32Array, head.ground), walls: slice(Uint8Array, head.walls) };
}

function height(x, z) {
  const { reach, grid } = data.head, g = data.ground;
  const u = Math.min(grid - 1.001, Math.max(0, (x / reach + 1) / 2 * (grid - 1))), v = Math.min(grid - 1.001, Math.max(0, (z / reach + 1) / 2 * (grid - 1)));
  const i = Math.floor(u), j = Math.floor(v), a = u - i, b = v - j, k = j * grid + i;
  return (g[k] * (1 - a) + g[k + 1] * a) * (1 - b) + (g[k + grid] * (1 - a) + g[k + grid + 1] * a) * b;
}
const car = new THREE.Object3D();
function traffic(time) {
  const t = time % (data.head.seconds - 1);
  for (const type of data.fleet) for (const look of type) for (const part of look) part.count = 0;
  for (const w of data.ways) {
    const f = t - w.from, i = Math.floor(f), last = w.at.length / 3 - 1;
    if (f < 0 || i >= last) continue;
    const a = w.at, k = 3 * i, s = f - i;
    if (Math.abs(a[k + 3] - a[k]) + Math.abs(a[k + 4] - a[k + 1]) > 45) continue;
    const turn = Math.atan2(Math.sin(a[k + 5] - a[k + 2]), Math.cos(a[k + 5] - a[k + 2]));
    const x = a[k] + (a[k + 3] - a[k]) * s, z = a[k + 1] + (a[k + 4] - a[k + 1]) * s;
    car.position.set(x, height(x, z) + 0.07, z);
    car.rotation.y = a[k + 2] + turn * s;
    car.updateMatrix();
    for (const part of data.fleet[w.type][w.look]) if (part.count < 70) part.setMatrixAt(part.count++, car.matrix);
  }
  for (const type of data.fleet) for (const look of type) for (const part of look) part.instanceMatrix.needsUpdate = true;
}
function blocked(x, z) {
  const { reach, cells } = data.head;
  const far = Math.hypot(x, z);
  if (far > reach * 0.8 || far < (place.round ?? 0)) return true;
  const i = Math.floor((x + reach) * 2), j = Math.floor((z + reach) * 2), k = j * cells + i;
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
      data.world.traverse((o) => o.geometry?.dispose());
      for (const m of data.paints) { m.map?.dispose(); m.emissiveMap?.dispose(); m.dispose(); }
      glowing.length = 0;
    }
    data = await open(key);
    place = PLACES[key];
    scene.add(data.world);
    let [x, z] = place.at;
    for (let i = 0; i < 400 && blocked(x, z); i++) {
      const a = i * 2.4, r = 0.7 * Math.sqrt(i);
      x = place.at[0] + Math.cos(a) * r;
      z = place.at[1] + Math.sin(a) * r;
    }
    camera.position.set(x, height(x, z) + 1.72, z);
    yaw = -place.yaw * Math.PI / 180;
    pitch = place.tilt ?? 0.09;
    light();
    $("where").textContent = place.title;
    $("gate").hidden = true;
    $("hud").hidden = false;
    $("status").textContent = "";
    canvas.focus();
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
  const want = side || ahead ? (keys.has("ShiftLeft") || keys.has("ShiftRight") ? 5.2 : 2.1) : 0;
  pace += (want - pace) * Math.min(1, dt * 9);
  const p = camera.position;
  if (pace > 0.05 && want) {
    const a = yaw + Math.atan2(-side, ahead), dx = -Math.sin(a) * pace * dt, dz = -Math.cos(a) * pace * dt;
    if (!blocked(p.x + dx, p.z + dz)) { p.x += dx; p.z += dz; }
    else if (!blocked(p.x + dx, p.z)) p.x += dx;
    else if (!blocked(p.x, p.z + dz)) p.z += dz;
    stride += pace * dt;
  }
  p.y += (height(p.x, p.z) + 1.72 + Math.sin(stride * 4.3) * 0.02 * Math.min(1, pace) - p.y) * Math.min(1, dt * 12);
  camera.rotation.set(pitch, yaw, 0);
  traffic(now / 1000);
  sky.position.copy(p);
  // Move the shadow frame in whole steps so its edges do not crawl.
  const s = 4, fx = Math.round((p.x - Math.sin(yaw) * 38) / s) * s, fz = Math.round((p.z - Math.cos(yaw) * 38) / s) * s;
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
  keys.add(e.code);
  if (e.code.startsWith("Arrow")) e.preventDefault();
});
addEventListener("keyup", (e) => keys.delete(e.code));
addEventListener("blur", () => keys.clear());
$("go").addEventListener("pointerdown", (e) => { keys.add("go"); $("go").setPointerCapture(e.pointerId); });
for (const t of ["pointerup", "pointercancel"]) $("go").addEventListener(t, () => keys.delete("go"));
$("time").onclick = () => { evening = !evening; light(); };
$("leave").onclick = () => { $("hud").hidden = true; $("gate").hidden = false; };

for (const [key, p] of Object.entries(PLACES)) {
  const b = document.createElement("button");
  b.innerHTML = `${p.title}<small>${p.note}</small>`;
  b.onclick = () => enter(key);
  $("places").append(b);
}
// For checks: what is loaded and a way to set the view.
globalThis.ktdtStreet = { enter, state: () => ({ place, x: camera?.position.x, z: camera?.position.z, evening, info: renderer?.info.render }),
  look: (x, z, turn, tilt, night) => { camera.position.set(x, height(x, z) + 1.72, z); yaw = -turn * Math.PI / 180; pitch = tilt; if (night !== undefined) { evening = night; light(); } } };
const asked = new URLSearchParams(location.search).get("place");
if (asked in PLACES) enter(asked);
