"""
hantek/reader.py
Hantek 1008 USB oscilloscope driver -- correct protocol from mfg92/hantek1008py.
Uses bulk OUT/IN endpoints. 12-bit samples. Complex init sequence required.
"""
import logging
import threading
import time
import math
import copy
from time import sleep
from typing import Optional, List, Dict, Callable, Union

logger = logging.getLogger("bluetunth.hantek")

HANTEK_VID = 0x0783
HANTEK_PID = 0x5725
NUM_CHANNELS = 8

# Valid vertical scale factors (Volt/Div multipliers)
VSCALE_FACTORS = [0.02, 0.125, 1.0]

# Roll mode: sampling_rate (samples/sec/ch) -> usb command id
ROLL_RATE_TO_ID = {
    440: 0x18, 220: 0x19, 88: 0x1a, 44: 0x1b,
    22:  0x1c, 11:  0x1d, 5:  0x1e, 2:  0x1f,
    1:   0x20,
}

# Burst mode: ns_per_div -> command id
BURST_NS_PER_DIV = {
    ({0:1, 1:2, 2:5}[i % 3] * 10 ** (i // 3)): i
    for i in range(26)
}

DEFAULT_VSCALE  = 1.0
DEFAULT_NS_DIV  = 500_000   # 500us/div

MAX_PKG = 64


class HantekConnectionError(Exception):
    pass


class Hantek1008:
    """
    Correct Hantek 1008 driver using the real USB protocol.
    Supports burst (single capture) and roll (streaming) modes.
    """

    def __init__(self):
        self._dev = None
        self._out = None   # bulk OUT endpoint
        self._in  = None   # bulk IN endpoint
        self._lock = threading.Lock()
        self._connected = False

        self._vscales: List[float] = [DEFAULT_VSCALE] * NUM_CHANNELS
        self._active_channels: List[int] = list(range(NUM_CHANNELS))
        self._ns_per_div: int = DEFAULT_NS_DIV
        self._trigger_ch: int = 0
        self._trigger_slope: str = "rising"
        self._trigger_level: int = 2048

        self._zero_offsets: Optional[Dict[float, List[float]]] = None

        self._live_thread: Optional[threading.Thread] = None
        self._live_running = False
        self._live_callbacks: List[Callable] = []

    # ââ USB low-level âââââââââââââââââââââââââââââââââââââââââââââââââââââââââ

    def _write_read(self, msg: bytes, resp_len: int,
                    delay_before: float = 0.002,
                    delay_after: float = 0.002) -> bytes:
        sleep(delay_before)
        self._out.write(msg)
        sleep(delay_after)
        resp = bytes(self._in.read(resp_len))
        return resp

    def _cmd(self, cmd_id: int, parameter: Union[bytes, List[int]] = b'',
             response_length: int = 0, echo_expected: bool = True,
             delay_before: float = 0.002, delay_after: float = 0.0) -> bytes:
        if isinstance(parameter, list):
            parameter = bytes(parameter)
        msg = bytes([cmd_id]) + parameter
        total = response_length + (1 if echo_expected else 0)
        resp = self._write_read(msg, total, delay_before=delay_before, delay_after=delay_after)
        if echo_expected:
            if resp[0] != cmd_id:
                logger.warning(f"Echo mismatch: expected {cmd_id:#04x} got {resp[0]:#04x}")
            return resp[1:]
        return resp

    def _ping(self, delay: float = 0.0):
        self._cmd(0xf3, delay_before=delay)

    def _c6_a6(self, param: int) -> bytes:
        """Fetch sample block: send c6, get length, then fetch via a6 in 64-byte chunks."""
        resp = self._cmd(0xc6, [param], response_length=2, echo_expected=False)
        length = int.from_bytes(resp, "big")
        pkgs = math.ceil(length / MAX_PKG)
        data = b''
        for _ in range(pkgs):
            chunk = self._cmd(0xa6, [param], response_length=MAX_PKG, echo_expected=False)
            data += chunk
        return data[:length]

    def _a55a(self, attempts: int = 20):
        """Poll until device signals ready (response 2 or 3)."""
        for _ in range(attempts):
            resp = self._cmd(0xa5, [0x5a], response_length=1)
            if resp[0] in [2, 3]:
                return
            sleep(0.02)
            self._ping()
        raise HantekConnectionError("Device not ready after a55a polling")

    # ââ Connection ââââââââââââââââââââââââââââââââââââââââââââââââââââââââââââ

    def connect(self) -> bool:
        try:
            import usb.core, usb.util, libusb_package
        except ImportError as e:
            raise HantekConnectionError(f"Missing USB library: {e}. pip install pyusb libusb-package")

        with self._lock:
            # If marked connected but endpoints are stale/None, force reconnect
            if self._connected and self._out is not None and self._in is not None:
                return True
            self._connected = False  # reset so we re-acquire cleanly

            backend = libusb_package.get_libusb1_backend()
            dev = usb.core.find(idVendor=HANTEK_VID, idProduct=HANTEK_PID, backend=backend)
            if dev is None:
                raise HantekConnectionError("Hantek 1008 not found. Check USB and driver.")

            try:
                dev.set_configuration()
            except Exception as e:
                if "not supported" in str(e).lower() or "not implemented" in str(e).lower():
                    raise HantekConnectionError(
                        "Device is using CyUSB vendor driver. "
                        "Run Zadig: Options > List All Devices > HANTEK1008 > Install WinUSB."
                    )
                raise HantekConnectionError(f"USB config error: {e}")

            cfg = dev.get_active_configuration()
            intf = cfg[(0, 0)]

            self._out = usb.util.find_descriptor(
                intf, custom_match=lambda e:
                usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT
            )
            self._in = usb.util.find_descriptor(
                intf, custom_match=lambda e:
                usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_IN
            )

            if self._out is None or self._in is None:
                raise HantekConnectionError("Could not find bulk endpoints")

            self._dev = dev
            self._connected = True
            logger.info(f"Hantek 1008 connected. OUT={self._out.bEndpointAddress:#04x} IN={self._in.bEndpointAddress:#04x}")
            return True

    def initialize(self):
        """Full device init -- must be called after connect() before any captures."""
        logger.info("Hantek 1008: running init sequence...")
        self._init1()
        self._init2()   # calibrate zero offsets (takes ~3 sec)
        self._init3()
        logger.info("Hantek 1008: init complete")

    def _init1(self):
        self._cmd(0xb0)
        sleep(0.7)
        self._cmd(0xb0)
        self._ping()

        # Generator setup (off)
        pulse = int(((8 * 360_000_000) / 8) / 300_000)
        self._cmd(0xb9, [0x01] + list(pulse.to_bytes(4, 'little')))
        self._cmd(0xb7, [0x00])
        self._cmd(0xbb, [0x08, 0x00])

        self._cmd(0xb5, response_length=64, echo_expected=False, delay_after=0.02)
        self._cmd(0xb6, response_length=64, echo_expected=False)
        self._cmd(0xe5, response_length=2, echo_expected=False)
        self._cmd(0xf7, response_length=64, echo_expected=False)
        self._cmd(0xf8, response_length=64, echo_expected=False)
        self._cmd(0xfa, response_length=56, echo_expected=False)
        self._cmd(0xf5, delay_after=0.2132)

        # Activate all 8 channels
        self._cmd(0xa0, [8])
        self._cmd(0xaa, [1]*8)
        # Default time div
        self._cmd(0xa3, [BURST_NS_PER_DIV[500_000]])
        # Default trigger
        self._cmd(0xc1, [0, 0])
        resp = self._cmd(0xa7, [0x00, 0x00], response_length=1)
        self._cmd(0xac, bytes.fromhex("01f40009c50009c5"))

    def _init2(self):
        """Calibrate zero offsets for all 3 vscales."""
        self._zero_offsets = {}
        for vs_id in range(1, 4):
            vs = VSCALE_FACTORS[vs_id - 1]
            self._ping()
            self._cmd(0xa2, [vs_id]*8, delay_after=0.2132)
            self._cmd(0xa4, [0x01])
            self._cmd(0xc0)
            sleep(0.012)
            self._cmd(0xc2)
            self._a55a()
            s2 = self._c6_a6(0x02)
            s3 = self._c6_a6(0x03)
            shorts = _bytes_to_shorts(s2 + s3)
            per_ch = _to_per_channel(shorts, list(range(NUM_CHANNELS)))
            self._zero_offsets[vs] = [
                sum(per_ch[ch]) / len(per_ch[ch]) for ch in range(NUM_CHANNELS)
            ]
            logger.debug(f"Zero offsets for vscale {vs}: {[round(x,1) for x in self._zero_offsets[vs]]}")

    def _init3(self):
        self._cmd(0xf6, delay_after=0.2132)
        self._cmd(0xe5, echo_expected=False, response_length=2)
        self._cmd(0xf7, echo_expected=False, response_length=64)
        self._cmd(0xf8, echo_expected=False, response_length=64)
        self._cmd(0xfa, echo_expected=False, response_length=56)

        self._cmd(0xa3, [BURST_NS_PER_DIV.get(self._ns_per_div, BURST_NS_PER_DIV[500_000])])
        self._cmd(0xac, bytes.fromhex("00c80002bd0002bd"))
        self._cmd(0xe4, [0x01])
        self._cmd(0xe6, [0x01], echo_expected=False, response_length=10)
        self._ping()

        self._apply_channel_config()
        self._cmd(0xa3, [BURST_NS_PER_DIV.get(self._ns_per_div, BURST_NS_PER_DIV[500_000])])
        self._cmd(0xc1, [self._trigger_ch, 0 if self._trigger_slope == "rising" else 1])
        self._cmd(0xa7, [0x00, 0x00], response_length=1)
        self._cmd(0xac, bytes.fromhex("0000000001000579"))
        level_bytes = list(self._trigger_level.to_bytes(2, 'big'))
        self._cmd(0xab, level_bytes)
        self._cmd(0xe9, echo_expected=False, response_length=2)

    def _apply_channel_config(self):
        if self._out is None or self._in is None:
            logger.debug("_apply_channel_config skipped: endpoints not ready")
            return
        active = sorted(self._active_channels)
        self._cmd(0xa0, [len(active)])
        mask = [(0x01 if i in active else 0x00) for i in range(NUM_CHANNELS)]
        self._cmd(0xaa, mask)
        vs_ids = [VSCALE_FACTORS.index(self._vscales[ch]) + 1 for ch in range(NUM_CHANNELS)]
        self._cmd(0xa2, vs_ids, delay_after=0.2132)

    def disconnect(self):
        self.stop_live()
        with self._lock:
            if self._dev:
                try:
                    self._ping()
                    self._cmd(0xf4)
                    self._dev.reset()
                except Exception:
                    pass
                try:
                    import usb.util
                    usb.util.dispose_resources(self._dev)
                except Exception:
                    pass
            self._dev = None
            self._out = None
            self._in = None
            self._connected = False
            logger.info("Hantek 1008 disconnected")

    @property
    def connected(self) -> bool:
        return self._connected

    # ââ Configuration ââââââââââââââââââââââââââââââââââââââââââââââââââââââââ

    def configure(self, vscale: float = DEFAULT_VSCALE,
                  active_channels: List[int] = None,
                  ns_per_div: int = DEFAULT_NS_DIV):
        if vscale not in VSCALE_FACTORS:
            raise ValueError(f"vscale must be one of {VSCALE_FACTORS}")
        if ns_per_div not in BURST_NS_PER_DIV:
            raise ValueError(f"ns_per_div must be one of {sorted(BURST_NS_PER_DIV.keys())}")
        self._vscales = [vscale] * NUM_CHANNELS
        self._active_channels = sorted(active_channels or list(range(NUM_CHANNELS)))
        self._ns_per_div = ns_per_div
        # Only push to hardware if fully initialized (zero offsets calibrated)
        if self._connected and self._zero_offsets is not None:
            self._apply_channel_config()

    # ââ Burst (single) capture ââââââââââââââââââââââââââââââââââââââââââââââââ

    def capture_burst(self) -> Dict[int, List[float]]:
        """Single triggered capture. Returns {channel: [volts...]}"""
        if not self._connected or self._out is None or self._in is None:
            raise HantekConnectionError("Not connected or endpoints stale  call connect() again")
        with self._lock:
            self._ping()
            self._cmd(0xe4, [0x01])
            self._cmd(0xe6, [0x01], echo_expected=False, response_length=10)
            self._cmd(0xa4, [0x01], delay_after=0.015)
            self._cmd(0xc0)
            self._cmd(0xc2)
            self._a55a()
            raw = self._c6_a6(0x02) + self._c6_a6(0x03)
            self._cmd(0xe4, [0x01])
            self._cmd(0xe6, [0x01], echo_expected=False, response_length=10)
            shorts = _bytes_to_shorts(raw)
            per_ch = _to_per_channel(shorts, self._active_channels)
            return {ch: self._raw_to_volts(vals, ch) for ch, vals in per_ch.items()}

    def _raw_to_volts(self, raws: List[int], ch: int) -> List[float]:
        vs = self._vscales[ch]
        zo = self._zero_offsets[vs][ch] if self._zero_offsets else 2048.0
        scale = 0.01 * vs
        return [round((v - zo) * scale, 4) for v in raws]

    def capture_summary(self) -> Dict[int, dict]:
        """Capture and return per-channel statistics dict."""
        data = self.capture_burst()
        summary = {}
        for ch, samples in data.items():
            if not samples:
                continue
            avg = sum(samples) / len(samples)
            mn, mx = min(samples), max(samples)
            crossings = sum(
                1 for i in range(1, len(samples))
                if (samples[i-1] < avg) != (samples[i] < avg)
            )
            # Frequency estimate from zero crossings
            # ns_per_div * 25 samples/div = time per sample set
            time_span = (self._ns_per_div * 25 * 2) / 1e9  # approx seconds for full window
            freq = round((crossings / 2) / time_span, 1) if crossings > 1 else None
            summary[ch] = {
                "channel": ch + 1,
                "label": f"CH{ch+1}",
                "enabled": ch in self._active_channels,
                "min_v": round(mn, 4),
                "max_v": round(mx, 4),
                "mean_v": round(avg, 4),
                "pk_pk_v": round(mx - mn, 4),
                "freq_hz": freq,
                "vscale": self._vscales[ch],
                "samples": len(samples),
            }
        return summary

    # ââ Roll (streaming) mode âââââââââââââââââââââââââââââââââââââââââââââââââ

    def start_live(self, callback: Callable, sampling_rate: int = 44):
        if sampling_rate not in ROLL_RATE_TO_ID:
            raise ValueError(f"sampling_rate must be one of {list(ROLL_RATE_TO_ID.keys())}")
        if self._live_running:
            self._live_callbacks.append(callback)
            return
        self._live_callbacks = [callback]
        self._live_running = True
        self._live_thread = threading.Thread(
            target=self._roll_loop, args=(sampling_rate,),
            daemon=True, name="hantek-live"
        )
        self._live_thread.start()
        logger.info(f"Hantek roll mode started @ {sampling_rate} sps/ch")

    def stop_live(self):
        self._live_running = False
        self._live_callbacks.clear()
        if self._live_thread:
            self._live_thread.join(timeout=3.0)
            self._live_thread = None

    def _roll_loop(self, sampling_rate: int):
        try:
            rate_id = ROLL_RATE_TO_ID[sampling_rate]
            self._cmd(0xa3, [rate_id])
            self._ping(delay=0.010)
            self._cmd(0xa4, [0x02])
            self._cmd(0xc0)
            self._cmd(0xc2)

            while self._live_running and self._connected:
                self._ping()
                resp = self._cmd(0xc7, response_length=2, echo_expected=False)
                ready_len = int.from_bytes(resp, "big")
                if ready_len == 0:
                    sleep(0.01)
                    continue

                raw = b''
                remaining = ready_len
                while remaining > 0:
                    chunk = self._cmd(0xc8, response_length=MAX_PKG, echo_expected=False)
                    take = min(remaining, MAX_PKG)
                    raw += chunk[:take]
                    remaining -= MAX_PKG

                shorts = _bytes_to_shorts(raw)
                # Roll mode has a phantom 9th channel -- strip it
                per_ch = _to_per_channel(shorts, self._active_channels, ninth_channel=True)
                volts = {ch: self._raw_to_volts(vals, ch) for ch, vals in per_ch.items()}
                summary = self._make_summary(volts)
                for cb in list(self._live_callbacks):
                    try:
                        cb(summary)
                    except Exception as e:
                        logger.warning(f"Live callback error: {e}")

        except Exception as e:
            logger.error(f"Hantek roll mode error: {e}")
            self._live_running = False

    def _make_summary(self, volt_data: Dict[int, List[float]]) -> Dict[int, dict]:
        summary = {}
        for ch, samples in volt_data.items():
            if not samples:
                continue
            avg = sum(samples) / len(samples)
            mn, mx = min(samples), max(samples)
            summary[ch] = {
                "channel": ch + 1,
                "label": f"CH{ch+1}",
                "mean_v": round(avg, 4),
                "min_v": round(mn, 4),
                "max_v": round(mx, 4),
                "pk_pk_v": round(mx - mn, 4),
                "samples": len(samples),
            }
        return summary

    # ââ Status ââââââââââââââââââââââââââââââââââââââââââââââââââââââââââââââââ

    def get_status(self) -> dict:
        return {
            "connected": self._connected,
            "initialized": self._zero_offsets is not None,
            "vid": f"{HANTEK_VID:#06x}",
            "pid": f"{HANTEK_PID:#06x}",
            "active_channels": self._active_channels,
            "vscales": self._vscales,
            "ns_per_div": self._ns_per_div,
            "live_streaming": self._live_running,
            "channels": [
                {
                    "index": ch,
                    "label": f"CH{ch+1}",
                    "enabled": ch in self._active_channels,
                    "vscale": self._vscales[ch],
                }
                for ch in range(NUM_CHANNELS)
            ],
            "available_vscales": VSCALE_FACTORS,
            "available_ns_per_div": sorted(BURST_NS_PER_DIV.keys()),
            "available_roll_rates": sorted(ROLL_RATE_TO_ID.keys()),
        }


# ââ Helpers âââââââââââââââââââââââââââââââââââââââââââââââââââââââââââââââââââ

def _bytes_to_shorts(data: bytes) -> List[int]:
    """Little-endian 2-byte -> int pairs."""
    return [data[i] + data[i+1] * 256 for i in range(0, len(data)-1, 2)]


def _to_per_channel(shorts: List[int], active_channels: List[int],
                    ninth_channel: bool = False) -> Dict[int, List[int]]:
    active = sorted(active_channels)
    stride = len(active) + (1 if ninth_channel else 0)
    return {active[i]: shorts[i::stride] for i in range(len(active))}
