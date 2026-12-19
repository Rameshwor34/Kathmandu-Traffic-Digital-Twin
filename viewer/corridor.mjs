import {OrthographicCamera, Vector3} from './vendor/three.module.js';

const $ = id => document.getElementById(id);
const labels = {fixed_time:'Fixed time', coordinated:'Coordinated', webster:'Webster',
  actuated:'Actuated', max_pressure:'Max-pressure'};
const junctions = ['Keshar Mahal', 'Durbar Marg', 'Hattisar', 'Sama Marg'];
const colors = ['#54e2be','#8db6ff'];
const queue = frame => frame.queues.reduce((a,b) => a+b,0);
const sum = values => values.reduce((a,b) => a+b,0);
let data, index = 0, playing = false, elapsed = 0, last = 0;
let zoom = 1, cx = 7600, cy = 13370, tilt = false;
const maps = [];
const camera = new OrthographicCamera();
const point = new Vector3();
const base = document.createElement('canvas');
let width, height, scale, vertical;

function project(x,y,z=0) {
  point.set(x,y,z).project(camera);
  return [(1+point.x)*width/2,(1-point.y)*height/2];
}

function prepare(canvas) {
  const ratio = Math.min(2,window.devicePixelRatio || 1);
  canvas.width = Math.round(width*ratio);
  canvas.height = Math.round(height*ratio);
  const ctx = canvas.getContext('2d');
  ctx.scale(ratio,ratio);
  return ctx;
}

function layout() {
  width = maps[0].canvas.clientWidth;
  height = maps[0].canvas.clientHeight;
  if (!width || !height) return;
  scale = width/1500*zoom;
  const angle = tilt ? Math.PI/4 : 0;
  vertical = scale*Math.cos(angle);
  const right = width/scale/2, top = height/scale/2;
  Object.assign(camera,{left:-right,right,top,bottom:-top,near:1,far:10000});
  camera.position.set(cx,cy-3000*Math.sin(angle),3000*Math.cos(angle));
  camera.lookAt(cx,cy,0);
  camera.updateProjectionMatrix();
  camera.updateMatrixWorld();
  const ctx = prepare(base);
  ctx.fillStyle = '#101e2a';
  ctx.fillRect(0,0,width,height);
  ctx.lineJoin = ctx.lineCap = 'round';
  const roads = new Path2D();
  for (const road of data.roads) {
    road.forEach(([x,y],i) => roads[i?'lineTo':'moveTo'](...project(x,y)));
  }
  for (const [color,size] of [['#526473',6],['#2e4050',4.7]]) {
    ctx.lineWidth = Math.max(1,size*scale);
    ctx.strokeStyle = color;
    ctx.stroke(roads);
  }
  ctx.lineWidth = .6;
  ctx.strokeStyle = '#475969';
  ctx.stroke(roads);
  for (const [z,ring] of data.buildings) {
    const [x,y] = project(...ring[0]);
    if(x < -160 || y < -160 || x > width+160 || y > height+160) continue;
    const roof = new Path2D();
    ring.forEach(([a,b],i) => roof[i?'lineTo':'moveTo'](...project(a,b,z)));
    if(tilt) {
      ctx.strokeStyle = '#13202b';
      ctx.lineWidth = 1;
      for(let i=1;i<ring.length;i++) {
        const a=ring[i-1], b=ring[i];
        ctx.beginPath();
        ctx.moveTo(...project(...a));
        ctx.lineTo(...project(...b));
        ctx.lineTo(...project(...b,z));
        ctx.lineTo(...project(...a,z));
        ctx.fillStyle = a[0]<b[0] ? '#1c3040' : '#152734';
        ctx.fill();
      }
    }
    ctx.fillStyle = tilt ? '#3c5264' : '#233544';
    ctx.fill(roof);
    ctx.strokeStyle = '#344958';
    ctx.lineWidth = .55;
    ctx.stroke(roof);
  }
  for(const map of maps) {
    map.ctx = prepare(map.canvas);
    map.pins.forEach((pin,i) => {
      const [x,y] = project(...data.junctions[i]);
      pin.hidden = x<0 || x>width || y<0 || y>height;
      const gap = width<520 ? 45 : 55;
      pin.style.left = Math.max(gap, Math.min(width-gap,x))+'px';
      const offset = i%2 ? 24 : 53;
      pin.anchor = y-offset < 75 ? y+16 : y-offset;
      pin.style.top = (pin.anchor>y ? pin.anchor+24 : pin.anchor)+'px';
    });
  }
  render();
}

