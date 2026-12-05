"""
Reconnect OBD2 session - adapter MAC 00:1D:A5:68:98:8D (COM6 pair)
"""
import requests, json, time

BASE = 'http://localhost:5000/api/obd2'

def post(path, data=None):
    try:
        r = requests.post(BASE + path, json=data or {}, timeout=30)
        if r.text.strip():
            return r.json()
        return {'error': f'empty {r.status_code}'}
    except Exception as e:
        return {'error': str(e)}

def get(path, params=None):
    try:
        r = requests.get(BASE + path, params=params or {}, timeout=15)
        if r.text.strip():
            return r.json()
        return {'error': f'empty {r.status_code}'}
    except Exception as e:
        return {'error': str(e)}

# First end the stale session
print("Ending stale session...")
r = requests.delete(BASE + '/session/default', timeout=10)
print(f"  Delete: {r.status_code}")
time.sleep(1)

# Try autodetect to find adapter address
print("\nAutodetecting adapters...")
ad = get('/autodetect')
print(json.dumps(ad, indent=2))

# The A4 adapter from COM6 hwid: 001DA568988D
# Try both known MACs from the COM port scan
candidates = [
    '00:1D:A5:68:98:8D',  # COM6 (A4 adapter)
    '00:1D:A5:68:98:8A',  # COM4/COM5 (other adapter)
]

connected = False
for mac in candidates:
    print(f"\nTrying {mac}...")
    result = post('/session/create', {
        'session_id': 'default',
        'address': mac,
        'mode': 'spp',
        'port': 1
    })
    print(json.dumps(result, indent=2))
    if result.get('ok'):
        print(f"  *** CONNECTED: {mac} ***")
        connected = True
        break
    time.sleep(2)

if not connected:
    print("\nAll connection attempts failed.")
    print("Check that the OBD2 adapter is plugged into the car and car ignition is ON.")
