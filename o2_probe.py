import urllib.request, json

BASE = 'http://localhost:5000'
from config import Config
TOKEN = Config.PUPPET_TOKEN
H = {'Authorization': f'Bearer {TOKEN}', 'Content-Type': 'application/json'}

def get(path):
    r = urllib.request.Request(BASE+path, headers=H)
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read())

def post(path, body):
    data = json.dumps(body).encode()
    r = urllib.request.Request(BASE+path, data=data, headers=H, method='POST')
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read())

def puppet(expr):
    return post('/api/puppet/eval', {'expression': expr})

print('=== Direct PID queries for O2/Catalyst ===')
for pid in ['0114', '0115', '0118', '0119']:
    r = get(f'/api/obd2/query?session_id=default&pids={pid}')
    print(f'  {pid}: {r.get("result", r.get("results", r))}')

print()
print('=== Raw responses (bypass decoder) ===')
for pid in ['0114', '0115', '0120']:
    r = puppet(f"obd2_scanner.get_session('default')._send('{pid}')")
    print(f'  {pid} raw -> {r.get("result")}')

print()
print('=== PID support bitmasks ===')
for cmd in ['0100', '0120', '0140']:
    r = puppet(f"obd2_scanner.get_session('default')._send('{cmd}')")
    print(f'  {cmd} -> {r.get("result")}')

print()
print('=== Supported PIDs list ===')
r = puppet("list(obd2_scanner.get_session('default').supported_pids)")
print(f'  {r.get("result")}')
