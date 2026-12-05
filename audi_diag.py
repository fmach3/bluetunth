"""
Audi A4 2009 OBD2 Diagnostic - COM6, fast flush, no blocking
"""
import sys, time, serial
sys.stdout.reconfigure(line_buffering=True)

PORT = 'COM6'
BAUD = 38400

def send(ser, cmd, wait=1.5):
    ser.reset_input_buffer()
    ser.write((cmd + '\r').encode())
    buf = b''
    t0 = time.time()
    while time.time() - t0 < wait + 1.0:
        chunk = ser.read(128)
        if chunk:
            buf += chunk
            t0 = time.time()  # reset idle timer on data
        if b'>' in buf:
            break
        time.sleep(0.04)
    return buf.decode(errors='replace').replace('\r',' ').replace('\n',' ').strip()

print(f"Opening {PORT}...", flush=True)
try:
    ser = serial.Serial(PORT, baudrate=BAUD, timeout=2)
    print("OK", flush=True)
except Exception as e:
    print(f"FAIL: {e}", flush=True)
    sys.exit(1)

print("ATZ...", flush=True)
r = send(ser, 'ATZ', 2.0)
print(f"  {r}", flush=True)

for cmd, lbl in [('ATE0','Echo'),('ATL0','LF'),('ATS0','Spaces'),('ATH1','Hdrs')]:
    r = send(ser, cmd, 0.8)
    print(f"  {lbl}: {r}", flush=True)

batt = send(ser, 'ATRV', 1.0)
print(f"Battery: {batt}", flush=True)

print("Setting protocol SP6 (CAN 11bit 500k)...", flush=True)
send(ser, 'ATST FF', 0.5)
send(ser, 'ATAT2', 0.5)
r = send(ser, 'ATSP6', 0.8)
print(f"  SP6: {r}", flush=True)

r0100 = send(ser, '0100', 7.0)
print(f"  PIDs 01-20: {r0100}", flush=True)

if 'UNABLE' in r0100 or 'NO DATA' in r0100 or not r0100.strip('<> '):
    print("SP6 no response, trying SP0 auto...", flush=True)
    send(ser, 'ATSP0', 0.5)
    r0100 = send(ser, '0100', 8.0)
    print(f"  SP0 result: {r0100}", flush=True)

dp = send(ser, 'ATDP', 1.0)
print(f"Protocol: {dp}", flush=True)

print("\n--- DTCs ---", flush=True)
print(f"Stored (03): {send(ser,'03',3.0)}", flush=True)
print(f"Pending (07): {send(ser,'07',3.0)}", flush=True)
print(f"Permanent (0A): {send(ser,'0A',3.0)}", flush=True)

print("\n--- Live Data ---", flush=True)
lpids = [('010C','RPM'),('010D','Speed'),('0105','Coolant'),
         ('010F','IAT'),('010B','MAP'),('0110','MAF'),
         ('0104','Load'),('0111','Throttle'),
         ('0106','STFT_B1'),('0107','LTFT_B1'),
         ('010E','Timing')]
for pid, nm in lpids:
    r = send(ser, pid, 0.9)
    print(f"  {nm}({pid}): {r}", flush=True)

print("\n--- Freeze Frame ---", flush=True)
for pid, nm in [('020C','FF_RPM'),('0204','FF_Load'),
                ('0206','FF_STFT_B1'),('020B','FF_MAP'),('0205','FF_Coolant')]:
    r = send(ser, pid, 1.2)
    print(f"  {nm}({pid}): {r}", flush=True)

print("\n--- Mode 06 Misfire Counters ---", flush=True)
for pid in ['0601','0602','0603','0604','0680','06A8','0621','0622','0623','0624']:
    r = send(ser, pid, 1.2)
    print(f"  Mode06 {pid}: {r}", flush=True)

print("\n--- O2 Sensors ---", flush=True)
for pid, nm in [('0114','O2_B1S1'),('0115','O2_B1S2'),
                ('0118','O2_B2S1'),('0119','O2_B2S2')]:
    r = send(ser, pid, 0.9)
    print(f"  {nm}({pid}): {r}", flush=True)

print("\n--- Monitors (0101) ---", flush=True)
print(f"  {send(ser,'0101',1.5)}", flush=True)

print("\n--- VIN ---", flush=True)
print(f"  {send(ser,'0902',4.0)}", flush=True)

ser.close()
print("\n=== DONE ===", flush=True)
