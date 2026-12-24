import {LiveModel, TYPES, TYPE_NAMES, kathmanduClock, checkDemand, targetVehicles, place} from './live_model.mjs';

const $ = id => document.getElementById(id);
const STEP = .5;
const PLACES = [  // EPSG:32645
  ['Swayambhu', 331453, 3066791], ['Durbar Square', 333113, 3065593], ['Narayanhiti', 334402, 3066806], ['Boudha', 338523, 3067426],
  ['Airport', 338200, 3064671], ['Patan', 334831, 3062068], ['Kirtipur', 330125, 3062798], ['Thimi', 340938, 3062862], ['Bhaktapur', 344990, 3061879]];
const DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const canvas = $('map'), ctx = canvas.getContext('2d'), base = document.createElement('canvas');
let model, demand, places, colors = {}, view = {x: 0, y: 0, scale: .05}, width = 0, height = 0, ratio = 1;
let live = true, playing = !matchMedia('(prefers-reduced-motion: reduce)').matches, rate = 1, offset = 0;
let ahead = 0, last = 0, dirty = true, painted = 0, told = 0, selected = null, sky = '';

const toX = x => (x - view.x) * view.scale + width / 2;
const toY = y => height / 2 - (y - view.y) * view.scale;

function whole() {
  const wide = width > 640, left = wide ? 340 : 0, top = wide ? 10 : height * .5, bottom = 170;
  const w = 15000, h = 11000;  // the urban core, Kirtipur to Bhaktapur
  view.scale = Math.min((width - left - 70) / w, (height - top - bottom) / h);
  view.x = places[4].x - 700 - left / 2 / view.scale;
  view.y = places[4].y + 400 + (top - bottom) / 2 / view.scale;
  dirty = true;
}

function resize() {
  const first = !width;
  width = innerWidth; height = innerHeight; ratio = Math.min(2, devicePixelRatio || 1);
  for (const c of [canvas, base]) { c.width = width * ratio; c.height = height * ratio; }
  if (first) whole();
  dirty = true;
}

/** Day or night from the sun's height at Kathmandu (27.7° N, 85.3° E). */
function light(ms) {
  const day = ms / 86400000 % 365.2425, tilt = -.4093 * Math.cos(2 * Math.PI * (day + 10) / 365.2425);
  const angle = ((ms / 3600000 % 24) * 15 - 180 + 85.3) * Math.PI / 180, lat = 27.7 * Math.PI / 180;
  const up = Math.sin(lat) * Math.sin(tilt) + Math.cos(lat) * Math.cos(tilt) * Math.cos(angle);
  const next = up > -.05 ? 'day' : 'night';
  if (next === sky) return;
  document.documentElement.dataset.sky = sky = next;
  const style = getComputedStyle(document.documentElement);
  for (const name of ['ground', 'road', 'edge', 'ink', 'dim', 'free', 'slow', 'stop', 'accent']) colors[name] = style.getPropertyValue('--' + name).trim();
  dirty = true;
}

function trace(path, link) {
  for (let i = 0; i < link.xy.length; i += 2) path[i ? 'lineTo' : 'moveTo'](toX(link.xy[i]), toY(link.xy[i + 1]));
}

