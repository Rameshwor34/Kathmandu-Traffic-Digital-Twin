// Kathmandu Traffic Digital Twin — web viewer (M9).
//
// Read-only rendering client: it draws the SUMO sample net and replays the
// recorded M7 TraCI frames exported by scripts/export_viewer_data.py
// (viewer/data/sample_scene.json). It never simulates traffic. Coordinates
// are metres relative to the EPSG:32645 origin in the scene meta:
// x = easting_rel, z = northing_rel (+Z is north), y = up. Heading is SUMO
// clockwise-from-north; vehicle meshes are built length-along-+Z so
// rotation.y = heading (radians) points the vehicle correctly.
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';

const TYPE_STYLE = {
  motorcycle:    { color: 0xff5964, width: 0.8, height: 1.25 },
  passenger_car: { color: 0x4cc9f0, width: 1.8, height: 1.45 },
  tempo:         { color: 0xffc857, width: 1.5, height: 1.8 },
  bus:           { color: 0x7bd88f, width: 2.5, height: 3.0 },
  truck:         { color: 0xc79bff, width: 2.5, height: 3.2 },
};
const FALLBACK_STYLE = { color: 0xd9e2ec, width: 1.9, height: 1.6 };
const METRES_PER_RAD = Math.PI / 180;

const errorBox = document.getElementById('error');
function fail(message) {
  errorBox.textContent = message;
  errorBox.style.display = 'block';
}

function roadStyle(type) {
  const t = String(type || '');
  if (/(motorway|trunk)/.test(t)) return { width: 15, color: 0x3b4754, y: 0.10 };
  if (t.includes('primary_link') || t.includes('secondary_link')) return { width: 6, color: 0x46525f, y: 0.06 };
  if (t.includes('primary')) return { width: 12, color: 0x414e5c, y: 0.09 };
  if (t.includes('secondary')) return { width: 10, color: 0x46525f, y: 0.08 };
  if (t.includes('tertiary')) return { width: 8, color: 0x4b4a45, y: 0.07 };
  if (t.includes('service') || t.includes('living_street')) return { width: 5, color: 0x55534c, y: 0.05 };
  return { width: 6.5, color: 0x4d4a43, y: 0.06 }; // residential / unclassified / other
}

function buildRoadMeshes(scene, roads) {
  const groups = new Map(); // styleKey -> {positions, indices, style}
  for (const road of roads) {
    const style = roadStyle(road.type);
    const key = `${style.width}|${style.color}|${style.y}`;
    if (!groups.has(key)) groups.set(key, { positions: [], indices: [], style, vertexCount: 0 });
    const g = groups.get(key);
    const pts = road.points;
    const base = g.vertexCount;
    for (let i = 0; i < pts.length; i++) {
      const prev = pts[Math.max(0, i - 1)];
      const next = pts[Math.min(pts.length - 1, i + 1)];
      let dx = next[0] - prev[0];
      let dz = next[1] - prev[1];
      const len = Math.hypot(dx, dz) || 1;
      dx /= len; dz /= len;
      const nx = -dz * style.width / 2;
      const nz = dx * style.width / 2;
      g.positions.push(pts[i][0] - nx, style.y, pts[i][1] - nz, pts[i][0] + nx, style.y, pts[i][1] + nz);
      if (i > 0) {
        const a = base + (i - 1) * 2;
        g.indices.push(a, a + 1, a + 2, a + 1, a + 3, a + 2);
      }
    }
    g.vertexCount += pts.length * 2;
  }
  const group = new THREE.Group();
  group.name = 'roads';
  for (const g of groups.values()) {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(g.positions, 3));
    geo.setIndex(g.indices);
    geo.computeVertexNormals();
    const mat = new THREE.MeshStandardMaterial({ color: g.style.color, roughness: 0.95, metalness: 0.0 });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.receiveShadow = true;
    group.add(mesh);
  }
  scene.add(group);
  return group;
}

function box(w, h, d, color, x, y, z, roughness = 0.55) {
  const mesh = new THREE.Mesh(
    new THREE.BoxGeometry(w, h, d),
    new THREE.MeshStandardMaterial({ color, roughness, metalness: 0.08 })
  );
  mesh.position.set(x, y, z);
  mesh.castShadow = true;
  return mesh;
}

function tinted(baseColor, vehicleId) {
  let hash = 0;
  for (const ch of String(vehicleId)) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  const factor = 0.82 + (hash % 37) / 100; // 0.82..1.18 deterministic per vehicle
  const c = new THREE.Color(baseColor).multiplyScalar(factor);
  return c.getHex();
}

