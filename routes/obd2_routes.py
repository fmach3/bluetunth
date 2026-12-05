"""
OBD2 REST API Routes — Torque-like vehicle scanner endpoints
POST /api/obd2/session/create    - Create OBD2 session (connect + init ELM327)
GET  /api/obd2/sessions          - List active sessions
DELETE /api/obd2/session/<id>    - End session
GET  /api/obd2/pids              - Full PID library
GET  /api/obd2/query             - Query single or multiple PIDs
GET  /api/obd2/snapshot          - Live data snapshot (common PIDs)
GET  /api/obd2/dtcs              - Read fault codes
POST /api/obd2/dtcs/clear        - Clear fault codes
GET  /api/obd2/vin               - Get vehicle VIN
GET  /api/obd2/voltage           - Battery voltage
POST /api/obd2/stream/start      - Start WebSocket PID stream
POST /api/obd2/stream/stop       - Stop stream
"""
import logging
import subprocess
import json as _json
from flask import Blueprint, jsonify, request, current_app
from bluetooth.connector import BluetoothConnector
from obd2.scanner import OBD2Scanner
from obd2.pids import PID_LIBRARY, PID_GROUPS
from bluetooth.profiles import BTProfile
from database.db import upsert_vehicle, start_session, end_session, record_dtc, get_vehicle, save_diagnostic_report, get_db

logger = logging.getLogger("bluetunth.routes.obd2")
obd2_bp = Blueprint("obd2", __name__)

obd2_scanner = OBD2Scanner()
connector = BluetoothConnector()


def _get_session(session_id: str):
    sess = obd2_scanner.get_session(session_id)
    if not sess:
        return None, jsonify({"ok": False, "error": f"Session '{session_id}' not found"}), 404
    return sess, None, None


def _ensure_vin(sess) -> str | None:
    """
    Lazily read and cache VIN on the live session.
    Updates the DB scan session record with the VIN if not already set.
    Returns the VIN string or None if unavailable.
    """
    vin = getattr(sess, "vin", None)
    if vin and vin not in ("N/A", "UNKNOWN", ""):
        return vin
    try:
        vin = sess.get_vin()
        if not vin or vin in ("N/A", "UNKNOWN", ""):
            return None
        sess.vin = vin
        # Ensure vehicle record exists
        if not get_vehicle(vin):
            upsert_vehicle(vin)
            logger.info(f"Auto-registered vehicle VIN: {vin}")
        # Link VIN to DB session
        db_sid = getattr(sess, "_db_session_id", None)
        if db_sid:
            with get_db() as conn:
                conn.execute("UPDATE scan_sessions SET vin=? WHERE id=?", (vin, db_sid))
            logger.info(f"Linked VIN {vin} to DB session {db_sid}")
        return vin
    except Exception as e:
        logger.warning(f"VIN read failed: {e}")
        return None


@obd2_bp.route("/session/create", methods=["POST"])
def create_session():
    data = request.json or {}
    session_id = data.get("session_id", "default")
    address = data.get("address")
    port = int(data.get("port", 1))
    mode = data.get("mode", "spp")  # spp or ble

    if not address:
        return jsonify({"ok": False, "error": "Bluetooth address required"}), 400

    # Establish BT connection
    try:
        if mode == "ble":
            conn = connector.connect_ble(address)
        else:
            conn = connector.connect_spp(address, port)
    except Exception as e:
        return jsonify({"ok": False, "error": f"BT connect failed: {e}"}), 500

    if not conn.connected:
        return jsonify({"ok": False, "error": "Could not connect to Bluetooth device"}), 500

    # Create OBD2 session and initialize ELM327
    session = obd2_scanner.create_session(session_id, conn)
    try:
        ok = session.initialize()
    except Exception as e:
        return jsonify({"ok": False, "error": f"ELM327 init failed: {e}"}), 500

    # ── Always start a DB scan session immediately so diagnostics/sweep can save data
    # even if VIN is never read (vin=None is allowed by schema).
    if not getattr(session, "_db_session_id", None):
        try:
            db_sid = start_session(
                vin=None,
                protocol=session.protocol,
                adapter=address,
            )
            session._db_session_id = db_sid
            logger.info(f"Auto-started DB scan session {db_sid} for adapter {address}")
        except Exception as e:
            logger.warning(f"DB session start failed: {e}")

    return jsonify({
        "ok": ok,
        "session_id": session_id,
        "address": address,
        "protocol": session.protocol,
        "supported_pids_count": len(session.supported_pids),
        "db_session_id": getattr(session, "_db_session_id", None),
    })


