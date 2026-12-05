import json, os

configs = {
  'vacuum': {
    'title':'Vacuum / Intake Leak','icon':'Vacuum','accent':'#34d399',
    'desc':'Detects unmetered air entering after the MAF sensor.',
    'score_label':'Vacuum Integrity Score','pids':['010C','010D','0106','0107','0110','010B','0111'],
    'metrics':[
      {'id':'stft','pid':'0106','label':'STFT B1','unit':'%','decimals':1,'color':'#ef4444','sub':'Normal: ±5%'},
      {'id':'ltft','pid':'0107','label':'LTFT B1','unit':'%','decimals':1,'color':'#f97316','sub':'Normal: ±5%'},
      {'id':'maf','pid':'0110','label':'MAF g/s','decimals':2,'color':'#34d399','sub':'Airflow'},
      {'id':'map','pid':'010B','label':'MAP kPa','decimals':0,'color':'#06b6d4','sub':'Manifold pressure'},
      {'id':'rpm','pid':'010C','label':'RPM','decimals':0,'color':'#00d4ff','sub':'Engine speed'},
      {'id':'tps','pid':'0111','label':'TPS %','decimals':1,'color':'#a78bfa','sub':'Throttle'},
    ],
  },
  'maf': {
    'title':'MAF Sensor Test','icon':'MAF','accent':'#06b6d4',
    'desc':'Tests MAF airflow vs RPM correlation.',
    'score_label':'MAF Health Score','pids':['010C','0110','0104','010B','0106'],
    'metrics':[
      {'id':'maf','pid':'0110','label':'MAF g/s','decimals':2,'color':'#06b6d4','sub':'Measured airflow'},
      {'id':'rpm','pid':'010C','label':'RPM','decimals':0,'color':'#00d4ff','sub':'Engine speed'},
      {'id':'load','pid':'0104','label':'Engine Load %','decimals':1,'color':'#a78bfa','sub':'Calculated load'},
      {'id':'map','pid':'010B','label':'MAP kPa','decimals':0,'color':'#34d399','sub':'Manifold pressure'},
      {'id':'stft','pid':'0106','label':'STFT B1 %','decimals':1,'color':'#f97316','sub':'Short term trim'},
    ],
  },
  'thermostat': {
    'title':'Thermostat and Cooling System','icon':'Temp','accent':'#f97316',
    'desc':'Monitors coolant warm-up curve and operating temperature stability.',
    'score_label':'Thermostat Health Score','pids':['010C','0105','015C','010F','010D'],
    'metrics':[
      {'id':'cool','pid':'0105','label':'Coolant C','decimals':0,'color':'#f97316','sub':'Target: 85-100C'},
      {'id':'oil','pid':'015C','label':'Oil Temp C','decimals':0,'color':'#f59e0b','sub':'Should trail coolant'},
      {'id':'iat','pid':'010F','label':'Intake Air C','decimals':0,'color':'#67e8f9','sub':'Ambient reference'},
      {'id':'rpm','pid':'010C','label':'RPM','decimals':0,'color':'#00d4ff','sub':'Engine speed'},
      {'id':'spd','pid':'010D','label':'Speed km/h','decimals':0,'color':'#3b82f6','sub':'Watch for temp drop'},
    ],
  },
  'ignition': {
    'title':'Ignition and Timing Health','icon':'Ignition','accent':'#fbbf24',
    'desc':'Monitors timing advance for knock retard and detonation conditions.',
    'score_label':'Ignition System Score','pids':['010C','010E','0104','0105','010F'],
    'metrics':[
      {'id':'timing','pid':'010E','label':'Timing BTDC','decimals':1,'color':'#fbbf24','sub':'Normal: 10-35 at cruise'},
      {'id':'rpm','pid':'010C','label':'RPM','decimals':0,'color':'#00d4ff','sub':'Engine speed'},
      {'id':'load','pid':'0104','label':'Engine Load %','decimals':1,'color':'#a78bfa','sub':'Calculated load'},
      {'id':'cool','pid':'0105','label':'Coolant C','decimals':0,'color':'#f97316','sub':'Affects timing base'},
      {'id':'iat','pid':'010F','label':'Intake Air C','decimals':0,'color':'#67e8f9','sub':'High IAT = knock risk'},
    ],
  },
  'charging': {
    'title':'Battery and Charging System','icon':'Charging','accent':'#3b82f6',
    'desc':'Tests alternator output, voltage regulation, and battery health.',
    'score_label':'Charging System Score','pids':['0142','010C','0104','0111'],
    'metrics':[
      {'id':'volts','pid':'0142','label':'Battery V','decimals':2,'color':'#3b82f6','sub':'Normal: 13.8-14.5V'},
      {'id':'rpm','pid':'010C','label':'RPM','decimals':0,'color':'#00d4ff','sub':'Engine speed'},
      {'id':'load','pid':'0104','label':'Engine Load %','decimals':1,'color':'#a78bfa','sub':'Electrical load'},
      {'id':'tps','pid':'0111','label':'TPS %','decimals':1,'color':'#34d399','sub':'Throttle position'},
    ],
  },
  'economy': {
    'title':'Fuel Economy and Efficiency','icon':'Economy','accent':'#34d399',
    'desc':'Calculates real-time fuel economy from MAF airflow and speed.',
    'score_label':'Efficiency Score','pids':['010C','010D','0110','0104','015E'],
    'metrics':[
      {'id':'maf','pid':'0110','label':'MAF g/s','decimals':2,'color':'#34d399','sub':'Airflow rate'},
      {'id':'spd','pid':'010D','label':'Speed km/h','decimals':0,'color':'#3b82f6','sub':'Vehicle speed'},
      {'id':'load','pid':'0104','label':'Engine Load %','decimals':1,'color':'#a78bfa','sub':'Calculated load'},
      {'id':'rpm','pid':'010C','label':'RPM','decimals':0,'color':'#00d4ff','sub':'Engine speed'},
    ],
  },
  'performance': {
    'title':'Performance and Acceleration','icon':'Perf','accent':'#f472b6',
    'desc':'Records acceleration runs and analyzes the power band.',
    'score_label':'Performance Score','pids':['010C','010D','0111','0104','010E','0106'],
    'metrics':[
      {'id':'rpm','pid':'010C','label':'RPM','decimals':0,'color':'#00d4ff','sub':'Engine speed'},
      {'id':'spd','pid':'010D','label':'Speed km/h','decimals':0,'color':'#3b82f6','sub':'Vehicle speed'},
      {'id':'tps','pid':'0111','label':'TPS %','decimals':1,'color':'#f472b6','sub':'Full throttle = 100%'},
      {'id':'load','pid':'0104','label':'Engine Load %','decimals':1,'color':'#a78bfa','sub':'Should match TPS at WOT'},
      {'id':'timing','pid':'010E','label':'Timing BTDC','decimals':1,'color':'#fbbf24','sub':'Should increase with RPM'},
      {'id':'stft','pid':'0106','label':'STFT B1 %','decimals':1,'color':'#ef4444','sub':'Near 0 at WOT = good'},
    ],
  },
  'o2sensor': {
    'title':'O2 Sensor Response Test','icon':'O2','accent':'#a78bfa',
    'desc':'Tests both O2 sensors for voltage swing, switching speed, and response.',
    'score_label':'O2 Sensor Health Score','pids':['0114','0115','0118','0119','0106','010C'],
    'metrics':[
      {'id':'b1s1','pid':'0114','label':'O2 B1S1 Upstream','decimals':3,'color':'#a78bfa','sub':'Cycle 0.1-0.9V'},
      {'id':'b1s2','pid':'0115','label':'O2 B1S2 Downstream','decimals':3,'color':'#f97316','sub':'Should be stable'},
      {'id':'b2s1','pid':'0118','label':'O2 B2S1','decimals':3,'color':'#c084fc','sub':'Bank 2 upstream'},
      {'id':'b2s2','pid':'0119','label':'O2 B2S2','decimals':3,'color':'#fb923c','sub':'Bank 2 downstream'},
      {'id':'stft','pid':'0106','label':'STFT B1 %','decimals':1,'color':'#34d399','sub':'ECU correction'},
      {'id':'rpm','pid':'010C','label':'RPM','decimals':0,'color':'#00d4ff','sub':'Engine speed'},
    ],
  },
}

