import {kathmanduClock} from '../live/live_model.mjs';

const $ = id => document.getElementById(id);
const PLACES = [  // x and z in metres from the project origin, distance, pitch, heading
  ['Narayanhiti', '-420 -120 330 24 18'], ['Durbar Square', '-1376 -1050 170 28 30'], ['Swayambhu', '-3036 148 300 22 300'],
  ['Boudha', '4034 783 230 30 20'], ['Bagmati bridge', '-472 -2702 120 16 60'], ['Patan', '342 -4575 190 28 20'],
  ['Ring Road', '1088 -5167 90 10 60'], ['Kirtipur', '-4364 -3845 330 22 200'], ['Bhaktapur', '10501 -4764 260 26 30'],
  ['Whole valley', '1500 -1500 9000 38 10']];
const touch = matchMedia('(pointer: coarse)').matches;
let game, worker, state = {}, picked = null, quiet, slow = 0;

const tell = (method, value = '') => game?.SendMessage('Web', method, value);
const now = () => kathmanduClock(Date.now());
const minutes = () => picked ?? Math.floor(now().second / 60);

function say(text) {
  $('notice').textContent = text;
  $('notice').hidden = false;
  clearTimeout(quiet);
  quiet = setTimeout(() => $('notice').hidden = true, 6000);
}

