"""
Automotive Diagnostic Intelligence Engine
Analyzes OBD2 live data and DTCs to identify patterns, anomalies, and generate
structured diagnostic workflows. Works with both Ollama (Qwen) and OpenAI backends.
"""
import logging
import json
from typing import Optional, List, Dict, Any

from config import Config

logger = logging.getLogger("bluetunth.ai.diagnostic_engine")

# ─── Diagnostic Thresholds ────────────────────────────────────────────────────
FUEL_TRIM_WARNING  = 10.0   # % — warn if STFT or LTFT beyond this
FUEL_TRIM_CRITICAL = 20.0   # % — critical if beyond this
MAF_IDLE_MIN       = 1.5    # g/s — below this at idle = MAF/vacuum suspect
MAF_IDLE_MAX       = 10.0   # g/s — above this at idle = possible restriction
COOLANT_WARM       = 80.0   # °C — below this = not fully warm
COOLANT_WARN       = 108.0  # °C — above this = overheating territory
O2_SWITCH_LO       = 0.2    # V — lower bound for switching upstream O2
O2_SWITCH_HI       = 0.7    # V — if downstream is above this = cat suspect
BATTERY_LOW        = 11.5   # V — running below this = charging fault
BATTERY_HIGH       = 15.0   # V — regulator fault if above this
OIL_TEMP_WARN      = 140.0  # °C
TIMING_RETARD_WARN = 5.0    # ° — if timing is retarded below this at load = knock/issue


def _val(pid_data: dict, pid_key: str) -> Optional[float]:
    """Safely extract numeric value from snapshot dict."""
    entry = pid_data.get(pid_key)
    if not entry or not isinstance(entry, dict):
        return None
    return entry.get("value")


# ─── Pattern Analysis Functions ───────────────────────────────────────────────

def analyze_fuel_trims(snapshot: Dict[str, Any]) -> List[dict]:
    """
    Analyze STFT/LTFT on B1 and B2. Returns list of findings with severity and likely causes.
    """
    findings = []
    stft1 = _val(snapshot, "0106")
    ltft1 = _val(snapshot, "0107")
    stft2 = _val(snapshot, "0108")
    ltft2 = _val(snapshot, "0109")

    for label, stft, ltft in [("Bank 1", stft1, ltft1), ("Bank 2", stft2, ltft2)]:
        if stft is None and ltft is None:
            continue
        combined = (stft or 0) + (ltft or 0)
        if combined > FUEL_TRIM_CRITICAL:
            findings.append({
                "system": "Fuel Trim",
                "bank": label,
                "severity": "high",
                "finding": f"{label} severely lean (STFT: {stft}%, LTFT: {ltft}%)",
                "likely_causes": [
                    "Major vacuum/intake leak",
                    "Failed MAF sensor (under-reading)",
                    "Low fuel pressure (weak pump or clogged filter)",
                    "Clogged injectors",
                ],
                "next_steps": [
                    "Smoke-test intake manifold for leaks",
                    "Check fuel pressure at rail",
                    "Inspect/clean MAF sensor",
                ],
            })
        elif combined > FUEL_TRIM_WARNING:
            findings.append({
                "system": "Fuel Trim",
                "bank": label,
                "severity": "medium",
                "finding": f"{label} lean (STFT: {stft}%, LTFT: {ltft}%)",
                "likely_causes": [
                    "Small vacuum leak (intake boot crack, loose hose)",
                    "Slightly dirty injectors",
                    "MAF sensor slightly contaminated",
                ],
                "next_steps": [
                    "Inspect vacuum hoses and intake boot",
                    "Check MAF at idle (expect 2–8 g/s for 4-cyl)",
                    "Run fuel system cleaner and recheck",
                ],
            })
        elif combined < -FUEL_TRIM_CRITICAL:
            findings.append({
                "system": "Fuel Trim",
                "bank": label,
                "severity": "high",
                "finding": f"{label} severely rich (STFT: {stft}%, LTFT: {ltft}%)",
                "likely_causes": [
                    "Leaking fuel injector(s)",
                    "Failed fuel pressure regulator (stuck open)",
                    "EVAP purge valve stuck open",
                    "MAF sensor over-reading",
                ],
                "next_steps": [
                    "Check EVAP purge valve operation",
                    "Inspect for injector leaks (long crank after sitting)",
                    "Compare MAF reading vs expected at RPM",
                ],
            })
        elif combined < -FUEL_TRIM_WARNING:
            findings.append({
                "system": "Fuel Trim",
                "bank": label,
                "severity": "medium",
                "finding": f"{label} slightly rich (STFT: {stft}%, LTFT: {ltft}%)",
                "likely_causes": [
                    "Partially leaking injector",
                    "EVAP system purging excessively",
                ],
                "next_steps": ["Monitor EVAP purge valve", "Check fuel trims with purge valve disconnected"],
            })

    if not findings:
        if stft1 is not None:
            findings.append({
                "system": "Fuel Trim",
                "severity": "ok",
                "finding": f"Fuel trims normal (B1 STFT: {stft1}%, LTFT: {ltft1}%)",
                "likely_causes": [],
                "next_steps": [],
            })
    return findings