function draw(map,frame) {
  const ctx = map.ctx;
  ctx.drawImage(base,0,0,width,height);
  for(const [,x,y,angle,speed,type] of frame.vehicles) {
    const [a,b] = project(x,y);
    if(a<0 || b<0 || a>width || b>height) continue;
    const radians = angle*Math.PI/180;
    const length = type==='bus'?10:type==='truck'?7:type==='motorcycle'?2.1:4.5;
    const len = Math.max(4,length*scale);
    ctx.save();
    ctx.translate(a,b);
    ctx.rotate(Math.atan2(-Math.cos(radians)*vertical,Math.sin(radians)*scale));
    ctx.fillStyle = speed<.1 ? '#ffbc55' : '#4cecc0';
    const size = Math.max(2.1,scale*(type==='motorcycle'?.8:1.7));
    ctx.fillRect(-len,-size/2,len,size);
    ctx.restore();
  }
  map.pins.forEach((pin,i) => {
    const [x,y] = project(...data.junctions[i]);
    const selected = i===Number($('junction').value);
    pin.classList.toggle('active',selected);
    pin.querySelector('b').textContent = frame.queues[i];
    ctx.strokeStyle = selected ? colors[map.side] : '#92a6b8';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x,pin.anchor);
    ctx.lineTo(x,y);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(x,y,6,0,2*Math.PI);
    ctx.fillStyle = '#081520';
    ctx.fill();
    ctx.stroke();
  });
  map.count.textContent = frame.vehicles.length+' on road';
}

function chart(runs) {
  const canvas = $('history'), ctx = canvas.getContext('2d');
  const series = runs.map(run=>run.frames.map(queue));
  const ceiling = Math.ceil(Math.max(1,...series.flat())/25)*25;
  ctx.clearRect(0,0,600,230);
  ctx.font = '22px system-ui';
  ctx.fillStyle = '#a0b0c1';
  for(const ratio of [0,.5,1]) {
    const y = 210-188*ratio;
    ctx.fillText(Math.round(ceiling*ratio),0,y+6);
    ctx.fillRect(50,y,546,1);
  }
  series.forEach((values,i) => {
    ctx.beginPath();
    values.forEach((v,j)=>ctx.lineTo(52+542*j/(values.length-1),210-188*v/ceiling));
    ctx.lineWidth=4;
    ctx.strokeStyle=colors[i];
    ctx.stroke();
  });
  ctx.fillStyle='#fff';
  ctx.fillRect(52+542*index/(series[0].length-1),10,2,208);
}

function render() {
  const runs = maps.map(m => data.runs[m.select.value]);
  const frames = runs.map(r=>r.frames[index]);
  maps.forEach((m,i)=>draw(m,frames[i]));
  const seconds = frames[0].time;
  $('clock').textContent = Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0');
  $('seek').value = index;
  const lines = [
    ['Queued now',frames.map(queue)],
    ['Exits · last 60 s',runs.map(r=>sum(r.frames.slice(Math.max(0,index-59),index+1).map(f=>f.exits)))],
    ['Delay · s/veh',runs.map(r=>r.delay.toFixed(1))],
    ['Flow · veh/h',runs.map(r=>r.throughput.toLocaleString('en-US'))]
  ];
  if(index<59) lines[1][0]='Exits · '+(index+1)+' s';
  $('metrics').innerHTML = '<div class="row"><span></span><b class="a">A</b><b class="b">B</b></div>'+
    lines.map(([label,[a,b]])=>`<div class="row"><span>${label}</span><b>${a}</b><b>${b}</b></div>`).join('')+
    '<p>Delay and flow use the full 30-minute measurement window.</p>';
  $('signals').replaceChildren();
  frames.forEach((frame,i)=>{
    const line=document.createElement('div');
    line.className='signal';
    line.innerHTML=i?'<b class="b">B</b>':'<b class="a">A</b>';
    const state=frame.states[Number($('junction').value)];
    line.setAttribute('aria-label',state);
    [...state].forEach((s,j)=>{
      const light=document.createElement('i');
      light.className='dot '+s;
      light.title='Link '+j+' · '+({G:'Green',g:'Yielding green',r:'Red',y:'Yellow'}[s]||s);
      line.append(light);
    });
    $('signals').append(line);
  });
  chart(runs);
}

