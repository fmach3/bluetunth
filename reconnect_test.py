import urllib.request, json, time

BASE = 'http://localhost:5000'
from config import Config
TOKEN = Config.PUPPET_TOKEN
H = {'Authorization': f'Bearer {TOKEN}', 'Content-Type': 'application/json'}

def get(path):
    r = urllib.request.Request(BASE+path, headers=H)
    with urllib.request.urlopen(r, timeout=10) as resp:
        return json.loads(resp.read())

def post(path, body):
    data = json.dumps(body).encode()
    r = urllib.request.Request(BASE+path, data=data, headers=H, method='POST')
    with urllib.request.urlopen(r, timeout=35) as resp:
        return json.loads(resp.read())

def delete(path):
    r = urllib.request.Request(BASE+path, headers=H, method='DELETE')
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return json.loads(resp.read())
    except Exception as e:
        return {"error": str(e)}

ALL = ['010C','010D','0111','0104','0105','010B','0142','015C','010F','010E',
       '0106','0107','0114','0115','012F','0110','015E']

for attempt in range(1, 5):
    print(f'--- Attempt {attempt}/4 ---')
    try:
        post('/api/obd2/stream/stop', {'session_id': 'default'})
    except Exception:
        pass
    delete('/api/obd2/session/default')
    time.sleep(4)

    r = post('/api/obd2/session/create', {
        'address': '00:1D:A5:68:98:8A', 'mode': 'spp',
        'session_id': 'default', 'port': 1
    })
    ok = r.get('ok')
    proto = r.get('protocol')
    pids = r.get('supported_pids_count')
    print(f'  Connect: ok={ok} protocol={proto} pids={pids}')

    if ok:
        v = get('/api/obd2/voltage?session_id=default')
        print(f'  Voltage: {v}')
        volts = v.get('voltage')
        if volts and volts > 10:
            print('  BT stable — starting stream')
            sr = post('/api/obd2/stream/start', {'session_id': 'default', 'pids': ALL, 'interval': 0.8})
            print(f'  Stream: {sr}')
            time.sleep(2)
            snap = get('/api/obd2/snapshot?session_id=default').get('snapshot', {})
            ok_pids = [pid for pid, val in snap.items() if val and val.get('value') is not None]
            print(f'  Responding PIDs ({len(ok_pids)}): {ok_pids}')
            for pid, name in [('010C','RPM'),('010D','Speed'),('0105','Coolant'),
                               ('0106','STFT'),('0107','LTFT'),('0114','O2-B1S1'),
                               ('010B','MAP'),('0142','Battery')]:
                sv = snap.get(pid, {})
                val = sv.get('value') if sv else None
                err = sv.get('error', 'no data') if sv else '--'
                tag = '[OK]' if val is not None else '[--]'
                print(f'    {tag} {pid} {name}: {val if val is not None else err}')
            break

    print('  Not stable — retrying in 5s...')
    time.sleep(5)
