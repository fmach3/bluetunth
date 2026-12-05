"""
Hantek capture server - runs as admin, exposes a local socket for BlueTunth to call.
Launch this once with: Right-click -> Run as Administrator
Or via: powershell Start-Process python -ArgumentList ... -Verb RunAs
"""
import sys, socket, json, time, threading
import os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hantek.reader import Hantek1008, HantekConnectionError

HOST = '127.0.0.1'
PORT = 7788

scope = Hantek1008()
initialized = False

def handle(conn):
    global initialized
    try:
        data = conn.recv(4096).decode()
        cmd = json.loads(data)
        action = cmd.get('action')

        if action == 'connect':
            scope.connect()
            scope.initialize()
            initialized = True
            conn.send(json.dumps({'ok': True, 'msg': 'Connected and initialized'}).encode())

        elif action == 'capture':
            if not initialized:
                conn.send(json.dumps({'ok': False, 'error': 'Not initialized'}).encode())
                return
            summary = scope.capture_summary()
            conn.send(json.dumps({'ok': True, 'capture': summary}).encode())

        elif action == 'configure':
            scope.configure(
                vscale=cmd.get('vscale', 1.0),
                ns_per_div=cmd.get('ns_per_div', 10000),
                active_channels=cmd.get('active_channels', list(range(8)))
            )
            conn.send(json.dumps({'ok': True}).encode())

        elif action == 'status':
            conn.send(json.dumps({'ok': True, 'status': scope.get_status(), 'initialized': initialized}).encode())

        elif action == 'disconnect':
            scope.disconnect()
            initialized = False
            conn.send(json.dumps({'ok': True}).encode())

        elif action == 'ping':
            conn.send(json.dumps({'ok': True, 'pong': True}).encode())

        else:
            conn.send(json.dumps({'ok': False, 'error': f'Unknown action: {action}'}).encode())

    except Exception as e:
        try:
            conn.send(json.dumps({'ok': False, 'error': str(e)}).encode())
        except Exception:
            pass
    finally:
        conn.close()

print(f"Hantek bridge server listening on {HOST}:{PORT}")
print("Run this as Administrator. BlueTunth will connect automatically.")
srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind((HOST, PORT))
srv.listen(10)

while True:
    conn, addr = srv.accept()
    threading.Thread(target=handle, args=(conn,), daemon=True).start()
