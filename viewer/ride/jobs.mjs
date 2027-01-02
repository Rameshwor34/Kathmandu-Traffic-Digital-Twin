// Jobs, money and the book of places. Invented game content; no real business or person is meant.
export const JOBS = [
  { id: "momo", title: "Momo while it's hot", from: "Asan Tol", to: "Maitighar Mandala", pay: 220, care: 0.5, ask: "Forty plates for a wedding hall. Keep the soup inside the tiffin.", thanks: "Still steaming. Dhanyabaad!" },
  { id: "flowers", title: "Marigolds for the puja", from: "Kalimati Vegetable Market", to: "Patan Durbar Square", pay: 260, care: 0.8, ask: "Ride gently. Petals fall when you brake hard.", thanks: "Every garland whole. Ramro!" },
  { id: "exam", title: "The forgotten admit card", from: "Baluwatar", to: "Tribhuvan University", pay: 420, care: 0.1, hurry: 0.82, ask: "The exam hall shuts soon and the card is on the kitchen table.", thanks: "Just in time. She is running to her seat." },
  { id: "drum", title: "A madal for tonight", from: "Patan Museum", to: "Boudhanath", pay: 390, care: 1, ask: "The drum skin is new. No falls, please.", thanks: "Listen to that sound. Perfect." },
  { id: "parts", title: "A bus waits for its clutch", from: "Naya Bus Park, Gongabu", to: "Kalanki", pay: 300, care: 0.1, ask: "The night bus cannot leave without this part.", thanks: "The driver will be on the highway within the hour." },
  { id: "tea", title: "Tea from Ilam", from: "Thamel", to: "Jawalakhel", pay: 210, care: 0.3, ask: "Ten packets of first flush for a shop near the zoo.", thanks: "Stay for a cup next time." },
  { id: "camera", title: "Chase the last light", from: "Ratna Park", to: "Swayambhunath", pay: 340, care: 0.4, hurry: 0.9, light: "golden", ask: "A photographer wants the stupa before the sun goes.", thanks: "The eyes caught the light. What a picture." },
  { id: "medicine", title: "Medicine across the river", from: "Lazimpat", to: "Lagankhel Bus Park", pay: 450, care: 0.6, hurry: 0.85, ask: "An aunt ran out of her tablets. Her nephew will meet you.", thanks: "She says you drive like her own grandson." },
  { id: "clay", title: "Pots still warm from the kiln", from: "Pottery Square", to: "Patan Durbar Square", pay: 640, care: 1, ask: "Twelve clay lamps wrapped in straw. They crack if you do.", thanks: "All twelve whole. They will burn for the festival." },
  { id: "curd", title: "King curd for a birthday", from: "Nyatapola Temple", to: "Maitighar Mandala", pay: 600, care: 0.6, hurry: 0.95, ask: "Juju dhau in a clay bowl. It must arrive cold.", thanks: "Set like a mirror. Have a spoonful." },
];
export const TOURS = [
  { id: "stupas", title: "Between two stupas", stops: ["Swayambhunath", "Thamel", "Boudhanath"], pay: 350 },
  { id: "squares", title: "The old squares", stops: ["Basantapur Durbar", "Indra Chowk", "Asan Tol", "Patan Durbar Square"], pay: 350 },
  { id: "bhaktapur", title: "The old city in the east", stops: ["Siddha Pokhari", "Bhaktapur Durbar Square", "Nyatapola Temple", "Pottery Square", "Dattatreya Square"], pay: 420 },
  { id: "south", title: "South to the gorge", stops: ["Maitighar Mandala", "Jawalakhel", "Chobhar Gorge", "Kirtipur"], pay: 520 },
];
export const UPGRADES = { engine: ["Engine", "More pull and a higher top speed"], tyres: ["Tyres", "More grip in bends and rain"], brakes: ["Brakes", "Stops in a shorter distance"] };
export const price = (level) => [300, 800, 1800][level] ?? null;

