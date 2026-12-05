"""
Diagnostic REST API Routes — Advanced OBD2 Diagnostic Intelligence
POST /api/diagnostic/full          - Full AI diagnosis (DTCs + live data + freeze frame)
GET  /api/diagnostic/readiness     - Emissions readiness monitors
GET  /api/diagnostic/freeze-frame  - Freeze frame data
GET  /api/diagnostic/pending-dtcs  - Pending DTCs (Mode 07)
GET  /api/diagnostic/permanent-dtcs- Permanent DTCs (Mode 0A)
GET  /api/diagnostic/fuel-trims    - Live fuel trim analysis
GET  /api/diagnostic/o2-sensors    - O2 sensor analysis
GET  /api/diagnostic/live-analysis - Full live data pattern analysis
POST /api/diagnostic/interpret-dtc - Single DTC interpretation (AI)
POST /api/diagnostic/workflow      - Generate repair workflow (AI)
GET  /api/diagnostic/routines      - List service routines
GET  /api/diagnostic/routine/<id>  - Get routine details
POST /api/diagnostic/routine/<id>/run      - Run routine (capture baseline)
POST /api/diagnostic/routine/<id>/evaluate - Evaluate routine outcome
"""
import logging
from flask import Blueprint, jsonify, request
from routes.obd2_routes import obd2_scanner, _ensure_vin  # shared VIN helper

logger = logging.getLogger("bluetunth.routes.diagnostic")
diag_bp = Blueprint("diagnostic", __name__)


def _sess(session_id: str):
    sess = obd2_scanner.get_session(session_id)
    if not sess:
        return None, jsonify({"ok": False, "error": f"Session '{session_id}' not found"}), 404
    return sess, None, None


@diag_bp.route("/full", methods=["POST"])
def full_diagnosis():
    """Full AI diagnosis: DTCs + freeze frame + live data + AI analysis."""
    data = request.json or {}
    session_id = data.get("session_id", "default")
    vin_param = data.get("vin", "")
    question = data.get("question", "")
    use_openai = data.get("use_openai", False)

    sess, err, code = _sess(session_id)
    if err:
        return err, code

    # Always read VIN first
    vin = _ensure_vin(sess) or vin_param or "unknown"

    stored  = sess.get_dtcs()
    pending = sess.get_pending_dtcs()
    freeze  = sess.get_freeze_frame()
    snapshot = sess.get_live_data_snapshot()

    from obd2.commands import OBD2Commands
    extra = sess.query_multiple(OBD2Commands.FUEL_TRIM_PIDS + OBD2Commands.O2_SENSOR_PIDS)
    snapshot.update(extra)

    from ai.diagnostic_engine import (
        build_dtc_context, run_ai_diagnosis, analyze_live_snapshot, estimate_dtc_severity
    )
    context = build_dtc_context(
        dtcs=stored.get("dtcs", []),
        snapshot=snapshot,
        vin=vin,
        pending=pending.get("dtcs", []),
        freeze_frame=freeze,
    )
    analysis = analyze_live_snapshot(snapshot)
    ai_result = run_ai_diagnosis(context, question=question or None, use_openai=use_openai)

    # ── Save diagnostic report ────────────────────────────────────────────────
    report_id = None
    try:
        from database.db import save_diagnostic_report
        db_sid = getattr(sess, "_db_session_id", None)
        dtc_codes = [d.get("code") for d in stored.get("dtcs", [])]
        title = f"Full Diagnosis — {', '.join(dtc_codes) if dtc_codes else 'No DTCs'}"
        report_id = save_diagnostic_report(
            session_id=db_sid,
            vin=vin if vin != "unknown" else None,
            report_type="full_diagnosis",
            title=title,
            score=None,
            data={
                "stored_dtcs":  stored.get("dtcs", []),
                "pending_dtcs": pending.get("dtcs", []),
                "freeze_frame": freeze,
                "live_analysis": analysis,
                "diagnosis": ai_result.get("content"),
                "model": ai_result.get("model"),
                "question": question,
            },
        )
        logger.info(f"Saved full diagnosis report {report_id} for VIN {vin}")
    except Exception as e:
        logger.warning(f"Full diagnosis report save failed: {e}")

    return jsonify({
        "ok": True,
        "vin": vin,
        "stored_dtcs": stored.get("dtcs", []),
        "pending_dtcs": pending.get("dtcs", []),
        "freeze_frame": freeze,
        "live_analysis": analysis,
        "diagnosis": ai_result.get("content"),
        "model": ai_result.get("model"),
        "error": ai_result.get("error"),
        "used_openai": use_openai,
        "report_id": report_id,
    })


