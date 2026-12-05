"""
routes/hantek_routes.py
Auto-detects: if bridge server running on :7788 use it (handles admin),
otherwise falls back to direct USB (works if running as admin already).
"""
import json, logging, time
from flask import Blueprint, jsonify, request, Response, stream_with_context

logger = logging.getLogger("bluetunth.routes.hantek")
hantek_bp = Blueprint("hantek", __name__)

from hantek import NUM_CHANNELS
from hantek.bridge_client import (bridge_ping, bridge_connect, bridge_disconnect,
                                   bridge_status, bridge_configure, bridge_capture)
from hantek.reader import Hantek1008, HantekConnectionError, VSCALE_FACTORS, BURST_NS_PER_DIV

# Direct scope instance (used if bridge unavailable)
_direct_scope = Hantek1008()
_last_capture: dict = {}
_channel_assignments: dict = {ch: "unassigned" for ch in range(NUM_CHANNELS)}

PRESETS = {
    "injector_4cyl": {
        "description": "4-cyl injector pulse + O2 + charging",
        "assignments": {0:"injector_cyl1",1:"injector_cyl2",2:"injector_cyl3",3:"injector_cyl4",
                        4:"o2_upstream_b1",5:"alternator_ripple",6:"unassigned",7:"unassigned"},
        "vscale":1.0, "ns_per_div":10000,
    },
    "charging_system": {
        "description": "Alternator ripple + battery voltage",
        "assignments": {0:"battery_voltage",1:"alternator_ac_ripple",2:"charging_output",
                        3:"unassigned",4:"unassigned",5:"unassigned",6:"unassigned",7:"unassigned"},
        "vscale":1.0, "ns_per_div":500000,
    },
    "ignition_coil": {
        "description": "Ignition primary (CH1-4) + CKP + CMP — 2009 Audi A4 Quattro 2.0T",
        "assignments": {0:"ignition_coil_cyl1",1:"ignition_coil_cyl2",2:"ignition_coil_cyl3",
                        3:"ignition_coil_cyl4",4:"ckp_sensor",5:"cmp_sensor",
                        6:"unassigned",7:"unassigned"},
        "vscale":1.0, "ns_per_div":10000,
    },
    "o2_sensors": {
        "description": "O2 sensor switching + MAP + MAF",
        "assignments": {0:"o2_upstream_b1",1:"o2_downstream_b1",2:"o2_upstream_b2",
                        3:"o2_downstream_b2",4:"map_sensor",5:"maf_sensor",
                        6:"unassigned",7:"unassigned"},
        "vscale":1.0, "ns_per_div":500000,
    },
    "all_1v": {
        "description": "All 8 channels 1V/div",
        "assignments": {ch:f"sensor_ch{ch+1}" for ch in range(NUM_CHANNELS)},
        "vscale":1.0, "ns_per_div":500000,
    },
}

# ── Bridge vs direct detection ────────────────────────────────────────────────

def _use_bridge() -> bool:
    return bridge_ping()

def _scope_connect():
    if _use_bridge():
        return bridge_connect()
    try:
        _direct_scope.connect()
        # Only initialize (calibrate zero offsets) if not already done
        if _direct_scope._zero_offsets is None:
            _direct_scope.initialize()
            msg = "Direct connect + initialized"
        else:
            msg = "Direct connect OK (already initialized)"
        return {"ok": True, "msg": msg}
    except HantekConnectionError as e:
        return {"ok": False, "error": str(e)}

def _scope_disconnect():
    if _use_bridge():
        return bridge_disconnect()
    _direct_scope.disconnect()
    return {"ok": True}

def _scope_status():
    if _use_bridge():
        r = bridge_status()
        return r.get("status", {}), r.get("initialized", False)
    return _direct_scope.get_status(), _direct_scope._zero_offsets is not None

def _scope_configure(vscale, ns_per_div, active_channels=None):
    if _use_bridge():
        return bridge_configure(vscale, ns_per_div, active_channels)
    try:
        _direct_scope.configure(vscale=vscale, ns_per_div=ns_per_div,
                                active_channels=active_channels)
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}

def _scope_capture():
    if _use_bridge():
        r = bridge_capture()
        if r.get("ok"):
            # bridge returns string keys, convert to int
            return {int(k): v for k, v in r["capture"].items()}
        raise HantekConnectionError(r.get("error", "Bridge capture failed"))
    return _direct_scope.capture_summary()

def _is_connected():
    if _use_bridge():
        r = bridge_status()
        return r.get("ok") and r.get("status", {}).get("connected", False)
    return _direct_scope.connected

def _ok(data, status=200):
    return jsonify(data), status

# ── Routes ────────────────────────────────────────────────────────────────────

@hantek_bp.route("/status")
def scope_status():
    bridge_up = bridge_ping()
    if bridge_up:
        r = bridge_status()
        status = r.get("status", {})
        initialized = r.get("initialized", False)
    else:
        status = _direct_scope.get_status()
        initialized = _direct_scope._zero_offsets is not None
    status["channel_assignments"] = _channel_assignments
    status["bridge_active"] = bridge_up
    return _ok({"ok": True, "scope": status, "initialized": initialized})