export class Book {
  constructor(saved = {}) {
    this.money = 150; this.done = {}; this.seen = {}; this.masks = {}; this.calls = 0; this.best = {}; this.medals = {}; this.greeted = 0; this.turned = 0; this.lit = 0; this.eaten = 0; this.fed = 0; this.metres = 0; this.tuned = { engine: 0, tyres: 0, brakes: 0 };
    for (const k of Object.keys(this)) if (saved && typeof saved[k] === typeof this[k] && saved[k] !== null) this[k] = typeof this[k] === "object" ? { ...this[k], ...saved[k] } : saved[k];
  }
  buy(what) {
    const cost = price(this.tuned[what]);
    if (!cost || this.money < cost) return false;
    this.money -= cost; this.tuned[what]++;
    return true;
  }
  /** Small pay for a trick, kept low so that jobs stay worth doing. */
  trick({ name, metres, time }) {
    const size = name === "Burnout" ? time : metres, pay = Math.min(60, Math.round(name === "Burnout" ? size * 2 : name === "Stoppie" ? size * 2 : /^(Hands|Nam|Stand)/.test(name) ? size * 0.15 : size * 0.5)), record = size > (this.best[name] ?? 0) && (this.best[name] ?? 0) > 0;
    this.best[name] = Math.max(this.best[name] ?? 0, Math.round(size * 10) / 10);
    this.money += pay;
    return { text: name === "Burnout" ? `${time.toFixed(1)} s` : `${Math.round(metres)} m`, pay, record };
  }
}

/** One job or tour under way. */
export class Errand {
  constructor(job, places) { this.job = job; this.stops = (job.stops ?? [job.from, job.to]).map((n) => places.find((p) => p.name === n)); this.leg = 0; this.care = 100; this.clock = null; this.limit = null; if (this.stops.some((s) => !s)) throw new Error("This job's place is missing."); }
  get goal() { return this.stops[this.leg]; }
  /** Start the clock for the leg that matters: metres of road at a fair pace. */
  start(metres) { if (this.job.hurry) { this.limit = Math.round((metres / 8.2 + 25) * this.job.hurry); this.clock = this.limit; } }
  knock(force) { this.care = Math.max(0, this.care - force * (this.job.care ?? 0)); }
  step(dt, x, z, speed) {
    if (this.clock !== null) { this.clock -= dt; if (this.clock <= 0) return "late"; }
    if (Math.hypot(this.goal.x - x, this.goal.z - z) > (this.goal.reach ?? 26) || Math.abs(speed) > 4) return null;
    return ++this.leg >= this.stops.length ? "done" : "next";
  }
  pay() { return Math.round(this.job.pay * (this.job.stops ? 1 : 0.4 + (0.6 * this.care) / 100) + (this.clock ? Math.min(120, this.clock) : 0)); }
}

/* ---------- calls on the phone ---------- */
const CALLERS = ["Sita", "Bikash", "Maya", "Rajan", "Anju", "Dipesh", "Laxmi", "Suman", "Pema", "Kiran", "Nirmala", "Ashok"];
const GOODS = [["a tiffin of dal bhat", 0.6], ["a birthday cake", 1], ["two sacks of onions", 0.1], ["a box of sel roti", 0.3], ["a mended laptop", 0.9], ["wedding cards", 0.2], ["a brass lamp", 0.4], ["school books", 0.1], ["a pot of curd", 1], ["fresh flowers", 0.7]];
/** A new errand between two real places near the rider: either something to carry or somebody who wants a lift. */
export function invent(places, me, random = Math.random) {
  const pick = (list) => list[Math.floor(random() * list.length)], far = (a, b) => Math.hypot(a.x - b.x, a.z - b.z), known = places.filter((p) => p.kind !== "Street");
  const close = known.filter((p) => far(p, me) > 120).sort((a, b) => far(a, me) - far(b, me)).slice(0, 7), from = pick(close);
  const ends = known.filter((p) => p !== from && far(p, from) > 700 && far(p, from) < 4200);
  if (!from || !ends.length) return null;
  const to = pick(ends), who = pick(CALLERS), lift = random() < 0.5, hurry = random() < 0.3, [thing, care] = pick(GOODS), long = far(from, to);
  return { id: "call", who, lift, from: from.name, to: to.name, care: lift ? 0.4 : care, hurry: hurry ? 1.05 : undefined, pay: Math.round((60 + long * 0.085 + (hurry ? 70 : 0)) / 10) * 10,
    title: lift ? `A lift for ${who}` : `${thing[0].toUpperCase()}${thing.slice(1)} for ${who}`,
    ask: lift ? `Namaste dai! Can you take me from ${from.name} to ${to.name}?${hurry ? " I am late." : ""}` : `Can you bring ${thing} from ${from.name} to ${to.name}?${hurry ? " It is urgent." : ""}`,
    thanks: lift ? "Dhanyabaad! That was quick." : "It came in one piece. Dhanyabaad!" };
}
