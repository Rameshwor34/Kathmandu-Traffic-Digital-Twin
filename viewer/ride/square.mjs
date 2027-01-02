// The detailed squares (KTS1 files of the walking page), placed in the valley and cut off in a circle that the city fits round.
import * as THREE from "three";
import { shared } from "./paint.mjs";

const ART = "../street/art/", loader = new THREE.TextureLoader(), images = new Map();
function picture(name, clamp) {
  if (!images.has(name)) images.set(name, new Promise((done) => loader.load(`${ART}${name}.webp`, (t) => {
    t.colorSpace = THREE.SRGBColorSpace;
    t.wrapS = t.wrapT = clamp ? THREE.ClampToEdgeWrapping : THREE.RepeatWrapping;
    t.anisotropy = 8;
    done(t);
  }, undefined, () => done(null))));
  return images.get(name);
}

export class Models {
  constructor(buffer) {
    const long = new DataView(buffer).getInt32(4, true);
    this.head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 8, long)));
    this.base = Math.ceil((8 + long) / 4) * 4;
    this.buffer = buffer;
  }
  slice(Type, [at, n]) { return new Type(this.buffer, this.base + at, n); }
  shape(p) {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(this.slice(Float32Array, p.p), 3));
    g.setAttribute("normal", new THREE.InterleavedBufferAttribute(new THREE.InterleavedBuffer(this.slice(Int8Array, p.n), 4), 3, 0, true));
    g.setAttribute("uv", new THREE.BufferAttribute(this.slice(Float32Array, p.uv), 2));
    g.setIndex(new THREE.BufferAttribute(this.slice(Uint32Array, p.i), 1));
    return g;
  }
  async paint(extra) {
    this.paints = await Promise.all(this.head.materials.map(async (m) => {
      const map = m.map ? await picture(m.map, m.clamp) : null, out = new THREE.MeshStandardMaterial({ map, roughness: 1 - 0.72 * m.smooth, side: THREE.DoubleSide, alphaTest: m.cut });
      out.color.setRGB(...m.color, THREE.SRGBColorSpace);
      if (/^(front\d+|shops)$/.test(m.map)) {
        out.emissiveMap = m.map === "shops" ? map : await picture(`${m.map}_e`);
        out.emissive.set(m.map === "shops" ? 0xffc080 : 0xffcf98);
        out.userData.glow = m.map === "shops" ? 0.75 : 1.5;
      }
      extra?.(out, m);
      return out;
    }));
    return this.paints;
  }
}

/** Cut a material off outside a circle round the square; the land also gets a grain of stone close by. */
function trim(material, edge, stone, land = false) {
  material.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, { stone: { value: stone }, zenith: shared.zenith, facing: shared.facing, behind: shared.behind, sunWay: shared.sunWay, wet: shared.wet });
    s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vHere, vWorld;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvHere = position; vWorld = (modelMatrix * vec4(position, 1.)).xyz;");
    s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying vec3 vHere, vWorld; uniform sampler2D stone; uniform vec3 zenith, facing, behind, sunWay; uniform float wet;")
      .replace("#include <clipping_planes_fragment>", `if (dot(vHere.xz, vHere.xz) > ${(edge * edge).toFixed(1)}) discard;`);
    if (stone) s.fragmentShader = s.fragmentShader.replace("#include <map_fragment>", `#include <map_fragment>
      float closeBy = 1. - smoothstep(60., 130., distance(vWorld, cameraPosition)); vec3 rock = texture2D(stone, vHere.xz / 4.2).rgb;
      diffuseColor.rgb *= mix(vec3(1.), rock / max(.05, textureLod(stone, vec2(.5), 9.).g) * vec3(1., .97, .92), closeBy * .8); diffuseColor.rgb *= 1. - .4 * wet;`)
      .replace("#include <opaque_fragment>", `vec3 look = normalize(vWorld - cameraPosition), r = reflect(look, vec3(0., 1., 0.)); float near = .5 + .5 * dot(normalize(r.xz + 1e-5), normalize(sunWay.xz));
      outgoingLight += mix(mix(behind, facing, near * near), zenith, smoothstep(0., .8, r.y)) * (.03 + .97 * pow(1. - clamp(-look.y, 0., 1.), 5.)) * mix(.16 + .22 * diffuseColor.g, ${land ? .12 : .5}, wet);\n#include <opaque_fragment>`);
  };
  material.customProgramCacheKey = () => `trim${edge}${stone ? 1 : 0}${land}`;
}

