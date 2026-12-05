import urllib.request, json, time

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

# Direct queries to check current state
print('=== Direct query (bypass stream) ===')
for pid in ['0124', '0134', '0113', '0114', '0115']:
    r = get(f'/api/obd2/query?session_id=default&pids={pid}')
    print(f'  {pid}: {r.get("result", r)}')

print()
print('=== Check stream no_data_count via puppet ===')
r = puppet("""
import threading
sm = live_monitor._active_sessions
result = {}
for sid, ev in sm.items():
    result[sid] = 'active' if not ev.is_set() else 'stopped'
_result = repr(result)
""")
print('Active streams:', r)

# Re-issue a direct 0124 raw command to see what ELM327 returns
print()
print('=== Raw ELM327 responses ===')
for pid in ['0124', '0134']:
    r = puppet(f"obd2_scanner.get_session('default')._send('{pid}')")
    print(f'  {pid} raw: {r}')

# Try with ATSP force
print()
print('=== LTFT sanity check (29.69% is critical) ===')
for pid in ['0106', '0107', '0108', '0109']:
    r = get(f'/api/obd2/query?session_id=default&pids={pid}')
    print(f'  {pid}: {r.get("result", {})}')