def analyze_o2_sensors(snapshot: Dict[str, Any]) -> List[dict]:
    """Analyze O2 sensor voltages and lambda for catalyst and sensor health."""
    findings = []
    b1s1 = _val(snapshot, "0114")
    b1s2 = _val(snapshot, "0115")
    b2s1 = _val(snapshot, "0118")
    b2s2 = _val(snapshot, "0119")
    lambda_b1 = _val(snapshot, "0124")

    # Upstream sensor check
    if b1s1 is not None:
        if b1s1 < 0.05:
            findings.append({
                "system": "O2 Sensor",
                "severity": "high",
                "finding": f"Upstream O2 B1S1 stuck low ({b1s1}V) — sensor failed or lean fault",
                "likely_causes": ["Failed O2 sensor", "Air leak before sensor", "Lean mixture"],
                "next_steps": ["Check wiring and connector", "Inspect for vacuum/exhaust leaks before sensor"],
            })
        elif b1s1 > 0.95:
            findings.append({
                "system": "O2 Sensor",
                "severity": "medium",
                "finding": f"Upstream O2 B1S1 stuck high ({b1s1}V) — possible rich condition or sensor issue",
                "likely_causes": ["Rich mixture", "Leaking injector", "Failed O2 sensor"],
                "next_steps": ["Check fuel trims", "Inspect injectors", "Test sensor switching"],
            })

    # Downstream catalyst evaluation
    for label, upstream, downstream in [("Bank 1", b1s1, b1s2), ("Bank 2", b2s1, b2s2)]:
        if upstream is not None and downstream is not None:
            # If downstream is nearly as active as upstream, catalyst is failing
            if abs(downstream - upstream) < 0.15 and downstream > 0.4:
                findings.append({
                    "system": "Catalyst",
                    "severity": "medium",
                    "finding": f"Catalyst {label} may be degraded — downstream O2 mirrors upstream",
                    "likely_causes": ["Catalytic converter aging or damage", "Rich condition degraded substrate"],
                    "next_steps": [
                        "Check for P0420/P0430 DTC",
                        "Warm engine fully and retest — cold readings can be misleading",
                        "Test with Mode 06 catalyst monitor if available",
                    ],
                })

    if lambda_b1 is not None:
        if lambda_b1 < 0.95:
            findings.append({
                "system": "Lambda",
                "severity": "medium",
                "finding": f"Wideband lambda rich ({lambda_b1:.3f}) — ECU running enriched",
                "likely_causes": ["Fueling issue", "Wideband O2 sensor fault"],
                "next_steps": ["Cross-reference with fuel trims"],
            })
        elif lambda_b1 > 1.05:
            findings.append({
                "system": "Lambda",
                "severity": "medium",
                "finding": f"Wideband lambda lean ({lambda_b1:.3f}) — ECU running lean",
                "likely_causes": ["Vacuum leak", "Low fuel pressure", "MAF issue"],
                "next_steps": ["Cross-reference with fuel trims"],
            })

    return findings