function makeVehicleMesh(typeId, lengthM, vehicleId) {
  const style = TYPE_STYLE[typeId] || FALLBACK_STYLE;
  const color = tinted(style.color, vehicleId);
  const dark = new THREE.Color(color).multiplyScalar(0.55).getHex();
  const glass = 0x18222c;
  const group = new THREE.Group();
  group.name = `vehicle:${vehicleId}`;
  const L = Math.max(1.6, lengthM || 4.5);

  if (typeId === 'motorcycle') {
    group.add(box(0.32, 0.35, L * 0.72, dark, 0, 0.55, 0, 0.4));
    group.add(box(0.42, 0.55, 0.5, color, 0, 1.0, -0.25, 0.5)); // rider torso
    const helmet = new THREE.Mesh(
      new THREE.SphereGeometry(0.21, 12, 10),
      new THREE.MeshStandardMaterial({ color, roughness: 0.35 })
    );
    helmet.position.set(0, 1.42, -0.18);
    helmet.castShadow = true;
    group.add(helmet);
  } else if (typeId === 'tempo') {
    group.add(box(style.width, style.height * 0.72, L, color, 0, style.height * 0.56, 0));
    group.add(box(style.width * 0.92, style.height * 0.3, L * 0.34, glass, 0, style.height * 0.78, L * 0.22, 0.25));
  } else if (typeId === 'bus') {
    group.add(box(style.width, style.height, L, color, 0, style.height / 2 + 0.25, 0, 0.45));
    group.add(box(style.width * 1.01, style.height * 0.34, L * 0.96, glass, 0, style.height * 0.72, 0, 0.2));
  } else if (typeId === 'truck') {
    const cabLen = Math.min(2.2, L * 0.3);
    group.add(box(style.width, style.height * 0.62, cabLen, color, 0, style.height * 0.42, L / 2 - cabLen / 2));
    group.add(box(style.width * 1.02, style.height * 0.82, L - cabLen - 0.15, dark, 0, style.height * 0.52, -(L - cabLen) / 2 + cabLen / 2));
  } else {
    group.add(box(style.width, style.height * 0.52, L, color, 0, 0.62, 0, 0.35));
    group.add(box(style.width * 0.84, style.height * 0.42, L * 0.46, glass, 0, style.height * 0.78, -L * 0.04, 0.2));
  }
  // wheels (simple dark cylinders, axis across the vehicle)
  const wheelGeo = new THREE.CylinderGeometry(0.32, 0.32, 0.22, 10);
  const wheelMat = new THREE.MeshStandardMaterial({ color: 0x11161b, roughness: 0.9 });
  for (const [wx, wz] of [[-style.width / 2, L * 0.32], [style.width / 2, L * 0.32],
                          [-style.width / 2, -L * 0.32], [style.width / 2, -L * 0.32]]) {
    if (typeId === 'motorcycle' && wx !== 0) continue;
    const wheel = new THREE.Mesh(wheelGeo, wheelMat);
    wheel.rotation.z = Math.PI / 2;
    wheel.position.set(typeId === 'motorcycle' ? 0 : wx, 0.32, wz);
    group.add(wheel);
  }
  return group;
}

function lerpAngleDeg(a, b, alpha) {
  let d = ((b - a + 540) % 360) - 180;
  return a + d * alpha;
}

function frameMaps(frame) {
  const map = new Map();
  if (frame) for (const v of frame.v) map.set(v[0], v);
  return map;
}