function panel(side,name) {
  const box=document.createElement('section');
  box.className='map';
  box.innerHTML=`<canvas class="surface"></canvas><div class="maphead"><div><span class="badge">${side?'B':'A'}</span><select aria-label="Controller ${side?'B':'A'}"></select></div><span class="count"></span></div>`;
  $('maps').append(box);
  const canvas=box.querySelector('canvas'), select=box.querySelector('select');
  for(const key of Object.keys(data.runs)) select.add(new Option(labels[key],key));
  select.value=name;
  select.onchange=()=>{
    const other=maps[1-side];
    if(other.select.value===select.value) other.select.value=name;
    maps.forEach(m=>m.remember());
    render();
  };
  const pins=junctions.map((title,i)=>{
    const pin=document.createElement('button');
    pin.className='pin';
    pin.innerHTML=title+' <b></b>';
    pin.title='Show signal links · number indicates queued vehicles';
    pin.onclick=()=>{$('junction').value=i;render();};
    box.append(pin);
    return pin;
  });
  let drag;
  canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,cx,cy];};
  canvas.onpointermove=e=>{
    if(!drag)return;
    cx=Math.max(6650,Math.min(8500,drag[2]-(e.clientX-drag[0])/scale));
    cy=Math.max(13000,Math.min(13800,drag[3]+(e.clientY-drag[1])/vertical));
    layout();
  };
  canvas.onlostpointercapture=()=>{drag=null;};
  canvas.onwheel=e=>{
    if (!e.shiftKey) return;
    e.preventDefault();
    magnify(e.deltaY>0 ? .8 : 1.25);
  };
  maps.push({side,canvas,select,pins,count:box.querySelector('.count'),remember:()=>{name=select.value;}});
}

function magnify(factor){zoom=Math.min(6,Math.max(.65,zoom*factor));layout();}
function pause(){
  playing=false;
  $('play').textContent='▶';
  $('play').setAttribute('aria-label','Play');
}
function tick(now){
  if(!playing)return;
  elapsed+=(now-last)*parseFloat($('speed').value);
  last=now;
  if(elapsed>=1000){
    index=Math.min(Number($('seek').max),index+Math.floor(elapsed/1000));
    elapsed%=1000;
    render();
    if(index===Number($('seek').max)){pause();return;}
  }
  requestAnimationFrame(tick);
}

async function start(){
  const response=await fetch('data/corridor.json.gz');
  if(!response.ok)throw Error('Missing replay. Run python scripts/export_s10.py from the repository root.');
  const bytes=await response.arrayBuffer();
  const blob=new Blob([bytes]);
  const stream=new Uint8Array(bytes)[0]===31 ? blob.stream().pipeThrough(new DecompressionStream('gzip')) : blob.stream();
  data=await new Response(stream).json();
  data.buildings.sort((a,b)=>b[1][0][1]-a[1][0][1]);
  $('dashboard').hidden=false;
  $('status').hidden=true;
  panel(0,'fixed_time');
  panel(1,'actuated');
  junctions.forEach((j,i)=>$('junction').add(new Option(j,i)));
  $('junction').onchange=render;
  $('seek').max=data.runs.actuated.frames.length-1;
  $('seek').oninput=e=>{index=Number(e.target.value);elapsed=0;render();};
  $('history').onclick=e=>{
    index=Math.round(Math.max(0,Math.min(1,(e.offsetX/e.target.clientWidth*600-52)/542))*$('seek').max);
    render();
  };
  $('plus').onclick=()=>magnify(1.3);
  $('minus').onclick=()=>magnify(1/1.3);
  $('reset').onclick=()=>{cx=7600;cy=13370;zoom=1;layout();};
  $('tilt').onclick=e=>{tilt=!tilt;e.target.setAttribute('aria-pressed',tilt);layout();};
  $('play').onclick=()=>{
    if(playing){pause();return;}
    if(index===Number($('seek').max)){index=0;render();}
    playing=true;last=performance.now();elapsed=0;
    $('play').textContent='Ⅱ';
    $('play').setAttribute('aria-label','Pause');
    requestAnimationFrame(tick);
  };
  new ResizeObserver(layout).observe(maps[0].canvas);
  layout();
}
start().catch(error=>{$('dashboard').hidden=true;$('status').hidden=false;$('status').textContent=error.message;});
