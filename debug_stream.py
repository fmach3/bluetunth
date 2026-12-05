import sys, time, json, requests
import socketio

BASE = 'http://localhost:5000'

print('=== 1. Create session ===')
r = requests.post(BASE + '/api/obd2/session/create', json={
    'address': '00:1D:A5:68:98:8A', 'mode': 'spp', 'session_id': 'test'})
print('Result:', r.status_code, r.json())

print('\n=== 2. Direct PID query 010C (RPM) ===')
r2 = requests.get(BASE + '/api/obd2/query?session_id=test&pids=010C')
print('Result:', r2.json())

print('\n=== 3. Snapshot ===')
r3 = requests.get(BASE + '/api/obd2/snapshot?session_id=test')
snap = r3.json()
print('ok:', snap.get('ok'))
for pid, v in list(snap.get('snapshot', {}).items())[:6]:
    print('  pid=%s value=%s error=%s raw=%s' % (pid, v.get('value'), v.get('error'), repr(v.get('raw',''))[:60]))

print('\n=== 4. SocketIO connect + stream ===')
received = []
sio = socketio.SimpleClient()
sio.connect(BASE)
print('SocketIO connected, sid=', sio.sid)

r4 = requests.post(BASE + '/api/obd2/stream/start', json={
    'session_id': 'test', 'pids': ['010C', '010D', '0105'], 'interval': 1.0})
print('Stream start:', r4.json())

deadline = time.time() + 8
while time.time() < deadline and len(received) < 3:
    try:
        event = sio.receive(timeout=2)
        name, data = event[0], event[1]
        if name == 'obd2_data':
            received.append(data)
            print('RECEIVED obd2_data #%d session=%s keys=%s' % (
                len(received), data.get('session_id'), list(data.get('data', {}).keys())))
            for pid, v in data.get('data', {}).items():
                print('  %s: value=%s error=%s' % (pid, v.get('value'), v.get('error')))
        else:
            print('other event:', name)
    except Exception as e:
        print('receive error:', e)

sio.disconnect()
print('\n=== Done: received %d obd2_data events ===' % len(received))
