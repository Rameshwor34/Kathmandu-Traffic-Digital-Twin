// Dogs, cows and monkeys of the streets. Simple models of this project's own; where they are is invented.
import * as THREE from "three";

const KINDS = {
  dog: { tints: [0xb98a55, 0x2c2521, 0xd9c7a6, 0x7d5a3a, 0xe9e2d3], room: 26, pace: 0.9, leg: 0.42, stride: 0.5, size: 0.35, body(a) {
    a.blob(0, 0.5, 0.02, 0.13, 0.145, 0.34); a.blob(0, 0.53, -0.2, 0.135, 0.16, 0.17); a.blob(0, 0.66, -0.36, 0.085, 0.12, 0.13, 0.6); a.blob(0, 0.74, -0.46, 0.09, 0.09, 0.11); a.blob(0, 0.71, -0.58, 0.045, 0.045, 0.1, 0, 0.75); a.blob(0, 0.725, -0.67, 0.02, 0.018, 0.02, 0, 0.1);
    for (const s of [-1, 1]) { a.blob(s * 0.065, 0.82, -0.43, 0.025, 0.055, 0.04, 0, 0.6); a.leg(s * 0.075, 0.47, -0.25, 0.034, s); a.leg(s * 0.075, 0.47, 0.27, 0.038, -s); }
    a.blob(0, 0.6, 0.38, 0.028, 0.13, 0.035, 0.75); a.blob(0, 0.72, 0.46, 0.022, 0.09, 0.03, -0.1);
  } },
  cow: { tints: [0xc9bda8, 0x3a2a22, 0xa8764a, 0xb5a48c, 0x6b4a34], room: 12, pace: 0.5, leg: 0.72, stride: 1.1, size: 0.9, body(a) {
    a.blob(0, 1, 0.08, 0.27, 0.32, 0.74); a.blob(0, 1.04, -0.36, 0.23, 0.33, 0.36); a.blob(0, 1.33, -0.34, 0.075, 0.1, 0.19); a.blob(0, 1.1, 0.5, 0.235, 0.25, 0.33); a.blob(0, 1.29, 0.25, 0.07, 0.05, 0.6, 0, 1.03);
    a.blob(0, 1.19, -0.72, 0.1, 0.17, 0.34, 0.5); a.blob(0, 0.97, -0.64, 0.035, 0.22, 0.24); a.blob(0, 1.33, -1.02, 0.1, 0.115, 0.17, -0.5); a.blob(0, 1.23, -1.16, 0.072, 0.075, 0.15, -0.6); a.blob(0, 1.16, -1.27, 0.062, 0.058, 0.05, 0, 0.4);
    for (const s of [-1, 1]) { a.blob(s * 0.17, 1.37, -0.95, 0.1, 0.03, 0.05, 0, 0.8); a.blob(s * 0.082, 1.36, -1.08, 0.018, 0.02, 0.022, 0, 0.1); a.horn(s * 0.065, 1.43, -0.95, s); a.leg(s * 0.13, 0.8, -0.44, 0.05, s); a.leg(s * 0.13, 0.8, 0.58, 0.055, -s); a.blob(s * 0.13, 0.9, 0.56, 0.1, 0.25, 0.19); a.blob(s * 0.13, 0.84, -0.43, 0.08, 0.2, 0.12); }
    a.blob(0, 0.86, 0.82, 0.02, 0.36, 0.022); a.blob(0, 0.48, 0.82, 0.034, 0.09, 0.034, 0, 0.3); a.blob(0, 0.72, 0.32, 0.11, 0.08, 0.14, 0, 1.05);
  } },
  monkey: { tints: [0x8f7552, 0x7c6547, 0xa08660], room: 26, pace: 1.3, leg: 0.3, stride: 0.45, size: 0.3, body(a) {
    a.blob(0, 0.37, 0.05, 0.1, 0.12, 0.2); a.blob(0, 0.42, -0.1, 0.1, 0.12, 0.13); a.blob(0, 0.54, -0.25, 0.085, 0.09, 0.085); a.blob(0, 0.525, -0.325, 0.05, 0.055, 0.035, 0, 1.5);
    for (const s of [-1, 1]) { a.blob(s * 0.085, 0.55, -0.24, 0.02, 0.03, 0.022, 0, 1.4); a.leg(s * 0.07, 0.36, -0.13, 0.027, s); a.leg(s * 0.08, 0.34, 0.16, 0.033, -s); }
    a.blob(0, 0.5, 0.33, 0.016, 0.2, 0.016, -0.45);
  } },
};
/** Joins ellipsoids into one mesh; `hang` marks legs so that the shader can swing them about their top. */
class Body {
  constructor() { this.p = []; this.n = []; this.c = []; this.hang = []; }
  add(g, shade, side = 0, top = 0) {
    g = g.toNonIndexed(); const p = g.attributes.position.array, n = g.attributes.normal.array;
    for (let i = 0; i < p.length; i += 3) { this.p.push(p[i], p[i + 1], p[i + 2]); this.n.push(n[i], n[i + 1], n[i + 2]); const k = shade * (0.78 + 0.22 * Math.max(0, n[i + 1]) + 0.1 * Math.sin(p[i] * 31 + p[i + 2] * 19)); this.c.push(k, k, k); this.hang.push(side, top); }
  }
  blob(x, y, z, w, h, d, tilt = 0, shade = 1) { this.add(new THREE.SphereGeometry(1, 12, 9).scale(w, h, d).rotateX(tilt).translate(x, y, z), shade); }
  leg(x, top, z, r, side) { this.add(new THREE.CylinderGeometry(r * 1.5, r * 0.8, top, 8).translate(x, top / 2, z), 0.92, side, top); this.add(new THREE.SphereGeometry(r * 1.15, 8, 6).scale(1, 0.6, 1.4).translate(x, r * 0.5, z - r * 0.4), 0.45, side, top); }
  horn(x, y, z, s) { for (let i = 0; i < 4; i++) this.add(new THREE.SphereGeometry(0.028 - i * 0.005, 7, 6).scale(1, 1.6, 1).translate(x + s * (0.02 + i * 0.028), y + i * 0.05, z), 0.5); }
  geometry() {
    const g = new THREE.BufferGeometry();
    for (const [k, a, n] of [["position", this.p, 3], ["normal", this.n, 3], ["color", this.c, 3], ["hang", this.hang, 2]]) g.setAttribute(k, new THREE.Float32BufferAttribute(a, n));
    return g;
  }
}

