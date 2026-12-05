/**
 * obd2.js - OBD2 Dashboard JavaScript
 * Handles session management, live data streaming via Socket.IO, gauge updates
 */

const API = '';
let socket = null;
let sessionId = 'default';
let streaming = false;

// ─── GAUGE INSTANCES (top 4 arc gauges on obd2 page) ─────────────────────────
let gauges = {};
function initPageGauges() {
  const defs = [
    { key:'rpm',      id:'rpm-gauge',      min:0,  max:8000, label:'RPM',      unit:'rpm',  redlineFrom:6500, ticks:9,  decimals:0 },
    { key:'speed',    id:'speed-gauge',    min:0,  max:260,  label:'SPEED',     unit:'km/h', ticks:9,  decimals:0, colNormal:'#3b82f6' },
    { key:'throttle', id:'throttle-gauge', min:0,  max:100,  label:'THROTTLE',  unit:'%',    ticks:5,  decimals:1, colNormal:'#34d399' },
    { key:'load',     id:'load-gauge',     min:0,  max:100,  label:'ENG LOAD',  unit:'%',    ticks:5,  decimals:1, colNormal:'#a78bfa' },
  ];
  defs.forEach(d => {
    const cv = document.getElementById(d.id);
    if (!cv) return;
    const cell = cv.parentElement;
    const sz   = cell ? Math.min(cell.offsetWidth, cell.offsetHeight) : 180;
    cv.width = sz; cv.height = sz;
    const opts = { min:d.min, max:d.max, label:d.label, unit:d.unit,
                   decimals:d.decimals??0, ticks:d.ticks??9,
                   redlineFrom:d.redlineFrom??null };
    if (d.colNormal) opts.colNormal = d.colNormal;
    gauges[d.key] = new ArcGauge(cv, opts);
  });
}
window.addEventListener('load', initPageGauges);

// ─── AUTO-DETECT ──────────────────────────────────────────────────────────────

async function autodetectAdapter() {
  const banner = document.getElementById('autodetect-banner');
  const status = document.getElementById('autodetect-status');
  if (!banner) return;

  status.textContent = '🔍 Scanning for paired OBD2 adapters...';
  banner.style.display = 'flex';

  try {
    const r = await fetch(`${API}/api/obd2/autodetect`);
    const d = await r.json();

    // Already have an active session — go straight to live dashboard
    if (d.active_sessions && d.active_sessions.length > 0) {
      const sess = d.active_sessions[0];
      sessionId = sess.session_id;
      banner.style.display = 'none';
      document.getElementById('connect-panel').style.display = 'none';
      document.getElementById('dashboard').style.display = 'block';
      setConnStatus('Connected', 'success');
      showProtocol(sess.protocol);
      log(`♻️ Resumed session: ${sess.session_id} — Protocol: ${sess.protocol}`);
      initSocketIO();
      setTimeout(startStream, 400);   // ← auto-start stream
      return;
    }

    const best = d.obd2_candidates && d.obd2_candidates[0];
    if (best) {
      document.getElementById('bt-address').value = best.address;
      document.getElementById('bt-mode').value = best.mode || 'spp';
      status.innerHTML =
        `✅ Found: <strong>${best.name || best.address}</strong> (${best.address})` +
        `&nbsp;<button class="btn btn-success btn-sm" onclick="createSession()">⚡ Connect Now</button>` +
        `&nbsp;<button class="btn btn-ghost btn-sm" onclick="dismissBanner()">Dismiss</button>`;
    } else if (d.candidates && d.candidates.length > 0) {
      const opts = d.candidates.map(c =>
        `<option value="${c.address}:${c.mode}">${c.name||c.address} (${c.address})</option>`
      ).join('');
      status.innerHTML =
        `⚠️ No OBD2 adapter detected. Pick a paired device:` +
        `<select id="autodetect-pick" style="margin:0 6px">${opts}</select>` +
        `<button class="btn btn-primary btn-sm" onclick="useAutodetectPick()">Use</button>` +
        `&nbsp;<button class="btn btn-ghost btn-sm" onclick="dismissBanner()">Dismiss</button>`;
    } else {
      status.innerHTML =
        `❌ No paired Bluetooth devices found. ` +
        `<a href="/" style="margin-left:8px">Go to BT Scanner</a>` +
        `&nbsp;<button class="btn btn-ghost btn-sm" onclick="dismissBanner()">Dismiss</button>`;
    }
  } catch(e) {
    status.innerHTML =
      `⚠️ Auto-detect failed: ${e.message}` +
      `&nbsp;<button class="btn btn-ghost btn-sm" onclick="dismissBanner()">Dismiss</button>`;
    log(`⚠️ Autodetect error: ${e.message}`);
  }
}

