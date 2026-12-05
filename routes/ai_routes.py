"""
AI / Voice REST API Routes
POST /api/ai/chat            - Chat with Qwen via Ollama (JSON body: session_id, message)
POST /api/ai/chat/stream     - Streaming chat (SSE)
GET  /api/ai/status          - Ollama + voice engine status
POST /api/ai/tts             - Text-to-speech → returns MP3 bytes (edge-tts) or 204 (pyttsx3)
POST /api/ai/stt             - Speech-to-text ← upload WAV/MP3 file
GET  /api/ai/sessions        - List chat sessions
DELETE /api/ai/session/<id>  - Clear a chat session
POST /api/ai/session/<id>/clear - Clear history
GET  /api/ai/voices          - List available TTS voices
POST /api/ai/obd2/diagnose   - AI OBD2 fault code analysis
"""
import logging
import json
from flask import Blueprint, jsonify, request, Response, stream_with_context, current_app

from ai import chat_manager, get_voice_engine
from ai.ollama_client import OllamaClient
from config import Config

logger = logging.getLogger("bluetunth.routes.ai")
ai_bp = Blueprint("ai", __name__)

_ollama = OllamaClient()


@ai_bp.route("/status", methods=["GET"])
def ai_status():
    voice = get_voice_engine()
    return jsonify({
        "ok": True,
        "ollama": chat_manager.check_ollama(),
        "voice": voice.status(),
    })


@ai_bp.route("/discover", methods=["POST"])
def ai_discover():
    """Manually trigger LAN/Tailscale Ollama discovery."""
    from ai.ollama_discovery import discover_ollama
    from ai.ollama_client import _discovery_lock, _discovered_host
    import threading
    data = request.json or {}
    model = data.get("model", Config.OLLAMA_MODEL)
    quick = data.get("quick", False)
    # Run synchronously (caller waits)
    host = discover_ollama(required_model=model, quick=quick)
    if host:
        import ai.ollama_client as _oc
        with _oc._discovery_lock:
            _oc._discovered_host = host
    return jsonify(ok=bool(host), host=host, model=model)


@ai_bp.route("/chat", methods=["POST"])
def chat():
    data = request.json or {}
    session_id = data.get("session_id", "default")
    message = data.get("message", "").strip()
    system_prompt = data.get("system_prompt")
    if not message:
        return jsonify({"ok": False, "error": "message required"}), 400

    sess = chat_manager.get_or_create(session_id, system_prompt)
    result = sess.chat(message,
                       temperature=data.get("temperature", 0.7),
                       max_tokens=data.get("max_tokens", 1024))
    return jsonify({
        "ok": True,
        "session_id": session_id,
        "response": result.get("content"),
        "model": result.get("model"),
        "elapsed": result.get("elapsed"),
        "error": result.get("error"),
    })


