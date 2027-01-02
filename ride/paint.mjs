// Materials of the ride: one picture stack for the whole city, the land, the sky and the light of each hour.
import * as THREE from "three";
import { LAYER } from "./city.mjs";

const ART = "../street/art/";
export const HOURS = {
  morning: { label: "Morning", way: [0.62, 0.62, -0.5], zenith: [0.13, 0.3, 0.7], facing: [0.9, 0.92, 0.94], behind: [0.56, 0.7, 0.88], halo: [0.5, 0.44, 0.34], sun: [0xfff0d8, 4.1], sky: [0xdfeaff, 0xc4ab90, 2.7], fog: 0xbccbd6, expose: 0.94, night: 0, cover: 0.53 },
  golden: { label: "Golden hour", way: [-0.9, 0.27, 0.36], zenith: [0.12, 0.25, 0.56], facing: [1.25, 0.78, 0.42], behind: [0.5, 0.5, 0.62], halo: [1.3, 0.72, 0.28], sun: [0xffb066, 4.4], sky: [0xc4cdf0, 0xbd9674, 2.75], fog: 0xc4a78e, expose: 0.98, night: 0.25, cover: 0.5 },
  dusk: { label: "Dusk", way: [-0.95, 0.075, 0.3], zenith: [0.035, 0.06, 0.2], facing: [0.95, 0.34, 0.16], behind: [0.17, 0.15, 0.3], halo: [0.9, 0.3, 0.12], sun: [0xff7440, 1.1], sky: [0x979fdc, 0x6a555a, 2.3], fog: 0x57475a, expose: 1.1, night: 1, cover: 0.47 },
  night: { label: "Night", way: [0.35, 0.62, 0.45], zenith: [0.007, 0.012, 0.04], facing: [0.05, 0.05, 0.085], behind: [0.05, 0.042, 0.06], halo: [0.12, 0.13, 0.17], sun: [0xa9bdf0, 0.85], sky: [0x7484c8, 0x5c4a48, 1.9], fog: 0x232840, expose: 1.36, night: 1, cover: 0.5 },
};
// A whole day: the hours in order and when each is reached. The days of this game are short and the nights shorter.
const ROUND = [[0, "morning"], [0.42, "morning"], [0.56, "golden"], [0.66, "dusk"], [0.74, "night"], [0.9, "night"], [1, "morning"]];
export function between(t) {
  const i = Math.max(1, ROUND.findIndex(([at]) => at > t)), [a, from] = ROUND[i - 1], [b, to] = ROUND[i], k = (t - a) / (b - a), A = HOURS[from], B = HOURS[to];
  const mix = (p, q) => p + (q - p) * k, hue = (p, q) => new THREE.Color(p).lerp(new THREE.Color(q), k), all = (p, q) => p.map((v, n) => mix(v, q[n]));
  const h = { label: "Day passes", sun: [hue(A.sun[0], B.sun[0]), mix(A.sun[1], B.sun[1])], sky: [hue(A.sky[0], B.sky[0]), hue(A.sky[1], B.sky[1]), mix(A.sky[2], B.sky[2])], fog: hue(A.fog, B.fog) };
  for (const n of ["way", "zenith", "facing", "behind", "halo"]) h[n] = all(A[n], B[n]);
  for (const n of ["expose", "night", "cover"]) h[n] = mix(A[n], B[n]);
  h.way[1] = Math.max(0.07, h.way[1]);
  return h;
}

async function bitmap(url) {
  const reply = await fetch(url);
  if (!reply.ok) throw new Error(`A picture is missing (${url.split("/").pop()}).`);
  return createImageBitmap(await reply.blob());
}
/** Load pictures as the layers of one texture. */
export async function stack(urls, size, tell = () => {}) {
  const data = new Uint8Array(size * size * 4 * urls.length), c = new OffscreenCanvas(size, size), g = c.getContext("2d", { willReadFrequently: true });
  const images = await Promise.all(urls.map(async (u) => { const b = Array.isArray(u) ? [await bitmap(u[0]), ...u.slice(1)] : [await bitmap(u)]; tell(); return b; }));
  images.forEach(([im, x = 0, y = 0, w = im.width, h = im.height], i) => { g.drawImage(im, x, y, w, h, 0, 0, size, size); data.set(g.getImageData(0, 0, size, size).data, i * size * size * 4); });
  const t = new THREE.DataArrayTexture(data, size, size, urls.length);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.minFilter = THREE.LinearMipmapLinearFilter;
  t.magFilter = THREE.LinearFilter;
  t.generateMipmaps = true;
  t.anisotropy = 8;
  t.onUpdate = () => { t.image.data = null; }; // the graphics card has it now
  t.needsUpdate = true;
  return t;
}

