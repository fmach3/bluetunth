"""
Live Bluetooth monitor - emits real-time data over WebSocket (SocketIO)
Used for OBD2 live gauges and BLE notification streaming
"""
import logging
import threading
import time
from typing import Optional

logger = logging.getLogger("bluetunth.live_monitor")

class LiveMonitor:
    def __init__(self, socketio):
        self.socketio = socketio
        self._active_sessions: dict = {}
        self._lock = threading.RLock()   # RLock: allows re-entrant acquisition (fixes deadlock)

    def start_obd2_stream(self, session_id: str, obd2_session, pids: list, interval: float = 1.0):
        """Start streaming OBD2 PID data over WebSocket."""
        with self._lock:
            if session_id in self._active_sessions:
                self.stop_stream(session_id)
            stop_event = threading.Event()
            self._active_sessions[session_id] = stop_event
        t = threading.Thread(
            target=self._obd2_stream_worker,
            args=(session_id, obd2_session, pids, interval, stop_event),
            daemon=True
        )
        t.start()
        logger.info(f"Started OBD2 stream session {session_id} for PIDs: {pids}")

    def _obd2_stream_worker(self, session_id, obd2_session, pids, interval, stop_event):
        # Adaptive PID tracking: skip PIDs that consistently return NO DATA
        # but retry them every RETRY_AFTER cycles in case ECU wakes up.
        no_data_count: dict = {}   # pid -> consecutive no-data count
        SKIP_AFTER  = 4            # skip after 4 consecutive no-data
        RETRY_AFTER = 60           # retry skipped PIDs every 60 poll cycles
        cycle = 0

        logger.info(f"Stream worker started: session={session_id} pids={pids}")

        while not stop_event.is_set():
            cycle += 1
            active_pids = []
            for p in pids:
                count = no_data_count.get(p, 0)
                if count < SKIP_AFTER or (cycle % RETRY_AFTER == 0):
                    active_pids.append(p)

            results = {}
            for pid in active_pids:
                if stop_event.is_set():
                    break
                try:
                    val = obd2_session.query_pid(pid)
                    results[pid] = val
                    if val.get('value') is None or val.get('error'):
                        no_data_count[pid] = no_data_count.get(pid, 0) + 1
                    else:
                        no_data_count[pid] = 0  # reset on success
                except Exception as e:
                    results[pid] = {"error": str(e), "value": None}
                    no_data_count[pid] = no_data_count.get(pid, 0) + 1

            if results:
                has_values = any(r.get('value') is not None for r in results.values() if r)
                logger.debug(
                    f"Stream emit session={session_id} cycle={cycle} "
                    f"active={len(active_pids)}/{len(pids)} has_values={has_values} "
                    f"skipped={[p for p,c in no_data_count.items() if c >= SKIP_AFTER]}"
                )
                self.socketio.emit("obd2_data", {
                    "session_id": session_id,
                    "timestamp": time.time(),
                    "data": results
                })
            stop_event.wait(interval)

    def start_ble_notify_stream(self, session_id: str, ble_conn, uuid: str):
        """Subscribe to BLE characteristic notifications and forward via WebSocket."""
        def on_notify(sender, data: bytearray):
            self.socketio.emit("ble_notify", {
                "session_id": session_id,
                "uuid": uuid,
                "data": list(data),
                "hex": data.hex(),
                "timestamp": time.time()
            })
        try:
            ble_conn.subscribe_notifications(uuid, on_notify)
            logger.info(f"BLE notify stream started: {session_id} UUID={uuid}")
        except Exception as e:
            logger.error(f"BLE notify subscribe error: {e}")

    def stop_stream(self, session_id: str):
        with self._lock:
            ev = self._active_sessions.pop(session_id, None)
            if ev:
                ev.set()
                logger.info(f"Stopped stream {session_id}")

    def list_streams(self) -> list:
        with self._lock:
            return [{"session_id": sid, "active": not ev.is_set()}
                    for sid, ev in self._active_sessions.items()]