@ai_bp.route("/chat/stream", methods=["POST"])
def chat_stream():
    data = request.json or {}
    session_id = data.get("session_id", "default_stream")
    message = data.get("message", "").strip()
    if not message:
        return jsonify({"ok": False, "error": "message required"}), 400

    sess = chat_manager.get_or_create(session_id)

    def generate():
        gen = sess.chat(message, stream=True,
                        temperature=data.get("temperature", 0.7))
        if hasattr(gen, "__iter__") and not isinstance(gen, dict):
            for token in gen:
                yield f"data: {json.dumps({'token': token})}\n\n"
        else:
            # Non-streaming fallback
            content = gen.get("content", "")
            yield f"data: {json.dumps({'token': content})}\n\n"
        yield "data: [DONE]\n\n"

    return Response(stream_with_context(generate()),
                    mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@ai_bp.route("/sessions", methods=["GET"])
def list_sessions():
    return jsonify({"ok": True, "sessions": chat_manager.list_sessions()})


@ai_bp.route("/session/<session_id>", methods=["DELETE"])
def delete_session(session_id):
    chat_manager.delete(session_id)
    return jsonify({"ok": True, "session_id": session_id})


@ai_bp.route("/session/<session_id>/clear", methods=["POST"])
def clear_session(session_id):
    sess = chat_manager.get(session_id)
    if sess:
        sess.clear()
    return jsonify({"ok": True, "session_id": session_id})


@ai_bp.route("/session/<session_id>/history", methods=["GET"])
def get_history(session_id):
    sess = chat_manager.get(session_id)
    if not sess:
        return jsonify({"ok": False, "error": "session not found"}), 404
    return jsonify({"ok": True, **sess.to_dict()})


@ai_bp.route("/tts", methods=["POST"])
def tts():
    """
    POST JSON: {text, engine?, voice?}
    Returns MP3 bytes if edge-tts, 204 if pyttsx3 (plays locally).
    """
    data = request.json or {}
    text = data.get("text", "").strip()
    engine = data.get("engine", Config.TTS_ENGINE)
    if not text:
        return jsonify({"ok": False, "error": "text required"}), 400

    voice_eng = get_voice_engine()
    mp3_bytes = voice_eng.speak(text, engine=engine)
    if mp3_bytes:
        return Response(mp3_bytes, mimetype="audio/mpeg",
                        headers={"Content-Length": str(len(mp3_bytes))})
    return Response(status=204)  # played locally, nothing to return


@ai_bp.route("/stt", methods=["POST"])
def stt():
    """
    POST multipart/form-data with 'audio' file (wav, mp3, webm).
    Returns {text, language, duration}.
    Also accepts JSON with {audio_base64, format}.
    """
    voice_eng = get_voice_engine()

    if request.content_type and "multipart" in request.content_type:
        if "audio" not in request.files:
            return jsonify({"ok": False, "error": "No audio file"}), 400
        f = request.files["audio"]
        audio_bytes = f.read()
        fmt = f.filename.rsplit(".", 1)[-1].lower() if f.filename else "wav"
    else:
        data = request.json or {}
        import base64
        audio_b64 = data.get("audio_base64", "")
        fmt = data.get("format", "wav")
        if not audio_b64:
            return jsonify({"ok": False, "error": "audio_base64 required"}), 400
        audio_bytes = base64.b64decode(audio_b64)

    result = voice_eng.transcribe(audio_bytes, fmt=fmt)
    return jsonify({"ok": True, **result})


@ai_bp.route("/voices", methods=["GET"])
def list_voices():
    voice_eng = get_voice_engine()
    return jsonify({
        "ok": True,
        "pyttsx3_voices": voice_eng.tts_local.list_voices(),
        "edge_tts_voice": Config.EDGE_TTS_VOICE,
    })


@ai_bp.route("/obd2/diagnose", methods=["POST"])
def diagnose_obd2():
    """
    AI-powered OBD2 fault code analysis with full context.
    POST {dtcs: [...], pids: {...}, vin: str, session_id: str, use_openai: bool}
    Returns AI diagnosis with structured repair suggestions.
    Set use_openai: true to use ChatGPT (requires OPENAI_API_KEY in .env).
    """
    data = request.json or {}
    dtcs = data.get("dtcs", [])
    pids = data.get("pids", {})
    vin = data.get("vin", "unknown")
    session_id = data.get("session_id", "obd2_diagnose")
    use_openai = data.get("use_openai", False)

    if not dtcs and not pids:
        return jsonify({"ok": False, "error": "dtcs or pids required"}), 400

    from ai.diagnostic_engine import build_dtc_context, run_ai_diagnosis, analyze_live_snapshot
    from obd2.pids import COMMON_DTC_DESCRIPTIONS

    # Enrich DTCs with descriptions
    enriched_dtcs = []
    for d in dtcs:
        code = d.get("code", str(d)).upper()
        desc = COMMON_DTC_DESCRIPTIONS.get(code, d.get("description", "Unknown"))
        enriched_dtcs.append({"code": code, "description": desc,
                               "category": d.get("category", ""), "severity": d.get("severity", "medium")})

    # Build context and run analysis
    analysis = analyze_live_snapshot(pids) if pids else None
    context = build_dtc_context(enriched_dtcs, snapshot=pids if pids else None, vin=vin)
    result = run_ai_diagnosis(context, use_openai=use_openai)

    return jsonify({
        "ok": True,
        "diagnosis": result.get("content"),
        "model": result.get("model"),
        "dtcs": enriched_dtcs,
        "live_analysis": analysis,
        "session_id": session_id,
        "used_openai": use_openai,
        "error": result.get("error"),
    })