@obd2_bp.route("/session/<session_id>/reinit", methods=["POST"])
def reinit_session(session_id):
    """Re-initialize ELM327 on an existing session (fixes stale/desynced adapter)."""
    sess, err, code = _get_session(session_id)
    if err:
        return err, code
    try:
        ok = sess.initialize()
        return jsonify({
            "ok": ok,
            "session_id": session_id,
            "protocol": sess.protocol,
            "supported_pids_count": len(sess.supported_pids),
        })
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@obd2_bp.route("/sessions", methods=["GET"])
def list_sessions():
    return jsonify({"ok": True, "sessions": obd2_scanner.list_sessions()})


@obd2_bp.route("/session/<session_id>", methods=["DELETE"])
def delete_session(session_id):
    sess = obd2_scanner.get_session(session_id)
    if sess:
        db_sid = getattr(sess, "_db_session_id", None)
        if db_sid:
            try:
                end_session(db_sid)
            except Exception:
                pass
    obd2_scanner.remove_session(session_id)
    return jsonify({"ok": True, "session_id": session_id})


@obd2_bp.route("/pids", methods=["GET"])
def get_pids():
    group = request.args.get("group")
    if group and group in PID_GROUPS:
        pid_keys = PID_GROUPS[group]
        pids = {k: PID_LIBRARY[k] for k in pid_keys if k in PID_LIBRARY}
    else:
        pids = PID_LIBRARY
    return jsonify({"ok": True, "groups": PID_GROUPS, "pids": pids})


@obd2_bp.route("/query", methods=["GET"])
def query_pid():
    session_id = request.args.get("session_id", "default")
    pids_param = request.args.get("pids", "")  # comma-separated

    sess, err, code = _get_session(session_id)
    if err:
        return err, code

    pid_list = [p.strip().upper() for p in pids_param.split(",") if p.strip()]
    if not pid_list:
        return jsonify({"ok": False, "error": "pids param required"}), 400

    if len(pid_list) == 1:
        result = sess.query_pid(pid_list[0])
        return jsonify({"ok": True, "result": result})
    else:
        results = sess.query_multiple(pid_list)
        return jsonify({"ok": True, "results": results})


@obd2_bp.route("/snapshot", methods=["GET"])
def snapshot():
    session_id = request.args.get("session_id", "default")
    sess, err, code = _get_session(session_id)
    if err:
        return err, code
    data = sess.get_live_data_snapshot()
    return jsonify({"ok": True, "snapshot": data})


@obd2_bp.route("/dtcs", methods=["GET"])
def get_dtcs():
    session_id = request.args.get("session_id", "default")
    sess, err, code = _get_session(session_id)
    if err:
        return err, code
    result = sess.get_dtcs()

    # ── Auto-read VIN then record DTCs + save diagnostic report ───────────────
    vin = _ensure_vin(sess)
    db_sid = getattr(sess, "_db_session_id", None)
    dtc_list = result.get("dtcs", [])
    try:
        if vin and dtc_list:
            for dtc in dtc_list:
                record_dtc(
                    vin=vin, session_id=db_sid,
                    code=dtc.get("code"), description=dtc.get("description", ""),
                    status="active",
                )
        # Always save a report entry (even if no DTCs — "clean scan" is useful data)
        report_id = save_diagnostic_report(
            session_id=db_sid,
            vin=vin,
            report_type="dtc_scan",
            title=f"DTC Scan — {len(dtc_list)} code(s) found",
            score=None,
            data={"dtcs": dtc_list, "count": len(dtc_list)},
        )
        result["report_id"] = report_id
        logger.info(f"Saved DTC scan report {report_id} for VIN {vin} ({len(dtc_list)} DTCs)")
    except Exception as e:
        logger.warning(f"DTC report save failed: {e}")

    return jsonify({"ok": True, **result})


