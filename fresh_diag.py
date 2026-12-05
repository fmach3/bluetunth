"""
Fresh full diagnostic pull - 2009 Audi A4 after intake cleaning
"""
import requests, json
OBD = 'http://localhost:5000/api/obd2'
DIA = 'http://localhost:5000/api/diagnostic'
SID = 'default'

def get(base, path, params=None):
    try:
        r = requests.get(base + path, params=params or {}, timeout=18)
        if r.text.strip():
            return r.json()
        return {'error': f'empty {r.status_code}'}
    except Exception as e:
        return {'error': str(e)}

def post(base, path, data=None):
    try:
        r = requests.post(base + path, json=data or {}, timeout=30)
        if r.text.strip():
            return r.json()
        return {'error': f'empty {r.status_code}'}
    except Exception as e:
        return {'error': str(e)}

# Check session still live
sessions = get(OBD, '/sessions')
print(f"SESSIONS: {json.dumps(sessions)}")

sess_ok = sessions.get('ok') and any(
    s.get('connected') for s in sessions.get('sessions', [])
)
print(f"Session alive: {sess_ok}")

# Pull all diagnostics
print("\n--- DTCs ---")
dtcs = get(OBD, '/dtcs', {'session_id': SID})
print(json.dumps(dtcs, indent=2))

print("\n--- Pending DTCs ---")
pend = get(DIA, '/pending-dtcs', {'session_id': SID})
print(json.dumps(pend, indent=2))

print("\n--- Live Snapshot ---")
snap = get(OBD, '/snapshot', {'session_id': SID})
print(json.dumps(snap, indent=2))

print("\n--- Battery ---")
batt = get(OBD, '/voltage', {'session_id': SID})
print(json.dumps(batt, indent=2))

print("\n--- Fuel Trim Analysis ---")
ft = get(DIA, '/fuel-trims', {'session_id': SID})
print(json.dumps(ft, indent=2))

print("\n--- Readiness Monitors ---")
mon = get(DIA, '/readiness', {'session_id': SID})
print(json.dumps(mon, indent=2))

print("\n--- Freeze Frame ---")
ff = get(DIA, '/freeze-frame', {'session_id': SID})
print(json.dumps(ff, indent=2))

print("\n--- O2 Sensors ---")
o2 = get(DIA, '/o2-sensors', {'session_id': SID})
print(json.dumps(o2, indent=2))

print("\nDONE")
