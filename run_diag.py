"""
ELM327 Port Hunter + Protocol Probe - 2009 Audi A4 Quattro 2.0T
Tries all COM ports, multiple baud rates, then forces CAN protocol
"""
import sys, time, serial, serial.tools.list_ports
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def send_cmd(ser, cmd, delay=1.2):
    ser.reset_input_buffer()
    ser.write((cmd + '\r').encode())
    resp = b''
    deadline = time.time() + delay + 1.5
    while time.time() < deadline:
        chunk = ser.read(256)
        if chunk:
            resp += chunk
        if b'>' in resp:
            break
        time.sleep(0.05)
    return resp.decode(errors='replace').replace('\r','').replace('\n',' ').strip()

print("=== ELM327 Port Hunter - Audi A4 2009 ===")
ports = list(serial.tools.list_ports.comports())
print(f"Available ports: {[p.device for p in ports]}")
print("")

ser = None
connected_port = None
for port in ports:
    for baud in [38400, 9600, 115200, 57600]:
        try:
            print(f"Trying {port.device} @ {baud}...", end=' ', flush=True)
            s = serial.Serial(port.device, baudrate=baud, timeout=2)
            time.sleep(0.3)
            s.reset_input_buffer()
            s.write(b'ATZ\r')
            time.sleep(1.5)
            resp = s.read(256).decode(errors='replace').strip()
            if 'ELM' in resp or 'OK' in resp:
                print(f"OK! Response: {repr(resp)}")
                ser = s
                connected_port = port.device
                break
            else:
                print(f"No response: {repr(resp[:40])}")
                s.close()
        except Exception as e:
            print(f"Error: {e}")
    if ser:
        break

if not ser:
    print("ERROR: No ELM327 found on any port/baud.")
    print("Make sure the OBD2 adapter is paired and the car ignition is ON.")
    sys.exit(1)

print(f"\nConnected on {connected_port}")
print("\n[INIT] Setting up ELM327...")
for cmd, label in [('ATE0','Echo off'),('ATL0','LF off'),
                   ('ATS0','Spaces off'),('ATSP0','Auto proto')]:
    r = send_cmd(ser, cmd, 0.8)
    print(f"  {label}: {r}")

batt = send_cmd(ser, 'ATRV', 1.0)
print(f"\n[BATTERY] Voltage: {batt}")

print("\n[PROTO] Trying CAN 11-bit 500k (ATSP6) - standard for Audi...")
send_cmd(ser, 'ATZ', 1.5)
send_cmd(ser, 'ATE0', 0.5); send_cmd(ser, 'ATL0', 0.5); send_cmd(ser, 'ATS0', 0.5)
r = send_cmd(ser, 'ATSP6', 0.8)
print(f"  Set SP6: {r}")
r0100 = send_cmd(ser, '0100', 4.0)
print(f"  0100 (supported PIDs): {r0100}")

if 'UNABLE' in r0100 or 'NO DATA' in r0100 or not r0100:
    print("\n[PROTO] Trying ATSP6 with header override for Audi (ATSH 7DF)...")
    send_cmd(ser, 'ATSH7DF', 0.5)
    r0100b = send_cmd(ser, '0100', 4.0)
    print(f"  0100 w/ 7DF header: {r0100b}")

print("\n[PROTO] Trying auto-detect with longer timeout (ATST FF)...")
send_cmd(ser, 'ATZ', 1.5)
send_cmd(ser, 'ATE0', 0.5); send_cmd(ser, 'ATL0', 0.5); send_cmd(ser, 'ATS0', 0.5)
send_cmd(ser, 'ATST FF', 0.5)
send_cmd(ser, 'ATAT2', 0.5)
send_cmd(ser, 'ATSP0', 0.5)
r_auto = send_cmd(ser, '0100', 6.0)
print(f"  0100 auto+timeout: {r_auto}")
proto_desc = send_cmd(ser, 'ATDP', 1.0)
print(f"  Detected protocol: {proto_desc}")

ser.close()
print("\nDone.")