function useAutodetectPick() {
  const sel = document.getElementById('autodetect-pick');
  if (!sel) return;
  const parts = sel.value.split(':');
  document.getElementById('bt-address').value = parts[0];
  document.getElementById('bt-mode').value = parts[1] || 'spp';
  createSession();
}

function dismissBanner() {
  const el = document.getElementById('autodetect-banner');
  if (el) el.style.display = 'none';
}

function showProtocol(proto) {
  const el = document.getElementById('protocol-display');
  if (el && proto) { el.textContent = proto; el.style.display = 'inline-block'; }
}

function runBtScan() { window.location.href = '/'; }

window.addEventListener('DOMContentLoaded', autodetectAdapter);


// ─── SESSION ──────────────────────────────────────────────────────────────────

async function createSession() {
  const addr = document.getElementById('bt-address').value.trim();
  const mode = document.getElementById('bt-mode').value;
  sessionId = document.getElementById('session-id').value.trim() || 'default';
  if (!addr) { alert('Enter a Bluetooth address first'); return; }

  setConnStatus('Connecting...', 'warn');
  log(`🔌 Connecting to ${addr} via ${mode.toUpperCase()}...`);
  try {
    const r = await fetch(`${API}/api/obd2/session/create`, {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ address: addr, mode, session_id: sessionId, port: 1 })
    });
    const d = await r.json();
    if (d.ok) {
      dismissBanner();
      document.getElementById('connect-panel').style.display = 'none';
      document.getElementById('dashboard').style.display = 'block';
      setConnStatus('Connected', 'success');
      showProtocol(d.protocol);
      log(`✅ ELM327 ready — Protocol: ${d.protocol} — ${d.supported_pids_count} PIDs`);
      initSocketIO();
      setTimeout(startStream, 500);   // ← auto-start stream immediately
    } else {
      setConnStatus('Failed', 'error');
      log(`❌ Connect failed: ${d.error}`);
      alert('Connection failed: ' + d.error);
    }
  } catch(e) {
    setConnStatus('Error', 'error');
    log(`❌ Error: ${e.message}`);
    alert('Error: ' + e.message);
  }
}

async function disconnect() {
  await fetch(`${API}/api/obd2/session/${sessionId}`, { method: 'DELETE' });
  streaming = false;
  document.getElementById('connect-panel').style.display = 'block';
  document.getElementById('dashboard').style.display = 'none';
  setConnStatus('Disconnected', 'error');
  const pd = document.getElementById('protocol-display');
  if (pd) pd.style.display = 'none';
  if (socket) { socket.disconnect(); socket = null; }
  log('🔌 Disconnected');
}


// ─── SOCKET.IO ────────────────────────────────────────────────────────────────

function initSocketIO() {
  if (socket) { socket.disconnect(); socket = null; }
  socket = io();
  socket.on('connect',    () => log('🟢 WebSocket connected'));
  socket.on('disconnect', () => log('🔴 WebSocket disconnected'));
  socket.on('obd2_data',  (msg) => {
    if (msg.session_id !== sessionId) return;
    updateLiveData(msg.data);
  });
}

// ─── STREAM ───────────────────────────────────────────────────────────────────

const STREAM_PIDS = [
  '010C','010D','0111','0104','0105','010F','0142',
  '010B','0110','012F','015E','0146','0133','015C','0106','011F','010E'
];

