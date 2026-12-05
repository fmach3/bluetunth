import requests, time, sys

BASE = 'http://localhost:5000'
from config import Config
TOKEN = Config.PUPPET_TOKEN
HEADERS = {'X-Puppet-Token': TOKEN, 'Content-Type': 'application/json'}

def eval_puppet(expr):
    r = requests.post(BASE + '/api/puppet/eval', json={'expression': expr}, headers=HEADERS)
    return r.json()

# Step 1: Check session state
print('=== Session state ===')
r = eval_puppet("{'connected': obd2_scanner.get_session('default').is_connected(), 'initialized': obd2_scanner.get_session('default').initialized}")
print(r)

# Step 2: Force stop stream
print('\n=== Stop stream ===')
r2 = requests.post(BASE + '/api/obd2/stream/stop', json={'session_id': 'default'})
print(r2.json())
time.sleep(0.5)

# Step 3: Send ATZ reset directly via the socket
print('\n=== ATZ reset via raw socket ===')
r3 = eval_puppet("""
sess = obd2_scanner.get_session('default')
conn = sess.connection
# Drain any pending data
import time, socket as _sock
conn._sock.settimeout(0.2)
try:
    while True: conn._sock.recv(4096)
except: pass
# Send ATZ
resp = conn.send_command('ATZ', timeout=3.0)
resp
""")
print('ATZ:', r3)

# Step 4: Re-run init sequence
print('\n=== Re-init ELM327 ===')
r4 = eval_puppet("""
sess = obd2_scanner.get_session('default')
sess.initialized = False
ok = sess.initialize()
{'ok': ok, 'protocol': sess.protocol, 'pids': len(sess.supported_pids)}
""")
print('Init:', r4)

# Step 5: Test ATRV and one PID
print('\n=== ATRV test ===')
r5 = requests.get(BASE + '/api/obd2/voltage?session_id=default')
print('Voltage:', r5.json())

print('\n=== PID 010C test ===')
r6 = requests.get(BASE + '/api/obd2/query?session_id=default&pids=010C')
print('RPM:', r6.json())

print('\n=== PID 010D test ===')
r7 = requests.get(BASE + '/api/obd2/query?session_id=default&pids=010D')
print('Speed:', r7.json())
