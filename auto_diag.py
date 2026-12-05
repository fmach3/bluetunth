"""
Auto-reconnect + full post-repair diagnostic - 2009 Audi A4 Quattro 2.0T
Run after disconnecting phone from OBD adapter
"""
import requests, json, time, sys

BASE_OBD = 'http://localhost:5000/api/obd2'
BASE_DIA = 'http://localhost:5000/api/diagnostic'
SID = 'default'
ADAPTERS = ['00:1D:A5:68:98:8D', '00:1D:A5:68:98:8A']

def obd(path, params=None):
    r = requests.get(BASE_OBD + path, params=params or {}, timeout=18)
    return r.json() if r.text.strip() else {'error': f'empty {r.status_code}'}

def dia(path, params=None):
    r = requests.get(BASE_DIA + path, params=params or {}, timeout=18)
    return r.json() if r.text.strip() else {'error': f'empty {r.status_code}'}

def post(base, path, data=None):
    r = requests.post(base + path, json=data or {}, timeout=35)
    return r.json() if r.text.strip() else {'error': f'empty {r.status_code}'}

def p(label, data):
    print(f"\n{'='*55}\n  {label}\n{'='*55}")
    print(json.dumps(data, indent=2)[:2500])

print("=== Audi A4 Post-Repair Diagnostic ===")

# Clear stale session
try:
    requests.delete(BASE_OBD + '/session/' + SID, timeout=5)
except: pass
time.sleep(1)

# Connect
print("Connecting to OBD2 adapter...")
connected_mac = None
for mac in ADAPTERS:
    print(f"  Trying {mac}...", end=' ', flush=True)
    try:
        result = post(BASE_OBD, '/session/create', {
            'session_id': SID, 'address': mac, 'mode': 'spp', 'port': 1
        })
        if result.get('ok'):
            print(f"CONNECTED (protocol: {result.get('protocol','?')})")
            connected_mac = mac
            break
        else:
            print(f"FAIL: {result.get('error','?')}")
    except Exception as e:
        print(f"ERROR: {e}")
    time.sleep(2)

if not connected_mac:
    print("\nERROR: Could not connect.")
    print("Make sure: 1) Phone BT disconnected from adapter  2) Car ON  3) Dongle plugged in")
    sys.exit(1)

print(f"\nConnected on {connected_mac}\n")
time.sleep(1)

# Full diagnostic pull
p("DTCs (stored)", obd('/dtcs', {'session_id': SID}))
p("Pending DTCs",  dia('/pending-dtcs', {'session_id': SID}))
p("Permanent DTCs",dia('/permanent-dtcs', {'session_id': SID}))
p("Live Snapshot", obd('/snapshot', {'session_id': SID}))
p("Battery",       obd('/voltage', {'session_id': SID}))
p("Fuel Trims",    dia('/fuel-trims', {'session_id': SID}))
p("O2 Sensors",    dia('/o2-sensors', {'session_id': SID}))
p("Readiness",     dia('/readiness', {'session_id': SID}))
p("Freeze Frame",  dia('/freeze-frame', {'session_id': SID}))

# AI full diagnosis with repair context
print("\n\n=== AI DIAGNOSIS ===")
result = post(BASE_DIA, '/full', {
    'session_id': SID,
    'use_openai': False,
    'question': (
        '2009 Audi A4 Quattro 2.0T TFSI. Recent work: new plugs, new coil packs, '
        'new PCV valve. Cyl 1 coil connector was broken and manually rewired. '
        'Intake tract was inspected and debris cleared. '
        'Previous reading showed LTFT Bank 1 at +22.7% (severely lean), '
        'timing retarded to -6 deg, P0010 cam actuator stored. '
        'Has the lean condition improved after the intake cleaning? '
        'Are misfires still present? What is the current primary fault '
        'and recommended next repair step?'
    )
})
print(f"Model: {result.get('model')}")
print(f"Stored DTCs: {result.get('stored_dtcs')}")
print(f"Pending DTCs: {result.get('pending_dtcs')}")
print(f"\nDiagnosis:\n{result.get('diagnosis','(none)')}")

print("\n\n=== DONE ===")
