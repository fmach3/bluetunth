import urllib.request, json

BASE = 'http://localhost:5000'
from config import Config
TOKEN = Config.PUPPET_TOKEN
H = {'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json'}

def get(path):
    r = urllib.request.Request(BASE+path, headers=H)
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read())

def puppet(expr):
    data = json.dumps({'expression': expr}).encode()
    r = urllib.request.Request(BASE+'/api/puppet/eval', data=data, headers=H, method='POST')
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read())

print('MAP live query (010B):', get('/api/obd2/query?session_id=default&pids=010B').get('result'))
r = puppet("obd2_scanner.get_session('default')._send('010B')")
print('MAP raw ELM327:', r.get('result'))
r2 = puppet("obd2_scanner.get_session('default')._send('0133')")
print('Barometric pressure (0133):', r2.get('result'))

# Decode the 0100 bitmask to see exactly which PIDs are supported in range 01-20
bitmask_0100 = 'BE1FA813'
bits = bin(int(bitmask_0100, 16))[2:].zfill(32)
print()
print('Supported PIDs 01-20 from bitmask', bitmask_0100, ':')
for i, b in enumerate(bits):
    pid = i + 1
    mark = 'YES' if b == '1' else '---'
    label = {0x0B: 'MAP (Intake Manifold Pressure)'}.get(pid, '')
    print(f'  01{pid:02X}: {mark}  {label}')