async function main() {
  let data;
  try {
    const response = await fetch('./data/sample_scene.json', { cache: 'no-store' });
    if (!response.ok) throw new Error(`HTTP ${response.status} fetching data/sample_scene.json`);
    data = await response.json();
  } catch (err) {
    fail(`Could not load viewer data (${err.message}). Serve the viewer/ directory over HTTP, e.g. ` +
         'python -m http.server 8765 --directory viewer — file:// will block fetch due to CORS.');
    return;
  }

  const app = document.getElementById('app');
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setSize(window.innerWidth, window.innerHeight);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  app.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x9fc3d8);
  scene.fog = new THREE.Fog(0x9fc3d8, 2600, 7000);

  const camera = new THREE.PerspectiveCamera(50, window.innerWidth / window.innerHeight, 0.5, 20000);
  const HOME_POS = new THREE.Vector3(850, 1150, 1250);
  camera.position.copy(HOME_POS);

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0, 0, 0);
  controls.enableDamping = true;
  controls.dampingFactor = 0.06;
  controls.maxPolarAngle = Math.PI * 0.47;
  controls.minDistance = 40;
  controls.maxDistance = 6500;

  scene.add(new THREE.HemisphereLight(0xdfefff, 0x3a4640, 1.05));
  const sun = new THREE.DirectionalLight(0xfff2d9, 2.0);
  sun.position.set(1200, 1800, 700);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.left = -1400; sun.shadow.camera.right = 1400;
  sun.shadow.camera.top = 1400; sun.shadow.camera.bottom = -1400;
  sun.shadow.camera.far = 5000;
  sun.shadow.bias = -0.0004;
  scene.add(sun);

  const [minE, minN, maxE, maxN] = data.bounds_m;
  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry((maxE - minE) * 3.2, (maxN - minN) * 3.2),
    new THREE.MeshStandardMaterial({ color: 0x66755f, roughness: 1 })
  );
  ground.rotation.x = -Math.PI / 2;
  ground.position.set((minE + maxE) / 2, -0.05, (minN + maxN) / 2);
  ground.receiveShadow = true;
  scene.add(ground);

  const grid = new THREE.GridHelper(Math.max(maxE - minE, maxN - minN) * 1.6, 36, 0x8fa58f, 0x5c6d58);
  grid.position.set((minE + maxE) / 2, 0.01, (minN + maxN) / 2);
  grid.material.transparent = true;
  grid.material.opacity = 0.18;
  scene.add(grid);

  buildRoadMeshes(scene, data.roads);

  // Signal junctions: small pole + amber beacon (placeholder timings in SUMO; visual only).
  const poleGeo = new THREE.CylinderGeometry(0.18, 0.18, 6, 8);
  const poleMat = new THREE.MeshStandardMaterial({ color: 0x39424c, roughness: 0.6 });
  const beaconGeo = new THREE.SphereGeometry(0.65, 12, 10);
  const beaconMat = new THREE.MeshStandardMaterial({ color: 0xffb020, emissive: 0xff9a00, emissiveIntensity: 0.9 });
  for (const [e, n] of data.signals) {
    const pole = new THREE.Mesh(poleGeo, poleMat);
    pole.position.set(e, 3, n);
    pole.castShadow = true;
    const beacon = new THREE.Mesh(beaconGeo, beaconMat);
    beacon.position.set(e, 6.3, n);
    scene.add(pole, beacon);
  }

  // ---- HUD metrics ----
  const m = data.metrics || {};
  const trip = m.tripinfo || {};
  const setText = (id, value) => { document.getElementById(id).textContent = value; };
  setText('mScenario', data.meta.scenario_id || '—');
  setText('mGenerated', m.generated_vehicles ?? '—');
  setText('mCompleted', m.completed_vehicles ?? trip.vehicle_count ?? '—');
  setText('mTravel', trip.mean_travel_time_s != null ? `${trip.mean_travel_time_s} s` : '—');
  setText('mWaiting', trip.mean_waiting_time_s != null ? `${trip.mean_waiting_time_s} s` : '—');
  setText('mLoss', trip.mean_time_loss_s != null ? `${trip.mean_time_loss_s} s` : '—');
  setText('mRoads', data.roads.length);
  setText('mSignals', data.signals.length);

  const legend = document.getElementById('legend');
  for (const [typeId, count] of Object.entries(m.type_counts_generated || {})) {
    const style = TYPE_STYLE[typeId] || FALLBACK_STYLE;
    const hex = `#${style.color.toString(16).padStart(6, '0')}`;
    const span = document.createElement('span');
    span.innerHTML = `<span class="sw" style="background:${hex}"></span>${typeId} · ${count}`;
    legend.appendChild(span);
  }

  // ---- Playback state ----
  const frames = data.frames;
  const tStart = frames[0].t;
  const tEnd = frames[frames.length - 1].t;
  // Optional deep link: ?t=<sim seconds> starts playback at that time.
  const startParam = Number(new URLSearchParams(window.location.search).get('t'));
  let simTime = Number.isFinite(startParam) && startParam > 0
    ? THREE.MathUtils.clamp(startParam, tStart, tEnd)
    : tStart;
  let playing = true;
  let speed = 1;

  const playBtn = document.getElementById('playBtn');
  const scrub = document.getElementById('scrub');
  const timeLabel = document.getElementById('timeLabel');
  const speedSel = document.getElementById('speedSel');
  scrub.min = String(tStart);
  scrub.max = String(tEnd);
  scrub.value = String(tStart);

  function setPlaying(value) {
    playing = value;
    playBtn.textContent = playing ? '⏸ Pause' : '▶ Play';
  }
  playBtn.addEventListener('click', () => {
    if (!playing && simTime >= tEnd) simTime = tStart;
    setPlaying(!playing);
  });
  scrub.addEventListener('input', () => { simTime = Number(scrub.value); });
  speedSel.addEventListener('change', () => { speed = Number(speedSel.value); });
  document.getElementById('resetBtn').addEventListener('click', () => {
    camera.position.copy(HOME_POS);
    controls.target.set(0, 0, 0);
  });

  // ---- Vehicle pool ----
  const active = new Map(); // id -> {group, typeId}
  const freeByType = new Map(); // typeId -> Group[]
  const vehicleRoot = new THREE.Group();
  vehicleRoot.name = 'vehicles';
  scene.add(vehicleRoot);

  function acquire(typeId, vehicleId) {
    const pool = freeByType.get(typeId);
    let group = pool && pool.length ? pool.pop() : null;
    if (!group) {
      const lengthM = (data.vehicle_types[typeId] || {}).length_m || 4.5;
      group = makeVehicleMesh(typeId, lengthM, vehicleId);
      vehicleRoot.add(group);
    }
    group.visible = true;
    active.set(vehicleId, { group, typeId });
    return group;
  }
  function release(vehicleId) {
    const entry = active.get(vehicleId);
    if (!entry) return;
    entry.group.visible = false;
    if (!freeByType.has(entry.typeId)) freeByType.set(entry.typeId, []);
    freeByType.get(entry.typeId).push(entry.group);
    active.delete(vehicleId);
  }

  function interpolatedVehicles(t) {
    let lo = 0;
    let hi = frames.length - 1;
    while (lo < hi) {
      const mid = Math.floor((lo + hi + 1) / 2);
      if (frames[mid].t <= t) lo = mid; else hi = mid - 1;
    }
    const f0 = frames[lo];
    const f1 = frames[Math.min(lo + 1, frames.length - 1)];
    const span = f1.t - f0.t;
    const alpha = span > 0 ? THREE.MathUtils.clamp((t - f0.t) / span, 0, 1) : 0;
    const map0 = frameMaps(f0);
    const map1 = frameMaps(f1);
    const out = new Map();
    for (const [id, v1] of map1) {
      const v0 = map0.get(id);
      if (v0) {
        out.set(id, {
          type: v1[1],
          e: v0[2] + (v1[2] - v0[2]) * alpha,
          n: v0[3] + (v1[3] - v0[3]) * alpha,
          heading: lerpAngleDeg(v0[5], v1[5], alpha),
        });
      } else {
        out.set(id, { type: v1[1], e: v1[2], n: v1[3], heading: v1[5] });
      }
    }
    if (alpha < 1) {
      for (const [id, v0] of map0) {
        if (!map1.has(id)) out.set(id, { type: v0[1], e: v0[2], n: v0[3], heading: v0[5] });
      }
    }
    return out;
  }

  function updateVehicles(t) {
    const desired = interpolatedVehicles(t);
    for (const id of [...active.keys()]) {
      if (!desired.has(id)) release(id);
    }
    for (const [id, state] of desired) {
      let entry = active.get(id);
      if (entry && entry.typeId !== state.type) { release(id); entry = null; }
      const group = entry ? entry.group : acquire(state.type, id);
      group.position.set(state.e, 0.05, state.n);
      group.rotation.y = state.heading * METRES_PER_RAD;
    }
    setText('mActive', desired.size);
    setText('mTime', `${t.toFixed(1)} s`);
    timeLabel.textContent = `t = ${t.toFixed(1)} s`;
    if (document.activeElement !== scrub) scrub.value = String(t);
  }

  const clock = new THREE.Clock();
  function animate() {
    requestAnimationFrame(animate);
    const dt = Math.min(clock.getDelta(), 0.1);
    if (playing) {
      simTime += dt * speed;
      if (simTime >= tEnd) {
        simTime = tEnd;
        setPlaying(false);
      }
    }
    updateVehicles(simTime);
    controls.update();
    renderer.render(scene, camera);
  }
  updateVehicles(simTime);
  animate();

  window.addEventListener('resize', () => {
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
  });

  console.info(
    `[traffic-twin viewer] ${data.meta.synthetic_label} | roads=${data.roads.length} ` +
    `frames=${frames.length} t=${tStart}..${tEnd}s origin=(${data.meta.origin_easting_m}, ${data.meta.origin_northing_m})`
  );
}

main().catch((err) => fail(`Viewer failed to start: ${err.stack || err.message}`));
