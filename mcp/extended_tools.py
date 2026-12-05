"""
Extended MCP Tools: AI, Voice, Logging, Puppet
Appended to mcp/tools.py via register_extended_tools()
"""
import json
import logging
from config import Config

logger = logging.getLogger("bluetunth.mcp.ext_tools")


def register_extended_tools(mcp):
    """Register AI, logging, and puppet tools."""

    # ─── AI / OLLAMA TOOLS ──────────────────────────────────────────────────

    @mcp.tool()
    def ai_check_status() -> str:
        """Check if Ollama is running and the Qwen model is available."""
        from ai.ollama_client import OllamaClient
        client = OllamaClient()
        avail = client.is_available()
        models = client.list_models() if avail else []
        return json.dumps({
            "ollama_available": avail,
            "host": Config.OLLAMA_HOST,
            "configured_model": Config.OLLAMA_MODEL,
            "installed_models": models,
            "model_ready": any(Config.OLLAMA_MODEL.split(":")[0] in m for m in models),
        }, indent=2)

    @mcp.tool()
    def ai_pull_model(model: str = "") -> str:
        """Pull/download the Qwen model to Ollama if not already present."""
        from ai.ollama_client import OllamaClient
        client = OllamaClient()
        m = model or Config.OLLAMA_MODEL
        ok = client.pull_model(m)
        return json.dumps({"ok": ok, "model": m})

    @mcp.tool()
    def ai_chat(message: str, session_id: str = "mcp_default",
                system_prompt: str = "") -> str:
        """
        Chat with the local Qwen AI model via Ollama.
        Falls back to OpenAI if Ollama is unavailable.
        Perfect for asking about OBD2 fault codes, Bluetooth development, or Python code help.
        """
        from ai import chat_manager
        sess = chat_manager.get_or_create(session_id, system_prompt or None)
        result = sess.chat(message)
        return json.dumps({
            "response": result.get("content"),
            "model": result.get("model"),
            "session_id": session_id,
            "error": result.get("error"),
        }, indent=2)

    @mcp.tool()
    def ai_diagnose_obd2(dtcs: list, session_id: str = "mcp_obd2_diag",
                          vin: str = "unknown", use_openai: bool = False) -> str:
        """
        Use AI to diagnose OBD2 fault codes with full context analysis.
        Pass DTCs as list of code strings: ['P0300', 'P0171'].
        use_openai: True to use ChatGPT for superior diagnostic reasoning (requires OPENAI_API_KEY).
        Returns: root cause, severity, diagnostic steps, recommended parts.
        """
        from ai import chat_manager
        from obd2.pids import COMMON_DTC_DESCRIPTIONS
        from ai.diagnostic_engine import DIAGNOSTIC_SYSTEM_PROMPT, run_ai_diagnosis

        # Build rich DTC context
        dtc_details = []
        for code in dtcs:
            desc = COMMON_DTC_DESCRIPTIONS.get(code.upper(), "Unknown fault code")
            dtc_details.append({"code": code.upper(), "description": desc})

        from ai.diagnostic_engine import build_dtc_context
        context = build_dtc_context(dtc_details, vin=vin)
        result = run_ai_diagnosis(context, use_openai=use_openai)

        return json.dumps({
            "diagnosis": result.get("content"),
            "model": result.get("model"),
            "dtcs": dtc_details,
            "used_openai": use_openai,
            "error": result.get("error"),
        }, indent=2)

    @mcp.tool()
    def ai_clear_session(session_id: str = "mcp_default") -> str:
        """Clear a chat session's history."""
        from ai import chat_manager
        sess = chat_manager.get(session_id)
        if sess:
            sess.clear()
        return json.dumps({"ok": True, "session_id": session_id})

    # ─── VOICE TOOLS ────────────────────────────────────────────────────────

    @mcp.tool()
    def voice_speak(text: str, engine: str = "") -> str:
        """
        Speak text aloud via the server's TTS engine (blocking — returns when done).
        engine: 'pyttsx3' (offline default), 'edge-tts' (neural, needs internet)
        """
        from ai.voice import get_voice_engine
        eng = get_voice_engine()
        result = eng.speak(text, engine=engine or Config.TTS_ENGINE)
        return json.dumps({"ok": True, "text": text[:80],
                           "engine": engine or Config.TTS_ENGINE,
                           "audio_bytes": len(result) if result else 0})

    @mcp.tool()
    def voice_status() -> str:
        """Get status of STT (Whisper) and TTS (pyttsx3/edge-tts) engines."""
        from ai.voice import get_voice_engine
        return json.dumps(get_voice_engine().status(), indent=2)

    # ─── LOGGING TOOLS ──────────────────────────────────────────────────────

    @mcp.tool()
    def logs_get_recent(n: int = 50) -> str:
        """Get the last N log entries from the in-memory ring buffer."""
        from logging_system import get_recent
        return json.dumps({"logs": get_recent(n)}, indent=2)

    @mcp.tool()
    def logs_query(level: str = "", logger_filter: str = "",
                   session: str = "", limit: int = 100) -> str:
        """
        Query the SQLite log database with optional filters.
        level: DEBUG/INFO/WARNING/ERROR/CRITICAL
        logger_filter: partial logger name match
        session: filter by session ID
        """
        from logging_system import get_sqlite_handler
        handler = get_sqlite_handler()
        if not handler:
            return json.dumps({"error": "SQLite handler not ready"})
        logs = handler.query(level=level or None, logger_filter=logger_filter or None,
                             session=session or None, limit=limit)
        stats = handler.stats()
        return json.dumps({"logs": logs, "stats": stats}, indent=2)

    @mcp.tool()
    def logs_stats() -> str:
        """Get log statistics: total count, counts by level, counts by logger."""
        from logging_system import get_sqlite_handler
        handler = get_sqlite_handler()
        if not handler:
            return json.dumps({"error": "SQLite handler not ready"})
        return json.dumps(handler.stats(), indent=2)

    # ─── PUPPET TOOLS ───────────────────────────────────────────────────────

    @mcp.tool()
    def puppet_state() -> str:
        """
        Get a full diagnostic state dump of the BlueTunth server.
        Includes BT connections, OBD2 sessions, AI sessions, Ollama status, log stats.
        Use this for remote diagnosis when something isn't working.
        """
        from puppet.controller import puppet_state_dump
        return json.dumps(puppet_state_dump(), indent=2)

    @mcp.tool()
    def puppet_run_eval(expression: str) -> str:
        """
        Evaluate a Python expression in the live BlueTunth server context.
        Access to: bt_connector, obd2_scanner, chat_manager, app, socketio, config.
        Example: 'bt_connector.list_connections()'
        """
        from puppet.controller import puppet_eval
        return json.dumps(puppet_eval(expression), indent=2)

    @mcp.tool()
    def puppet_run_shell(command: str) -> str:
        """Run a PowerShell command on the server machine for diagnostics."""
        from puppet.controller import puppet_shell
        return json.dumps(puppet_shell(command), indent=2)

    logger.info("Extended MCP tools (AI/voice/logs/puppet) registered")
