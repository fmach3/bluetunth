"""
hantek/bridge_client.py
Talks to hantek/bridge_server.py over localhost:7788.
Used by routes when the main process doesn't have admin rights.
"""
import socket, json, logging

logger = logging.getLogger("bluetunth.hantek.bridge")
BRIDGE_HOST = '127.0.0.1'
BRIDGE_PORT = 7788


def _call(payload: dict) -> dict:
    try:
        with socket.create_connection((BRIDGE_HOST, BRIDGE_PORT), timeout=30) as s:
            s.sendall(json.dumps(payload).encode())
            data = b''
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                data += chunk
            return json.loads(data.decode())
    except ConnectionRefusedError:
        return {"ok": False, "error":
                "Hantek bridge not running. Launch: python hantek/bridge_server.py (as Administrator)"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def bridge_ping() -> bool:
    r = _call({"action": "ping"})
    return r.get("ok", False)

def bridge_connect() -> dict:
    return _call({"action": "connect"})

def bridge_disconnect() -> dict:
    return _call({"action": "disconnect"})

def bridge_status() -> dict:
    return _call({"action": "status"})

def bridge_configure(vscale=1.0, ns_per_div=10000, active_channels=None) -> dict:
    return _call({"action": "configure", "vscale": vscale,
                  "ns_per_div": ns_per_div,
                  "active_channels": active_channels or list(range(8))})

def bridge_capture() -> dict:
    return _call({"action": "capture"})
