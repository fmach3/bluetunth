"""
BlueTunth Puppet Diagnostic Runner
Connects via Puppet API, dumps state, queries live PIDs,
runs all 10 diagnostic scoring algorithms, reports findings.
"""
import json, time, sys, math, statistics
import urllib.request, urllib.error

BASE = "http://localhost:5000"
from config import Config
TOKEN = Config.PUPPET_TOKEN
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}

def pp(label, data):
    print(f"\n{'='*60}")
    print(f"  {label}")
    print(f"{'='*60}")
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, (dict, list)):
                print(f"  {k}:")
                print(f"    {json.dumps(v, indent=2)[:600]}")
            else:
                print(f"  {k}: {v}")
    else:
        print(f"  {data}")

def req(method, path, body=None):
    url = BASE + path
    data = json.dumps(body).encode() if body else None
    r = urllib.request.Request(url, data=data, headers=HEADERS, method=method)
    try:
        with urllib.request.urlopen(r, timeout=15) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return {"ok": False, "error": f"HTTP {e.code}: {e.read().decode()}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

def puppet_eval(expr):
    return req("POST", "/api/puppet/eval", {"expression": expr})

def puppet_state():
    return req("GET", "/api/puppet/state")

def puppet_ping():
    return req("GET", "/api/puppet/ping")

# ── Diagnostic scoring (mirrors sweep.html JS logic) ─────────────────────────
def avg(arr):
    a = [v for v in arr if v is not None]
    return sum(a)/len(a) if a else None

def score_exhaust(h):
    s = avg(h.get("0106",[])); l = avg(h.get("0107",[])); o2 = h.get("0114",[])
    if l is None: return 50, "Insufficient data", "#f5a623"
    pen = 0
    if l > 8: pen += 30
    elif l > 4: pen += 15
    if s and s > 10: pen += 25
    elif s and s > 5: pen += 10
    if len(o2) > 8:
        sw = max(o2) - min(o2)
        ao2 = avg(o2)
        if sw < 0.15 and ao2 < 0.35: pen += 30
        elif sw < 0.25: pen += 10
    if s and l and (s+l) > 15: pen += 15
    pen = min(100, pen); sc = max(0, 100 - pen)
    verdict = ("FAIL — Exhaust leak signature" if sc < 40 else
               "CAUTION — Elevated fuel trims" if sc < 65 else
               "MARGINAL — Monitor" if sc < 80 else "PASS — Fuel trims normal")
    color = "#ef4444" if sc < 40 else "#f5a623" if sc < 65 else "#fbbf24" if sc < 80 else "#34d399"
    return sc, verdict, color

def score_catalyst(h):
    u = h.get("0114",[]); d = h.get("0115",[])
    if len(u) < 6 or len(d) < 6: return 50, "Insufficient data", "#f5a623"
    swU = max(u)-min(u); swD = max(d)-min(d)
    ratio = swD / (swU or 0.001)
    sc = 100 if ratio <= 0.15 else 80 if ratio <= 0.3 else 65 if ratio <= 0.5 else 45 if ratio <= 0.7 else 20
    verdict = ("FAIL — Catalyst failing" if sc < 40 else "CAUTION — Reduced efficiency" if sc < 65 else
               "MARGINAL — Aging" if sc < 80 else f"PASS — Catalyst OK (ratio {ratio:.2f})")
    color = "#ef4444" if sc < 40 else "#f5a623" if sc < 65 else "#fbbf24" if sc < 80 else "#34d399"
    return sc, verdict, color

def score_o2(h):
    u = h.get("0114",[])
    if len(u) < 5: return 50, "Insufficient data", "#f5a623"
    sw = max(u)-min(u); au = avg(u)
    sc = 100 if sw >= 0.7 else 85 if sw >= 0.5 else 70 if sw >= 0.3 else 50 if sw >= 0.1 else 20
    if au is not None and (au < 0.15 or au > 0.85): sc = min(sc, 40)
    verdict = ("FAIL — O2 stuck" if sc < 40 else "CAUTION — Lazy sensor" if sc < 65 else
               "MARGINAL — Monitor" if sc < 80 else f"PASS — Cycling OK (swing {sw:.2f}V)")
    color = "#ef4444" if sc < 40 else "#f5a623" if sc < 65 else "#fbbf24" if sc < 80 else "#34d399"
    return sc, verdict, color

def score_vacuum(h):
    stft = avg(h.get("0106",[])); ltft = avg(h.get("0107",[])); maf = avg(h.get("0110",[])); mp = avg(h.get("010B",[]))
    if stft is None: return 50, "Insufficient data", "#f5a623"
    sc = 100
    if stft > 10 and mp and mp > 55: sc -= 40
    elif stft > 6: sc -= 20
    if ltft and ltft > 8: sc -= 20
    elif ltft and ltft > 4: sc -= 10
    if maf is not None and maf < 1.5 and mp and mp > 50: sc -= 15
    sc = max(0, sc)
    verdict = (f"FAIL — Vacuum leak (STFT {stft:.1f}%)" if sc < 40 else
               "CAUTION — Possible small leak" if sc < 65 else "PASS — MAP/MAF normal")
    color = "#ef4444" if sc < 40 else "#f5a623" if sc < 65 else "#34d399"
    return sc, verdict, color

def score_maf(h):
    maf = avg(h.get("0110",[])); rpm = avg(h.get("010C",[])); stft = avg(h.get("0106",[]))
    if maf is None or rpm is None: return 50, "Insufficient data", "#f5a623"
    expected = rpm / 400; dev = abs(maf - expected) / expected * 100
    sc = 100 if dev <= 8 else 85 if dev <= 15 else 70 if dev <= 25 else 50 if dev <= 40 else 20
    if stft and abs(stft) > 8: sc = min(sc, 60)
    verdict = (f"FAIL — MAF off {dev:.0f}%" if sc < 40 else "CAUTION — Low MAF, clean sensor" if sc < 65 else
               "MARGINAL — Slight deviation" if sc < 80 else "PASS — Airflow normal")
    color = "#ef4444" if sc < 40 else "#f5a623" if sc < 65 else "#fbbf24" if sc < 80 else "#34d399"
    return sc, verdict, color

def score_thermostat(h):
    cool = h.get("0105",[])
    if len(cool) < 4: return 50, "Insufficient data", "#f5a623"
    mx = max(cool); mn = min(cool); ac = avg(cool)
    sc = 100
    if ac < 70: sc = 30
    elif ac < 80: sc = 60
    elif ac > 115: sc = 20
    elif ac > 108: sc = 50
    if (mx-mn) > 20 and ac < 85: sc = min(sc, 45)
    verdict = (f"FAIL — Thermostat stuck open (avg {ac:.0f}°C)" if sc < 40 and ac < 75 else
               f"FAIL — Overheating (max {mx:.0f}°C)" if sc < 40 else
               "CAUTION — Temp out of range" if sc < 65 else f"PASS — Coolant stable ({ac:.0f}°C)")
    color = "#ef4444" if sc < 40 else "#f5a623" if sc < 65 else "#34d399"
    return sc, verdict, color

def score_ignition(h):
    timing = h.get("010E",[]); rpm = avg(h.get("010C",[]))
    if len(timing) < 4: return 50, "Insufficient data", "#f5a623"
    at = avg(timing); mn = min(timing)
    sc = 100
    if at is not None and at < 5 and rpm and rpm > 700: sc -= 30
    if mn < 0: sc -= 40
    elif mn < 5: sc -= 20
    spread = max(timing) - mn
    if spread > 20: sc -= 15
    sc = max(0, sc)
    verdict = (f"FAIL — Timing retard (min {mn:.1f}°)" if sc < 40 else
               "CAUTION — Retard events" if sc < 65 else "MARGINAL — Monitor" if sc < 80 else
               f"PASS — Timing OK (avg {at:.1f}°)")
    color = "#ef4444" if sc < 40 else "#f5a623" if sc < 65 else "#fbbf24" if sc < 80 else "#34d399"
    return sc, verdict, color

def score_charging(h):
    v = h.get("0142",[])
    if len(v) < 4: return 50, "Insufficient data", "#f5a623"
    av = avg(v); mn = min(v); mx = max(v)
    sc = 100
    if av < 12.5: sc = 10
    elif av < 13.5: sc = 50
    elif av > 15.2: sc = 30
    ripple = mx - mn
    if ripple > 0.8: sc = min(sc, 50)
    verdict = (f"FAIL — Charging failure ({av:.2f}V)" if sc < 40 and av < 12.5 else
               f"FAIL — Overcharging ({mx:.2f}V)" if sc < 40 else
               "CAUTION — Voltage low" if sc < 65 else
               "MARGINAL — Acceptable" if sc < 80 else f"PASS — Charging OK ({av:.2f}V)")
    color = "#ef4444" if sc < 40 else "#f5a623" if sc < 65 else "#fbbf24" if sc < 80 else "#34d399"
    return sc, verdict, color

def score_economy(h):
    maf = h.get("0110",[]); spd = h.get("010D",[])
    if len(maf) < 4: return 70, "Baseline collected", "#34d399"
    am = avg(maf); aspd = avg(spd) or 0
    fuel_gs = am / 14.7 * 0.74
    lp100 = f"{(fuel_gs / aspd * 100 * 3.6 / 0.74):.1f}" if aspd > 5 else "--"
    verdict = f"{fuel_gs:.3f} g/s fuel burn. {'L/100km: '+lp100 if lp100 != '--' else 'Speed too low'}"
    return 80, verdict, "#34d399"

def score_performance(h):
    rpm = h.get("010C",[]); load = h.get("0104",[]); timing = h.get("010E",[])
    if len(rpm) < 4: return 50, "Insufficient data", "#f5a623"
    mx = max(rpm); al = avg(load); at = avg(timing)
    sc = 75
    if al and al > 15: sc += 5
    if at and at > 10: sc += 10
    if mx > 1500: sc += 5
    sc = min(100, sc)
    verdict = f"Max RPM: {mx:.0f}, Avg load: {al:.1f}% avgTiming: {at:.1f}° — baseline recorded" if al and at else f"Max RPM: {mx:.0f}"
    return sc, verdict, "#34d399"

TESTS = [
    ("💨 Pre-Cat Exhaust Leak",    score_exhaust),
    ("♻️  Catalytic Converter",     score_catalyst),
    ("⚗️  O2 Sensor Response",      score_o2),
    ("🌀 Vacuum / Intake Leak",    score_vacuum),
    ("💨 MAF Sensor Health",       score_maf),
    ("🌡️  Thermostat & Cooling",    score_thermostat),
    ("⚡ Ignition & Timing",       score_ignition),
    ("🔋 Battery & Charging",      score_charging),
    ("⛽ Fuel Economy",             score_economy),
    ("🏁 Performance Check",       score_performance),
]

# ── MAIN DIAGNOSTIC RUNNER ────────────────────────────────────────────────────
def main():
    import io, sys as _sys
    _sys.stdout = io.TextIOWrapper(_sys.stdout.buffer, encoding='utf-8', errors='replace')
    print("\n" + "#"*60)
    print("  BLUETUNTH PUPPET DIAGNOSTIC RUNNER")
    print("  " + time.strftime("%Y-%m-%d %H:%M:%S"))
    print("#"*60)

    # 1. Ping
    print("\n[1/6] Puppet ping...")
    ping = puppet_ping()
    if not ping.get("ok"):
        print(f"  ❌ PUPPET UNREACHABLE: {ping.get('error')}")
        sys.exit(1)
    print(f"  ✅ Puppet active")

    # 2. Full state dump
    print("\n[2/6] Full state dump...")
    state = puppet_state()
    srv = state.get("server", {})
    cfg = state.get("config", {})
    print(f"  Python : {srv.get('python','?')[:40]}")
    print(f"  PID    : {srv.get('pid')}")
    print(f"  Ollama : {state.get('ollama')} ({cfg.get('ollama_model')})")
    print(f"  Puppet : enabled={cfg.get('puppet_enabled')}")

    # BT connections
    bt = state.get("bt_connections", [])
    print(f"\n  📡 BT Connections: {len(bt)}")
    for c in bt:
        print(f"     {c.get('address')} [{c.get('type','?')}] connected={c.get('connected')}")

    # OBD2 sessions
    sessions = state.get("obd2_sessions", [])
    print(f"\n  🔌 OBD2 Sessions: {len(sessions)}")
    for s in sessions:
        print(f"     id={s.get('session_id')} protocol={s.get('protocol')} streaming={s.get('streaming')}")

    if not sessions:
        print("\n  ⚠️  No active OBD2 sessions. Checking via eval...")
        r = puppet_eval("list(obd2_scanner.sessions.keys()) if hasattr(obd2_scanner,'sessions') else 'no attr'")
        print(f"  Session keys: {r.get('result')}")

    # 3. Check SocketIO streaming status
    print("\n[3/6] Checking SocketIO / stream state...")
    r = puppet_eval("[(k, getattr(v,'_streaming',False), getattr(v,'protocol','?')) for k,v in obd2_scanner.sessions.items()]")
    print(f"  Sessions+streaming: {r.get('result','N/A')}")

    r2 = puppet_eval("obd2_scanner.list_sessions()")
    print(f"  list_sessions(): {r2.get('result','N/A')[:400]}")

    # 4. Grab live snapshot
    print("\n[4/6] Live PID snapshot...")
    session_id = "default"
    if sessions:
        session_id = sessions[0].get("session_id","default")

    snap_r = puppet_eval(f"obd2_scanner.get_session('{session_id}').get_live_data_snapshot() if obd2_scanner.get_session('{session_id}') else 'no session'")
    snap_raw = snap_r.get("result","")
    snapshot = {}
    try:
        snapshot = json.loads(snap_raw.replace("'",'"'))
    except Exception:
        # try eval approach
        pass

    # Also try direct API
    import urllib.request as ureq
    try:
        snap_req = ureq.Request(f"{BASE}/api/obd2/snapshot?session_id={session_id}",
                                headers=HEADERS)
        with ureq.urlopen(snap_req, timeout=10) as resp:
            snap_data = json.loads(resp.read())
            snapshot = snap_data.get("snapshot", {})
    except Exception as e:
        print(f"  Snapshot API error: {e}")

    if snapshot:
        DISPLAY_PIDS = {
            "010C":"RPM","010D":"Speed km/h","0105":"Coolant °C","0111":"Throttle %",
            "0104":"Engine Load %","0110":"MAF g/s","0106":"STFT B1 %","0107":"LTFT B1 %",
            "0114":"O2 B1S1 V","0115":"O2 B1S2 V","010E":"Timing °","0142":"Battery V",
            "010B":"MAP kPa","015C":"Oil °C","010F":"IAT °C"
        }
        print(f"  {'PID':<8} {'Name':<20} {'Value':>10} {'Unit':<10}")
        print(f"  {'-'*50}")
        for pid, name in DISPLAY_PIDS.items():
            res = snapshot.get(pid, {})
            if res and res.get("value") is not None:
                print(f"  {pid:<8} {name:<20} {res['value']:>10.2f} {res.get('unit',''):<10}")
            else:
                print(f"  {pid:<8} {name:<20} {'--':>10}")
    else:
        print(f"  No snapshot data. Raw: {snap_raw[:300]}")

    # 5. Collect multi-sample history for diagnostics
    print("\n[5/6] Collecting 20-sample history for diagnostic scoring...")
    ALL_DIAG_PIDS = ["010C","010D","0106","0107","0110","010B","010E","0105",
                     "010F","0111","0114","0115","0118","0119","0142","0104"]
    history = {p: [] for p in ALL_DIAG_PIDS}

    # Pull from streaming buffer via puppet eval
    r = puppet_eval(f"obd2_scanner.get_session('{session_id}')._stream_buffer if hasattr(obd2_scanner.get_session('{session_id}') or object(),'_stream_buffer') else None")
    buf_raw = r.get("result","None")
    print(f"  Stream buffer: {buf_raw[:200] if buf_raw else 'None'}")

    # Sample live data 15 times, 0.4s apart
    sample_count = 0
    for i in range(15):
        try:
            snap_req = ureq.Request(f"{BASE}/api/obd2/snapshot?session_id={session_id}", headers=HEADERS)
            with ureq.urlopen(snap_req, timeout=5) as resp:
                sd = json.loads(resp.read()).get("snapshot", {})
            for pid in ALL_DIAG_PIDS:
                v = sd.get(pid, {})
                if v and v.get("value") is not None:
                    history[pid].append(v["value"])
            sample_count += 1
            sys.stdout.write(f"\r  Sampling... {i+1}/15 ({sum(len(v) for v in history.values())} readings)")
            sys.stdout.flush()
        except Exception:
            pass
        time.sleep(0.4)
    print(f"\n  ✅ Collected {sample_count} snapshots")

    # 6. Run all 10 diagnostic tests
    print("\n[6/6] Running 10 diagnostic algorithms...")
    print()
    results = []
    for name, scorer in TESTS:
        sc, verdict, color = scorer(history)
        results.append((name, sc, verdict))
        bar = "█" * (sc//5) + "░" * (20 - sc//5)
        flag = "✅" if sc >= 80 else "⚠️ " if sc >= 50 else "❌"
        print(f"  {flag} {name:<30} [{bar}] {sc:>3}/100")
        print(f"       └─ {verdict}")

    # Overall score
    scores = [r[1] for r in results]
    overall = round(sum(scores) / len(scores))
    grade = ("A — Excellent" if overall >= 90 else "B — Good" if overall >= 80 else
             "C — Fair" if overall >= 65 else "D — Needs Attention" if overall >= 50 else "F — Critical")

    print(f"\n{'='*60}")
    print(f"  OVERALL SCORE: {overall}/100  --  {grade}")
    print(f"{'='*60}")

    fails = [(n,v) for n,s,v in results if s < 50]
    warns = [(n,v) for n,s,v in results if 50 <= s < 70]

    if fails:
        print(f"\n  ❌ FAILURES ({len(fails)}):")
        for n,v in fails: print(f"     • {n}: {v}")
    if warns:
        print(f"\n  ⚠️  WARNINGS ({len(warns)}):")
        for n,v in warns: print(f"     • {n}: {v}")
    if not fails and not warns:
        print("\n  ✅ ALL SYSTEMS NOMINAL")

    # Also query DTCs
    print("\n  📋 Checking DTCs...")
    dtc_r = puppet_eval(f"obd2_scanner.get_session('{session_id}').get_dtcs() if obd2_scanner.get_session('{session_id}') else {{'dtcs':[]}}")
    print(f"  DTCs: {dtc_r.get('result','N/A')[:400]}")

    # Check why browser UI isn't connecting
    print("\n  🔍 UI Connect Diagnostic:")
    r = puppet_eval("[(k, getattr(v,'_initialized',False), getattr(v,'protocol','?'), len(getattr(v,'supported_pids',[]))) for k,v in obd2_scanner.sessions.items()]")
    print(f"  Sessions detail: {r.get('result','N/A')}")
    r2 = puppet_eval("[{'sid':k,'addr':getattr(v,'address','?'),'mode':getattr(v,'mode','?'),'streaming':getattr(v,'_streaming',False)} for k,v in obd2_scanner.sessions.items()]")
    print(f"  Session addresses: {r2.get('result','N/A')}")

    print(f"\n{'#'*60}")
    print(f"  DIAGNOSTIC COMPLETE -- {time.strftime('%H:%M:%S')}")
    print(f"{'#'*60}\n")

if __name__ == "__main__":
    main()
