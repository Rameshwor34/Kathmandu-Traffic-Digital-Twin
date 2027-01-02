// The rider's motorcycle: steering with lean, wheelies, stoppies, burnouts, drifts and falls. No drawing here.
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const G = 9.81, BASE = 1.32;

/** Three invented machines. pull: drive (m/s2), top: m/s, hold: tyre grip, turn: how quickly it leans, lift: how readily the front rises. */
export const BIKES = {
  bullet: { name: "Thunder 350", note: "Steady and heavy. Easy to keep upright.", pull: 4.1, top: 31, hold: 0.92, turn: 2.0, lift: 0.85, tone: 0.8, paint: 0 },
  trail: { name: "Trail 200", note: "Light, tall and happy off the road.", pull: 4.9, top: 29, hold: 0.95, turn: 2.7, lift: 1.1, tone: 1.15, paint: 2, rough: 0.9 },
  street: { name: "Arrow 250", note: "Quickest on the Ring Road. Lifts its front easily.", pull: 6.1, top: 40, hold: 1.04, turn: 2.6, lift: 1.25, tone: 1.35, paint: 4 },
};

/** What the rider can do in the saddle while rolling. */
export const POSES = { free: "Hands free", namaste: "Namaste", stand: "Standing ride" };

export class Moto {
  constructor(x, z, yaw, kind = "bullet") { Object.assign(this, { x, z, yaw, kind, tuned: { engine: 0, tyres: 0, brakes: 0 } }); this.reset(); }
  reset() { Object.assign(this, { speed: 0, steer: 0, lean: 0, pitch: 0, spinUp: 0, slip: 0, slide: 0, down: 0, smoke: 0, trick: null, pose: null, travelled: 0 }); }
  get spec() { return BIKES[this.kind]; }
  /** way: gas 0..1, brake 0..1, turn -1 (left) to 1 (right), hard: rear brake, lift: pull the front up. free(x, z) says where wheels may go. */
  step(dt, { gas = 0, brake = 0, turn = 0, hard = false, lift = false }, { free = () => true, grip = 1, rough = false } = {}) {
    const b = this.spec, out = { fell: null, hit: 0, done: null };
    if (this.down > 0) {
      this.down -= dt;
      this.speed *= Math.exp(-dt * 2.4);
      const dx = -Math.sin(this.yaw + this.slide) * this.speed * dt, dz = -Math.cos(this.yaw + this.slide) * this.speed * dt;
      if (free(this.x + dx, this.z + dz)) { this.x += dx; this.z += dz; } else this.speed = 0;
      this.lean += ((this.lean < 0 ? -1.42 : 1.42) - this.lean) * Math.min(1, dt * 9);
      this.pitch *= Math.exp(-dt * 6);
      this.smoke = 0;
      if (this.down <= 0) { this.reset(); out.up = true; }
      return out;
    }
    const v = this.speed, fast = Math.abs(v), hold = b.hold * (1 + 0.05 * this.tuned.tyres) * grip * (rough ? b.rough ?? 0.66 : 1), pull = b.pull * (1 + 0.1 * this.tuned.engine), top = (b.top + 2 * this.tuned.engine) * (rough ? 0.5 + 0.25 * ((b.rough ?? 0.66) - 0.66) / 0.24 : 1);
    const fall = (why) => { out.fell = why; this.down = 2.6; this.trick = null; this.pose = null; this.lean = this.lean || turn * 0.1 || 0.1; return out; };

    // Both hands off the bars, or standing on the pegs: only while rolling, and braking brings the hands back.
    if (this.pose && (fast < 2.5 || ((brake || hard || lift) && this.pose !== "stand"))) this.pose = null;
    const handsOff = this.pose && this.pose !== "stand";

    // Along the road.
    const burn = hard && gas > 0.3 && fast < 2.2;
    this.smoke = burn ? Math.min(1, this.smoke + dt * 2) : Math.max(0, this.smoke - dt * 1.5);
    let a = 0;
    if (burn) { a = -v * 4; this.yaw -= turn * 1.9 * dt; }
    else {
      if (gas > 0 && v < top) a += Math.min(gas * pull * (1 - (Math.max(0, v) / top) ** 2) * (v < 1 ? 1.1 : 1), hold * G * 0.9);
      const stopping = Math.min((brake * 7.2 + (hard ? 4.6 : 0)) * (1 + 0.08 * this.tuned.brakes), hold * G * 0.92);
      if (v > 0.05) a -= Math.min(stopping, v / dt);
      else if (brake > 0 && v > -1.6) a -= 1.6;
      if (!gas) a -= Math.sign(v) * Math.min(0.55 + 0.012 * v * v, fast / dt);
    }
    this.speed = v + a * dt;
    if (v < 0 && !brake) this.speed = Math.min(0, this.speed + 2 * dt);

    // Steering: the handlebar at walking pace, leaning above it. The tyres set the limit.
    const most = Math.min(0.6, Math.atan((BASE * hold * G * 0.78) / Math.max(1, v * v))), goal = turn * most * (this.pitch > 0.12 ? 0.35 : handsOff ? 0.5 : 1);
    this.steer += clamp(goal - this.steer, -b.turn * dt * (0.25 + most), b.turn * dt * (0.25 + most));
    const rate = (this.speed / BASE) * Math.tan(this.steer);
    this.yaw -= rate * dt;
    if (fast < 1.4 && turn && (gas || brake) && !burn) this.yaw -= turn * 0.9 * dt; // feet down, turning on the spot
    this.lean += (-Math.atan((this.speed * rate) / G) - this.lean) * Math.min(1, dt * 8);

    // A locked or spinning rear wheel steps out while turning.
    const loose = hard && fast > 5 && Math.abs(turn) > 0.25;
    if (loose) this.slide += -turn * dt * (0.8 + 0.02 * fast) * (1.5 - hold * 0.5);
    else this.slide *= Math.exp(-dt * (3.4 * hold));
    if (loose) { this.yaw -= turn * 0.55 * dt; this.smoke = Math.max(this.smoke, 0.5); }
    if (Math.abs(this.slide) > 1.12) return fall("The rear wheel slid too far.");

    // Front wheel up (positive) or rear wheel up (negative), balanced on the throttle and the brake.
    const up = lift && gas > 0 && v > 1.5 && Math.abs(this.lean) < 0.5, nose = lift && brake > 0 && v > 5;
    if (up || this.pitch > 0) {
      const push = up ? (4.4 + 1.1 * gas * b.lift * (1 + 0.06 * this.tuned.engine)) * (1 - 0.25 * (v / top)) : 0;
      this.spinUp += (push - 4.7 * Math.cos(this.pitch * 1.05) + (up ? 0.9 : 0) - (brake || hard ? 7 : 0)) * dt;
      this.spinUp *= Math.exp(-dt * 1.1);
      this.pitch += this.spinUp * dt;
      if (this.pitch <= 0) { this.pitch = 0; this.spinUp = 0; }
    } else if (nose || this.pitch < 0) {
      this.spinUp += ((nose ? -4.6 * brake : 0) + 4.2) * dt - (nose ? 1.3 * dt : 0);
      if (!nose) this.spinUp += 4 * dt;
      this.pitch += this.spinUp * dt;
      if (this.pitch >= 0) { this.pitch = 0; this.spinUp = 0; }
    }
    if (this.pitch > 1.3) return fall("The front came up too far.");
    if (this.pitch < -0.95) return fall("The rear came up too far.");

    const course = this.yaw + this.slide, dx = -Math.sin(course) * this.speed * dt, dz = -Math.cos(course) * this.speed * dt;
    if (free(this.x + dx, this.z + dz)) { this.x += dx; this.z += dz; this.travelled += Math.hypot(dx, dz); }
    else {
      // Slide along a wall met at an angle and let it turn the front wheel; only a square hit stops the machine.
      const back = this.speed < 0 ? Math.PI : 0, go = Math.abs(this.speed) * dt, first = turn ? -Math.sign(turn) : 1;
      let bent = 0;
      for (const angle of [0.15, 0.35, 0.6, 0.9, 1.2, 1.45]) {
        for (const side of [first, -first]) {
          const c = course + back + side * angle, x = this.x - Math.sin(c) * go * Math.cos(angle), z = this.z - Math.cos(c) * go * Math.cos(angle);
          if (!free(x, z)) continue;
          this.x = x; this.z = z; bent = side * angle;
          break;
        }
        if (bent) break;
      }
      const force = bent ? fast * Math.sin(Math.abs(bent)) : fast;
      out.hit = force;
      if (bent) { if (!back) this.yaw += Math.sign(bent) * Math.min(Math.abs(bent), 2.6 * dt); this.speed *= 1 - Math.min(0.5, Math.abs(bent) * 2.2 * dt); }
      else this.speed *= fast > 2 ? 0.25 : -0.2;
      if (force > 8.5) return fall("You hit something.");
    }

    // Name the trick under way and hand over its score when it ends.
    const now = this.pitch > 0.16 ? "Wheelie" : this.pitch < -0.1 ? "Stoppie" : Math.abs(this.slide) > 0.16 && fast > 4 ? "Drift" : burn && this.smoke > 0.5 ? "Burnout" : POSES[this.pose] ?? null;
    if (this.trick && this.trick.name !== now) { if (this.trick.time > 0.7) out.done = this.trick; this.trick = null; }
    if (now) { this.trick ??= { name: now, time: 0, metres: 0 }; this.trick.time += dt; this.trick.metres += fast * dt; }
    return out;
  }
}
