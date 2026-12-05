"""
MCP Diagnostic Tools — Advanced OBD2 Diagnostic Intelligence
Registers tools for: freeze frame, readiness monitors, pending/permanent DTCs,
service routines, AI-powered analysis, fuel trim patterns, misfire monitoring.
"""
import json
import logging
from obd2.scanner import OBD2Scanner
from obd2.service_routines import ROUTINE_CATALOG, ServiceRoutineRunner
from config import Config

logger = logging.getLogger("bluetunth.mcp.diag_tools")

# Use the SAME shared scanner instance as the routes (not a new one)
from routes.obd2_routes import obd2_scanner as _obd2


def register_diagnostic_tools(mcp):
    """Register all advanced diagnostic MCP tools."""

    # ─── FREEZE FRAME ────────────────────────────────────────────────────────

    @mcp.tool()
    def obd2_get_freeze_frame(session_id: str = "default", frame: int = 0) -> str:
        """
        Read freeze frame data (Mode 02) — the sensor snapshot captured when a DTC was set.
        Includes: RPM, speed, coolant temp, fuel trims, MAP, throttle, MAF at fault moment.
        frame: 0 = most recent fault frame.
        """
        sess = _obd2.get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        result = sess.get_freeze_frame(frame)
        return json.dumps(result, indent=2)

    # ─── READINESS MONITORS ───────────────────────────────────────────────────

    @mcp.tool()
    def obd2_get_readiness_monitors(session_id: str = "default") -> str:
        """
        Read OBD2 emissions readiness monitor status (PID 0101).
        Shows which monitors (catalyst, O2 sensor, EVAP, misfire, etc.) have completed.
        Essential for emissions inspection preparation.
        """
        sess = _obd2.get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        result = sess.get_readiness_monitors()
        return json.dumps(result, indent=2)

    # ─── PENDING / PERMANENT DTCs ────────────────────────────────────────────

    @mcp.tool()
    def obd2_get_pending_dtcs(session_id: str = "default") -> str:
        """
        Read pending DTCs (Mode 07) — codes set on first failure but not yet confirmed.
        Pending codes do NOT illuminate the MIL but indicate developing faults.
        """
        sess = _obd2.get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        result = sess.get_pending_dtcs()
        return json.dumps(result, indent=2)

    @mcp.tool()
    def obd2_get_permanent_dtcs(session_id: str = "default") -> str:
        """
        Read permanent DTCs (Mode 0A) — codes that cannot be cleared by a scan tool.
        These persist until the monitor runs and passes — typically requires a drive cycle.
        """
        sess = _obd2.get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        result = sess.get_permanent_dtcs()
        return json.dumps(result, indent=2)

    # ─── FUEL TRIM ANALYSIS ───────────────────────────────────────────────────

    @mcp.tool()
    def obd2_analyze_fuel_trims(session_id: str = "default") -> str:
        """
        Capture live fuel trim PIDs and run automated pattern analysis.
        Detects: vacuum leaks, rich/lean conditions, MAF issues, injector problems.
        Returns structured findings with severity and recommended next steps.
        """
        sess = _obd2.get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        from obd2.commands import OBD2Commands
        pids = OBD2Commands.FUEL_TRIM_PIDS + ["010C", "0110", "0105"]
        snapshot = sess.query_multiple(pids)
        from ai.diagnostic_engine import analyze_fuel_trims
        findings = analyze_fuel_trims(snapshot)
        return json.dumps({"snapshot": snapshot, "findings": findings}, indent=2)


    # ─── FULL LIVE DATA ANALYSIS ──────────────────────────────────────────────

    @mcp.tool()
    def obd2_analyze_live_data(session_id: str = "default") -> str:
        """
        Capture a full live data snapshot and run all automated pattern analyses.
        Checks: fuel trims, O2 sensors, coolant/oil temp, battery voltage, lambda.
        Returns overall status (ok/warning/critical) with ranked findings.
        """
        sess = _obd2.get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        snapshot = sess.get_live_data_snapshot()
        # Add O2 and fuel trim pids
        from obd2.commands import OBD2Commands
        extra = sess.query_multiple(OBD2Commands.O2_SENSOR_PIDS + OBD2Commands.FUEL_TRIM_PIDS + ["015C"])
        snapshot.update(extra)
        from ai.diagnostic_engine import analyze_live_snapshot
        analysis = analyze_live_snapshot(snapshot)
        return json.dumps({"snapshot": snapshot, "analysis": analysis}, indent=2)

    # ─── AI DIAGNOSIS ─────────────────────────────────────────────────────────

    @mcp.tool()
    def ai_full_diagnosis(session_id: str = "default", vin: str = "unknown",
                           question: str = "", use_openai: bool = False) -> str:
        """
        Run a complete AI-powered diagnosis:
        1. Reads stored, pending, and permanent DTCs
        2. Captures live data snapshot and runs pattern analysis
        3. Reads freeze frame data
        4. Sends full context to AI for root-cause analysis and repair guidance

        use_openai: set True to use ChatGPT (requires OPENAI_API_KEY) — much more capable
        Returns: primary diagnosis, severity, ordered repair steps.
        """
        sess = _obd2.get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})

        stored  = sess.get_dtcs()
        pending = sess.get_pending_dtcs()
        freeze  = sess.get_freeze_frame()
        snapshot = sess.get_live_data_snapshot()
        from obd2.commands import OBD2Commands
        extra = sess.query_multiple(OBD2Commands.FUEL_TRIM_PIDS + OBD2Commands.O2_SENSOR_PIDS)
        snapshot.update(extra)

        from ai.diagnostic_engine import build_dtc_context, run_ai_diagnosis
        context = build_dtc_context(
            dtcs=stored.get("dtcs", []),
            snapshot=snapshot,
            vin=vin,
            pending=pending.get("dtcs", []),
            freeze_frame=freeze,
        )
        result = run_ai_diagnosis(context, question=question or None, use_openai=use_openai)
        return json.dumps({
            "vin": vin,
            "stored_dtcs": stored.get("dtcs", []),
            "pending_dtcs": pending.get("dtcs", []),
            "diagnosis": result.get("content"),
            "model": result.get("model"),
            "error": result.get("error"),
            "context_summary": context[:500] + "..." if len(context) > 500 else context,
        }, indent=2)

    @mcp.tool()
    def ai_generate_workflow(task: str, vehicle_context: str = "") -> str:
        """
        Generate a step-by-step diagnostic or repair workflow using AI.
        task: e.g. 'diagnose intermittent P0300 on 2015 Toyota Camry 2.5L'
        vehicle_context: optional additional context (mileage, symptoms, history)
        use_openai is automatic based on API key availability.
        """
        from ai.diagnostic_engine import run_ai_workflow
        result = run_ai_workflow(task, context=vehicle_context)
        return json.dumps({
            "task": task,
            "workflow": result.get("content"),
            "model": result.get("model"),
            "error": result.get("error"),
        }, indent=2)

    @mcp.tool()
    def ai_interpret_dtc(code: str, vehicle_info: str = "") -> str:
        """
        Get detailed AI interpretation of a single DTC code.
        code: e.g. 'P0171', 'P0300', 'C0035'
        vehicle_info: optional e.g. '2018 Audi A4 2.0T, 85k miles'
        Returns: description, common causes, diagnostic steps, typical parts.
        """
        from ai import chat_manager
        from obd2.pids import COMMON_DTC_DESCRIPTIONS
        code = code.upper().strip()
        known_desc = COMMON_DTC_DESCRIPTIONS.get(code, "")
        prompt = (
            f"DTC Code: {code}\n"
            f"Known description: {known_desc or 'Not in standard library'}\n"
            f"Vehicle: {vehicle_info or 'Generic'}\n\n"
            "Provide: 1) Detailed explanation of what this code means mechanically, "
            "2) Top 5 most likely causes in order of probability, "
            "3) Step-by-step diagnosis procedure with expected test values, "
            "4) Parts most commonly replaced for this code."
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
        return json.dumps({
            "code": code,
            "known_description": known_desc,
            "ai_interpretation": result.get("content"),
            "model": result.get("model"),
        }, indent=2)


    # ─── SERVICE ROUTINES ─────────────────────────────────────────────────────

    @mcp.tool()
    def obd2_list_service_routines() -> str:
        """
        List all available guided service/maintenance routines.
        Includes: throttle relearn, fuel trim diagnosis, O2 sensor test, DPF check,
        EPB service mode, steering angle reset, battery/alternator test, misfire monitoring.
        """
        from obd2.service_routines import ROUTINE_CATALOG
        routines = [
            {
                "id": rid,
                "name": r["name"],
                "description": r["description"],
                "compatible": r["compatible"],
                "requires_bidirectional": r.get("requires_bidirectional", False),
                "step_count": len(r.get("steps", [])),
                "caution": r.get("caution"),
            }
            for rid, r in ROUTINE_CATALOG.items()
        ]
        return json.dumps({"routines": routines, "count": len(routines)}, indent=2)

    @mcp.tool()
    def obd2_describe_service_routine(routine_id: str) -> str:
        """
        Get full details and step-by-step instructions for a service routine.
        routine_id examples: 'throttle_relearn', 'idle_fuel_trim_diagnosis',
        'o2_sensor_test', 'battery_alternator_test', 'misfire_monitor',
        'dpf_regen_check', 'epb_service_mode', 'steering_angle_reset'
        """
        from obd2.service_routines import ROUTINE_CATALOG
        routine = ROUTINE_CATALOG.get(routine_id)
        if not routine:
            available = list(ROUTINE_CATALOG.keys())
            return json.dumps({"error": f"Unknown routine '{routine_id}'",
                               "available": available})
        return json.dumps({"id": routine_id, **routine}, indent=2)

    @mcp.tool()
    def obd2_run_service_routine(routine_id: str, session_id: str = "default") -> str:
        """
        Execute a service routine: captures baseline sensor readings, returns
        the full routine steps, monitoring PIDs, and current sensor baseline.
        Use this before starting a procedure to get current values for comparison.
        """
        sess = _obd2.get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        from obd2.service_routines import ServiceRoutineRunner, ROUTINE_CATALOG
        routine = ROUTINE_CATALOG.get(routine_id)
        if not routine:
            return json.dumps({"error": f"Unknown routine: {routine_id}"})
        runner = ServiceRoutineRunner(sess)
        baseline = runner.capture_baseline(routine_id)
        return json.dumps({
            "routine_id": routine_id,
            "name": routine["name"],
            "description": routine["description"],
            "steps": routine["steps"],
            "caution": routine.get("caution"),
            "compatible": routine["compatible"],
            "requires_bidirectional": routine.get("requires_bidirectional", False),
            "baseline_readings": baseline,
        }, indent=2)

    @mcp.tool()
    def obd2_evaluate_routine_outcome(routine_id: str, session_id: str = "default") -> str:
        """
        After completing a service routine, re-read sensor values and evaluate
        whether success criteria have been met (pass/fail per PID).
        """
        sess = _obd2.get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        from obd2.service_routines import ServiceRoutineRunner, ROUTINE_CATALOG
        routine = ROUTINE_CATALOG.get(routine_id)
        if not routine:
            return json.dumps({"error": f"Unknown routine: {routine_id}"})
        runner = ServiceRoutineRunner(sess)
        pids = routine.get("monitor_pids", [])
        live = sess.query_multiple(pids) if pids else {}
        evaluation = runner.evaluate_success(routine_id, live)
        return json.dumps({"current_readings": live, "evaluation": evaluation}, indent=2)

    # ─── O2 SENSOR ANALYSIS ───────────────────────────────────────────────────

    @mcp.tool()
    def obd2_analyze_o2_sensors(session_id: str = "default") -> str:
        """
        Capture O2 sensor voltages and wideband lambda readings.
        Automatically evaluates upstream switching behavior, downstream stability,
        and catalyst efficiency. Flags P0420/P0430-type catalyst degradation.
        """
        sess = _obd2.get_session(session_id)
        if not sess:
            return json.dumps({"error": f"Session '{session_id}' not found"})
        from obd2.commands import OBD2Commands
        snapshot = sess.query_multiple(OBD2Commands.O2_SENSOR_PIDS + ["010C", "0105"])
        from ai.diagnostic_engine import analyze_o2_sensors
        findings = analyze_o2_sensors(snapshot)
        return json.dumps({"snapshot": snapshot, "findings": findings}, indent=2)

    logger.info("Advanced diagnostic MCP tools registered")