export class Square {
  constructor(key, buffer) { this.key = key; this.models = new Models(buffer); this.head = this.models.head; this.x = this.head.x; this.z = -this.head.z; this.edge = this.head.reach - 14; }
  async build() {
    const { head, models } = this, stone = await picture(head.kora ? "paving" : "asphalt"), edge = this.edge;
    const paints = await models.paint((m, d) => trim(m, edge, null));
    const world = (this.world = new THREE.Group());
    world.position.set(this.x, 0, this.z);
    for (const m of head.meshes) {
      const mesh = new THREE.Mesh(models.shape(m), paints[m.m]);
      mesh.geometry.computeBoundingSphere();
      if (mesh.geometry.boundingSphere.radius > head.reach * 1.3) trim(mesh.material, edge, stone, true);
      else if (/^(paving|setts|asphalt)$/.test(head.materials[m.m].map)) trim(mesh.material, edge, await picture(head.materials[m.m].map));
      mesh.castShadow = mesh.receiveShadow = true;
      world.add(mesh);
    }
    this.walls = models.slice(Uint8Array, head.walls);
    this.roads = models.slice(Uint8Array, head.roads);
    this.birds = [];
    this.stalls = [];
    const spot = new THREE.Object3D();
    for (const model of head.models) {
      const at = models.slice(Float32Array, model.at), n = at.length / 7;
      if (model.kind === 21) { for (let i = 0; i < n; i++) this.birds.push([at[7 * i], at[7 * i + 1], at[7 * i + 2], at[7 * i + 3], at[7 * i + 4]]); this.feathers ??= model.parts; continue; }
      const wide = { 8: 1.15, 9: 1.1, 10: 0.6, 11: 1, 12: 0.8, 13: 0.7, 14: 0.7, 15: 0.7, 20: 0.9 }[model.kind] ?? (model.kind < 6 ? 0.35 : 0), keep = [];
      for (let i = 0; i < n; i++) if (Math.hypot(at[7 * i], at[7 * i + 2]) < edge) { keep.push(i); if (model.kind === 8 || model.kind === 9 || model.kind === 11) this.stalls.push({ x: this.x + at[7 * i], z: this.z + at[7 * i + 2] }); if (wide) this.fill(at[7 * i], at[7 * i + 2], wide); }
      if (!keep.length) continue;
      for (const part of model.parts) {
        const paint = paints[part.m].clone(); // instances sit at their own origin, so the circle does not apply to them
        paint.onBeforeCompile = () => {};
        paint.customProgramCacheKey = () => "model";
        const many = new THREE.InstancedMesh(models.shape(part), paint, keep.length);
        keep.forEach((i, k) => { spot.position.set(at[7 * i], at[7 * i + 1], at[7 * i + 2]); spot.rotation.y = at[7 * i + 3]; spot.scale.set(at[7 * i + 4], at[7 * i + 5], at[7 * i + 6]); spot.updateMatrix(); many.setMatrixAt(k, spot.matrix); });
        many.receiveShadow = true;
        many.castShadow = keep.length < 160;
        many.computeBoundingSphere();
        world.add(many);
      }
    }
    return this;
  }
  cell(x, z) { return Math.floor((z + this.head.reach) * 2) * this.head.cells + Math.floor((x + this.head.reach) * 2); }
  fill(x, z, r) {
    const { reach } = this.head;
    for (let a = -r; a <= r; a += 0.4) for (let b = -r; b <= r; b += 0.4) {
      if (a * a + b * b > r * r || Math.abs(x + a) >= reach || Math.abs(z + b) >= reach) continue;
      const k = this.cell(x + a, z + b);
      this.walls[k >> 3] |= 1 << (k & 7);
    }
  }
  has(x, z) { return (x - this.x) ** 2 + (z - this.z) ** 2 < this.edge * this.edge; }
  /** World position; true when a wall, a stall or the stupa is there. */
  shut(x, z) {
    x -= this.x; z -= this.z;
    const kora = this.head.kora;
    if (kora) { const dx = x - kora.x, dz = z - kora.z, n = kora.wall.length, t = ((Math.atan2(dx, -dz) / (Math.PI * 2) + 1) % 1) * n; if (Math.hypot(dx, dz) < kora.wall[Math.floor(t) % n] + 0.75) return true; }
    const k = this.cell(x, z);
    return (this.walls[k >> 3] >> (k & 7) & 1) === 1;
  }
  night(on) { this.world.traverse((o) => { if (o.material?.userData.glow) o.material.emissiveIntensity = on * o.material.userData.glow; }); }
  dispose() { this.world.removeFromParent(); this.world.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); }); }
}
