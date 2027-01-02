// Mapped bridges as surfaces to ride on (KRB1 from scripts/pack_ride_web.py). Their heights are made up: a slight arch from bank to bank.
const CELL = 64;
export class Bridges {
  constructor(buffer) {
    const v = new DataView(buffer);
    if (v.getUint32(0, true) !== 0x3142524b) throw new Error("The bridge file is damaged.");
    this.cells = new Map();
    this.count = v.getInt32(4, true);
    for (let b = 0, at = 8; b < this.count; b++) {
      const n = v.getInt32(at, true), half = v.getFloat32(at + 4, true), walkway = v.getInt32(at + 8, true) > 0, p = new Float32Array(buffer, at + 12, 3 * n);
      at += 12 + 12 * n;
      for (let i = 0; i < n - 1; i++) {
        const [ax, ay, az, bx, by, bz] = p.subarray(3 * i, 3 * i + 6), long = Math.hypot(bx - ax, bz - az);
        if (long < 0.01) continue;
        const s = { ax, ay, az, by, dx: (bx - ax) / long, dz: (bz - az) / long, long, half, walkway, ends: (i === 0 ? 1 : 0) + (i === n - 2 ? 2 : 0) };
        for (let c = Math.floor((Math.min(ax, bx) - half) / CELL); c <= Math.floor((Math.max(ax, bx) + half) / CELL); c++)
          for (let r = Math.floor((Math.min(az, bz) - half) / CELL); r <= Math.floor((Math.max(az, bz) + half) / CELL); r++) {
            const k = c * 4096 + r;
            this.cells.has(k) ? this.cells.get(k).push(s) : this.cells.set(k, [s]);
          }
      }
    }
  }
  /** The highest deck at a point that passes the test, or -Infinity. */
  top(x, z, test) {
    let best = -Infinity;
    for (const s of this.cells.get(Math.floor(x / CELL) * 4096 + Math.floor(z / CELL)) ?? []) {
      const along = (x - s.ax) * s.dx + (z - s.az) * s.dz, side = Math.abs((x - s.ax) * s.dz - (z - s.az) * s.dx);
      if (side > s.half || along < -0.3 || along > s.long + 0.3) continue;
      const y = s.ay + ((s.by - s.ay) * Math.min(s.long, Math.max(0, along))) / s.long;
      if (y > best && test(y, s)) best = y;
    }
    return best;
  }
  /** What somebody at this height stands on: a deck no more than a step above them. */
  from(x, z, height) { return this.top(x, z, (y) => y < height + 0.7); }
  /** The deck for something heading along the bridge; a road that passes under it is left alone. */
  along(x, z, yaw) { const fx = -Math.sin(yaw), fz = -Math.cos(yaw); return this.top(x, z, (y, s) => Math.abs(fx * s.dx + fz * s.dz) > 0.85); }
}
