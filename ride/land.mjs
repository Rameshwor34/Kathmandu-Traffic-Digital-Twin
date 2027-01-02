// Heights of the land (KRL1 from scripts/pack_ride_web.py). x runs east and z south, in metres from the project's origin.
/** Raise this when packed data or its format changes, so that no browser mixes old data with new code. */
export const DATA = 4;
export async function fetchGz(url, tell) {
  const reply = await fetch(`${url}?v=${DATA}`);
  if (!reply.ok) throw new Error(`Part of the city could not be downloaded (${reply.status}). Check the connection and try again.`);
  let body = reply.body;
  if (tell) body = body.pipeThrough(new TransformStream({ transform(part, out) { tell(part.length); out.enqueue(part); } }));
  return new Response(body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
}

export class Land {
  constructor(buffer) {
    const v = new DataView(buffer);
    if (v.getUint32(0, true) !== 0x314c524b) throw new Error("The land file is damaged.");
    const ni = v.getInt32(4, true), nj = v.getInt32(8, true), low = v.getFloat32(28, true);
    const oi = v.getInt32(32, true), oj = v.getInt32(36, true);
    const grid = (n, m, at, step) => {
      const d = new Int32Array(buffer, at, n * m), h = new Float32Array(n * m);
      for (let j = 0, left = 0; j < m; j++) {
        let run = (left += d[j * n]);
        h[j * n] = low + run * step;
        for (let i = 1; i < n; i++) h[j * n + i] = low + (run += d[j * n + i]) * step;
      }
      return h;
    };
    this.inner = { n: ni, m: nj, step: 30, x: v.getFloat32(20, true), z: -v.getFloat32(24, true), h: grid(ni, nj, 52, 0.02) };
    this.outer = { n: oi, m: oj, step: v.getFloat32(40, true), x: v.getFloat32(44, true), z: -v.getFloat32(48, true), h: grid(oi, oj, 52 + 4 * ni * nj, 0.2) };
  }
  /** Height at a point, on the same triangles that are drawn. */
  at(x, z) {
    const g = this.inner, u = Math.min(g.n - 1.001, Math.max(0, (x - g.x) / 30)), v = Math.min(g.m - 1.001, Math.max(0, (z - g.z) / 30));
    const i = u | 0, j = v | 0, a = u - i, b = v - j, k = j * g.n + i, h = g.h;
    return a + b <= 1 ? h[k] * (1 - a - b) + h[k + 1] * a + h[k + g.n] * b : h[k + g.n + 1] * (a + b - 1) + h[k + g.n] * (1 - a) + h[k + 1] * (1 - b);
  }
}