def analyze_temperatures(snapshot: Dict[str, Any]) -> List[dict]:
    """Check coolant, intake, oil, and catalyst temperatures for anomalies."""
    findings = []
    coolant = _val(snapshot, "0105")
    iat = _val(snapshot, "010F")
    oil_t = _val(snapshot, "015C")
    cat_b1 = _val(snapshot, "013C")

    if coolant is not None:
        if coolant < COOLANT_WARM:
            findings.append({
                "system": "Cooling",
                "severity": "low",
                "finding": f"Engine not fully warm ({coolant}°C) — data may be unreliable",
                "likely_causes": ["Short drive cycle", "Thermostat stuck open (if persistent)"],
                "next_steps": ["Allow engine to reach operating temp before diagnostic readings"],
            })
        elif coolant > COOLANT_WARN:
            findings.append({
                "system": "Cooling",
                "severity": "high",
                "finding": f"Coolant overheating ({coolant}°C) — stop driving",
                "likely_causes": ["Low coolant", "Faulty thermostat", "Water pump failure", "Head gasket"],
                "next_steps": ["Check coolant level", "Inspect for leaks", "Test thermostat"],
            })

    if iat is not None and coolant is not None:
        if iat > coolant + 15:
            findings.append({
                "system": "Intake",
                "severity": "low",
                "finding": f"Intake air temp ({iat}°C) high relative to coolant ({coolant}°C)",
                "likely_causes": ["Heat soak", "Intake routing near heat source"],
                "next_steps": ["Check intercooler (if turbocharged)", "Inspect intake routing"],
            })

    if oil_t is not None and oil_t > OIL_TEMP_WARN:
        findings.append({
            "system": "Lubrication",
            "severity": "medium",
            "finding": f"Engine oil temp high ({oil_t}°C) — possible oil cooler issue",
            "likely_causes": ["Clogged oil cooler", "Low oil level", "Extended high-load driving"],
            "next_steps": ["Check oil level and condition", "Inspect oil cooler"],
        })
    return findings


def analyze_electrical(snapshot: Dict[str, Any]) -> List[dict]:
    """Check battery/charging voltage anomalies."""
    findings = []
    volts = _val(snapshot, "0142")
    if volts is not None:
        if volts < BATTERY_LOW:
            findings.append({
                "system": "Electrical",
                "severity": "high",
                "finding": f"Battery/module voltage critically low ({volts}V) with engine running",
                "likely_causes": ["Alternator failure", "Loose/corroded battery terminals", "Battery drain"],
                "next_steps": ["Test alternator output", "Inspect battery terminals"],
            })
        elif volts > BATTERY_HIGH:
            findings.append({
                "system": "Electrical",
                "severity": "high",
                "finding": f"Voltage dangerously high ({volts}V) — regulator failure suspected",
                "likely_causes": ["Faulty voltage regulator in alternator"],
                "next_steps": ["Stop driving", "Replace alternator"],
            })
        elif volts < 13.2:
            findings.append({
                "system": "Electrical",
                "severity": "medium",
                "finding": f"Charging voltage low ({volts}V) — alternator may be underperforming",
                "likely_causes": ["Worn alternator brushes", "Stretched drive belt", "High electrical load"],
                "next_steps": ["Test alternator under load", "Check drive belt tension"],
            })
    return findings