@obd2_bp.route("/dtcs/clear", methods=["POST"])
def clear_dtcs():
    data = request.json or {}
    session_id = data.get("session_id", "default")
    sess, err, code = _get_session(session_id)
    if err:
        return err, code

    # Read VIN and snapshot DTCs before clearing so the report captures what was cleared
    vin = _ensure_vin(sess)
    db_sid = getattr(sess, "_db_session_id", None)
    pre_dtcs = []
    try:
        pre = sess.get_dtcs()
        pre_dtcs = pre.get("dtcs", [])
    except Exception:
        pass

    result = sess.clear_dtcs()

    # ── Mark DTCs cleared in history + save report ────────────────────────────
    try:
        if vin and pre_dtcs:
            with get_db() as conn:
                for dtc in pre_dtcs:
                    conn.execute(
                        """UPDATE dtc_history SET status='cleared', cleared_at=datetime('now')
                           WHERE vin=? AND code=? AND status='active'""",
                        (vin, dtc.get("code")))
        report_id = save_diagnostic_report(
            session_id=db_sid,
            vin=vin,
            report_type="dtc_clear",
            title=f"DTC Clear — {len(pre_dtcs)} code(s) cleared",
            score=None,
            data={"cleared_dtcs": pre_dtcs, "success": result.get("success", False)},
        )
        result["report_id"] = report_id
        logger.info(f"Saved DTC clear report {report_id} for VIN {vin}")
    except Exception as e:
        logger.warning(f"DTC clear report save failed: {e}")

    return jsonify({"ok": result["success"], **result})


@obd2_bp.route("/vin", methods=["GET"])
def get_vin():
    session_id = request.args.get("session_id", "default")
    sess, err, code = _get_session(session_id)
    if err:
        return err, code
    vin = _ensure_vin(sess)
    return jsonify({"ok": True, "vin": vin or getattr(sess, "vin", None)})


@obd2_bp.route("/voltage", methods=["GET"])
def get_voltage():
    session_id = request.args.get("session_id", "default")
    sess, err, code = _get_session(session_id)
    if err:
        return err, code
    result = sess.read_battery_voltage()
    return jsonify({"ok": True, **result})


@obd2_bp.route("/autodetect", methods=["GET"])
def autodetect():
    """
    Auto-detect paired OBD2 Bluetooth adapters on Windows.
    Queries the BT registry for paired Classic BT devices and filters by OBD2 name keywords.
    Also returns any currently active OBD2 sessions.
    """
    candidates = []

    # ── Active sessions (fastest path) ───────────────────────────────────────
    active = obd2_scanner.list_sessions()

    # ── Registry scan for paired Classic BT devices ───────────────────────────
    ps_script = r"""
$out = @()
$regPath = "HKLM:\SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\Devices"
if (Test-Path $regPath) {
    Get-ChildItem $regPath | ForEach-Object {
        $mac = $_.PSChildName
        # format: 001da568988a -> 00:1D:A5:68:98:8A
        $fmt = ($mac -replace '(?i)(.{2})(.{2})(.{2})(.{2})(.{2})(.{2})', '$1:$2:$3:$4:$5:$6').ToUpper()
        $props = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
        $nameBytes = $props.Name
        $nameStr = ""
        if ($nameBytes) {
            try { $nameStr = [System.Text.Encoding]::UTF8.GetString($nameBytes).TrimEnd([char]0) } catch {}
        }
        $out += [PSCustomObject]@{ mac=$fmt; name=$nameStr }
    }
}
$out | ConvertTo-Json -Compress
""".strip()

    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True, text=True, timeout=8
        )
        raw = result.stdout.strip()
        if raw:
            parsed = _json.loads(raw)
            if isinstance(parsed, dict):
                parsed = [parsed]
            for dev in parsed:
                name = dev.get("name", "") or ""
                mac  = dev.get("mac", "") or ""
                if not mac:
                    continue
                likely = BTProfile.is_obd2_device(name, [])
                candidates.append({
                    "address": mac,
                    "name": name or "Unknown",
                    "likely_obd2": likely,
                    "mode": "spp",       # classic BT is always SPP
                    "source": "registry",
                })
    except Exception as e:
        logger.warning(f"Autodetect registry scan failed: {e}")

    # Sort OBD2 matches first
    candidates.sort(key=lambda d: (0 if d["likely_obd2"] else 1, d["name"]))

    return jsonify({
        "ok": True,
        "candidates": candidates,
        "obd2_candidates": [c for c in candidates if c["likely_obd2"]],
        "active_sessions": active,
    })


@obd2_bp.route("/stream/start", methods=["POST"])
def start_stream():
    data = request.json or {}
    session_id = data.get("session_id", "default")
    pids = data.get("pids", ["010C", "010D", "0105"])
    interval = float(data.get("interval", 1.0))
    sess, err, code = _get_session(session_id)
    if err:
        return err, code
    monitor = current_app.live_monitor
    monitor.start_obd2_stream(session_id, sess, pids, interval)
    return jsonify({"ok": True, "session_id": session_id, "pids": pids, "interval": interval})


@obd2_bp.route("/stream/stop", methods=["POST"])
def stop_stream():
    data = request.json or {}
    session_id = data.get("session_id", "default")
    current_app.live_monitor.stop_stream(session_id)
    return jsonify({"ok": True, "session_id": session_id})
