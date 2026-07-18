"""Builds the embedded Three.js 3D visualisation for the Streamlit dashboard.

Returns a self-contained HTML document (Three.js loaded from a CDN) that renders
a perspective 3D highway with real road geometry and 3D vehicle meshes, plays a
precomputed frame list smoothly (client-side, with interpolation — no Streamlit
reruns during playback) and draws the full automotive HUD (speed, automation
mode, ODD, driver, takeover countdown, sensors, metrics) over the WebGL canvas,
reproducing the project banner. Camera modes: chase / top / cockpit.
"""

from __future__ import annotations

import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_THREE_PATH = os.path.join(_HERE, "vendor", "three.min.js")


def _three_js() -> str:
    """Return the inlined Three.js source (no external CDN dependency)."""

    try:
        with open(_THREE_PATH, "r", encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        # Fallback to a CDN if the vendored copy is missing.
        return '"use strict";document.write(\'<script src="https://unpkg.com/three@0.128.0/build/three.min.js"><\\/script>\');'


def build_scene_html(frames: list[dict], road: dict, meta: dict, height: int = 620) -> str:
    """Return the full HTML for the 3D scene component."""

    payload = json.dumps({"frames": frames, "road": road, "meta": meta})
    return (
        _TEMPLATE
        .replace("__THREEJS__", _three_js())
        .replace("__PAYLOAD__", payload)
        .replace("__HEIGHT__", str(height))
    )


_TEMPLATE = r"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8"/>
<style>
  :root{
    --accent:#2f9bff; --safe:#39d98a; --caution:#f5c451; --prepare:#ff9f43;
    --danger:#ff5a5f; --muted:#7b8aa3; --panel:#0d1522; --edge:#1e2c42; --text:#dbe6f5;
  }
  html,body{margin:0;padding:0;background:#070d17;overflow:hidden;font-family:ui-sans-serif,system-ui,'Segoe UI',Roboto,sans-serif;color:var(--text);}
  #wrap{position:relative;width:100%;height:__HEIGHT__px;}
  #c{display:block;width:100%;height:100%;}
  .ov{position:absolute;pointer-events:none;}
  .card{background:rgba(13,21,34,.82);border:1px solid var(--edge);border-radius:10px;padding:8px 11px;backdrop-filter:blur(6px);}
  .title{font-size:10px;letter-spacing:1px;text-transform:uppercase;color:var(--muted);font-weight:700;margin-bottom:5px;}
  .row{display:flex;justify-content:space-between;font-size:12px;gap:14px;padding:1px 0;}
  .row .k{color:var(--muted);} .row .v{font-family:ui-monospace,Menlo,monospace;}
  .badge{font-size:11px;font-weight:700;border-radius:999px;padding:2px 9px;white-space:nowrap;border:1px solid;}
  .brand{font-weight:800;font-size:15px;letter-spacing:.5px;} .brand .l3{color:var(--accent);}
  #speed{font-family:ui-monospace,Menlo,monospace;font-weight:800;font-size:40px;line-height:1;}
  #tkcard{left:50%;top:14px;transform:translateX(-50%);width:300px;text-align:center;pointer-events:none;display:none;}
  #tkcard .rem{font-family:ui-monospace,Menlo,monospace;font-weight:800;font-size:40px;}
  .dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px;}
  #ctrl{position:absolute;left:12px;bottom:12px;right:12px;display:flex;align-items:center;gap:10px;pointer-events:auto;}
  #ctrl button{background:var(--panel);color:var(--text);border:1px solid var(--edge);border-radius:8px;padding:6px 10px;font-size:13px;cursor:pointer;}
  #ctrl button:hover{border-color:var(--accent);color:var(--accent);}
  #scrub{flex:1;accent-color:var(--accent);}
  #tlabel{font-family:ui-monospace,Menlo,monospace;font-size:12px;color:var(--muted);min-width:120px;}
  .disc{position:absolute;left:12px;bottom:46px;font-size:10px;color:var(--muted);}
</style>
<script>__THREEJS__</script>
</head>
<body>
<div id="wrap">
  <canvas id="c"></canvas>

  <!-- Top-left brand + scenario -->
  <div class="ov" style="left:12px;top:12px;">
    <div class="brand">ADAS <span class="l3">L3+</span> SIMULATOR</div>
    <div style="font-size:11px;color:var(--muted)" id="scenario"></div>
  </div>

  <!-- Top-center speed HUD -->
  <div class="ov card" style="left:50%;top:70px;transform:translateX(-50%);text-align:center;">
    <span id="speed">0</span> <span style="color:var(--muted);font-size:13px">km/h</span>
    <div style="font-size:10px;color:var(--muted)" id="tgt">target 0</div>
  </div>

  <!-- Top-right status -->
  <div class="ov" style="right:12px;top:12px;text-align:right;">
    <div style="margin-bottom:5px"><span class="badge" id="autoBadge">MANUAL</span></div>
    <div style="margin-bottom:5px"><span class="badge" id="oddBadge">AVAILABLE</span></div>
    <div style="font-family:ui-monospace;font-size:14px" id="simtime">00:00</div>
  </div>

  <!-- Right telemetry stack -->
  <div class="ov card" style="right:12px;top:96px;width:210px;">
    <div class="title">Vehicle Status</div>
    <div class="row"><span class="k">Speed</span><span class="v" id="v_speed">0</span></div>
    <div class="row"><span class="k">Target</span><span class="v" id="v_tgt">0</span></div>
    <div class="row"><span class="k">Accel</span><span class="v" id="v_acc">0</span></div>
    <div class="row"><span class="k">Brake</span><span class="v" id="v_brk">0%</span></div>
    <div class="row"><span class="k">Lead</span><span class="v" id="v_lead">—</span></div>
    <div class="row"><span class="k">Lane</span><span class="v" id="v_lane">1/1</span></div>
    <div class="row"><span class="k">Behaviour</span><span class="v" id="v_beh">keep lane</span></div>
  </div>

  <div class="ov card" style="right:12px;top:270px;width:210px;">
    <div class="title">ODD &amp; Driver</div>
    <div class="row"><span class="k">ODD</span><span class="v" id="v_odd">available</span></div>
    <div class="row"><span class="k">Weather</span><span class="v" id="v_wx">clear</span></div>
    <div class="row"><span class="k">Localization</span><span class="v" id="v_loc">100%</span></div>
    <div class="row"><span class="k">Markings</span><span class="v" id="v_lmq">100%</span></div>
    <div class="row"><span class="k">Driver</span><span class="v" id="v_drv">attentive</span></div>
    <div class="row"><span class="k">Min TTC</span><span class="v" id="v_ttc">—</span></div>
  </div>

  <div class="ov card" style="right:12px;top:432px;width:210px;">
    <div class="title">Sensors</div>
    <div id="sensors" style="font-size:11px"></div>
  </div>

  <!-- Bottom-left metrics -->
  <div class="ov card" style="left:12px;bottom:78px;width:200px;">
    <div class="title">Metrics</div>
    <div class="row"><span class="k">Collisions</span><span class="v" id="m_col">0</span></div>
    <div class="row"><span class="k">Near miss</span><span class="v" id="m_nm">0</span></div>
    <div class="row"><span class="k">Mode</span><span class="v" id="m_mode">manual</span></div>
  </div>

  <!-- Takeover overlay -->
  <div class="ov card" id="tkcard">
    <div style="font-size:11px;font-weight:800;text-transform:uppercase" id="tk_head">Takeover Requested</div>
    <div style="font-weight:700" id="tk_reason"></div>
    <div style="font-size:11px;color:var(--muted)" id="tk_act"></div>
    <div class="rem" id="tk_rem">0.0</div>
    <div style="font-size:10px;color:var(--muted)">seconds remaining</div>
  </div>

  <div class="disc">Software simulation — not for controlling a real vehicle.</div>

  <!-- Playback controls -->
  <div id="ctrl">
    <button id="play">⏸ Pause</button>
    <button id="restart">⟲ Restart</button>
    <button id="cam">Cam: Chase</button>
    <span id="tlabel">00:00 / 00:00</span>
    <input id="scrub" type="range" min="0" max="1000" value="0"/>
    <span style="font-size:12px;color:var(--muted)">Speed</span>
    <button id="spd">1.0×</button>
  </div>
</div>

<script>
const DATA = __PAYLOAD__;
const FRAMES = DATA.frames, ROAD = DATA.road, META = DATA.meta;

// ---------- palette ----------
const COL = {accent:0x2f9bff, safe:0x39d98a, caution:0xf5c451, prepare:0xff9f43,
             danger:0xff5a5f, car:0x8fb0d9, truck:0x6b83a8, bus:0xb0895b};
function modeBadge(m){const M={manual:['#7b8aa3','MANUAL'],adas_assist:['#39d98a','ADAS'],
  l2_supervised:['#2f9bff','L2 SUPERVISED'],l3_conditional:['#2f9bff','L3 ACTIVE'],
  takeover_requested:['#ff9f43','TAKEOVER'],minimum_risk_manoeuvre:['#ff5a5f','MIN-RISK'],
  emergency_intervention:['#ff5a5f','EMERGENCY'],system_unavailable:['#7b8aa3','UNAVAILABLE'],
  sensor_degraded:['#f5c451','SENSOR DEGRADED']};return M[m]||['#7b8aa3',m.toUpperCase()];}
function oddBadge(s){const M={available:['#39d98a','AVAILABLE'],approaching_boundary:['#f5c451','APPROACHING'],
  degraded:['#ff9f43','DEGRADED'],unavailable:['#ff5a5f','UNAVAILABLE'],exited:['#ff5a5f','EXITED']};
  return M[s]||['#7b8aa3',s.toUpperCase()];}
function healthCol(h){return {ok:'#39d98a',degraded:'#f5c451',blocked:'#ff9f43',failed:'#ff5a5f'}[h]||'#7b8aa3';}
function typeCol(t){return {car:0x9fc0ff,truck:0x8aa6cc,bus:0xd0a56b,motorcycle:0xc792ea,
  auto_rickshaw:0xf5c451,bicycle:0xc792ea,pedestrian:0xf5c451,animal:0xf5c451,
  emergency_vehicle:0xff5a5f,static_obstacle:0xff9f43}[t]||0x9fc0ff;}

// ---------- scene ----------
const wrap=document.getElementById('wrap');
const canvas=document.getElementById('c');
const renderer=new THREE.WebGLRenderer({canvas,antialias:true});
renderer.setPixelRatio(Math.min(devicePixelRatio,2));
const scene=new THREE.Scene();
scene.background=new THREE.Color(0x0a1424);
scene.fog=new THREE.Fog(0x0a1424, 120, 340);
const camera=new THREE.PerspectiveCamera(55, 1, 0.1, 1200);

scene.add(new THREE.AmbientLight(0x94a8c8, 0.9));
const sun=new THREE.DirectionalLight(0xffffff, 0.85); sun.position.set(-60,120,40); scene.add(sun);
const hemi=new THREE.HemisphereLight(0xbcd6ff, 0x0a1420, 0.5); scene.add(hemi);

const LANES=ROAD.lanes, LW=ROAD.lane_w, HALF=LANES*LW/2, LEN=Math.min(ROAD.length,3000);
// map sim (x fwd, y lateral) -> three (x fwd, y up, z = -y)
function TX(x){return x;} function TZ(y){return -y;}

// Ground / grass
const grass=new THREE.Mesh(new THREE.PlaneGeometry(LEN+400, 400),
  new THREE.MeshStandardMaterial({color:0x0e2018}));
grass.rotation.x=-Math.PI/2; grass.position.set(LEN/2, -0.05, 0); scene.add(grass);
// Asphalt
const road=new THREE.Mesh(new THREE.PlaneGeometry(LEN+200, HALF*2+1.2),
  new THREE.MeshStandardMaterial({color:0x181f2b, roughness:0.95}));
road.rotation.x=-Math.PI/2; road.position.set(LEN/2, 0, 0); scene.add(road);
// Edge lines (solid)
function lineStrip(zPos,color,dashed){
  const mat=new THREE.MeshBasicMaterial({color});
  if(!dashed){const m=new THREE.Mesh(new THREE.PlaneGeometry(LEN+200,0.18),mat);
    m.rotation.x=-Math.PI/2;m.position.set(LEN/2,0.02,zPos);scene.add(m);return;}
  for(let x=-40;x<LEN;x+=9){const seg=new THREE.Mesh(new THREE.PlaneGeometry(4.5,0.16),mat);
    seg.rotation.x=-Math.PI/2;seg.position.set(x,0.02,zPos);scene.add(seg);}
}
window.__laneMats=[];
lineStrip(TZ(HALF),0xffffff,false); lineStrip(TZ(-HALF),0xffffff,false);
for(let i=1;i<LANES;i++){lineStrip(TZ(-HALF+i*LW),0xdfe8f5,true);}
// Guardrails
function rail(zPos){const g=new THREE.Mesh(new THREE.BoxGeometry(LEN+200,0.5,0.12),
  new THREE.MeshStandardMaterial({color:0x2a3a52}));
  g.position.set(LEN/2,0.55,zPos);scene.add(g);
  for(let x=-40;x<LEN;x+=20){const p=new THREE.Mesh(new THREE.BoxGeometry(0.12,0.9,0.12),
    new THREE.MeshStandardMaterial({color:0x33465f}));p.position.set(x,0.45,zPos);scene.add(p);}}
rail(TZ(HALF+0.7)); rail(TZ(-HALF-0.7));

// ---------- vehicle factory ----------
function buildCar(colorHex,len,wid,ped){
  const g=new THREE.Group();
  if(ped){const b=new THREE.Mesh(new THREE.CapsuleGeometry?new THREE.CapsuleGeometry(0.25,0.7,4,8):new THREE.CylinderGeometry(0.28,0.28,1.5,8),
      new THREE.MeshStandardMaterial({color:colorHex}));b.position.y=0.85;g.add(b);return g;}
  const bodyMat=new THREE.MeshStandardMaterial({color:colorHex,roughness:0.4,metalness:0.3});
  const body=new THREE.Mesh(new THREE.BoxGeometry(len,0.7,wid),bodyMat);
  body.position.y=0.55;g.add(body);
  const cabin=new THREE.Mesh(new THREE.BoxGeometry(len*0.55,0.55,wid*0.9),
    new THREE.MeshStandardMaterial({color:0x0d1622,roughness:0.2,metalness:0.6,transparent:true,opacity:0.9}));
  cabin.position.set(-len*0.05,1.05,0);g.add(cabin);
  const wr=0.33, wheelMat=new THREE.MeshStandardMaterial({color:0x0a0d12});
  [[len*0.32,wid/2],[len*0.32,-wid/2],[-len*0.32,wid/2],[-len*0.32,-wid/2]].forEach(p=>{
    const w=new THREE.Mesh(new THREE.CylinderGeometry(wr,wr,0.2,14),wheelMat);
    w.rotation.x=Math.PI/2;w.position.set(p[0],wr,p[1]);g.add(w);});
  const hl=new THREE.MeshBasicMaterial({color:0xfff4c2});
  [[len/2,wid*0.3],[len/2,-wid*0.3]].forEach(p=>{const l=new THREE.Mesh(new THREE.BoxGeometry(0.08,0.18,0.3),hl);
    l.position.set(p[0],0.55,p[1]);g.add(l);});
  const tl=new THREE.MeshBasicMaterial({color:0xff3b3b});
  [[-len/2,wid*0.3],[-len/2,-wid*0.3]].forEach(p=>{const l=new THREE.Mesh(new THREE.BoxGeometry(0.08,0.18,0.3),tl);
    l.position.set(p[0],0.55,p[1]);g.add(l);});
  return g;
}

// Ego
const ego=buildCar(COL.accent, 4.6, 1.9, false);
const egoGlow=new THREE.Mesh(new THREE.RingGeometry(2.6,2.9,32),
  new THREE.MeshBasicMaterial({color:COL.accent,transparent:true,opacity:0.5,side:THREE.DoubleSide}));
egoGlow.rotation.x=-Math.PI/2; egoGlow.position.y=0.05; ego.add(egoGlow);
scene.add(ego);

// Sensor cones (attached to ego, along +x)
function cone(range,halfDeg,color){
  const geo=new THREE.CircleGeometry(range, 24, -halfDeg*Math.PI/180, 2*halfDeg*Math.PI/180);
  const m=new THREE.Mesh(geo,new THREE.MeshBasicMaterial({color,transparent:true,opacity:0.08,side:THREE.DoubleSide}));
  m.rotation.x=-Math.PI/2; m.position.y=0.06; return m;
}
const radarCone=cone(80,14,COL.accent), camCone=cone(55,42,COL.safe), lidarCone=cone(45,88,0xc792ea);
ego.add(radarCone); ego.add(camCone); ego.add(lidarCone);

// NPC + object pools
let npcPool=[], objPool=[];
function ensurePool(pool, n, factory){while(pool.length<n){const o=factory();o.visible=false;scene.add(o);pool.push(o);}}

// ---------- playback ----------
let playing=true, t0=performance.now()/1000, simT=FRAMES.length?FRAMES[0].t:0;
let speed=1.0, camMode=0; const camModes=['Chase','Top','Cockpit'];
const T_END=FRAMES.length?FRAMES[FRAMES.length-1].t:0, T_START=FRAMES.length?FRAMES[0].t:0;

function frameAt(t){
  if(!FRAMES.length) return null;
  if(t<=FRAMES[0].t) return {a:FRAMES[0],b:FRAMES[0],k:0};
  if(t>=FRAMES[FRAMES.length-1].t) {const f=FRAMES[FRAMES.length-1];return {a:f,b:f,k:0};}
  let lo=0,hi=FRAMES.length-1;
  while(hi-lo>1){const mid=(lo+hi)>>1; if(FRAMES[mid].t<=t) lo=mid; else hi=mid;}
  const a=FRAMES[lo],b=FRAMES[hi]; const k=(t-a.t)/Math.max(1e-3,(b.t-a.t));
  return {a,b,k};
}
function lerp(a,b,k){return a+(b-a)*k;}
function alerp(a,b,k){let d=b-a; while(d>Math.PI)d-=2*Math.PI; while(d<-Math.PI)d+=2*Math.PI; return a+d*k;}

function place(mesh, x, y, h){mesh.position.set(TX(x),0,TZ(y)); mesh.rotation.y=-h;}

function fmtT(t){t=Math.max(0,t);const m=Math.floor(t/60),s=Math.floor(t%60);
  return String(m).padStart(2,'0')+':'+String(s).padStart(2,'0');}
function setBadge(el,[c,l]){el.textContent=l;el.style.color=c;el.style.borderColor=c+'66';el.style.background=c+'1a';}

const $=id=>document.getElementById(id);

function updateHUD(fa){
  const a=fa.a,b=fa.b,k=fa.k;
  const v=Math.round(lerp(a.ego.v,b.ego.v,k)*3.6);
  $('speed').textContent=v; $('v_speed').textContent=v+' km/h';
  $('tgt').textContent='target '+Math.round(a.tgt*3.6);
  $('v_tgt').textContent=Math.round(a.tgt*3.6)+' km/h';
  $('v_acc').textContent=lerp(a.ego.a,b.ego.a,k).toFixed(2)+' m/s²';
  $('v_brk').textContent=Math.min(100,Math.round(a.brake*100))+'%';
  $('v_lead').textContent=a.gap==null?'—':Math.round(a.gap)+' m';
  $('v_lane').textContent=(a.ego.lane+1)+'/'+ROAD.lanes;
  $('v_beh').textContent=a.beh.replace(/_/g,' ');
  $('v_odd').textContent=a.odd.s.replace(/_/g,' ');
  $('v_wx').textContent=a.odd.wx;
  $('v_loc').textContent=Math.round(a.odd.loc*100)+'%';
  $('v_lmq').textContent=Math.round(a.odd.lmq*100)+'%';
  $('v_drv').textContent=a.drv.s.replace(/_/g,' ');
  $('v_ttc').textContent=a.m.mttc==null?'—':a.m.mttc.toFixed(2)+' s';
  $('m_col').textContent=a.m.col; $('m_nm').textContent=a.m.nm; $('m_mode').textContent=a.mode.replace(/_/g,' ');
  setBadge($('autoBadge'),modeBadge(a.mode)); setBadge($('oddBadge'),oddBadge(a.odd.s));
  $('simtime').textContent=fmtT(a.t);
  $('scenario').textContent=META.scenario_name||'';
  // sensors
  let sh=''; (a.sensors||[]).forEach(s=>{sh+='<span class="dot" style="background:'+healthCol(s.h)+'"></span>'+s.t.replace(/_/g,' ')+'<br/>';});
  $('sensors').innerHTML=sh;
  // takeover
  const tk=a.tk, card=$('tkcard');
  if(tk.on){card.style.display='block'; const crit=tk.sev==='critical';
    const col=crit?'#ff5a5f':'#ff9f43'; card.style.borderColor=col;
    $('tk_head').textContent='⚠ Takeover Requested'; $('tk_head').style.color=col;
    $('tk_reason').textContent=tk.reason; $('tk_act').textContent=tk.act;
    $('tk_rem').textContent=tk.rem.toFixed(1); $('tk_rem').style.color=col;
  } else if(a.mrm && a.mrm.on){card.style.display='block';card.style.borderColor='#ff9f43';
    $('tk_head').textContent='Minimum-Risk Manoeuvre';$('tk_head').style.color='#ff9f43';
    $('tk_reason').textContent=a.mrm.done?'Vehicle stopped':'In progress';
    $('tk_act').textContent=(a.mrm.strat||'').replace(/_/g,' ');$('tk_rem').textContent='';
  } else {card.style.display='none';}
}

function updateScene(fa){
  const a=fa.a,b=fa.b,k=fa.k;
  const ex=lerp(a.ego.x,b.ego.x,k), ey=lerp(a.ego.y,b.ego.y,k), eh=alerp(a.ego.h,b.ego.h,k);
  place(ego, ex, ey, eh);
  // NPCs (match by index; pools sized to max)
  ensurePool(npcPool, a.npcs.length, ()=>buildCar(0x9fc0ff,4.5,1.8,false));
  for(let i=0;i<npcPool.length;i++){
    if(i<a.npcs.length){const n=a.npcs[i]; const nb=(b.npcs[i]&&b.npcs.length===a.npcs.length)?b.npcs[i]:n;
      const isPed=(n.t==='pedestrian'||n.t==='animal');
      // rebuild if type/kind changed
      if(npcPool[i].userData.kind!==n.t){scene.remove(npcPool[i]);
        npcPool[i]=buildCar(typeCol(n.t), n.L||4.5, n.W||1.8, isPed);
        npcPool[i].userData.kind=n.t; scene.add(npcPool[i]);}
      place(npcPool[i], lerp(n.x,nb.x,k), lerp(n.y,nb.y,k), alerp(n.h,nb.h,k));
      npcPool[i].visible=true;
    } else npcPool[i].visible=false;
  }
  // Detection boxes
  ensurePool(objPool, a.objs.length, ()=>{
    const m=new THREE.Mesh(new THREE.BoxGeometry(1,1,1),
      new THREE.MeshBasicMaterial({color:COL.safe,wireframe:true}));m.userData.box=1;return m;});
  for(let i=0;i<objPool.length;i++){
    if(i<a.objs.length){const o=a.objs[i];
      objPool[i].scale.set((o.L||4.5)*1.05,1.6,(o.W||1.8)*1.15);
      objPool[i].position.set(TX(o.x),0.8,TZ(o.y));
      objPool[i].material.color.setHex(o.risk>0.5?COL.danger:COL.safe);
      objPool[i].visible=true;
    } else objPool[i].visible=false;
  }
  // Emergency tint via fog color
  scene.fog.color.setHex(a.eb?0x1a0e12:(a.mode==='minimum_risk_manoeuvre'?0x1a140a:0x0a1424));
  // Camera
  const z=TZ(ey);
  if(camMode===0){camera.position.set(ex-13, 6.0, z); camera.lookAt(ex+30, 1.2, z);}
  else if(camMode===1){camera.position.set(ex+4, 60, z); camera.lookAt(ex+5, 0, z);}
  else {camera.position.set(ex+1.2, 1.9, z); camera.lookAt(ex+40, 1.2, z);}
}

function render(){
  const now=performance.now()/1000;
  if(playing){simT+=(now-t0)*speed;}
  t0=now;
  if(simT>T_END){simT=T_END; playing=false; $('play').textContent='▶ Play';}
  const fa=frameAt(simT);
  if(fa){updateScene(fa); updateHUD(fa);
    const p=(simT-T_START)/Math.max(1e-3,(T_END-T_START));
    $('scrub').value=Math.round(p*1000);
    $('tlabel').textContent=fmtT(simT)+' / '+fmtT(T_END);
  }
  renderer.render(scene,camera);
  requestAnimationFrame(render);
}

function resize(){const w=wrap.clientWidth,h=wrap.clientHeight;
  renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();}
window.addEventListener('resize',resize); resize();

$('play').onclick=()=>{playing=!playing;t0=performance.now()/1000;$('play').textContent=playing?'⏸ Pause':'▶ Play';};
$('restart').onclick=()=>{simT=T_START;playing=true;t0=performance.now()/1000;$('play').textContent='⏸ Pause';};
$('cam').onclick=()=>{camMode=(camMode+1)%3;$('cam').textContent='Cam: '+camModes[camMode];};
$('spd').onclick=()=>{const opts=[0.5,1,2,4];let i=opts.indexOf(speed);speed=opts[(i+1)%opts.length];$('spd').textContent=speed+'×';};
$('scrub').oninput=(e)=>{const p=e.target.value/1000;simT=T_START+p*(T_END-T_START);playing=false;$('play').textContent='▶ Play';t0=performance.now()/1000;};

render();
</script>
</body>
</html>
"""
