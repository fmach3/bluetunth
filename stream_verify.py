import urllib.request, json, time

BASE = 'http://localhost:5000'
from config import Config
TOKEN = Config.PUPPET_TOKEN
H = {'Authorization': f'Bearer {TOKEN}', 'Content-Type': 'application/json'}

def post(path, body):
    data = json.dumps(body).encode()
    r = urllib.request.Request(BASE+path, data=data, headers=H, method='POST')
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read())

def get(path):
    r = urllib.request.Request(BASE+path, headers=H)
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read())

ALL = ['010C','010D','0106','0107','0110','010B','010E','0105','015C',
       '010F','0111','0114','0115','0118','0119','0142','0104',
       '0124','0134','0113']

print('Restarting stream with wideband PIDs...')
post('/api/obd2/stream/stop', {'session_id': 'default'})
time.sleep(0.3)
r = post('/api/obd2/stream/start', {'session_id': 'default', 'pids': ALL, 'interval': 0.8})
print('Stream start:', r)

time.sleep(2)
snap = get('/api/obd2/snapshot?session_id=default').get('snapshot', {})
print()
print('=== Snapshot with wideband PIDs ===')
checks = [
    ('0114', 'O2 B1S1 narrowband'),
    ('0115', 'O2 B1S2 downstream'),
    ('0124', 'Wideband lambda'),
    ('0134', 'Wideband current'),
    ('0113', 'O2 sensors bitmask'),
    ('0106', 'STFT'),
    ('0107', 'LTFT'),
]
for pid, name in checks:
    v = snap.get(pid, {})
    val = v.get('value') if v else None
    err = v.get('error', '--') if v else '--'
    tag = '[OK]' if val is not None else '[--]'
    disp = str(val) if val is not None else err
    print(f'  {tag} {pid} {name}: {disp}')