function paintRoads() {
  const c = base.getContext('2d');
  c.setTransform(ratio, 0, 0, ratio, 0, 0);
  c.fillStyle = colors.ground;
  c.fillRect(0, 0, width, height);
  c.lineCap = c.lineJoin = 'round';
  const groups = new Map();
  for (const link of model.links) {
    const key = link.kind + '/' + link.lanes;
    if (!groups.has(key)) groups.set(key, {path: new Path2D(), link});
    trace(groups.get(key).path, link);
  }
  const size = link => Math.max([2.4, 2.4, 2, 1.5, .9][link.kind], link.lanes * 3.2 * view.scale);
  for (const {path, link} of groups.values()) { c.lineWidth = size(link) + 1.6; c.strokeStyle = colors.edge; c.stroke(path); }
  for (const {path, link} of groups.values()) { c.lineWidth = size(link); c.strokeStyle = colors.road; c.stroke(path); }
  for (const [name, color] of [['free', colors.free], ['slow', colors.slow], ['stop', colors.stop]].slice(view.scale > .12 ? 0 : 1)) {
    c.strokeStyle = color;
    for (const link of model.links) if (link.state === name) {
      const path = new Path2D();
      trace(path, link);
      c.lineWidth = Math.max(name === 'free' ? 1 : 2.2, size(link) * .45);
      c.globalAlpha = name === 'free' ? .55 : .85;
      c.stroke(path);
    }
  }
  c.globalAlpha = 1;
  if (selected) {
    const path = new Path2D();
    trace(path, selected);
    c.strokeStyle = colors.accent; c.lineWidth = size(selected) + 4; c.globalAlpha = .6; c.stroke(path); c.globalAlpha = 1;
  }
  const taken = [];
  const label = (text, x, y, font, color) => {
    c.font = font;
    const w = c.measureText(text).width / 2 + 4;
    if (taken.some(b => Math.abs(b.x - x) < b.w + w && Math.abs(b.y - y) < 18)) return;
    taken.push({x, y, w});
    c.textAlign = 'center'; c.textBaseline = 'middle';
    c.lineWidth = 4; c.strokeStyle = colors.ground; c.strokeText(text, x, y);
    c.fillStyle = color; c.fillText(text, x, y);
  };
  for (const p of places) label(p.name, toX(p.x), toY(p.y), '600 14px "Work Sans",system-ui,sans-serif', colors.ink);
  if (view.scale > .12) {
    const seen = new Map();
    for (const link of model.links) if (link.name && link.length * view.scale > 60) {
      const [x, y] = place(link, link.length / 2), px = toX(x), py = toY(y);
      if (px < 0 || py < 0 || px > width || py > height) continue;
      const list = seen.get(link.name) || [];
      if (list.some(q => Math.hypot(q[0] - px, q[1] - py) < 420)) continue;
      seen.set(link.name, [...list, [px, py]]);
      label(link.name, px, py - 12, '500 12px "Work Sans",system-ui,sans-serif', colors.dim);
    }
  }
  if (view.scale > .25) for (const link of model.links) if (link.signal >= 0) {
    const n = link.xy.length, x = toX(link.xy[n - 2]), y = toY(link.xy[n - 1]);
    c.fillStyle = model.green(link) ? colors.free : colors.stop;
    c.beginPath(); c.arc(x, y, 4, 0, 7); c.fill();
  }
}

/** Where every vehicle is after a step, kept with the step before so that frames can move between them. */
function locate(fresh) {
  for (const v of model.vehicles) {
    const p = place(v.link, v.pos, v.lane, v.type ? 0 : v.side * 1.8);
    v.from = fresh || !v.at || Math.hypot(p[0] - v.at[0], p[1] - v.at[1]) > 40 ? p : v.at;
    v.at = p;
  }
}

function measure() {
  for (const link of model.links) {
    let n = 0, speed = 0;
    for (const queue of link.queues) for (const v of queue) { n++; speed += v.speed; }
    const now = n ? speed / n / link.speed : 1;
    link.ratio = link.ratio === undefined ? now : link.ratio * .7 + now * .3;
    link.state = n * 200 < link.length ? '' : n < 3 ? 'free' : link.ratio < .25 ? 'stop' : link.ratio < .5 ? 'slow' : 'free';
  }
}

function paintVehicles(f) {
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.drawImage(base, 0, 0, width, height);
  const near = view.scale > .5, paths = Array.from({length: 5}, () => new Path2D());
  const inks = near ? TYPE_NAMES.map(name => name === 'heavy' || name === 'tempo' ? colors.accent : colors.ink) : [colors.free, colors.slow, colors.stop];
  for (const v of model.vehicles) {
    const [ax, ay] = v.from, [bx, by, angle] = v.at;
    const x = toX(ax + (bx - ax) * f), y = toY(ay + (by - ay) * f);
    if (x < -20 || y < -20 || x > width + 20 || y > height + 20) continue;
    if (!near) { paths[v.speed < 5 / 3.6 ? 2 : v.speed < v.link.speed / 2 ? 1 : 0].rect(x - 1, y - 1, 2, 2); continue; }
    const path = paths[v.type];
    const p = TYPES[TYPE_NAMES[v.type]], l = Math.max(3, p.drawn * view.scale), w = Math.max(1.6, p.width * view.scale) / 2;
    const c = Math.cos(angle), s = -Math.sin(angle);  // the reference point is the front bumper
    path.moveTo(x - s * w, y + c * w); path.lineTo(x + s * w, y - c * w);
    path.lineTo(x + s * w - c * l, y - c * w - s * l); path.lineTo(x - s * w - c * l, y + c * w - s * l); path.closePath();
  }
  inks.forEach((ink, i) => { ctx.fillStyle = ink; ctx.fill(paths[i]); });
}