ICON_MAP = {
  'Vacuum': '🌀', 'MAF': '💨', 'Temp': '🌡️', 'Ignition': '⚡',
  'Charging': '🔋', 'Economy': '⛽', 'Perf': '🏁', 'O2': '⚗️',
}

CHART_COLORS = {
  '010C': 'rgba(0,212,255,.5)', '010D': 'rgba(59,130,246,.8)',
  '0106': 'rgba(239,68,68,.8)', '0107': 'rgba(249,115,22,.8)',
  '0110': 'rgba(52,211,153,.8)', '010B': 'rgba(6,182,212,.6)',
  '010E': 'rgba(251,191,36,.8)', '0105': 'rgba(249,115,22,.7)',
  '015C': 'rgba(245,158,11,.5)', '0114': 'rgba(167,139,250,.9)',
  '0115': 'rgba(249,115,22,.8)', '0142': 'rgba(59,130,246,.9)',
  '0104': 'rgba(167,139,250,.5)', '0111': 'rgba(244,114,182,.7)',
}

for key, cfg in configs.items():
    icon = ICON_MAP.get(cfg['icon'], cfg['icon'])
    pids = cfg['pids']
    metrics = cfg['metrics']
    chart_lines = [{'pid': p, 'color': CHART_COLORS.get(p, '#ffffff'), 'min': None, 'max': None}
                   for p in pids[:3]]
    cfg_json = json.dumps({'pids': pids, 'metrics': metrics, 'chartLines': chart_lines})

    metric_cards = '\n'.join(
        f'  <div class="mc" id="mc-{m["id"]}">'
        f'<div class="mc-lbl">{m["label"]}</div>'
        f'<div class="mc-val" id="mv-{m["id"]}" style="color:{m.get("color","var(--accent)")}">'
        f'--</div><div class="mc-sub">{m.get("sub","")}</div></div>'
        for m in metrics
    )

    html = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0">