export const shared = {
  wet: { value: 0 }, night: { value: 0 }, holes: { value: Array.from({ length: 5 }, () => new THREE.Vector3(0, 0, 0)) },
  zenith: { value: new THREE.Color() }, facing: { value: new THREE.Color() }, behind: { value: new THREE.Color() }, sunWay: { value: new THREE.Vector3() }, clock: { value: 0 },
  lights: { value: Array.from({ length: 16 }, () => new THREE.Vector4(0, 0, 0, 0)) },
};
const POOLS = `uniform vec4 lights[16];
  vec3 pools(vec3 at, vec3 n) { float sum = 0.; for (int i = 0; i < 16; i++) { if (lights[i].w <= 0.) continue; vec3 to = lights[i].xyz - at; float d2 = dot(to, to); if (d2 < 260.) sum += lights[i].w * max(0., dot(n, to) / sqrt(d2) * .8 + .2) / (1.2 + d2 * .32) * smoothstep(260., 60., d2); } return vec3(1., .64, .3) * sum; }`;
const SKYWARD = `uniform vec3 zenith, facing, behind, sunWay; uniform float wet, night;
  vec3 mirrored(vec3 look, float clean) { vec3 r = reflect(look, vec3(0., 1., 0.)); float near = .5 + .5 * dot(normalize(r.xz + 1e-5), normalize(sunWay.xz));
    vec3 rim = mix(behind, facing, near * near); return mix(rim, zenith, smoothstep(0., .8, r.y)) * (.03 + .97 * pow(1. - clamp(-look.y, 0., 1.), 5.)) * clean; }`;

