"""
Bluetooth Connection Manager - handles both BLE (GATT) and Classic (RFCOMM/SPP) connections
"""
import asyncio
import logging
import socket
import threading
from typing import Optional, Callable, Dict
from bleak import BleakClient

logger = logging.getLogger("bluetunth.connector")

class BLEConnection:
    """Manages a single BLE GATT connection."""
    def __init__(self, address: str):
        self.address = address
        self.client: Optional[BleakClient] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self.connected = False
        self._notifications: Dict[str, list] = {}

    def connect(self) -> bool:
        try:
            self._loop = asyncio.new_event_loop()
            self.connected = self._loop.run_until_complete(self._connect_async())
            return self.connected
        except Exception as e:
            logger.error(f"BLE connect failed for {self.address}: {e}")
            return False

    async def _connect_async(self) -> bool:
        self.client = BleakClient(self.address, timeout=15.0)
        await self.client.connect()
        return self.client.is_connected

    def disconnect(self):
        if self.client and self._loop:
            self._loop.run_until_complete(self.client.disconnect())
        self.connected = False

    def read_characteristic(self, uuid: str) -> Optional[bytes]:
        if not self.client or not self._loop:
            return None
        return self._loop.run_until_complete(self.client.read_gatt_char(uuid))

    def write_characteristic(self, uuid: str, data: bytes, response: bool = True) -> bool:
        if not self.client or not self._loop:
            return False
        self._loop.run_until_complete(self.client.write_gatt_char(uuid, data, response=response))
        return True

    def subscribe_notifications(self, uuid: str, callback: Callable):
        if not self.client or not self._loop:
            return False
        self._loop.run_until_complete(self.client.start_notify(uuid, callback))
        return True


class SPPConnection:
    """Classic Bluetooth SPP (Serial Port Profile) RFCOMM connection."""
    RFCOMM_PORT = 1

    def __init__(self, address: str, port: int = RFCOMM_PORT):
        self.address = address
        self.port = port
        self._sock: Optional[socket.socket] = None
        self.connected = False

    def connect(self) -> bool:
        try:
            self._sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._sock.settimeout(10.0)
            self._sock.connect((self.address, self.port))
            self.connected = True
            return True
        except Exception as e:
            logger.error(f"SPP connect failed for {self.address}:{self.port}: {e}")
            return False

    def disconnect(self):
        if self._sock:
            try:
                self._sock.close()
            except:
                pass
        self.connected = False

    def send(self, data: bytes) -> bool:
        if not self._sock or not self.connected:
            return False
        try:
            self._sock.sendall(data)
            return True
        except Exception as e:
            logger.error(f"SPP send error: {e}")
            self.connected = False
            return False

    def recv(self, size: int = 1024, timeout: float = 5.0) -> Optional[bytes]:
        if not self._sock or not self.connected:
            return None
        try:
            self._sock.settimeout(timeout)
            return self._sock.recv(size)
        except socket.timeout:
            return b""
        except Exception as e:
            logger.error(f"SPP recv error: {e}")
            self.connected = False
            return None

    def send_command(self, cmd: str, timeout: float = 5.0) -> str:
        """
        Send AT/ELM327 style command and return full response.
        Flushes stale input first, then accumulates chunks until '>' prompt.
        """
        if not self._sock or not self.connected:
            return ""
        # ── Flush any stale bytes left in the socket buffer ──────────────────
        self._sock.settimeout(0)
        try:
            while True:
                stale = self._sock.recv(4096)
                if not stale:
                    break
        except Exception:
            pass  # EAGAIN / EWOULDBLOCK = buffer empty, which is what we want
        # ── Send command ─────────────────────────────────────────────────────
        self.send((cmd + "\r").encode())
        import time as _time
        buf = b""
        deadline = _time.time() + timeout
        while _time.time() < deadline:
            remaining = max(0.05, deadline - _time.time())
            chunk = self.recv(4096, min(0.5, remaining))
            if chunk:
                buf += chunk
                if b">" in buf:
                    break
            elif buf:
                # Got some data but nothing more arriving — likely done
                break
        response = buf.decode("ascii", errors="replace").strip()
        # Strip echoed command if echo is on (ATE1 mode or just after ATZ)
        if response.upper().startswith(cmd.upper()):
            response = response[len(cmd):].strip()
        return response


class BluetoothConnector:
    """Connection pool and manager for multiple BT connections."""
    def __init__(self):
        self._connections: Dict[str, object] = {}

    def connect_spp(self, address: str, port: int = 1) -> SPPConnection:
        conn = SPPConnection(address, port)
        if conn.connect():
            self._connections[address] = conn
        return conn

    def connect_ble(self, address: str) -> BLEConnection:
        conn = BLEConnection(address)
        conn.connect()
        self._connections[address] = conn
        return conn

    def get_connection(self, address: str):
        return self._connections.get(address)

    def disconnect(self, address: str):
        conn = self._connections.pop(address, None)
        if conn:
            conn.disconnect()

    def list_connections(self) -> list:
        return [
            {"address": addr, "type": type(c).__name__, "connected": c.connected}
            for addr, c in self._connections.items()
        ]

    def disconnect_all(self):
        for addr in list(self._connections.keys()):
            self.disconnect(addr)
