import requests, json

BASE = 'http://localhost:5000'

def get(path):
    try:
        r = requests.get(BASE + path, timeout=10)
        ct = r.headers.get('content-type','')
        return r.status_code, r.json() if 'json' in ct else r.text[:200]
    except Exception as e:
        return 0, str(e)

# Discover actual routes from the app
s, d = get('/api/obd2/pid/07')
print(f"Pending via pid/07 ({s}): {json.dumps(d, indent=2)}")
print()

s, d = get('/api/obd2/pid/0A')
print(f"Permanent via pid/0A ({s}): {json.dumps(d, indent=2)}")
print()

s, d = get('/api/obd2/pid/0200')
print(f"Freeze frame 0200 ({s}): {json.dumps(d, indent=2)}")
print()

# Mode 06 misfire counters via raw PID
for pid in ['0601','0602','0603','0604','0680','06A8']:
    s, d = get(f'/api/obd2/pid/{pid}')
    print(f"Mode06 {pid} ({s}): {json.dumps(d, indent=2)}")

print()
# Try readiness monitors
s, d = get('/api/obd2/pid/0101')
print(f"Monitors 0101 ({s}): {json.dumps(d, indent=2)}")
print()

# Timing advance and more
for pid in ['010E','0106','0107','0121','011F','0130']:
    s, d = get(f'/api/obd2/pid/{pid}')
    print(f"PID {pid} ({s}): {json.dumps(d, indent=2)}")