def analyze_live_snapshot(snapshot: Dict[str, Any]) -> dict:
    """
    Run all pattern analyses on a live data snapshot.
    Returns a structured report with findings, severity summary, and recommendations.
    """
    all_findings = []
    all_findings.extend(analyze_fuel_trims(snapshot))
    all_findings.extend(analyze_o2_sensors(snapshot))
    all_findings.extend(analyze_temperatures(snapshot))
    all_findings.extend(analyze_electrical(snapshot))

    high   = [f for f in all_findings if f.get("severity") == "high"]
    medium = [f for f in all_findings if f.get("severity") == "medium"]
    low    = [f for f in all_findings if f.get("severity") in ("low", "ok")]

    overall = "ok" if not high and not medium else ("warning" if not high else "critical")

    return {
        "overall": overall,
        "findings": all_findings,
        "summary": {
            "high":   len(high),
            "medium": len(medium),
            "low":    len(low),
        },
        "top_issues": [f["finding"] for f in high] + [f["finding"] for f in medium[:3]],
        "immediate_actions": [s for f in high for s in f.get("next_steps", [])],
    }


# ─── DTC Context Builder ──────────────────────────────────────────────────────

def build_dtc_context(dtcs: list, snapshot: dict = None, vin: str = "unknown",
                      pending: list = None, freeze_frame: dict = None) -> str:
    """
    Build a rich diagnostic context string for the AI model from DTC and live data.
    """
    parts = [f"Vehicle: {vin}\n"]

    if dtcs:
        parts.append("=== STORED DTCs ===")
        for d in dtcs:
            parts.append(f"  {d.get('code','?')} — {d.get('description','Unknown')} [{d.get('severity','?')}]")

    if pending:
        parts.append("\n=== PENDING DTCs (not yet confirmed) ===")
        for d in pending:
            parts.append(f"  {d.get('code','?')} — {d.get('description','Unknown')}")

    if snapshot:
        parts.append("\n=== LIVE SENSOR DATA ===")
        important_pids = [
            ("010C","RPM"), ("010D","Speed km/h"), ("0105","Coolant °C"),
            ("0106","STFT B1 %"), ("0107","LTFT B1 %"), ("0108","STFT B2 %"),
            ("0109","LTFT B2 %"), ("0110","MAF g/s"), ("010B","MAP kPa"),
            ("010E","Timing °"), ("0104","Load %"), ("0142","Voltage V"),
            ("0114","O2 B1S1 V"), ("0115","O2 B1S2 V"), ("015C","Oil °C"),
        ]
        for pid, label in important_pids:
            entry = snapshot.get(pid)
            if entry and isinstance(entry, dict) and entry.get("value") is not None:
                val = entry["value"]
                anomaly = entry.get("anomaly")
                flag = f" ⚠ {anomaly}" if anomaly else ""
                parts.append(f"  {label}: {val} {entry.get('unit','')}{flag}")

        # Run analysis
        analysis = analyze_live_snapshot(snapshot)
        if analysis["findings"]:
            parts.append("\n=== AUTOMATED PATTERN ANALYSIS ===")
            for f in analysis["findings"]:
                if f.get("severity") not in ("ok",):
                    parts.append(f"  [{f['severity'].upper()}] {f['finding']}")

    if freeze_frame and freeze_frame.get("data"):
        parts.append("\n=== FREEZE FRAME (at time of fault) ===")
        trigger = freeze_frame.get("trigger_dtc")
        if trigger:
            parts.append(f"  Triggered by: {trigger.get('code')} — {trigger.get('description','')}")
        for pid, d in freeze_frame["data"].items():
            if isinstance(d, dict) and d.get("value") is not None:
                parts.append(f"  {d.get('name', pid)}: {d['value']} {d.get('unit','')}")

    return "\n".join(parts)


# ─── AI-Powered Diagnostic Functions ─────────────────────────────────────────

DIAGNOSTIC_SYSTEM_PROMPT = """You are an expert automotive diagnostic technician with 20+ years of experience.
You have deep knowledge of OBD2 protocols (Modes 01-0A), sensor behavior, fuel trim analysis,
ignition systems, fuel systems, emissions systems, and vehicle-specific quirks for Toyota, Audi/VW,
Honda, Ford, and GM vehicles.

When analyzing diagnostic data:
1. Be specific and actionable — name the exact component to test/inspect
2. Order steps by likelihood and ease of access (easy tests first)
3. Quantify expected values — "fuel pressure should be 58-62 PSI" not just "check fuel pressure"
4. Flag safety-critical issues clearly
5. Distinguish between likely causes and possible causes
6. Note if a symptom pattern is vehicle-make specific

Output format: structured text with clear sections for Diagnosis, Root Cause, Severity, Steps, Parts."""

