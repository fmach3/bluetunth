"""
Toyota 2AZ-FE Rich Fuel Trim — Electrical Fault Diagnostic Routes
GET  /api/diagnostic/toyota-2azfe/electrical   — score + test plan from live data
GET  /api/diagnostic/toyota-2azfe/context      — engine context (no OBD2 needed)
GET  /api/diagnostic/toyota-2azfe/trouble-spots — all known harness trouble spots
POST /api/diagnostic/toyota-2azfe/ai-advice    — Ollama AI narrative interpretation
"""
import logging
from flask import Blueprint, jsonify, request
from routes.obd2_routes import obd2_scanner

logger = logging.getLogger("bluetunth.routes.toyota_2azfe")
azfe_bp = Blueprint("toyota_2azfe", __name__)


def _sess(session_id: str):
    sess = obd2_scanner.get_session(session_id)
    if not sess:
        return None, jsonify({"ok": False, "error": f"Session '{session_id}' not found"}), 404
    return sess, None, None


@azfe_bp.route("/electrical", methods=["GET"])
def electrical_score():
    """
    Pull live OBD2 snapshot for 2AZ-FE monitoring PIDs, run electrical scoring,
    return scored result + ordered test plan.
    """
    session_id = request.args.get("session_id", "default")
    sess, err, code = _sess(session_id)
    if err:
        return err, code

    from ai.toyota_2azfe_electrical import (
        MONITORING_PIDS, score_electrical_cause, get_ordered_test_plan, build_vehicle_context
    )

    pids = list(MONITORING_PIDS.keys())
    try:
        snapshot = sess.query_multiple(pids)
    except Exception as e:
        logger.warning(f"2AZ-FE snapshot query failed: {e}")
        snapshot = {}

    scored = score_electrical_cause(snapshot)
    test_plan = get_ordered_test_plan(scored)
    ctx = build_vehicle_context()

    return jsonify({
        "ok": True,
        "snapshot": snapshot,
        "score": scored,
        "test_plan": test_plan,
        "vehicle": ctx,
        "pid_map": MONITORING_PIDS,
    })


@azfe_bp.route("/context", methods=["GET"])
def vehicle_context():
    """Return 2AZ-FE engine static context (no OBD2 session required)."""
    from ai.toyota_2azfe_electrical import build_vehicle_context, HARNESS_TROUBLE_SPOTS, ELECTRICAL_TESTS, MONITORING_PIDS
    return jsonify({
        "ok": True,
        "vehicle": build_vehicle_context(),
        "trouble_spots": HARNESS_TROUBLE_SPOTS,
        "electrical_tests": ELECTRICAL_TESTS,
        "monitoring_pids": MONITORING_PIDS,
    })


@azfe_bp.route("/trouble-spots", methods=["GET"])
def trouble_spots():
    from ai.toyota_2azfe_electrical import HARNESS_TROUBLE_SPOTS
    return jsonify({"ok": True, "spots": HARNESS_TROUBLE_SPOTS, "count": len(HARNESS_TROUBLE_SPOTS)})


@azfe_bp.route("/ai-advice", methods=["POST"])
def ai_advice():
    """
    Send scored result + snapshot to Ollama for a plain-English narrative
    of what's happening electrically and what to check first.
    """
    data = request.json or {}
    score = data.get("score", {})
    snapshot = data.get("snapshot", {})
    question = data.get("question", "")

    evidence_text = "\n".join(
        f"  [{e['weight']}] {e['sensor']}: {e['detail']}"
        for e in score.get("evidence", [])
    ) or "  No evidence data provided."

    prompt = f"""You are an expert Toyota technician diagnosing a 2006 Toyota Camry/RAV4 with a 2AZ-FE 2.4L 4-cylinder engine.
The vehicle has a RICH fuel trim condition suspected to be caused by water intrusion in the engine harness OR a bad ground.

Electrical probability score: {score.get('electrical_score', '?')}/100
Mechanical probability score: {score.get('mechanical_score', '?')}/100
Top suspect: {score.get('top_suspect', 'unknown')}
Confidence: {score.get('confidence', 'unknown')}

Evidence found:
{evidence_text}

Live snapshot summary:
  STFT B1: {_safe_val(snapshot, '0106')}%
  LTFT B1: {_safe_val(snapshot, '0107')}%
  Coolant: {_safe_val(snapshot, '0105')}°C
  MAF: {_safe_val(snapshot, '0110')} g/s
  O2 B1S1: {_safe_val(snapshot, '0114')}V
  System Voltage: {_safe_val(snapshot, '0142')}V
  RPM: {_safe_val(snapshot, '010C')}

{f'Technician question: {question}' if question else ''}

Provide a clear, practical diagnosis narrative:
1. What is most likely causing the rich condition (electrical root cause)
2. The single most impactful first test to perform RIGHT NOW with a multimeter or OBD2 scanner
3. What to look for when inspecting the engine harness
4. Expected fix: connector cleaning, ground strap replacement, or sensor replacement
Keep it under 250 words, use plain language a car owner can understand."""

    from ai.ollama_client import OllamaClient, OpenAIFallback
    openai = OpenAIFallback()
    ollama = OllamaClient()

    system = "You are an expert automotive technician specializing in Toyota electrical diagnostics. Be direct, concise, and practical."

    if openai.is_available():
        result = openai.chat([
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ], max_tokens=512, temperature=0.3)
    else:
        result = ollama.chat(
            [{"role": "user", "content": prompt}],
            system=system,
            max_tokens=512,
            temperature=0.3,
        )

    return jsonify({
        "ok": True,
        "advice": result.get("content", ""),
        "model": result.get("model", ""),
        "error": result.get("error"),
    })


def _safe_val(snapshot, pid):
    e = snapshot.get(pid)
    if not e or not isinstance(e, dict):
        return "N/A"
    v = e.get("value")
    return f"{v:.1f}" if isinstance(v, (int, float)) else str(v or "N/A")
