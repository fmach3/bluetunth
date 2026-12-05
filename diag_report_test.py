import urllib.request, json, time, sqlite3
from pathlib import Path

BASE = 'http://localhost:5000'
H = {'Content-Type': 'application/json'}

def get(path):
    r = urllib.request.Request(BASE+path, headers=H)
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read())

def post(path, body):
    data = json.dumps(body).encode()
    r = urllib.request.Request(BASE+path, data=data, headers=H, method='POST')
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read())

def patch(path, body):
    data = json.dumps(body).encode()
    r = urllib.request.Request(BASE+path, data=data, headers=H, method='PATCH')
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read())

time.sleep(3)

# 1. Check DB schema has diagnostic_reports table
DB = Path(__file__).resolve().parent / 'data' / 'bluetunth.db'
conn = sqlite3.connect(str(DB))
tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
print('Tables:', tables)
has_diag = 'diagnostic_reports' in tables
print('diagnostic_reports table exists:', has_diag)
if has_diag:
    cols = [r[1] for r in conn.execute("PRAGMA table_info(diagnostic_reports)").fetchall()]
    print('Columns:', cols)
conn.close()

# 2. Test POST /api/db/reports (what sweep calls)
print()
print('=== Test: create a report ===')
r = post('/api/db/reports', {
    'session_id': 'default',
    'type': 'sweep',
    'title': 'Test Sweep — Score 72/100 (C)',
    'score': 72,
    'data': {'exhaust': {'score': 50}, 'catalyst': {'score': 60}},
})
print('Create:', r)
rid = r.get('report_id')

# 3. Test PATCH notes
if rid:
    print()
    print('=== Test: add notes ===')
    r2 = patch(f'/api/db/reports/{rid}/notes', {'notes': 'Cleaned MAF sensor, retest needed.'})
    print('Notes update:', r2)

    # 4. Read it back
    print()
    print('=== Test: read back ===')
    r3 = get(f'/api/db/reports/{rid}')
    print('Report:', json.dumps(r3, indent=2))