@diag_bp.route("/readiness", methods=["GET"])
def readiness():
    sess, err, code = _sess(request.args.get("session_id", "default"))
    if err:
        return err, code
    return jsonify({"ok": True, **sess.get_readiness_monitors()})


@diag_bp.route("/freeze-frame", methods=["GET"])
def freeze_frame():
    sess, err, code = _sess(request.args.get("session_id", "default"))
    if err:
        return err, code
    frame = int(request.args.get("frame", 0))
    return jsonify({"ok": True, **sess.get_freeze_frame(frame)})


@diag_bp.route("/pending-dtcs", methods=["GET"])
def pending_dtcs():
    sess, err, code = _sess(request.args.get("session_id", "default"))
    if err:
        return err, code
    return jsonify({"ok": True, **sess.get_pending_dtcs()})


@diag_bp.route("/permanent-dtcs", methods=["GET"])
def permanent_dtcs():
    sess, err, code = _sess(request.args.get("session_id", "default"))
    if err:
        return err, code
    return jsonify({"ok": True, **sess.get_permanent_dtcs()})


@diag_bp.route("/fuel-trims", methods=["GET"])
def fuel_trims():
    sess, err, code = _sess(request.args.get("session_id", "default"))
    if err:
        return err, code
    from obd2.commands import OBD2Commands
    snapshot = sess.query_multiple(OBD2Commands.FUEL_TRIM_PIDS + ["010C", "0110", "0105"])
    from ai.diagnostic_engine import analyze_fuel_trims
    findings = analyze_fuel_trims(snapshot)
    return jsonify({"ok": True, "snapshot": snapshot, "findings": findings})


@diag_bp.route("/o2-sensors", methods=["GET"])
def o2_sensors():
    sess, err, code = _sess(request.args.get("session_id", "default"))
    if err:
        return err, code
    from obd2.commands import OBD2Commands
    snapshot = sess.query_multiple(OBD2Commands.O2_SENSOR_PIDS + ["010C", "0105"])
    from ai.diagnostic_engine import analyze_o2_sensors
    findings = analyze_o2_sensors(snapshot)
    return jsonify({"ok": True, "snapshot": snapshot, "findings": findings})


@diag_bp.route("/live-analysis", methods=["GET"])
def live_analysis():
    sess, err, code = _sess(request.args.get("session_id", "default"))
    if err:
        return err, code
    snapshot = sess.get_live_data_snapshot()
    from obd2.commands import OBD2Commands
    extra = sess.query_multiple(OBD2Commands.FUEL_TRIM_PIDS + OBD2Commands.O2_SENSOR_PIDS + ["015C"])
    snapshot.update(extra)
    from ai.diagnostic_engine import analyze_live_snapshot
    analysis = analyze_live_snapshot(snapshot)
    return jsonify({"ok": True, "snapshot": snapshot, "analysis": analysis})