WORKFLOW_SYSTEM_PROMPT = """You are an expert automotive diagnostic technician creating step-by-step repair workflows.
Generate concise, numbered diagnostic and repair procedures that:
- Start with the quickest/cheapest verification steps
- Include specific tool requirements
- Specify exact sensor readings and pass/fail criteria
- Include safety warnings where relevant
- Are suitable for both professional technicians and informed DIYers
Keep workflows under 12 steps. Use plain language."""


def build_ai_diagnosis_prompt(context: str, question: str = None) -> str:
    """Build a complete prompt for the AI diagnostic model."""
    base = f"{context}\n\n"
    if question:
        base += f"Technician question: {question}\n\n"
    base += (
        "Provide:\n"
        "1. PRIMARY DIAGNOSIS: Most likely root cause with reasoning\n"
        "2. SEVERITY: Critical/High/Medium/Low + explanation\n"
        "3. DIAGNOSTIC STEPS: Ordered list of verification steps with expected values\n"
        "4. PARTS TO INSPECT: Specific components to check\n"
        "5. REPAIR RECOMMENDATION: What to fix and estimated difficulty\n"
    )
    return base


def run_ai_diagnosis(context: str, question: str = None,
                     session_id: str = "diag_engine",
                     use_openai: bool = False) -> dict:
    """
    Run AI diagnosis using the diagnostic context. 
    Prefers OpenAI if configured and use_openai=True; otherwise falls back to Ollama.
    """
    from ai.ollama_client import ChatSession, OllamaClient, OpenAIFallback

    prompt = build_ai_diagnosis_prompt(context, question)
    ollama = OllamaClient()
    openai = OpenAIFallback()

    # Use OpenAI if explicitly requested and available (much better for diagnostics)
    if use_openai and openai.is_available():
        logger.info("Using OpenAI (GPT-4) for diagnostic reasoning")
        openai.model = Config.OPENAI_MODEL  # e.g. gpt-4o or gpt-4o-mini
        messages = [
            {"role": "system", "content": DIAGNOSTIC_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
        result = openai.chat(messages, max_tokens=2048, temperature=0.3)
    elif ollama.is_available():
        logger.info("Using Ollama (Qwen) for diagnostic reasoning")
        messages = [{"role": "user", "content": prompt}]
        result = ollama.chat(messages, system=DIAGNOSTIC_SYSTEM_PROMPT,
                              max_tokens=1536, temperature=0.4)
    else:
        return {"content": None, "error": "No AI backend available (Ollama offline, no OpenAI key)"}

    return result


def run_ai_workflow(task_description: str, context: str = "") -> dict:
    """Generate a step-by-step diagnostic/repair workflow using AI."""
    from ai.ollama_client import OllamaClient, OpenAIFallback

    prompt = f"Task: {task_description}\n"
    if context:
        prompt += f"Context: {context}\n"
    prompt += "\nGenerate a numbered step-by-step diagnostic/repair workflow."

    ollama = OllamaClient()
    openai = OpenAIFallback()

    if openai.is_available():
        messages = [
            {"role": "system", "content": WORKFLOW_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
        return openai.chat(messages, max_tokens=1024, temperature=0.3)
    elif ollama.is_available():
        messages = [{"role": "user", "content": prompt}]
        return ollama.chat(messages, system=WORKFLOW_SYSTEM_PROMPT,
                           max_tokens=1024, temperature=0.3)
    return {"content": None, "error": "No AI backend available"}


def estimate_dtc_severity(dtcs: list) -> str:
    """Quick heuristic severity estimate for a list of DTCs without AI."""
    if not dtcs:
        return "ok"
    severities = [d.get("severity", "medium") for d in dtcs]
    if "high" in severities:
        return "high"
    if "medium" in severities:
        return "medium"
    return "low"
