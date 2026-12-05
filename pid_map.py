import urllib.request, json

BASE = 'http://localhost:5000'
from config import Config
TOKEN = Config.PUPPET_TOKEN
H = {'Authorization': f'Bearer {TOKEN}', 'Content-Type': 'application/json'}

def puppet(expr):
    data = json.dumps({'expression': expr}).encode()
    r = urllib.request.Request(BASE+'/api/puppet/eval', data=data, headers=H, method='POST')
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read()).get('result')

def query(pid):
    r = urllib.request.Request(BASE+f'/api/obd2/query?session_id=default&pids={pid}', headers=H)
    with urllib.request.urlopen(r, timeout=8) as resp: return json.loads(resp.read()).get('result', {})

# Decode the three bitmask responses
def decode_bitmask(label, raw_hex, start_pid):
    # raw_hex like '4100BE1FA813' — skip first 2 bytes (mode+pid echo)
    raw_hex = raw_hex.replace('>','').strip()
    parts = raw_hex.split()
    # could be spaced or not
    if len(parts) == 1:
        hex_str = raw_hex
        # skip '41XX' prefix (4 chars)
        data_hex = hex_str[4:]
    else:
        data_hex = ''.join(parts[2:])  # skip first two bytes
    
    supported = []
    for i, nibble_pair in enumerate([data_hex[j:j+2] for j in range(0, min(len(data_hex),8), 2)]):
        byte_val = int(nibble_pair, 16)
        for bit in range(8):
            if byte_val & (1 << (7 - bit)):
                pid_num = start_pid + i * 8 + bit
                supported.append(f'01{pid_num:02X}')
    return supported

# Get raw bitmasks
b0 = puppet("obd2_scanner.get_session('default')._send('0100')").replace('\r','').replace('\n','')
b20 = puppet("obd2_scanner.get_session('default')._send('0120')").replace('\r','').replace('\n','')
b40 = puppet("obd2_scanner.get_session('default')._send('0140')").replace('\r','').replace('\n','')

print('Raw 0100:', b0)
print('Raw 0120:', b20)
print('Raw 0140:', b40)
print()

s1 = decode_bitmask('01-20', b0, 1)
s2 = decode_bitmask('21-40', b20, 0x21)
s3 = decode_bitmask('41-60', b40, 0x41)
all_supported = s1 + s2 + s3

print('Supported PIDs (01-20):', s1)
print('Supported PIDs (21-40):', s2)
print('Supported PIDs (41-60):', s3)
print()

# Key PIDs for catalyst/O2
key = {
    '0113': 'O2 sensors present bitmask',
    '0114': 'O2 B1S1 narrowband voltage',
    '0115': 'O2 B1S2 narrowband voltage',
    '0124': 'O2 B1S1 wideband (lambda+mA)',
    '0125': 'O2 B1S2 wideband',
    '0128': 'O2 B2S1 wideband',
    '0142': 'Battery voltage',
    '0110': 'MAF',
    '0106': 'STFT',
    '0107': 'LTFT',
}
print('=== O2/Catalyst relevant PIDs ===')
for pid, name in key.items():
    sup = pid.upper() in [p.upper() for p in all_supported]
    print(f'  {"[SUPPORTED]" if sup else "[NOT SUPP ]"} {pid} {name}')

print()
print('=== Live query of available O2 PIDs ===')
for pid in ['0113', '0115', '0124', '0125']:
    try:
        r = query(pid)
        print(f'  {pid}: {r}')
    except Exception as e:
        print(f'  {pid}: ERROR {e}')