@diag_bp.route("/interpret-dtc", methods=["POST"])
def interpret_dtc():
    data = request.json or {}
    code = data.get("code", "").upper().strip()
    vehicle_info = data.get("vehicle_info", "")
    if not code:
        return jsonify({"ok": False, "error": "code required"}), 400

    from obd2.pids import COMMON_DTC_DESCRIPTIONS
    known = COMMON_DTC_DESCRIPTIONS.get(code, "")
    prompt = (
        f"DTC Code: {code}\nKnown description: {known or 'Not in standard library'}\n"
        f"Vehicle: {vehicle_info or 'Generic'}\n\n"
        "Provide: 1) What this means mechanically, 2) Top 5 causes by probability, "
        "3) Step-by-step diagnosis with expected test values, 4) Common replacement parts."
    )
    from ai.diagnostic_engine import DIAGNOSTIC_SYSTEM_PROMPT
    from ai.ollama_client import OllamaClient, OpenAIFallback
    openai = OpenAIFallback()
    ollama = OllamaClient()
    if openai.is_available():
        result = openai.chat([
            {"role": "system", "content": DIAGNOSTIC_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ], max_tokens=1024, temperature=0.3)
    else:
        result = ollama.chat([{"role": "user", "content": prompt}],
                             system=DIAGNOSTIC_SYSTEM_PROMPT, max_tokens=1024, temperature=0.3)
    return jsonify({
        "ok": True, "code": code, "known_description": known,
        "interpretation": result.get("content"), "model": result.get("model"),
    })


@diag_bp.route("/workflow", methods=["POST"])
def generate_workflow():
    data = request.json or {}
    task = data.get("task", "").strip()
    context = data.get("context", "")
    if not task:
        return jsonify({"ok": False, "error": "task required"}), 400
    from ai.diagnostic_engine import run_ai_workflow
    result = run_ai_workflow(task, context=context)
    return jsonify({
        "ok": True, "task": task,
        "workflow": result.get("content"), "model": result.get("model"),
    })


@diag_bp.route("/routines", methods=["GET"])
def list_routines():
    from obd2.service_routines import ROUTINE_CATALOG
    routines = [
        {
            "id": rid, "name": r["name"], "description": r["description"],
            "compatible": r["compatible"],
            "requires_bidirectional": r.get("requires_bidirectional", False),
            "step_count": len(r.get("steps", [])),
            "caution": r.get("caution"),
        }
        for rid, r in ROUTINE_CATALOG.items()
    ]
    return jsonify({"ok": True, "routines": routines, "count": len(routines)})


@diag_bp.route("/routine/<routine_id>", methods=["GET"])
def get_routine(routine_id):
    from obd2.service_routines import ROUTINE_CATALOG
    r = ROUTINE_CATALOG.get(routine_id)
    if not r:
        return jsonify({"ok": False, "error": f"Unknown routine: {routine_id}",
                        "available": list(ROUTINE_CATALOG.keys())}), 404
    return jsonify({"ok": True, "id": routine_id, **r})


@diag_bp.route("/routine/<routine_id>/run", methods=["POST"])
def run_routine(routine_id):
    data = request.json or {}
    session_id = data.get("session_id", "default")
    from obd2.service_routines import ROUTINE_CATALOG, ServiceRoutineRunner
    r = ROUTINE_CATALOG.get(routine_id)
    if not r:
        return jsonify({"ok": False, "error": f"Unknown routine: {routine_id}"}), 404
    sess, err, code = _sess(session_id)
    if err:
        return err, code
    runner = ServiceRoutineRunner(sess)
    baseline = runner.capture_baseline(routine_id)
    return jsonify({
        "ok": True, "routine_id": routine_id, "name": r["name"],
        "description": r["description"], "steps": r["steps"],
        "caution": r.get("caution"),
        "compatible": r["compatible"],
        "requires_bidirectional": r.get("requires_bidirectional", False),
        "baseline_readings": baseline,
    })


@diag_bp.route("/routine/<routine_id>/evaluate", methods=["POST"])
def evaluate_routine(routine_id):
    data = request.json or {}
    session_id = data.get("session_id", "default")
    from obd2.service_routines import ROUTINE_CATALOG, ServiceRoutineRunner
    r = ROUTINE_CATALOG.get(routine_id)
    if not r:
        return jsonify({"ok": False, "error": f"Unknown routine: {routine_id}"}), 404
    sess, err, code = _sess(session_id)
    if err:
        return err, code
    runner = ServiceRoutineRunner(sess)
    pids = r.get("monitor_pids", [])
    live = sess.query_multiple(pids) if pids else {}
    evaluation = runner.evaluate_success(routine_id, live)
    return jsonify({"ok": True, "current_readings": live, "evaluation": evaluation})