let _streamNullCount = 0;      // consecutive all-null emissions
let _streamWatchdog  = null;   // watchdog timer

async function startStream() {
  if (streaming) return;
  _streamNullCount = 0;
  const intervalEl = document.getElementById('stream-interval');
  const interval = intervalEl ? (parseFloat(intervalEl.value) || 1.0) : 1.0;
  try {
    const r = await fetch(`${API}/api/obd2/stream/start`, {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ session_id: sessionId, pids: STREAM_PIDS, interval })
    });
    const d = await r.json();
    if (d.ok) {
      streaming = true;
      const s = document.getElementById('btn-stream-start');
      const e = document.getElementById('btn-stream-stop');
      if (s) s.disabled = true;
      if (e) e.disabled = false;
      log(`▶ Stream started — ${STREAM_PIDS.length} PIDs @ ${interval}s`);
      // Watchdog: if 5 consecutive emissions are all-null, reinit
      _streamWatchdog = setInterval(checkStreamHealth, 5000);
    } else {
      log(`❌ Stream start failed: ${d.error || 'unknown error'}`);
    }
  } catch(e) {
    log(`❌ Stream error: ${e.message}`);
  }
}

async function checkStreamHealth() {
  if (!streaming || _streamNullCount < 4) return;
  log('⚠️ Stream producing no data — re-initializing ELM327...');
  _streamNullCount = 0;
  try {
    const r = await fetch(`${API}/api/obd2/session/${sessionId}/reinit`, { method: 'POST' });
    const d = await r.json();
    if (d.ok) {
      log(`🔄 Re-init OK — Protocol: ${d.protocol}`);
    } else {
      log(`❌ Re-init failed: ${d.error}`);
    }
  } catch(e) {
    log(`❌ Re-init error: ${e.message}`);
  }
}

async function stopStream() {
  clearInterval(_streamWatchdog); _streamWatchdog = null;
  try {
    await fetch(`${API}/api/obd2/stream/stop`, {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ session_id: sessionId })
    });
  } catch(e) { /* ignore */ }
  streaming = false;
  const s = document.getElementById('btn-stream-start');
  const e = document.getElementById('btn-stream-stop');
  if (s) s.disabled = false;
  if (e) e.disabled = true;
  log('⏹ Stream stopped');
}


// ─── LIVE DATA RENDERING ──────────────────────────────────────────────────────

function updateLiveData(data) {
  let anyValue = false;
  for (const [pid, result] of Object.entries(data)) {
    if (!result || result.error) continue;
    const val = result.value;
    if (val == null) continue;
    anyValue = true;

    // Arc gauges (top row)
    if (pid === '010C' && gauges.rpm)      { gauges.rpm.setValue(val);      setEl('val-rpm',      val.toFixed(0)); }
    if (pid === '010D' && gauges.speed)    { gauges.speed.setValue(val);    setEl('val-speed',    val.toFixed(0)); }
    if (pid === '0111' && gauges.throttle) { gauges.throttle.setValue(val); setEl('val-throttle', val.toFixed(1) + '%'); }
    if (pid === '0104' && gauges.load)     { gauges.load.setValue(val);     setEl('val-load',     val.toFixed(1) + '%'); }

    // Data tiles
    const tile = document.getElementById(`tv-${pid}`);
    if (tile) {
      tile.textContent = val.toFixed ? val.toFixed(1) : val;
      tile.className = 'tile-val';
      if (pid === '0105') { if (val > 105) tile.className += ' hot'; else if (val > 90) tile.className += ' warn'; }
      if (pid === '0142') { if (val < 11.5) tile.className += ' hot'; else if (val < 12.0) tile.className += ' warn'; }
      if (pid === '0106' || pid === '0107') { const a = Math.abs(val); if (a > 20) tile.className += ' hot'; else if (a > 10) tile.className += ' warn'; }
      const parent = document.getElementById(`tile-${pid}`);
      if (parent) { parent.classList.add('updated'); setTimeout(() => parent.classList.remove('updated'), 500); }
    }
  }
  // Track null runs for watchdog
  if (anyValue) { _streamNullCount = 0; }
  else { _streamNullCount++; }
}