const pageTime = () => Date.now() + offset;

function restart(ms) {
  const {second, weekday} = kathmanduClock(ms);
  model.reset(second, weekday);
  for (const link of model.links) link.ratio = undefined;
  ahead = 0;
  locate(true);
  measure();
  dirty = true;
  tell();
}

function tell() {
  const second = ((model.time % 86400) + 86400) % 86400, {weekday} = kathmanduClock(pageTime());
  const hh = String(second / 3600 | 0).padStart(2, '0'), mm = String(second / 60 % 60 | 0).padStart(2, '0');
  $('time').textContent = `${hh}:${mm}`;
  $('when').textContent = live ? `${DAYS[weekday]}, now in Kathmandu` : `${DAYS[weekday]}, chosen time`;
  const s = model.summary();
  $('count').textContent = s.vehicles.toLocaleString('en');
  $('speed').textContent = `${Math.round(s.kmh)} km/h`;
  $('crawl').textContent = `${Math.round(s.crawling * 100)}%`;
  $('mark').style.left = `${second / 864}%`;
  if (document.activeElement !== $('hour')) $('hour').value = second / 60;
  $('hour').setAttribute('aria-valuetext', `${hh}:${mm}`);
  $('now').hidden = live;
  if (selected) {
    let n = 0, speed = 0;
    for (const queue of selected.queues) for (const v of queue) { n++; speed += v.speed; }
    $('road').textContent = `${selected.name || 'Unnamed road'}: ${n} ${n === 1 ? 'vehicle' : 'vehicles'}` +
      (n ? `, ${Math.round(speed / n * 3.6)} km/h. ` : '. ') + `Modelled limit ${Math.round(selected.speed * 3.6)} km/h.`;
  }
  light(pageTime());
}

function frame(now) {
  requestAnimationFrame(frame);
  const passed = Math.min(1, (now - last) / 1000);
  if (now - last > 60000 && live && last) restart(pageTime());  // the tab was asleep
  last = now;
  if (playing) {
    ahead += passed * rate;
    if (rate !== 1) offset += passed * (rate - 1) * 1000;
    while (ahead >= STEP) { model.step(STEP); ahead -= STEP; locate(false); }
  } else offset -= passed * 1000;
  if (now - told > 500) { told = now; tell(); measure(); }
  if (dirty || now - painted > 1000) { paintRoads(); painted = now; dirty = false; }
  paintVehicles(Math.min(1, ahead / STEP));
}

function setLive(on) {
  live = on;
  if (on) { offset = 0; setRate(1); setPlaying(true); }
}
function setPlaying(on) {
  playing = on;
  $('play').textContent = on ? 'Pause' : 'Play';
  if (!on) live = false;
}
function setRate(x) {
  rate = x;
  $('fast').setAttribute('aria-pressed', String(x !== 1));
  if (x !== 1) live = false;
}

function zoom(by, x = middle()[0], y = middle()[1]) {
  const scale = Math.min(12, Math.max(.015, view.scale * by)), wx = view.x + (x - width / 2) / view.scale, wy = view.y - (y - height / 2) / view.scale;
  view.scale = scale;
  view.x = wx - (x - width / 2) / scale;
  view.y = wy + (y - height / 2) / scale;
  dirty = true;
}
/** Middle of the map that the panels leave visible. */
function middle() {
  const panel = $('panel').getBoundingClientRect(), day = $('day').getBoundingClientRect(), wide = width > 640;
  return [wide ? (panel.right + width) / 2 : width / 2, ((wide ? 0 : panel.bottom) + day.top) / 2];
}
function pan(dx, dy) { view.x -= dx / view.scale; view.y += dy / view.scale; dirty = true; }

function choose(x, y) {
  let best = null, found = 14;
  for (const link of model.links) for (let i = 2; i < link.xy.length; i += 2) {
    const ax = toX(link.xy[i - 2]), ay = toY(link.xy[i - 1]), bx = toX(link.xy[i]), by = toY(link.xy[i + 1]);
    const size = (bx - ax) ** 2 + (by - ay) ** 2 || 1, t = Math.max(0, Math.min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / size));
    const d = Math.hypot(ax + t * (bx - ax) - x, ay + t * (by - ay) - y);
    if (d < found) { found = d; best = link; }
  }
  selected = best;
  if (!best) $('road').textContent = 'Select a road to see its speed.';
  dirty = true;
  tell();
}