const MONKEYS = [[-3036, -152, 150], [2703, 422, 170]]; // the hill of Swayambhu and the woods by Pashupatinath
export class Animals {
  constructor(scene, touch, random = Math.random) {
    this.random = random; this.list = []; this.sets = {}; this.at = [1e9, 1e9]; this.share = touch ? 0.5 : 1;
    const body = (this.spot = new THREE.Object3D()); body.rotation.order = "YXZ";
    for (const [name, k] of Object.entries(KINDS)) {
      const a = new Body(); k.body(a);
      const g = a.geometry(), m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 }), gait = new THREE.InstancedBufferAttribute(new Float32Array(2 * k.room), 2);
      g.setAttribute("gait", gait);
      m.onBeforeCompile = (s) => { s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nattribute vec2 hang, gait;").replace("#include <begin_vertex>", `#include <begin_vertex>
        if (hang.x != 0.) { float w = sin(gait.x) * hang.x * gait.y * .55; float d = hang.y - position.y; transformed.z += sin(w) * d; transformed.y += (1. - cos(w)) * d + max(0., cos(gait.x) * hang.x) * gait.y * d * .14; }`); };
      const many = new THREE.InstancedMesh(g, m, k.room);
      many.count = 0; many.castShadow = many.receiveShadow = true; many.frustumCulled = false;
      many.setColorAt(0, new THREE.Color(1, 1, 1));
      scene.add(many);
      this.sets[name] = { ...k, many, gait };
    }
  }
  /** Keep some animals round the visitor. near(x, z) gives a road, open(x, z) says whether an animal can stand there. */
  fill(x, z, near, open) {
    if (Math.hypot(x - this.at[0], z - this.at[1]) < 14 && !(--this.wait < 0)) return;
    this.at = [x, z]; this.wait = 150; // look again now and then: the streets may still have been arriving
    this.list = this.list.filter((q) => (q.x - x) ** 2 + (q.z - z) ** 2 < 150 ** 2);
    const wood = MONKEYS.find(([a, b, r]) => Math.hypot(a - x, b - z) < r + 60), most = { dog: 9 * this.share, cow: 3 * this.share, monkey: wood ? 16 * this.share : 0 };
    for (const kind of Object.keys(KINDS)) {
      let now = this.list.filter((q) => q.kind === kind).length;
      for (let i = 0; now < most[kind] && i < 14; i++) {
        const g = this.random() * 6.283, d = 22 + this.random() * 105;
        let px = x + Math.sin(g) * d, pz = z + Math.cos(g) * d;
        if (kind !== "monkey") { const road = near(px, pz); if (!road) continue; const side = (this.random() < 0.5 ? 1 : -1) * (kind === "cow" && this.random() < 0.35 ? 0.9 : 2.3 + this.random() * 2); px = road.x + Math.cos(road.yaw) * side; pz = road.z - Math.sin(road.yaw) * side; }
        else if (Math.hypot(px - wood[0], pz - wood[1]) > wood[2]) continue;
        if (!open(px, pz) || Math.hypot(px - x, pz - z) < 16) continue;
        const k = KINDS[kind];
        this.list.push({ kind, x: px, z: pz, yaw: this.random() * 6.28, beat: this.random() * 6, go: 0, rest: this.random() * 9, tint: k.tints[Math.floor(this.random() * k.tints.length)], size: 0.86 + this.random() * 0.26, lies: kind !== "monkey" && this.random() < 0.4, scared: 0 });
        now++;
      }
    }
  }
  step(dt, me, speed, open, height) {
    for (const q of this.list) {
      const k = KINDS[q.kind], dx = q.x - me.x, dz = q.z - me.z, d = Math.hypot(dx, dz);
      if (q.kind !== "cow" && d < (q.kind === "monkey" ? 7 : 3.4) && (speed > 2 || q.kind === "monkey")) { q.scared = 1.6; q.lies = false; q.want = Math.atan2(-dx, -dz); }
      let pace = 0;
      if (q.scared > 0) { q.scared -= dt; pace = 4.6; }
      else if (!q.lies) { q.rest -= dt; if (q.rest < 0) { q.rest = q.walk ? 3 + this.random() * 12 : 2 + this.random() * 5; q.walk = !q.walk; if (q.walk) q.want = this.random() * 6.283; } pace = q.walk ? k.pace : 0; }
      if (pace && q.want !== undefined) {
        q.yaw += Math.max(-4 * dt, Math.min(4 * dt, Math.atan2(Math.sin(q.want - q.yaw), Math.cos(q.want - q.yaw))));
        const x = q.x - Math.sin(q.yaw) * pace * dt, z = q.z - Math.cos(q.yaw) * pace * dt;
        if (open(x, z)) { q.x = x; q.z = z; } else { q.want += 1.9; pace = 0; }
      }
      q.go += ((pace ? Math.min(1, 0.5 + pace / 4) : 0) - q.go) * Math.min(1, dt * 6);
      q.beat += (pace / k.stride) * dt * 3.1;
    }
    for (const [name, set] of Object.entries(this.sets)) {
      let n = 0;
      for (const q of this.list) {
        if (q.kind !== name || n >= set.room) continue;
        const s = this.spot;
        s.position.set(q.x, height(q.x, q.z) - (q.lies ? set.leg * 0.82 * q.size : 0), q.z); s.rotation.set(0, q.yaw, q.lies ? 0.12 : 0); s.scale.setScalar(q.size); s.updateMatrix();
        set.many.setMatrixAt(n, s.matrix); set.many.setColorAt(n, tint.set(q.tint)); set.gait.setXY(n, q.beat, q.go); n++;
      }
      set.many.count = n; set.many.instanceMatrix.needsUpdate = set.many.instanceColor.needsUpdate = set.gait.needsUpdate = true;
    }
  }
  /** The animal that a rider at this point would touch. */
  at_(x, z) { return this.list.find((q) => (q.x - x) ** 2 + (q.z - z) ** 2 < KINDS[q.kind].size ** 2); }
}
const tint = new THREE.Color();