// Strings of small lamps hang down some house fronts after dark, as at Tihar. Which fronts have them is invented.
const STRINGS = `if (night > .5 && layer < 15.5 && abs(vTex.x) < 1e5) { vec3 face = normalize(cross(dFdx(vWorld), dFdy(vWorld))); if (abs(face.y) < .3) { vec2 run = normalize(vec2(-face.z, face.x) + 1e-5); float u = dot(vWorld.xz, run), lot = floor(u / 9.) + floor(dot(vWorld.xz, normalize(face.xz)) / 6.) * 17.; float pick = fract(sin(lot * 12.9898) * 43758.5);
  if (pick < .16) { float far = distance(vWorld, cameraPosition); vec2 g = vec2(u / 1.15, vWorld.y / .24); vec2 f = abs(fract(g) - .5) * vec2(1.15, .24); float r = .04 + far * .0013, dotty = smoothstep(r, r * .35, length(f)) * smoothstep(170., 50., far); vec3 tone = pick < .1 ? vec3(1., .62, .22) : pick < .13 ? vec3(.35, .5, 1.) : vec3(1., .3, .22); lamp += tone * (dotty * 4.5 + .1) * (.8 + .2 * sin(clock * 2. + floor(g.y) * .7 + lot)); } } }
`;
export function cityMaterial(city, glow) {
  const m = new THREE.MeshStandardMaterial({ roughness: 0.92, metalness: 0, side: THREE.DoubleSide });
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, shared, { city: { value: city }, glow: { value: glow } });
    s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>
      attribute float shade; attribute vec4 tex; varying vec4 vTex; varying vec3 vAt, vWorld; varying float vShade;`)
      .replace("#include <begin_vertex>", `#include <begin_vertex>
      vTex = tex * vec4(vec2(1. / 1024.), 1., 1.); vAt = position * .02; vShade = shade * .001; vWorld = (modelMatrix * vec4(position, 1.)).xyz;`);
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
      varying vec4 vTex; varying vec3 vAt, vWorld; varying float vShade; uniform highp sampler2DArray city; uniform highp sampler2DArray glow; uniform float clock; uniform vec3 holes[5]; const vec3 OLD[5] = vec3[5](vec3(2703., 422., 130.), vec3(-1420., 1075., 420.), vec3(318., 4500., 380.), vec3(10490., 4790., 420.), vec3(11150., 4600., 340.)); ${SKYWARD} ${POOLS}
      float gloss = 0.; vec3 lamp = vec3(0.);
      float speck(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); vec4 h = fract(sin(vec4(0., 1., 57., 58.) + dot(i, vec2(1., 57.))) * 43758.5453); return mix(mix(h.x, h.y, f.x), mix(h.z, h.w, f.x), f.y); }`)
      .replace("#include <clipping_planes_fragment>", "for (int i = 0; i < 5; i++) if (holes[i].z > 0. && distance(vWorld.xz, holes[i].xy) < holes[i].z) discard;")
      .replace("#include <map_fragment>", `
      float layer = floor(vTex.z + .5); bool flatTop = layer > 15.5 && layer < 28.5, plain = layer > 61.5;
      vec2 at = flatTop ? (layer > 25.5 ? vAt.xz * .25 : vAt.xz * .125) : vTex.xy;
      vec3 picture = texture(city, vec3(at, plain ? 0. : layer)).rgb;
      if (layer > 25.5 && layer < 26.5) { mat2 r = mat2(.8, .6, -.6, .8); picture = mix(texture(city, vec3(r * vWorld.xz * .13, layer)).rgb, texture(city, vec3(vWorld.zx * .31 + .37, layer)).rgb, .2 + .6 * speck(vWorld.xz * .09)); }
      if (plain) { int t = int(floor(vTex.w + .5)) & 65535; vec3 c = vec3(float(t >> 11) / 31., float((t >> 5) & 63) / 63., float(t & 31) / 31.); picture = pow(c, vec3(2.2)) * (.9 + .2 * speck(vWorld.xz * 1.7 + vWorld.y)); }
      if (layer > 25.5 && layer < 28.5) { float worn = speck(vWorld.xz * .11) * .6 + speck(vWorld.xz * .031) * .4; picture *= .78 + .5 * worn; if (layer < 26.5) picture = mix(picture, vec3(.2, .165, .125), .28 * smoothstep(.45, .8, worn));
        gloss = mix(.1, smoothstep(.25, .62, speck(vWorld.xz * .23) * .7 + speck(vWorld.xz * 1.9) * .3), wet); picture *= 1. - .48 * wet; }
      else if (flatTop) { picture *= .8 + .35 * speck(vWorld.xz * .07); gloss = .35 * wet; picture *= 1. - .25 * wet; }
      if (layer > 61.5 && layer < 62.5) { picture *= .75; gloss = .9; }
      diffuseColor.rgb = picture * vShade;
      if (night > 0.) { if (layer < 15.5) lamp = texture(glow, vec3(vTex.xy, layer)).rgb * vec3(2.1, 1.45, .85); else if (layer > 29.5 && layer < 33.5) lamp = picture * vec3(1.5, 1.15, .8); else if (layer > 33.5 && layer < 34.5) lamp = picture * .8; }`)
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = mix(roughness, flatTop ? .24 : .1, gloss * (flatTop ? wet * .9 + .1 : 1.));")
      .replace("#include <emissivemap_fragment>", STRINGS + "totalEmissiveRadiance += lamp * night; if (night > .5) totalEmissiveRadiance += diffuseColor.rgb * pools(vWorld, normalize(cross(dFdx(vWorld), dFdy(vWorld))));")
      .replace("#include <opaque_fragment>", "outgoingLight += mirrored(normalize(vWorld - cameraPosition), gloss);\n#include <opaque_fragment>");
  };
  return m;
}

