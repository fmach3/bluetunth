import urllib.request, json, time

BASE = 'http://localhost:5000'
from config import Config
TOKEN = Config.PUPPET_TOKEN
H = {'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json'}

def get(path):
    r = urllib.request.Request(BASE+path, headers=H)
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read())

def post(path, body):
    data = json.dumps(body).encode()
    r = urllib.request.Request(BASE+path, data=data, headers=H, method='POST')
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read())

# Check active session has a db_session_id now
active = get('/api/obd2/sessions')
print('Active sessions:', json.dumps(active, indent=2))

# Check if _db_session_id is set via puppet
from urllib.request import Request
def puppet(expr):
    data = json.dumps({'expression': expr}).encode()
    r = Request(BASE+'/api/puppet/eval', data=data, headers=H, method='POST')
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read())

r = puppet("getattr(obd2_scanner.get_session('default'), '_db_session_id', 'NOT SET')")
print('_db_session_id on live session:', r.get('result'))

# Test the sweep score endpoint directly
print()
r2 = post('/api/db/sessions/by_obd2/default/sweep_score',
          {'score': 64, 'data': json.dumps({'test': 'history_verify'})})
print('Sweep score save result:', r2)