function controls() {
  const fingers = new Map();
  let travelled = 0;
  canvas.addEventListener('pointerdown', e => { canvas.setPointerCapture(e.pointerId); fingers.set(e.pointerId, [e.clientX, e.clientY]); if (fingers.size === 1) travelled = 0; });
  canvas.addEventListener('pointermove', e => {
    const old = fingers.get(e.pointerId);
    if (!old) return;
    const here = [e.clientX, e.clientY], other = [...fingers].find(([id]) => id !== e.pointerId)?.[1];
    travelled += Math.hypot(here[0] - old[0], here[1] - old[1]);
    if (other) {
      const d = p => Math.hypot(p[0] - other[0], p[1] - other[1]) || 1;
      zoom(d(here) / d(old), (here[0] + other[0]) / 2, (here[1] + other[1]) / 2);
      pan((here[0] - old[0]) / 2, (here[1] - old[1]) / 2);
    } else pan(here[0] - old[0], here[1] - old[1]);
    fingers.set(e.pointerId, here);
  });
  canvas.addEventListener('pointerup', e => { if (fingers.size === 1 && travelled < 6) choose(e.clientX, e.clientY); fingers.delete(e.pointerId); });
  canvas.addEventListener('pointercancel', e => fingers.delete(e.pointerId));
  canvas.addEventListener('wheel', e => { e.preventDefault(); zoom(Math.exp(-Math.max(-100, Math.min(100, e.deltaY)) * .003), e.clientX, e.clientY); }, {passive: false});
  canvas.addEventListener('keydown', e => {
    const move = {ArrowLeft: [80, 0], ArrowRight: [-80, 0], ArrowUp: [0, 80], ArrowDown: [0, -80]}[e.key];
    if (move) pan(...move); else if (e.key === '+' || e.key === '=') zoom(1.5); else if (e.key === '-') zoom(1 / 1.5); else return;
    e.preventDefault();
  });
  $('in').onclick = () => zoom(1.7);
  $('out').onclick = () => zoom(1 / 1.7);
  $('fit').onclick = whole;
  $('play').onclick = () => { setPlaying(!playing); tell(); };
  $('fast').onclick = () => { setRate(rate === 1 ? 20 : 1); tell(); };
  $('now').onclick = () => { setLive(true); restart(pageTime()); };
  $('hour').oninput = () => {
    const now = kathmanduClock(Date.now()).second;
    setLive(false);
    offset = ($('hour').value * 60 - now) * 1000;
    restart(pageTime());
  };
  addEventListener('resize', resize);
}

function describe() {
  $('basis').textContent = demand.label;
  $('sources').replaceChildren(...demand.sources.flatMap(({title, url, used_for}) => {
    const link = Object.assign(document.createElement('a'), {textContent: title});
    if (/^https:\/\//.test(url)) link.href = url;
    return [link, `. ${used_for}. `];
  }));
  $('assumed').replaceChildren(...demand.assumptions.map(text => Object.assign(document.createElement('li'), {textContent: text})));
  const top = demand.peak_vehicles, points = [];
  for (let i = 0; i <= 96; i++) points.push(`${i * 2.5} ${40 - 36 * targetVehicles(demand, i * 900 % 86400, 0) / top}`);
  $('curve').setAttribute('d', `M0 40L${points.join('L')}L240 40Z`);
}

async function read(path) {
  const response = await fetch(path);
  if (!response.ok) throw Error(`${path} returned ${response.status}`);
  return response;
}

try {
  const [roads, settings] = await Promise.all([read('data/live_network.json.gz'), read('data/live_demand.json')]);
  const bytes = await roads.arrayBuffer(), blob = new Blob([bytes]);
  const stream = new Uint8Array(bytes)[0] === 31 ? blob.stream().pipeThrough(new DecompressionStream('gzip')) : blob.stream();
  const data = JSON.parse(await new Response(stream).text());
  demand = checkDemand(await settings.json());
  places = PLACES.map(([name, x, y]) => ({name, x: x - data.meta.origin[0], y: y - data.meta.origin[1]}));
  model = new LiveModel(data, demand, Date.now() / 60000 | 0);
  describe();
  controls();
  resize();
  restart(pageTime());
  if (!playing) setPlaying(false);
  tell();
  document.fonts?.ready.then(() => dirty = true);
  requestAnimationFrame(frame);
} catch (error) {
  $('error').hidden = false;
  $('error').textContent = `The simulation could not start: ${error.message}. Reload the page. If you opened the file directly, serve the folder over HTTP.`;
}