/** The land from an aerial colour picture, with the grain of earth close by. */
export function landMaterial(map, city, inner) {
  const m = new THREE.MeshStandardMaterial({ map, roughness: 0.97 });
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, shared, { city: { value: city } });
    s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vWorld;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvWorld = position;");
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
      varying vec3 vWorld; uniform highp sampler2DArray city; uniform vec3 holes[5]; const vec3 OLD[5] = vec3[5](vec3(2703., 422., 130.), vec3(-1420., 1075., 420.), vec3(318., 4500., 380.), vec3(10490., 4790., 420.), vec3(11150., 4600., 340.)); ${SKYWARD} ${POOLS}`)
      .replace("#include <emissivemap_fragment>", "if (night > .5) totalEmissiveRadiance += diffuseColor.rgb * pools(vWorld, vec3(0., 1., 0.));")
      .replace("#include <clipping_planes_fragment>", inner ? `if (vWorld.x > ${inner[0].toFixed(1)} && vWorld.x < ${inner[1].toFixed(1)} && vWorld.z > ${inner[2].toFixed(1)} && vWorld.z < ${inner[3].toFixed(1)}) discard;`
        : "for (int i = 0; i < 5; i++) if (holes[i].z > 0. && distance(vWorld.xz, holes[i].xy) < holes[i].z) discard;")
      .replace("#include <map_fragment>", inner ? "#include <map_fragment>\n diffuseColor.rgb *= vec3(.86, .95, .9);" : `#include <map_fragment>
        float close = 1. - smoothstep(60., 260., distance(vWorld, cameraPosition));
        vec3 dirt = texture(city, vec3(vWorld.xz / 5., ${LAYER.asphalt}.)).rgb;
        float green = smoothstep(.0, .05, diffuseColor.g - max(diffuseColor.r, diffuseColor.b) * .97);
        float turf = texture(city, vec3(vWorld.xz / 83., 16.)).g * .9 + texture(city, vec3(vWorld.zx / 29., 17.)).g * .5 + 1.2 * (dirt.g - .12);
        vec3 soil = mix(vec3(.15, .118, .082) * (.55 + 4. * dirt.g), vec3(.07, .1, .03) * (.6 + 5. * dirt.g), max(green, smoothstep(.27, .4, turf) * .9));
        float old = 0., edge = texture(city, vec3(vWorld.xz / 61., 16.)).r * 90.; // brick paving round the old squares
        for (int i = 0; i < 5; i++) old = max(old, 1. - smoothstep(OLD[i].z - 50., OLD[i].z, distance(vWorld.xz, OLD[i].xy) + edge));
        vec3 laid = texture(city, vec3(vWorld.xz / 2.6, ${LAYER.paving + 1}.)).rgb * vec3(.95, .74, .62);
        soil = mix(soil, laid, old * (1. - .75 * smoothstep(.62, .8, turf)));
        diffuseColor.rgb = mix(diffuseColor.rgb * vec3(.68, .72, .6), soil, close * .85) * (1. - .3 * wet);`);
  };
  m.customProgramCacheKey = () => (inner ? "far land" : "near land");
  return m;
}

/** A snowy skyline for the sky's northern edge. Drawn from noise: a likeness of the range and not its survey. */
function snows() {
  const w = 2048, h = 160, c = document.createElement("canvas"), g = c.getContext("2d");
  c.width = w; c.height = h;
  const n = (x, k) => { const i = Math.floor(x), f = x - i, r = (q) => { const s = Math.sin(q * 127.1 + k * 311.7) * 43758.5; return s - Math.floor(s); }; return r(i) + (r(i + 1) - r(i)) * f; };
  const top = [];
  for (let x = 0; x < w; x++) { const u = x / w; let y = 0; for (const [f, a] of [[7, 0.5], [17, 0.3], [41, 0.17], [97, 0.09], [230, 0.05]]) y += a * (1 - Math.abs(2 * n(u * f, f) - 1)); top.push(h - h * (0.2 + 0.78 * y) * Math.sin(Math.PI * Math.min(1, Math.max(0, u))) ** 0.5); }
  const im = g.createImageData(w, h);
  for (let x = 0; x < w; x++) for (let y = Math.max(0, Math.floor(top[x])); y < h; y++) {
    const slope = top[Math.min(w - 1, x + 3)] - top[Math.max(0, x - 3)], rib = n(x * 0.13 + y * 0.09 * Math.sign(slope || 1), 5) * 0.5 + n(x * 0.4, y >> 2) * 0.25, deep = (y - top[x]) / (h * 0.55), lit = Math.min(1, Math.max(0, 0.62 - slope * 0.05 + rib * 0.35)), k = 4 * (y * w + x);
    im.data[k] = 255 * lit; im.data[k + 1] = 255 * Math.min(1, deep); im.data[k + 2] = 0; im.data[k + 3] = 255 * Math.min(1, (y - top[x]) * 0.7);
  }
  g.putImageData(im, 0, 0);
  const t = new THREE.CanvasTexture(c);
  t.premultiplyAlpha = false;
  t.wrapS = THREE.ClampToEdgeWrapping;
  return t;
}

export function skyDome() {
  const sky = new THREE.Mesh(new THREE.SphereGeometry(9000, 48, 24), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: { zenith: shared.zenith, facing: shared.facing, behind: shared.behind, way: shared.sunWay, night: shared.night, wet: shared.wet, clock: shared.clock, halo: { value: new THREE.Color() }, cover: { value: 0.5 }, peaks: { value: snows() } },
    vertexShader: "varying vec3 d; void main(){ d = position; gl_Position = projectionMatrix * vec4(mat3(modelViewMatrix) * position, 1.); gl_Position.z = gl_Position.w * .999999; }",
    fragmentShader: `varying vec3 d; uniform vec3 zenith, facing, behind, halo, way; uniform float cover, night, wet, clock; uniform sampler2D peaks;
      float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f); return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y); }
      float cloud(vec2 p){ float s = 0., a = .5; for(int i = 0; i < 5; i++){ s += a * noise(p); p = p * 2.03 + 17.; a *= .5; } return s; }
      void main(){ vec3 n = normalize(d); float up = max(n.y, 0.), near = .5 + .5 * dot(normalize(n.xz + 1e-5), normalize(way.xz));
        vec3 rim = mix(behind, facing, near * near), c = mix(zenith, rim, pow(1. - up, 4.2));
        float angle = acos(clamp(dot(n, normalize(way)), -1., 1.)); c += halo * (exp(-angle * 3.6) * .5 + smoothstep(.014, .010, angle) * 6.) * (1. - wet);
        if(night > .6 && n.y > .05){ vec2 q = n.xz / (n.y + .4) * 130.; float s = hash(floor(q)); c += step(.9965, s) * smoothstep(.5, .1, length(fract(q) - .5)) * (1. - wet) * .5; }
        float north = atan(n.x, -n.z); vec2 p = vec2(north / 2.5 + .5, (n.y + .004) / .14);
        if(p.x > 0. && p.x < 1. && p.y > 0. && p.y < 1. && wet < .9){ vec4 s = texture2D(peaks, p); vec3 snow = mix(mix(behind, zenith, .35) * .8, mix(vec3(1.), facing, .55) * (1. - night * .55), s.r); snow = mix(snow, rim, .18 + .72 * s.g); c = mix(c, snow, s.a * (1. - wet)); }
        if(n.y > .02){ vec2 q = n.xz / (n.y + .12) * 1.15; float k = smoothstep(cover - wet * .3, cover + .26 - wet * .1, cloud(q + 3. + clock * .004)) * smoothstep(.05, .2, n.y); c = mix(c, mix(rim * 1.2 + halo * .22 * near, rim * .55, wet), k * mix(.8, 1., wet)); }
        gl_FragColor = vec4(c, 1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  }));
  sky.frustumCulled = false;
  sky.renderOrder = -1;
  return sky;
}

export const fronts = (touch) => [
  ...Array.from({ length: 16 }, (_, i) => `${ART}front${i}.webp`), ...Array.from({ length: 10 }, (_, i) => `${ART}roof${i}.webp`),
  `${ART}asphalt.webp`, `${ART}paving.webp`, `${ART}setts.webp`, `${ART}brick.webp`,
  ...[[0, 0], [1, 0], [0, 1], [1, 1]].map(([x, y]) => [`${ART}shops.webp`, x * 1024, y * 1024, 1024, 1024]), "signs.webp",
];
export const windows = Array.from({ length: 16 }, (_, i) => `${ART}front${i}_e.webp`);