<title>BlueTunth — {cfg["title"]}</title>
<script src="https://cdn.socket.io/4.7.5/socket.io.min.js"></script>
<style>
*,*::before,*::after{{box-sizing:border-box;margin:0;padding:0}}
:root{{--bg:#060a10;--bg2:#0a1020;--bg3:#0d1628;--border:#1a2840;--border2:#1e3a5f;
  --text:#e2e8f0;--text2:#64748b;--text3:#94a3b8;
  --cyan:#00d4ff;--green:#34d399;--orange:#f5a623;--red:#ff3b30;--accent:{cfg["accent"]};}}
html,body{{width:100%;height:100%;overflow:hidden;background:var(--bg);color:var(--text);font-family:-apple-system,sans-serif}}
#app{{display:flex;flex-direction:column;height:100vh}}
#topbar{{display:flex;align-items:center;gap:12px;height:62px;padding:0 14px;
  background:var(--bg2);border-bottom:1px solid var(--border);flex-shrink:0}}
.tlogo{{font-size:1rem;font-weight:800;color:var(--accent);display:flex;align-items:center;gap:10px}}
.tlogo-img{{height:46px;width:46px;object-fit:contain;filter:drop-shadow(0 0 12px rgba(0,212,255,.4))}}
.spacer{{flex:1}}
#nav-links{{display:flex;gap:6px;font-size:.75rem}}
#nav-links a{{color:var(--text2);text-decoration:none;padding:3px 8px;border-radius:5px;border:1px solid var(--border)}}
#conn-status{{font-size:.75rem;padding:2px 9px;border-radius:20px;border:1px solid}}
.connected{{color:var(--green)!important;border-color:var(--green)!important}}
.disconnected{{color:var(--red)!important;border-color:var(--red)!important}}
#content{{flex:1;display:grid;grid-template-columns:1fr 320px;overflow:hidden}}
#main-panel{{padding:10px;overflow-y:auto;display:flex;flex-direction:column;gap:8px}}
#side-panel{{background:var(--bg2);border-left:1px solid var(--border);display:flex;flex-direction:column;overflow:hidden}}
#side-title{{padding:10px 14px;border-bottom:1px solid var(--border);font-size:.78rem;font-weight:600;color:var(--accent);flex-shrink:0}}
#sig-log{{flex:1;overflow-y:auto;padding:8px;font-size:.71rem;font-family:monospace}}
.se{{padding:3px 0;border-bottom:1px solid rgba(30,40,64,.4);display:flex;gap:6px}}
.se-ts{{color:var(--text2);flex-shrink:0;width:55px}} .se-m{{color:var(--text3)}}
.se-m.w{{color:var(--orange)}} .se-m.a{{color:var(--red)}} .se-m.g{{color:var(--green)}}
.m-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:8px}}
.mc{{background:var(--bg2);border:1px solid var(--border);border-radius:10px;padding:12px 14px;transition:border-color .3s}}
.mc-lbl{{font-size:.64rem;text-transform:uppercase;color:var(--text2);margin-bottom:3px;letter-spacing:.4px}}
.mc-val{{font-size:1.4rem;font-weight:700;font-family:monospace}}
.mc-sub{{font-size:.68rem;color:var(--text2);margin-top:2px}}
.mc.good{{border-color:var(--green)}} .mc.warn{{border-color:var(--orange)}} .mc.bad{{border-color:var(--red)}}
.chart-box{{background:var(--bg2);border:1px solid var(--border);border-radius:10px;padding:10px}}
.chart-box h3{{font-size:.7rem;text-transform:uppercase;color:var(--text2);margin-bottom:8px;letter-spacing:.5px}}
canvas.chart{{width:100%;background:#020609;border-radius:6px}}
#score-box{{background:var(--bg2);border:1px solid var(--border);border-radius:10px;padding:14px}}
#score-num{{font-size:3.5rem;font-weight:900;font-family:monospace;text-align:center;line-height:1;color:var(--text2)}}
#score-label{{font-size:.68rem;text-transform:uppercase;color:var(--text2);text-align:center;margin-top:2px;letter-spacing:.5px}}
#score-bar-outer{{height:10px;background:var(--bg3);border-radius:5px;overflow:hidden;margin-top:10px}}
#score-bar{{height:100%;width:0%;transition:width .5s,background .4s;border-radius:5px}}
#score-verdict{{font-size:.78rem;padding:8px 10px;border-radius:7px;background:var(--bg3);border:1px solid var(--border);margin-top:10px;color:var(--text2)}}
#bottombar{{height:28px;background:var(--bg2);border-top:1px solid var(--border);display:flex;align-items:center;gap:16px;padding:0 12px;font-size:.7rem;color:var(--text2);flex-shrink:0}}
.bs span{{color:var(--cyan);font-family:monospace}}
#overlay{{position:fixed;inset:0;background:rgba(6,10,16,.94);display:flex;align-items:center;justify-content:center;z-index:200}}
#ov-box{{background:var(--bg2);border:1px solid var(--border);border-radius:14px;padding:28px 32px;width:360px}}
#ov-box h2{{font-size:1rem;color:var(--accent);margin-bottom:6px}}
#ov-box p{{font-size:.78rem;color:var(--text2);margin-bottom:14px}}
.field{{display:flex;flex-direction:column;gap:5px;margin-bottom:12px}}
.field label{{font-size:.68rem;text-transform:uppercase;color:var(--text2)}}
.field input,.field select{{background:var(--bg3);border:1px solid var(--border);border-radius:7px;padding:8px;color:var(--text);font-size:.88rem;outline:none}}
#go-btn{{width:100%;padding:10px;background:var(--accent);color:#000;border:none;border-radius:8px;font-size:.92rem;font-weight:700;cursor:pointer}}
#det-row{{background:var(--bg3);border:1px solid var(--border2);border-radius:8px;padding:8px 12px;margin-bottom:12px;font-size:.78rem;color:#7ab8f5;display:flex;align-items:center;min-height:32px}}
#ov-err{{font-size:.75rem;color:var(--red);margin-top:6px;min-height:14px}}
</style>
</head>
<body>
<div id="app">
  <div id="topbar">
    <span class="tlogo"><img src="/static/logo.png" class="tlogo-img" alt="" onerror="this.style.display=\'none\'">{icon} {cfg["title"]}</span>
    <span id="conn-status" class="disconnected">● Disconnected</span>
    <div class="spacer"></div>
    <div id="nav-links">
      <a href="/diagnostics">Back to Hub</a>
      <a href="/gauges">Gauges</a>
      <a href="/obd2">Scanner</a>
    </div>
  </div>
  <div id="content">
    <div id="main-panel">
      <div class="m-grid">
{metric_cards}
      </div>
      <div class="chart-box"><h3>Live Data</h3><canvas class="chart" id="chart" height="120"></canvas></div>
      <div id="score-box">
        <div id="score-num">--</div>
        <div id="score-label">{cfg["score_label"]}</div>
        <div id="score-bar-outer"><div id="score-bar"></div></div>
        <div id="score-verdict">Connect adapter and start engine to begin test. Ensure engine is fully warmed up.</div>
      </div>
    </div>
    <div id="side-panel">
      <div id="side-title">{icon} {cfg["title"]}</div>
      <div id="sig-log"></div>
    </div>
  </div>
  <div id="bottombar"><span id="b-hz">--</span> Hz &nbsp; <span id="b-samples">0</span> samples</div>
</div>
<div id="overlay">
  <div id="ov-box">
    <h2>{icon} {cfg["title"]}</h2>
    <p>{cfg["desc"]}</p>
    <div id="det-row"><span id="det-txt">Checking for session...</span></div>
    <div class="field"><label>Bluetooth Address</label><input id="inp-addr" placeholder="00:1D:A5:68:98:8A"></div>
    <div class="field"><label>Mode</label>
      <select id="inp-mode"><option value="spp">Classic BT / SPP</option><option value="ble">BLE</option></select>
    </div>
    <button id="go-btn" onclick="doConnect()">Start Test</button>
    <div id="ov-err"></div>
  </div>
</div>
<script>
'use strict';
const CFG = {cfg_json};
let sid='default',sock=null,streaming=false,samples=0,hz=0;
const chartBufs={{}};
CFG.chartLines.forEach(l=>chartBufs[l.pid]=[]);
setInterval(()=>{{document.getElementById('b-hz').textContent=hz;hz=0;}},1000);

window.addEventListener('DOMContentLoaded',async()=>{{
  try{{
    const r=await fetch('/api/obd2/autodetect');const d=await r.json();
    if(d.active_sessions?.length){{
      const s=d.active_sessions[0];sid=s.session_id;
      document.getElementById('det-txt').textContent='Resuming session...';
      onConnected({{resumed:true}});return;
    }}
    const b=d.obd2_candidates?.[0];
    if(b){{document.getElementById('inp-addr').value=b.address;
      document.getElementById('det-txt').textContent='Found: '+( b.name||b.address);}}
    else document.getElementById('det-txt').textContent='No adapter found — enter manually.';
  }}catch(e){{document.getElementById('det-txt').textContent='Error: '+e.message;}}
}});

async function doConnect(){{
  const addr=document.getElementById('inp-addr').value.trim();
  const mode=document.getElementById('inp-mode').value;
  if(!addr){{document.getElementById('ov-err').textContent='Address required.';return;}}
  document.getElementById('go-btn').disabled=true;document.getElementById('go-btn').textContent='Connecting...';
  try{{
    const r=await fetch('/api/obd2/session/create',{{method:'POST',headers:{{'Content-Type':'application/json'}},
      body:JSON.stringify({{address:addr,mode,session_id:sid,port:1}})}});
    const d=await r.json();if(!d.ok)throw new Error(d.error||'failed');
    onConnected({{protocol:d.protocol}});
  }}catch(e){{document.getElementById('ov-err').textContent='Error: '+e.message;
    document.getElementById('go-btn').disabled=false;document.getElementById('go-btn').textContent='Start Test';}}
}}

function onConnected(info){{
  document.getElementById('overlay').style.display='none';
  const cs=document.getElementById('conn-status');cs.className='connected';cs.textContent='Connected';
  initSocket();setTimeout(startStream,info.resumed?300:700);
  slog('Connected — stream starting','g');
}}

function initSocket(){{
  sock=io();
  sock.on('obd2_data',msg=>{{if(msg.session_id!==sid)return;hz++;samples++;onData(msg.data);document.getElementById('b-samples').textContent=samples;}});
}}

async function startStream(){{
  if(streaming)return;
  const r=await fetch('/api/obd2/stream/start',{{method:'POST',headers:{{'Content-Type':'application/json'}},
    body:JSON.stringify({{session_id:sid,pids:CFG.pids,interval:0.75}})}});
  const d=await r.json();
  if(d.ok){{streaming=true;slog('Stream active — '+CFG.pids.length+' PIDs','g');}}
  else slog('Stream failed: '+d.error,'a');
}}

function onData(data){{
  const g=pid=>{{const r=data[pid];return(r&&r.value!=null&&!r.error)?r.value:null;}};
  CFG.metrics.forEach(m=>{{
    const v=g(m.pid);if(v==null)return;
    const el=document.getElementById('mv-'+m.id);
    if(el)el.textContent=v.toFixed(m.decimals??1)+(m.unit??' ');
  }});
  CFG.chartLines.forEach(l=>{{
    const v=g(l.pid);if(v!=null){{chartBufs[l.pid].push(v);if(chartBufs[l.pid].length>200)chartBufs[l.pid].shift();}}
  }});
  drawChart();
}}

function drawChart(){{
  const cv=document.getElementById('chart');
  const W=cv.offsetWidth,H=120;
  if(cv.width!==W){{cv.width=W;cv.height=H;}}
  const ctx=cv.getContext('2d');
  ctx.fillStyle='#020609';ctx.fillRect(0,0,W,H);
  ctx.strokeStyle='rgba(30,58,95,.4)';ctx.lineWidth=1;
  for(let i=1;i<4;i++){{ctx.beginPath();ctx.moveTo(0,i*H/4);ctx.lineTo(W,i*H/4);ctx.stroke();}}
  CFG.chartLines.forEach(l=>{{
    const buf=chartBufs[l.pid];if(buf.length<2)return;
    const mn=Math.min(...buf),mx=Math.max(...buf),rng=mx-mn||1;
    ctx.strokeStyle=l.color||'#fff';ctx.lineWidth=1.5;ctx.beginPath();
    const step=W/Math.max(buf.length-1,1);
    buf.forEach((v,i)=>{{const x=i*step,y=H-((v-mn)/rng)*H*0.88-H*0.06;
      i===0?ctx.moveTo(x,y):ctx.lineTo(x,y);}});
    ctx.stroke();
  }});
}}

function slog(msg,type){{
  const log=document.getElementById('sig-log');
  const ts=new Date().toLocaleTimeString('en',{{hour:'2-digit',minute:'2-digit',second:'2-digit'}});
  const d=document.createElement('div');d.className='se';
  d.innerHTML='<span class="se-ts">'+ts+'</span><span class="se-m '+(type||'')+'">'+msg+'</span>';
  log.prepend(d);if(log.children.length>150)log.lastElementChild.remove();
}}
</script>
</body>
</html>'''

    fname = os.path.join('templates', f'diagnose_{key}.html')
    html_out = html.replace('{cfg_json}', cfg_json)
    with open(fname, 'w', encoding='utf-8') as f:
        f.write(html_out)
    print(f'Written {fname} ({len(html_out)} chars)')

print('All diagnostic templates generated!')