function showTime() {
  const m = minutes();
  $('clock').textContent = `${String(m / 60 | 0).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
  $('hour').value = m;
  $('now').hidden = picked === null;
  tell('Hour', m / 60);
}

function traffic() {
  worker = new Worker('traffic.mjs', {type: 'module'});
  worker.onmessage = ({data}) => {
    const bytes = new Uint8Array(data.frame.buffer);
    let text = '';
    for (let i = 0; i < bytes.length; i += 8192) text += String.fromCharCode(...bytes.subarray(i, i + 8192));
    tell('Frame', btoa(text));
    $('total').textContent = data.total.toLocaleString('en');
  };
  worker.onerror = () => say('The traffic model did not start. The recorded SUMO traffic keeps running.');
  worker.postMessage({start: {second: minutes() * 60, weekday: now().weekday, seen: {x: state.x || 0, z: state.z || 0}}});
  document.addEventListener('visibilitychange', () => worker.postMessage({running: !document.hidden}));
}

/** Draw fewer pixels when the computer cannot keep up. Below 5 frames a second the tab is only being held back. */
function ease() {
  slow = state.waiting || state.fps < 5 ? 0 : state.fps < 24 ? slow + 1 : 0;
  if (slow < 24) return;
  slow = 0;
  const ratio = game.Module.devicePixelRatio || devicePixelRatio;
  if (ratio > .6) game.Module.devicePixelRatio = Math.max(.6, ratio * .8);
}

function show(next) {
  const mode = state.mode;
  state = next;
  ease();
  const driving = state.mode === 'drive';
  $('road').textContent = state.road || 'Kathmandu Valley';
  $('info').textContent = driving ? 'You are driving' : `${Math.max(0, Math.round(state.height)).toLocaleString('en')} m up` +
    (state.waiting ? ', loading streets' : '');
  $('gauge').hidden = state.mode === 'fly';
  $('kmh').textContent = Math.round(state.speed);
  worker?.postMessage({seen: driving ? {x: state.nose_x, z: state.nose_z} : {x: state.x, z: state.z},
    car: driving && {x: state.nose_x, z: state.nose_z, yaw: state.yaw, speed: state.speed / 3.6}});
  if (mode === state.mode) return;
  document.body.classList.toggle('driving', driving);
  $('free').hidden = state.mode === 'fly';
  $('drive').hidden = driving;
  $('pads').hidden = !(driving && touch);
  $('help').textContent = driving ? 'Arrow keys or W A S D to drive, Space for the handbrake.' :
    'Drag to look, scroll to move in and out, W A S D to move, Q and E for height.';
}

// Unity listens to every key on the page. Keep keys meant for the buttons, slider and menu away from it.
for (const type of ['keydown', 'keypress', 'keyup']) {
  addEventListener(type, event => event.target !== $('unity') && event.target !== document.body && event.stopImmediatePropagation(), true);
}

window.ktdtTell = text => {
  const data = JSON.parse(text);
  if (data.kind === 'progress') { $('progress').value = .45 + .5 * data.progress; $('status').textContent = 'Loading the valley'; }
  else if (data.kind === 'ready') {
    $('gate').hidden = true;
    $('hud').hidden = false;
    $('unity').focus();
    showTime();
    traffic();
    setInterval(() => picked === null && showTime(), 20000);
  } else if (data.kind === 'state') show(data);
  else if (data.kind === 'notice') say(data.error);
  else fail(data.error);
};

function fail(reason) {
  $('gate').hidden = false;
  $('progress').hidden = true;
  $('start').hidden = false;
  $('start').textContent = 'Try again';
  $('start').onclick = () => location.reload();
  $('status').textContent = `The simulation could not start (${reason}). Check the connection, or open the page on a computer.`;
}

$('start').onclick = () => {
  if (!document.createElement('canvas').getContext('webgl2')) return fail('this browser has no WebGL 2');
  $('start').hidden = true;
  $('progress').hidden = false;
  $('status').textContent = 'Loading Unity';
  const script = document.createElement('script');
  script.src = 'Build/unity.loader.js';
  script.onerror = () => fail('Unity did not download');
  script.onload = () => createUnityInstance($('unity'), {
    dataUrl: 'Build/unity.data.unityweb', frameworkUrl: 'Build/unity.framework.js.unityweb', codeUrl: 'Build/unity.wasm.unityweb',
    companyName: 'Rameshwor Poudel', productName: 'Kathmandu', productVersion: '1',
    devicePixelRatio: Math.min(devicePixelRatio || 1, touch ? 1.25 : 1.5),
  }, p => $('progress').value = p * .45).then(made => { game = window.game = made; }, error => fail(String(error).slice(0, 160)));
  document.body.append(script);
};

/** Offer a place once most of the 960 m blocks around it are on the website. city.json lists those that are. */
function covered(view, blocks) {
  const [x, z] = view.split(' ').map(Number), column = Math.floor((x + 14463.94) / 960), row = Math.floor((14851.71 - z) / 960);
  let near = 0;
  for (let i = -1; i < 2; i++) for (let j = -1; j < 2; j++) near += blocks.has((row + j) * 42 + column + i);
  return near >= 6;
}

const city = await fetch('city/city.json').then(r => r.json()).catch(() => ({}));
const blocks = new Set(city.published);
$('part').hidden = !city.partial;
for (const [name, view] of PLACES) {
  if (blocks.size && !covered(view, blocks)) continue;
  const button = document.createElement('button');
  button.textContent = name;
  button.onclick = () => { tell('Visit', view); $('unity').focus(); };
  $('places').append(button);
}
const act = (id, method, value) => $(id).onclick = () => { tell(method, value); $('unity').focus(); };
act('drive', 'Drive'); act('bus', 'Follow', 'bus'); act('car', 'Follow', 'car'); act('free', 'Free');
$('about').onclick = () => { $('notes').hidden = !$('notes').hidden; $('about').ariaExpanded = String(!$('notes').hidden); };
$('weather').onchange = event => tell('Weather', Number(event.target.value));
$('hour').oninput = event => { picked = Number(event.target.value); showTime(); };
$('hour').onchange = () => worker?.postMessage({clock: {second: minutes() * 60, weekday: now().weekday}});
$('now').onclick = () => { picked = null; showTime(); worker?.postMessage({clock: {second: now().second, weekday: now().weekday}}); };
$('unity').addEventListener('pointerdown', () => $('unity').focus());
$('unity').addEventListener('contextmenu', event => event.preventDefault());

const pad = {steer: 0, pedal: 0};
const sendPad = () => tell('Pad', `${pad.steer.toFixed(2)} ${pad.pedal}`);
$('steer').onpointerdown = event => $('steer').setPointerCapture(event.pointerId);
$('steer').onpointermove = event => {
  if (!$('steer').hasPointerCapture(event.pointerId)) return;
  const box = $('steer').getBoundingClientRect();
  pad.steer = Math.max(-1, Math.min(1, (event.clientX - box.left - box.width / 2) / (box.width / 2 - 33)));
  $('steer').firstElementChild.style.transform = `translateX(${pad.steer * (box.width / 2 - 38)}px)`;
  sendPad();
};
$('steer').onpointerup = $('steer').onpointercancel = () => { pad.steer = 0; $('steer').firstElementChild.style.transform = ''; sendPad(); };
for (const [id, value] of [['gas', 1], ['brake', -1]]) {
  $(id).onpointerdown = event => { $(id).setPointerCapture(event.pointerId); pad.pedal = value; sendPad(); };
  $(id).onpointerup = $(id).onpointercancel = () => { pad.pedal = 0; sendPad(); };
}