// ─── DIAGNOSTICS ─────────────────────────────────────────────────────────────

async function readDTCs() {
  log('Reading DTCs...');
  const r = await fetch(`${API}/api/obd2/dtcs?session_id=${sessionId}`);
  const d = await r.json();
  const panel = document.getElementById('dtc-panel');
  const list  = document.getElementById('dtc-list');
  panel.style.display = 'block';
  if (!d.dtcs?.length) {
    list.innerHTML = '<p style="color:#3fb950;padding:10px">✅ No fault codes — all clear!</p>';
    log('✅ No DTCs found');
    return;
  }
  list.innerHTML = d.dtcs.map(dtc =>
    `<div class="dtc-list-item">
      <span class="dtc-code">${dtc.code}</span>
      <span class="dtc-desc">${dtc.description||'See code lookup'}</span>
      <span class="dtc-category">${dtc.category}</span>
    </div>`).join('');
  log(`🔴 ${d.count} DTC(s): ${d.dtcs.map(x=>x.code).join(', ')}`);
}

async function clearDTCs() {
  if (!confirm('Clear all DTCs and reset Check Engine light?')) return;
  const r = await fetch(`${API}/api/obd2/dtcs/clear`, {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({ session_id: sessionId })
  });
  const d = await r.json();
  log(d.ok ? '✅ DTCs cleared' : `❌ Clear failed: ${d.error}`);
  document.getElementById('dtc-panel').style.display = 'none';
}

async function readVIN() {
  const r = await fetch(`${API}/api/obd2/vin?session_id=${sessionId}`);
  const d = await r.json();
  const vin = d.vin || 'N/A';
  const el = document.getElementById('vin-display');
  if (el) el.textContent = 'VIN: ' + vin;
  log(`📋 VIN: ${vin}`);
  // Show vehicle history button once VIN is known
  if (vin !== 'N/A') {
    const btn = document.getElementById('vehicle-history-btn');
    if (btn) { btn.href = '/vehicles?vin=' + vin; btn.style.display = 'inline-block'; }
  }
}

async function readVoltage() {
  const r = await fetch(`${API}/api/obd2/voltage?session_id=${sessionId}`);
  const d = await r.json();
  log(`⚡ Battery: ${d.voltage}V`);
}

async function takeSnapshot() {
  log('📸 Taking snapshot...');
  const r = await fetch(`${API}/api/obd2/snapshot?session_id=${sessionId}`);
  const d = await r.json();
  if (d.ok) { updateLiveData(d.snapshot); log(`📸 Snapshot: ${Object.keys(d.snapshot).length} PIDs`); }
}

async function queryCustomPID() {
  const pid = document.getElementById('custom-pid').value.trim().toUpperCase();
  if (!pid) return;
  const r = await fetch(`${API}/api/obd2/query?session_id=${sessionId}&pids=${pid}`);
  const d = await r.json();
  const res = d.result || {};
  log(`PID ${pid} → ${res.name||''}: ${res.value} ${res.unit||''} (raw: ${res.raw||''})`);
}

// ─── UTILS ───────────────────────────────────────────────────────────────────

function setEl(id, val) { const el = document.getElementById(id); if (el) el.textContent = val; }

function setConnStatus(msg, type) {
  const b = document.getElementById('conn-badge');
  if (b) { b.textContent = msg; b.className = `badge ${type==='success'?'success':type==='warn'?'classic':'error'}`; }
}

function log(msg) {
  const out = document.getElementById('query-log');
  if (!out) return;
  const ts = new Date().toLocaleTimeString();
  out.innerHTML += `<div><span class="cmd">[${ts}]</span><span class="resp"> ${msg}</span></div>`;
  out.scrollTop = out.scrollHeight;
}

function clearLog() { const o = document.getElementById('query-log'); if (o) o.innerHTML = ''; }
