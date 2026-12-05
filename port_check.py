"""
Identify which COM ports are free vs in use, then connect to the A4's adapter
"""
import sys, time, serial, serial.tools.list_ports
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ports = list(serial.tools.list_ports.comports())
print("=== COM Port Status Check ===")
for p in ports:
    try:
        s = serial.Serial(p.device, baudrate=38400, timeout=1)
        s.close()
        print(f"  {p.device} - FREE  | {p.description}")
    except Exception as e:
        print(f"  {p.device} - BUSY  | {p.description} | {e}")
