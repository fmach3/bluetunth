import requests, json

BASE = 'http://localhost:5000'

def get(path):
    try:
        r = requests.get(BASE + path, timeout=10)
        return r.status_code, r.json() if r.headers.get('content-type','').startswith('application/json') else r.text
    except Exception as e:
        return 0, str(e)

print("=== BlueTunth API Diagnostic Pull ===")
print()

# Health check
s, d = get('/api/health')
print(f"Health ({s}): {json.dumps(d, indent=2)}")
print()

# OBD2 sessions
s, d = get('/api/obd2/sessions')
print(f"OBD2 Sessions ({s}): {json.dumps(d, indent=2)}")
print()

# Live data snapshot
s, d = get('/api/obd2/snapshot')
print(f"Live Snapshot ({s}): {json.dumps(d, indent=2)}")
print()

# DTCs
s, d = get('/api/obd2/dtcs')
print(f"DTCs ({s}): {json.dumps(d, indent=2)}")
print()

# Pending DTCs
s, d = get('/api/obd2/dtcs/pending')
print(f"Pending DTCs ({s}): {json.dumps(d, indent=2)}")
print()

# Freeze frame
s, d = get('/api/obd2/freeze-frame')
print(f"Freeze Frame ({s}): {json.dumps(d, indent=2)}")
print()

# Fuel trims
s, d = get('/api/obd2/fuel-trims')
print(f"Fuel Trims ({s}): {json.dumps(d, indent=2)}")
print()

# Monitors
s, d = get('/api/obd2/monitors')
print(f"Monitors ({s}): {json.dumps(d, indent=2)}")
print()
