"""
OBD2 Scanner - High-level session manager over ELM327 Bluetooth adapter
Supports both SPP (Classic BT) and BLE (GATT UART) adapters
"""
import logging
import time
import threading
from typing import Optional, List, Dict

from .commands import OBD2Commands
from .decoder import OBD2Decoder
from .pids import PID_LIBRARY

logger = logging.getLogger("bluetunth.obd2.scanner")


class OBD2Session:
    """Manages one OBD2 session over a Bluetooth connection."""

    def __init__(self, connection):
        self.connection = connection
        self.initialized = False
        self.protocol = None
        self.vin = None
        self.supported_pids: List[str] = []
        self._lock = threading.Lock()

    def initialize(self) -> bool:
        """Send ELM327 init sequence and verify ECU communication."""
        logger.info("Initializing ELM327 adapter...")
        for cmd in OBD2Commands.INIT_SEQUENCE:
            resp = self._send(cmd, timeout=3.0)
            logger.debug(f"  {cmd} -> {resp!r}")
            time.sleep(0.15)

        # --- CAN protocol negotiation ---
        # 0100 triggers the ELM327 to auto-detect bus speed; give it up to 30s.
        logger.info("Probing 0100 for protocol negotiation (up to 30s)...")
        raw_0100 = self._send_raw_timeout("0100", timeout=30.0)
        logger.debug(f"  0100 -> {raw_0100!r}")

        if raw_0100 and "NO DATA" not in raw_0100 and "ERROR" not in raw_0100 and raw_0100.strip():
            self.initialized = True
            self._discover_supported_pids(raw_0100)
            logger.info("ELM327 initialization SUCCESS")
        else:
            logger.warning(f"0100 probe failed ({raw_0100!r}) — adapter may still respond to individual PIDs")
            self.initialized = True

        # Read protocol AFTER negotiation so ATDP returns the real name
        dp = self._send("ATDP", timeout=3.0)
        # ATDP response may contain leftover bytes from 0100; find the actual protocol name
        # It's the last non-empty line that doesn't look like hex data
        protocol = "AUTO"
        for line in reversed(dp.replace("\r", "\n").split("\n")):
            line = line.strip()
            if line and not all(c in "0123456789ABCDEFabcdef " for c in line) and ">" not in line:
                protocol = line
                break
        self.protocol = protocol
        logger.info(f"OBD2 Protocol: {self.protocol}")
        return self.initialized

    def _send_raw_timeout(self, command: str, timeout: float = 30.0) -> str:
        """Send command with extended timeout — bypasses the 5s default."""
        with self._lock:
            return self.connection.send_command(command, timeout=timeout)

    def _send(self, command: str, timeout: float = 5.0) -> str:
        """Send raw AT/OBD2 command and return response string."""
        with self._lock:
            return self.connection.send_command(command, timeout=timeout)

    def _discover_supported_pids(self, raw_0100: str):
        """Parse PID support bitmask from 0100 response."""
        clean = OBD2Decoder.parse_raw(raw_0100)
        if not clean:
            return
        bytes_ = OBD2Decoder.hex_bytes(clean)
        if len(bytes_) >= 6:
            bitmask = (bytes_[2] << 24) | (bytes_[3] << 16) | (bytes_[4] << 8) | bytes_[5]
            for i in range(32):
                if bitmask & (1 << (31 - i)):
                    pid_num = i + 1
                    self.supported_pids.append(f"01{pid_num:02X}")
        logger.info(f"Discovered {len(self.supported_pids)} supported PIDs")

    def query_pid(self, pid_key: str) -> dict:
        """Query a single PID and return decoded result."""
        if not self.connection.connected:
            return {"pid": pid_key, "error": "not connected"}
        raw = self._send(pid_key, timeout=5.0)
        if not raw or "NO DATA" in raw or "ERROR" in raw or "UNABLE" in raw:
            return {"pid": pid_key, "error": raw.strip() if raw else "no response",
                    "value": None}
        return OBD2Decoder.decode_pid(pid_key, raw)

    def query_multiple(self, pid_list: List[str]) -> Dict[str, dict]:
        """Query multiple PIDs sequentially."""
        results = {}
        for pid in pid_list:
            results[pid] = self.query_pid(pid)
        return results

    def get_dtcs(self) -> dict:
        """Read stored Diagnostic Trouble Codes (Mode 03)."""
        raw = self._send("03", timeout=8.0)
        dtcs = OBD2Decoder.decode_dtc(raw, mode_byte=0x43)
        return {"raw": raw, "count": len(dtcs), "dtcs": dtcs, "type": "stored"}

    def get_pending_dtcs(self) -> dict:
        """Read pending DTCs (Mode 07) — set but not yet confirmed."""
        raw = self._send("07", timeout=8.0)
        dtcs = OBD2Decoder.decode_dtc(raw, mode_byte=0x47)
        return {"raw": raw, "count": len(dtcs), "dtcs": dtcs, "type": "pending"}

    def get_permanent_dtcs(self) -> dict:
        """Read permanent DTCs (Mode 0A) — can't be cleared by scan tool."""
        raw = self._send("0A", timeout=8.0)
        dtcs = OBD2Decoder.decode_dtc(raw, mode_byte=0x4A)
        return {"raw": raw, "count": len(dtcs), "dtcs": dtcs, "type": "permanent"}

    def clear_dtcs(self) -> dict:
        """Clear DTCs and reset MIL (Mode 04)."""
        raw = self._send("04", timeout=8.0)
        success = raw and ("44" in raw or "OK" in raw.upper())
        return {"success": success, "raw": raw}

    def get_readiness_monitors(self) -> dict:
        """Read readiness monitor status from PID 0101."""
        raw = self._send("0101", timeout=5.0)
        monitors = OBD2Decoder.decode_readiness(raw)
        not_ready = [k for k, v in monitors.items()
                     if not k.startswith("_") and isinstance(v, dict)
                     and v.get("supported") and not v.get("ready")]
        return {
            "raw": raw,
            "monitors": monitors,
            "mil_on": monitors.get("_mil_on", False),
            "dtc_count": monitors.get("_dtc_count", 0),
            "not_ready_count": len(not_ready),
            "not_ready": not_ready,
            "emission_ready": len(not_ready) == 0,
        }

    def get_freeze_frame(self, frame: int = 0) -> dict:
        """
        Read freeze frame data (Mode 02) — sensor values captured when a DTC set.
        frame: freeze frame number (0 = most recent).
        """
        freeze_pids = ["020C", "020D", "0205", "0206", "0207",
                       "020B", "020E", "020F", "0210", "0211", "0204"]
        decoded = {}
        errors = []
        for pid in freeze_pids:
            # Mode 02 command: append frame number
            cmd = f"{pid}{frame:02X}"
            raw = self._send(cmd, timeout=5.0)
            if raw and "NO DATA" not in raw and "ERROR" not in raw:
                decoded[pid] = OBD2Decoder.decode_pid(pid, raw)
            else:
                errors.append(pid)
        # Also try to read the trigger DTC
        trigger_raw = self._send(f"0202{frame:02X}", timeout=5.0)
        trigger_dtcs = OBD2Decoder.decode_dtc(trigger_raw, mode_byte=0x42) if trigger_raw else []
        return {
            "frame": frame,
            "trigger_dtc": trigger_dtcs[0] if trigger_dtcs else None,
            "data": decoded,
            "unavailable_pids": errors,
        }

    def get_vin(self) -> str:
        """Read vehicle VIN (Mode 09 PID 02)."""
        raw = self._send("0902", timeout=8.0)
        self.vin = OBD2Decoder.decode_vin(raw)
        return self.vin

    def read_battery_voltage(self) -> dict:
        """Read ELM327's measured battery voltage."""
        raw = self._send("ATRV", timeout=3.0)
        try:
            volts = float(raw.replace("V", "").strip())
        except ValueError:
            volts = None
        return {"voltage": volts, "unit": "V", "raw": raw}

    def get_live_data_snapshot(self) -> dict:
        """Quick snapshot of common live PIDs."""
        return self.query_multiple(OBD2Commands.COMMON_LIVE_PIDS)

    def is_connected(self) -> bool:
        return self.connection.connected


class OBD2Scanner:
    """Global scanner that manages multiple OBD2 sessions."""
    def __init__(self):
        self._sessions: Dict[str, OBD2Session] = {}

    def create_session(self, session_id: str, connection) -> OBD2Session:
        session = OBD2Session(connection)
        self._sessions[session_id] = session
        return session

    def get_session(self, session_id: str) -> Optional[OBD2Session]:
        return self._sessions.get(session_id)

    def remove_session(self, session_id: str):
        sess = self._sessions.pop(session_id, None)
        if sess:
            sess.connection.disconnect()

    def list_sessions(self) -> list:
        return [
            {"session_id": sid, "connected": s.is_connected(),
             "initialized": s.initialized, "protocol": s.protocol, "vin": s.vin,
             "db_session_id": getattr(s, "_db_session_id", None)}
            for sid, s in self._sessions.items()
        ]
