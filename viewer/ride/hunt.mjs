// The mask hunt: twelve Lakhe masks hidden round the valley. The story, clues and places are this project's own.
import * as THREE from "three";
// place, how far from it in metres (east, south), and the clue
export const MASKS = [
  ["Asan Tol", 24, -18, "Where six lanes trade rice and brass, look behind the busiest corner."],
  ["Basantapur Durbar", -38, 46, "Kings were crowned near nine storeys of brick. I rest among the sellers."],
  ["Boudhanath", 62, 40, "Walk as the sun walks, round the white dome, and watch the outer wall."],
  ["Patan Durbar Square", 30, -44, "Three courts stand in a row in the city of crafts. Look past the northern one."],
  ["Nyatapola Temple", 26, 30, "Five roofs, five steps, five pairs of guards. I watch them from the square."],
  ["Pashupatinath", -24, 34, "Gold above, silver doors below. The bull turns its back to me."],
  ["Swayambhunath", 40, 30, "The monkeys on the hill know where I am. They will not tell."],
  ["Maitighar Mandala", 16, 18, "A great wheel of colour lies where the big roads meet."],
  ["Changu Narayan", -16, -14, "The oldest of them all, alone on its ridge in the east."],
  ["Rani Pokhari", -98, 6, "A queen's pond. Look where the causeway meets the shore."],
  ["Singha Durbar", -96, 30, "White columns and many clerks. I wait on the lawn in front."],
  ["Pottery Square", 12, 14, "Clay turns here before it meets the fire."],
].map(([place, dx, dz, clue], id) => ({ id, place, dx, dz, clue }));
export const PRIZE = 1500;
/** How close the nearest mask that is still hidden is, in words. */
export const warmth = (d) => (d < 30 ? "Very hot" : d < 90 ? "Hot" : d < 200 ? "Warm" : null);

/** A Lakhe mask: red face, gold crown, big eyes and a mane. */
export function mask() {
  const c = document.createElement("canvas"), g = c.getContext("2d"); c.width = c.height = 256;
  const disc = (x, y, r, f, ry = r) => { g.fillStyle = f; g.beginPath(); g.ellipse(x, y, r, ry, 0, 0, 7); g.fill(); };
  for (let i = 0; i < 40; i++) { const a = (i / 40) * 6.283; g.strokeStyle = i % 2 ? "#1a0f0c" : "#3a1710"; g.lineWidth = 15; g.beginPath(); g.moveTo(128 + Math.cos(a) * 70, 138 + Math.sin(a) * 76); g.lineTo(128 + Math.cos(a) * 112, 138 + Math.sin(a) * 114); g.stroke(); }
  disc(128, 142, 78, "#b3160f", 84); disc(128, 176, 46, "#d8281b", 40);
  g.fillStyle = "#e5b02c"; g.beginPath(); g.moveTo(46, 92); for (let i = 0; i <= 5; i++) { g.lineTo(46 + i * 33, i % 2 ? 72 : 88); if (i < 5) g.lineTo(62 + i * 33, 22 + 10 * Math.abs(i - 2)); } g.lineTo(210, 92); g.quadraticCurveTo(128, 64, 46, 92); g.fill();
  for (let i = 0; i < 5; i++) disc(62 + i * 33, 60 + 3 * Math.abs(i - 2), 7, i % 2 ? "#1d7a5c" : "#c41a12");
  for (const s of [-1, 1]) { disc(128 + s * 34, 130, 23, "#f4ead2"); disc(128 + s * 32, 132, 11, "#16100e"); disc(128 + s * 29, 128, 4, "#fff"); g.strokeStyle = "#16100e"; g.lineWidth = 8; g.beginPath(); g.arc(128 + s * 34, 134, 31, s > 0 ? 4 : 3.9, s > 0 ? 5.6 : 5.45); g.stroke(); }
  disc(128, 156, 15, "#8f0f0a", 12); g.fillStyle = "#16100e"; g.beginPath(); g.ellipse(128, 189, 42, 17, 0, 0, 7); g.fill(); g.fillStyle = "#f4ead2"; for (let i = -3; i <= 3; i++) g.fillRect(123 + i * 11, 176, 9, 9); for (const s of [-1, 1]) { g.beginPath(); g.moveTo(128 + s * 36, 184); g.lineTo(128 + s * 24, 184); g.lineTo(128 + s * 31, 208); g.fill(); }
  disc(128, 104, 8, "#e5b02c");
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  const face = new THREE.SphereGeometry(0.62, 28, 20, Math.PI * 0.12, Math.PI * 0.76, Math.PI * 0.1, Math.PI * 0.8), p = face.attributes.position, uv = face.attributes.uv;
  for (let i = 0; i < p.count; i++) { uv.setXY(i, 0.5 + p.getX(i) / 1.22, 0.5 + p.getY(i) / 1.22); p.setZ(i, p.getZ(i) * 0.5); }
  face.computeVertexNormals();
  const o = new THREE.Group(), m = new THREE.Mesh(face, new THREE.MeshStandardMaterial({ map: t, emissive: 0xffffff, emissiveMap: t, emissiveIntensity: 0.35, roughness: 0.45, transparent: true, alphaTest: 0.35, side: THREE.DoubleSide }));
  const ring = new THREE.Mesh(new THREE.TorusGeometry(0.95, 0.03, 8, 44), new THREE.MeshBasicMaterial({ color: 0xffc94a }));
  o.add(m, ring); o.visible = false;
  return o;
}
