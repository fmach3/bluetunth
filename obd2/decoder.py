"""
OBD2 Response Decoder
Parses raw ELM327 ASCII responses into typed Python values
Supports Mode 01 (live data), Mode 02 (freeze frame), Mode 03/07/0A (DTCs),
Mode 09 (vehicle info), and readiness monitor parsing.
"""
import re
import logging
from typing import Any, Optional, List, Dict
from .pids import PID_LIBRARY, READINESS_MONITORS, COMMON_DTC_DESCRIPTIONS

logger = logging.getLogger("bluetunth.obd2.decoder")

DTC_PREFIX = {"P": "Powertrain", "C": "Chassis", "B": "Body", "U": "Network"}

# DTC severity heuristics
DTC_SEVERITY = {
    "P030": "high",    # misfires
    "P017": "medium",  # fuel trims
    "P042": "medium",  # catalyst
    "P044": "low",     # EVAP
    "P019": "medium",  # injector / O2
    "P010": "medium",  # MAF/MAP
    "P011": "medium",  # temp sensors
    "P0700": "high",   # transmission
}


class OBD2Decoder:
    @staticmethod
    def parse_raw(raw: str) -> Optional[str]:
        """Strip ELM327 prompt/echo noise, return clean hex data string."""
        if not raw:
            return None
        lines = [l.strip() for l in raw.replace("\r", "\n").split("\n")]
        data_lines = []
        for line in lines:
            line = re.sub(r"[^0-9A-Fa-f ]", "", line).strip()
            if line:
                data_lines.append(line)
        return " ".join(data_lines) if data_lines else None

    @staticmethod
    def hex_bytes(hex_str: str) -> list:
        """
        Convert hex string to list of ints.
        Handles both space-separated ('41 0C 0B 98') and
        concatenated ('410C0B98') formats — ELM327 uses ATS0 (no spaces).
        """
        if not hex_str:
            return []
        try:
            # Remove all whitespace then chunk into 2-char pairs
            compact = hex_str.replace(" ", "").replace("\t", "")
            if len(compact) % 2 != 0:
                compact = compact[:-1]  # drop trailing nibble if odd length
            return [int(compact[i:i+2], 16) for i in range(0, len(compact), 2)]
        except ValueError:
            return []

    @classmethod
    def decode_pid(cls, pid_key: str, raw_response: str) -> dict:
        """Decode a PID response to a human-readable value with anomaly flags."""
        pid_info = PID_LIBRARY.get(pid_key.upper())
        if not pid_info:
            return {"pid": pid_key, "raw": raw_response, "value": None, "unit": "unknown"}

        clean = cls.parse_raw(raw_response)
        if not clean:
            return {"pid": pid_key, "name": pid_info["name"], "raw": raw_response,
                    "value": None, "unit": pid_info.get("unit", ""), "error": "no data"}

        data_bytes = cls.hex_bytes(clean)
        mode_byte = int(pid_key[:2], 16) + 0x40 if len(pid_key) >= 2 else None
        if data_bytes and data_bytes[0] == mode_byte:
            data_bytes = data_bytes[2:]  # skip mode + PID echo

        result = {"pid": pid_key, "name": pid_info["name"],
                  "unit": pid_info.get("unit", ""), "raw": raw_response}

        formula = pid_info.get("formula")
        if formula and data_bytes:
            A = data_bytes[0] if len(data_bytes) > 0 else 0
            B = data_bytes[1] if len(data_bytes) > 1 else 0
            C = data_bytes[2] if len(data_bytes) > 2 else 0
            D = data_bytes[3] if len(data_bytes) > 3 else 0
            try:
                value = eval(formula, {"__builtins__": {}}, {"A": A, "B": B, "C": C, "D": D})
                result["value"] = round(float(value), 2)
            except Exception as e:
                result["value"] = None
                result["error"] = f"formula eval error: {e}"
        else:
            result["value"] = data_bytes[0] if data_bytes else None

        # Anomaly flags
        if result.get("value") is not None:
            result["anomaly"] = cls._check_anomaly(pid_info, result["value"])

        return result

    @classmethod
    def _check_anomaly(cls, pid_info: dict, value: float) -> Optional[str]:
        """Return anomaly description if value is outside expected range."""
        normal_range = pid_info.get("normal_range")
        warn_above = pid_info.get("warn_above")
        warn_below = pid_info.get("warn_below")
        warn_outside = pid_info.get("warn_outside")

        if warn_above is not None and value > warn_above:
            return f"HIGH ({value} > {warn_above})"
        if warn_below is not None and value < warn_below:
            return f"LOW ({value} < {warn_below})"
        if warn_outside is not None and abs(value) > warn_outside:
            return f"OUT_OF_RANGE (|{value}| > {warn_outside})"
        if normal_range and not (normal_range[0] <= value <= normal_range[1]):
            return f"OUTSIDE_NORMAL [{normal_range[0]}-{normal_range[1]}]"
        return None

    @classmethod
    def decode_dtc(cls, raw_response: str, mode_byte: int = 0x43) -> list:
        """Decode DTC response (Mode 03/07/0A) into list of fault code dicts."""
        clean = cls.parse_raw(raw_response)
        if not clean:
            return []
        data_bytes = cls.hex_bytes(clean)
        dtcs = []
        i = 1 if data_bytes and data_bytes[0] == mode_byte else 0
        while i + 1 < len(data_bytes):
            word = (data_bytes[i] << 8) | data_bytes[i + 1]
            if word == 0:
                i += 2
                continue
            prefix_bits = (word >> 14) & 0x03
            letters = ["P", "C", "B", "U"]
            letter = letters[prefix_bits]
            num = f"{(word & 0x3FFF):04X}"
            code = f"{letter}{num}"
            description = COMMON_DTC_DESCRIPTIONS.get(code, "Unknown fault code")
            severity = cls._dtc_severity(code)
            dtcs.append({
                "code": code,
                "category": DTC_PREFIX.get(letter, "Unknown"),
                "description": description,
                "severity": severity,
            })
            i += 2
        return dtcs

    @classmethod
    def _dtc_severity(cls, code: str) -> str:
        """Heuristic severity rating for a DTC code."""
        for prefix, severity in DTC_SEVERITY.items():
            if code.startswith(prefix):
                return severity
        return "medium"

    @classmethod
    def decode_vin(cls, raw_response: str) -> str:
        """Decode VIN from Mode 09 PID 02 multi-frame response."""
        clean = cls.parse_raw(raw_response)
        if not clean:
            return ""
        data_bytes = cls.hex_bytes(clean)
        vin_chars = [chr(b) for b in data_bytes if 0x20 <= b <= 0x7E]
        return "".join(vin_chars).strip()

    @classmethod
    def decode_readiness(cls, raw_response: str) -> Dict[str, dict]:
        """
        Parse Mode 01 PID 01 (Monitor Status) into readiness monitor states.
        Returns dict of monitor name -> {ready: bool, supported: bool, continuous: bool}
        """
        clean = cls.parse_raw(raw_response)
        if not clean:
            return {}
        data_bytes = cls.hex_bytes(clean)
        # Skip 41 01 echo prefix if present
        if len(data_bytes) >= 2 and data_bytes[0] == 0x41 and data_bytes[1] == 0x01:
            data_bytes = data_bytes[2:]
        if len(data_bytes) < 4:
            return {}

        mil_on = bool(data_bytes[0] & 0x80)
        dtc_count = data_bytes[0] & 0x7F

        result = {
            "_mil_on": mil_on,
            "_dtc_count": dtc_count,
        }

        # Byte 2: continuous monitors (bits 0-2 = not complete, bits 4-6 = supported)
        # Byte 3: non-continuous (bits 0-7 = not complete, supported in byte 4)
        byte2 = data_bytes[1]
        byte3 = data_bytes[2]
        byte4 = data_bytes[3]

        continuous_monitors = ["misfire", "fuel_system", "components"]
        for i, name in enumerate(continuous_monitors):
            mon = READINESS_MONITORS.get(name, {})
            bit = i
            supported = not bool(byte2 & (1 << (bit + 4)))
            ready = not bool(byte2 & (1 << bit))
            result[name] = {
                "name": mon.get("name", name),
                "supported": supported,
                "ready": ready if supported else None,
                "continuous": True
            }

        non_continuous = ["catalyst", "heated_catalyst", "evap_system",
                          "sec_air", "ac_refrig", "o2_sensor", "o2_heater", "egr_sys"]
        for i, name in enumerate(non_continuous):
            mon = READINESS_MONITORS.get(name, {})
            bit = i
            supported = not bool(byte4 & (1 << bit))
            ready = not bool(byte3 & (1 << bit))
            result[name] = {
                "name": mon.get("name", name),
                "supported": supported,
                "ready": ready if supported else None,
                "continuous": False
            }

        return result

    @classmethod
    def decode_freeze_frame(cls, pid_responses: dict) -> dict:
        """
        Decode a dict of freeze frame PID responses.
        pid_responses: {"020C": raw_str, "020D": raw_str, ...}
        Returns decoded values with labels.
        """
        decoded = {}
        for pid_key, raw in pid_responses.items():
            # Map freeze frame PIDs back to Mode 01 for formula lookup
            live_pid = "01" + pid_key[2:] if pid_key.startswith("02") else pid_key
            pid_info = PID_LIBRARY.get(pid_key.upper()) or PID_LIBRARY.get(live_pid.upper())
            if pid_info:
                decoded[pid_key] = cls.decode_pid(pid_key, raw)
            else:
                decoded[pid_key] = {"pid": pid_key, "raw": raw, "value": None}
        return decoded