@hantek_bp.route("/connect", methods=["POST"])
def scope_connect():
    r = _scope_connect()
    if r.get("ok"):
        return _ok({"ok": True, "message": r.get("msg", "Connected"),
                    "bridge": _use_bridge()})
    return _ok({"ok": False, "error": r.get("error")}, 503)


@hantek_bp.route("/disconnect", methods=["POST"])
def scope_disconnect():
    _scope_disconnect()
    return _ok({"ok": True})


@hantek_bp.route("/configure", methods=["POST"])
def scope_configure():
    global _channel_assignments
    body = request.get_json(silent=True) or {}

    if "preset" in body:
        p = PRESETS.get(body["preset"])
        if not p:
            return _ok({"ok": False, "error": f"Unknown preset. Options: {list(PRESETS)}"}, 400)
        _channel_assignments = {int(k): v for k, v in p["assignments"].items()}
        r = _scope_configure(p["vscale"], p["ns_per_div"])
        if not r.get("ok", True):
            return _ok({"ok": False, "error": r.get("error")}, 400)
        return _ok({"ok": True, "preset": body["preset"], "assignments": _channel_assignments})

    vscale     = float(body.get("vscale", 1.0))
    ns_per_div = int(body.get("ns_per_div", 500000))
    channels   = body.get("active_channels")
    assigns    = body.get("assignments", {})
    _channel_assignments.update({int(k): v for k, v in assigns.items()})
    r = _scope_configure(vscale, ns_per_div, channels)
    if not r.get("ok", True):
        return _ok({"ok": False, "error": r.get("error")}, 400)
    return _ok({"ok": True, "assignments": _channel_assignments})


@hantek_bp.route("/capture")
def scope_capture():
    global _last_capture
    if not _is_connected():
        return _ok({"ok": False,
                    "error": "Scope not connected. POST /api/hantek/connect first. "
                             "If permission denied, run hantek/start_bridge.bat as Administrator."}, 503)
    try:
        summary = _scope_capture()
        for idx, ch in summary.items():
            ch["assignment"] = _channel_assignments.get(int(idx), "unassigned")
        _last_capture = summary
        return _ok({"ok": True, "capture": summary, "timestamp": time.time()})
    except HantekConnectionError as e:
        return _ok({"ok": False, "error": str(e)}, 503)
    except Exception as e:
        logger.exception("Capture error")
        return _ok({"ok": False, "error": str(e)}, 500)


@hantek_bp.route("/stream")
def scope_stream():
    if not _is_connected():
        return _ok({"ok": False, "error": "Not connected"}, 503)

    def gen():
        interval = int(request.args.get("interval", 300)) / 1000.0
        while True:
            try:
                summary = _scope_capture()
                for idx, ch in summary.items():
                    ch["assignment"] = _channel_assignments.get(int(idx), "unassigned")
                yield f"data: {json.dumps({'ok':True,'capture':summary,'t':time.time()})}\n\n"
                time.sleep(interval)
            except GeneratorExit:
                break
            except Exception as e:
                yield f"data: {json.dumps({'ok':False,'error':str(e)})}\n\n"
                time.sleep(1.0)

    return Response(stream_with_context(gen()), mimetype="text/event-stream",
                    headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})


@hantek_bp.route("/analyze", methods=["POST"])
def scope_analyze():
    global _last_capture
    body = request.get_json(silent=True) or {}
    question = body.get("question")
    obd2_snapshot = body.get("obd2_snapshot", {})
    dtcs = body.get("dtcs", [])
    assignments = {**_channel_assignments, **{int(k): v for k, v in body.get("channel_assignments", {}).items()}}

    try:
        scope_summary = _scope_capture()
        _last_capture = scope_summary
    except Exception as e:
        if _last_capture:
            scope_summary = _last_capture
            logger.warning(f"Using cached capture: {e}")
        else:
            return _ok({"ok": False, "error": str(e)}, 503)

    from ai.hantek_analysis import run_scope_ai_analysis, analyze_channel_automotive, correlate_with_obd2

    local_findings = [
        analyze_channel_automotive(ch_data, assignments.get(int(idx), "unassigned"))
        for idx, ch_data in scope_summary.items()
        if assignments.get(int(idx), "unassigned") != "unassigned"
    ]
    correlations = correlate_with_obd2(local_findings, obd2_snapshot) if obd2_snapshot else []
    ai_result = run_scope_ai_analysis(scope_summary, assignments, obd2_snapshot, dtcs, question)

    return _ok({
        "ok": True,
        "local_findings": local_findings,
        "correlations": correlations,
        "ai_analysis": ai_result.get("content"),
        "ai_error": ai_result.get("error"),
    })


@hantek_bp.route("/presets")
def scope_presets():
    return _ok({"ok": True, "presets": {k: {"description": v["description"]} for k, v in PRESETS.items()}})


@hantek_bp.route("/bridge/status")
def bridge_status_check():
    up = bridge_ping()
    return _ok({"ok": True, "bridge_running": up,
                "bridge_url": "127.0.0.1:7788",
                "launch_cmd": "hantek\\start_bridge.bat (run as Administrator)"})
