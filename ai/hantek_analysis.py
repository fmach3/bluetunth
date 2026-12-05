"""
ai/hantek_analysis.py
AI-powered waveform analysis: correlates Hantek 1008 scope readings with OBD2 live data
to produce automotive-grade diagnostic insights. Works with Ollama (Qwen) or OpenAI.
"""
import logging
from typing import Dict, Optional, List, Any

logger = logging.getLogger("bluetunth.ai.hantek_analysis")

# ── Automotive Waveform Thresholds ────────────────────────────────────────────

# Injector pulse (inductive kick ~60-80V, on-time ~2-15ms at idle)
INJECTOR_PK_MIN_V   = 40.0    # minimum expected peak during inductive kick
INJECTOR_IDLE_FREQ  = (10, 20) # Hz range at idle (500-1200 RPM)

# Alternator ripple (AC component on DC supply, measured at battery)
ALT_RIPPLE_OK_MV    = 50      # mV pk-pk — below this = healthy alternator
ALT_RIPPLE_WARN_MV  = 150     # above this = suspect diode failure
ALT_RIPPLE_FAIL_MV  = 300     # above this = definite diode failure

# O2 sensor waveform (upstream, narrowband)
O2_SWITCH_FREQ_MIN  = 0.5     # Hz — slower than this = lazy sensor
O2_SWITCH_FREQ_OK   = (0.5, 3.0)

# Ignition primary coil (dwell + collapse spike ~200-400V at primary, scaled)
IGN_PRIMARY_DWELL_V = (4.0, 13.0)   # battery voltage during dwell
IGN_COLLAPSE_MIN_V  = 50.0           # minimum collapse spike (at primary)

# CKP/CMP sensor (reluctor wheel pickup, ~5V digital or AC sine)
CKP_MIN_V = 0.5    # below this = possible sensor/circuit fault

# MAP sensor (typical 0-5V ratiometric)
MAP_IDLE_V = (0.5, 2.0)   # expected voltage at idle

# MAF (frequency-type: Bosch 0-12kHz; voltage-type: 0-5V)
MAF_VOLTAGE_IDLE = (0.8, 1.5)


# ── Pattern Analyzers ─────────────────────────────────────────────────────────

def analyze_channel_automotive(ch_summary: dict, assignment: str) -> dict:
    """
    Analyze a single channel summary against its assigned automotive signal type.
    Returns a findings dict with severity, signal, and recommendations.
    """
    label    = ch_summary.get("label", f"CH{ch_summary.get('channel', '?')}")
    pk_pk    = ch_summary.get("pk_pk_v", 0)
    mean_v   = ch_summary.get("mean_v", 0)
    min_v    = ch_summary.get("min_v", 0)
    max_v    = ch_summary.get("max_v", 0)
    freq_hz  = ch_summary.get("freq_hz")

    findings = {
        "channel": label,
        "assignment": assignment,
        "severity": "ok",
        "observations": [],
        "likely_faults": [],
        "next_steps": [],
    }

    a = assignment.lower()

    if "injector" in a:
        if pk_pk < 20.0:
            findings["severity"] = "high"
            findings["observations"].append(f"No injector inductive kick detected (pk-pk {pk_pk:.1f}V, expected >40V)")
            findings["likely_faults"] = ["Open injector winding", "Broken injector wire", "ECU driver failure"]
            findings["next_steps"] = ["Check injector resistance (spec: 12-16 ohm port, 0.5-3 ohm DI)",
                                       "Verify power and ground at injector connector",
                                       "Compare with known-good cylinder"]
        elif pk_pk < INJECTOR_PK_MIN_V:
            findings["severity"] = "medium"
            findings["observations"].append(f"Injector kick low ({pk_pk:.1f}V) — may indicate high resistance or weak driver")
            findings["next_steps"] = ["Check injector wiring for high resistance", "Test ECU driver output"]
        else:
            findings["observations"].append(f"Injector waveform normal (pk-pk {pk_pk:.1f}V)")
        if freq_hz:
            if freq_hz < INJECTOR_IDLE_FREQ[0]:
                findings["observations"].append(f"Injector frequency low ({freq_hz}Hz) — low RPM or misfiring cylinder")
            elif freq_hz > INJECTOR_IDLE_FREQ[1] * 2:
                findings["observations"].append(f"Injector frequency high ({freq_hz}Hz) — high RPM capture")

    elif "alternator" in a or "charging" in a or "battery" in a:
        ripple_mv = pk_pk * 1000
        if ripple_mv < ALT_RIPPLE_OK_MV:
            findings["observations"].append(f"Alternator ripple excellent ({ripple_mv:.0f}mV pk-pk)")
        elif ripple_mv < ALT_RIPPLE_WARN_MV:
            findings["severity"] = "low"
            findings["observations"].append(f"Alternator ripple slightly elevated ({ripple_mv:.0f}mV) — monitor diodes")
        elif ripple_mv < ALT_RIPPLE_FAIL_MV:
            findings["severity"] = "medium"
            findings["observations"].append(f"Alternator ripple high ({ripple_mv:.0f}mV) — diode failure likely")
            findings["likely_faults"] = ["1-2 failed rectifier diodes", "Worn brushes affecting regulation"]
            findings["next_steps"] = ["Load test alternator at 2000 RPM", "Check diode pack with meter"]
        else:
            findings["severity"] = "high"
            findings["observations"].append(f"Alternator ripple critical ({ripple_mv:.0f}mV) — multiple diode failures")
            findings["likely_faults"] = ["Multiple failed diodes", "Complete rectifier failure"]
            findings["next_steps"] = ["Replace alternator", "Check battery for damage from ripple"]
        if mean_v < 12.5:
            findings["severity"] = max(findings["severity"], "medium") if findings["severity"] != "high" else "high"
            findings["observations"].append(f"Mean charging voltage low ({mean_v:.2f}V) — alternator undercharging")
        elif mean_v > 15.0:
            findings["severity"] = "high"
            findings["observations"].append(f"Charging voltage too high ({mean_v:.2f}V) — regulator failure")
            findings["next_steps"].insert(0, "Stop engine — overvoltage can damage ECU and battery")

    elif "o2" in a or "oxygen" in a or "lambda" in a:
        if freq_hz is not None:
            if freq_hz < O2_SWITCH_FREQ_MIN:
                findings["severity"] = "medium"
                findings["observations"].append(f"O2 sensor switching slowly ({freq_hz}Hz) — lazy/contaminated sensor")
                findings["likely_faults"] = ["Aging O2 sensor", "Coolant contamination", "Silicon poisoning"]
                findings["next_steps"] = ["Compare with new sensor switching rate (>1Hz warm)",
                                           "Check coolant for combustion gases (block test)"]
            else:
                findings["observations"].append(f"O2 sensor switching normally ({freq_hz}Hz)")
        if pk_pk < 0.4:
            findings["severity"] = "medium"
            findings["observations"].append(f"O2 voltage swing narrow ({pk_pk:.2f}V) — sensor may be failing or engine lean")
        elif pk_pk > 0.85:
            findings["observations"].append(f"O2 voltage swing good ({pk_pk:.2f}V)")

    elif "ignition" in a or "coil" in a:
        if pk_pk < 5.0:
            findings["severity"] = "high"
            findings["observations"].append(f"No significant ignition signal ({pk_pk:.1f}V) — coil or trigger issue")
            findings["likely_faults"] = ["Failed ignition coil", "No trigger signal from ECU", "Open primary circuit"]
            findings["next_steps"] = ["Check coil primary resistance", "Verify crank signal at ECU", "Check fuse/relay"]
        elif max_v < IGN_COLLAPSE_MIN_V:
            findings["severity"] = "medium"
            findings["observations"].append(f"Ignition collapse spike low ({max_v:.0f}V) — weak coil or short in secondary")
            findings["next_steps"] = ["Check spark plug condition and gap", "Test coil secondary resistance"]
        else:
            findings["observations"].append(f"Ignition primary looks normal (peak {max_v:.0f}V)")

    elif "ckp" in a or "crankshaft" in a or "cmp" in a or "camshaft" in a:
        if pk_pk < CKP_MIN_V:
            findings["severity"] = "high"
            findings["observations"].append(f"CKP/CMP signal absent or very weak ({pk_pk:.3f}V)")
            findings["likely_faults"] = ["Failed sensor", "Damaged reluctor wheel", "Open circuit"]
            findings["next_steps"] = ["Check air gap (spec: 0.5-1.5mm)", "Test sensor resistance", "Inspect tone wheel"]
        else:
            findings["observations"].append(f"CKP/CMP signal present ({pk_pk:.2f}V pk-pk)")

    elif "map" in a:
        if not (MAP_IDLE_V[0] <= mean_v <= MAP_IDLE_V[1]):
            findings["severity"] = "medium"
            findings["observations"].append(f"MAP sensor voltage out of idle range ({mean_v:.2f}V, expect {MAP_IDLE_V[0]}-{MAP_IDLE_V[1]}V)")
            findings["likely_faults"] = ["MAP sensor failure", "Vacuum leak affecting reference", "Sensor contamination"]
            findings["next_steps"] = ["Check reference vacuum at sensor", "Test sensor with known vacuum source"]
        else:
            findings["observations"].append(f"MAP sensor voltage normal at idle ({mean_v:.2f}V)")

    else:
        # Generic signal analysis
        findings["observations"].append(
            f"Signal: mean={mean_v:.3f}V pk-pk={pk_pk:.3f}V" +
            (f" freq={freq_hz}Hz" if freq_hz else "")
        )

    return findings


def correlate_with_obd2(scope_findings: List[dict], obd2_snapshot: dict) -> List[dict]:
    """
    Cross-reference scope findings with OBD2 live data for corroborating evidence.
    Returns list of correlation notes to add to AI context.
    """
    correlations = []

    stft1 = _obd_val(obd2_snapshot, "0106")
    ltft1 = _obd_val(obd2_snapshot, "0107")
    volts = _obd_val(obd2_snapshot, "0142")
    rpm   = _obd_val(obd2_snapshot, "010C")

    for finding in scope_findings:
        assign = finding.get("assignment", "").lower()
        sev    = finding.get("severity", "ok")

        if sev == "ok":
            continue

        # Injector fault + lean fuel trim = consistent
        if "injector" in assign and stft1 is not None and stft1 > 10:
            correlations.append({
                "scope_channel": finding["channel"],
                "correlation": f"Injector anomaly + OBD2 STFT lean ({stft1:+.1f}%) — consistent with dead/weak injector causing lean trim",
                "confidence": "high",
            })

        # Alternator ripple + low charging voltage = consistent
        if ("alternator" in assign or "charging" in assign) and volts is not None:
            if volts < 13.0:
                correlations.append({
                    "scope_channel": finding["channel"],
                    "correlation": f"Charging ripple fault + OBD2 module voltage {volts:.1f}V — corroborates alternator failure",
                    "confidence": "high",
                })

        # O2 issue + fuel trim issue = sensor or mixture problem
        if ("o2" in assign or "lambda" in assign) and stft1 is not None:
            if abs(stft1 + (ltft1 or 0)) > 15:
                correlations.append({
                    "scope_channel": finding["channel"],
                    "correlation": f"O2 waveform anomaly + fuel trim deviation ({stft1:+.1f}% STFT) — could be sensor fault or real mixture issue",
                    "confidence": "medium",
                })

    return correlations


def _obd_val(snapshot: dict, pid: str) -> Optional[float]:
    entry = snapshot.get(pid)
    if not entry or not isinstance(entry, dict):
        return None
    return entry.get("value")


def build_scope_ai_context(scope_summary: Dict[int, dict],
                            channel_assignments: Dict[int, str],
                            obd2_snapshot: dict = None,
                            dtcs: list = None) -> str:
    """
    Build a rich context string for the AI model combining scope + OBD2 data.
    """
    parts = ["=== HANTEK 1008 OSCILLOSCOPE READINGS ==="]

    all_findings = []
    for ch_idx, ch_data in scope_summary.items():
        assignment = channel_assignments.get(ch_idx, "unassigned")
        if assignment == "unassigned":
            continue
        finding = analyze_channel_automotive(ch_data, assignment)
        all_findings.append(finding)
        label = ch_data.get("label", f"CH{ch_idx+1}")
        parts.append(
            f"  {label} [{assignment}]: mean={ch_data.get('mean_v',0):.3f}V "
            f"pk-pk={ch_data.get('pk_pk_v',0):.3f}V "
            f"freq={ch_data.get('freq_hz','N/A')}Hz "
            f"-> [{finding['severity'].upper()}] {'; '.join(finding['observations'])}"
        )

    if obd2_snapshot:
        parts.append("\n=== OBD2 LIVE DATA (correlated) ===")
        key_pids = [
            ("010C", "RPM"), ("0105", "Coolant C"), ("0106", "STFT B1 %"),
            ("0107", "LTFT B1 %"), ("0110", "MAF g/s"), ("0142", "Voltage V"),
            ("0114", "O2 B1S1 V"), ("0115", "O2 B1S2 V"),
        ]
        for pid, label in key_pids:
            entry = obd2_snapshot.get(pid)
            if entry and isinstance(entry, dict) and entry.get("value") is not None:
                parts.append(f"  {label}: {entry['value']} {entry.get('unit','')}")

        correlations = correlate_with_obd2(all_findings, obd2_snapshot)
        if correlations:
            parts.append("\n=== SCOPE + OBD2 CORRELATIONS ===")
            for c in correlations:
                parts.append(f"  [{c['confidence'].upper()}] {c['scope_channel']}: {c['correlation']}")

    if dtcs:
        parts.append("\n=== ACTIVE DTCs ===")
        for d in dtcs:
            parts.append(f"  {d.get('code')} — {d.get('description')} [{d.get('severity')}]")

    return "\n".join(parts)


SCOPE_SYSTEM_PROMPT = """You are an expert automotive oscilloscope technician and diagnostic engineer.
You interpret waveform data from a Hantek 1008 8-channel USB oscilloscope correlated with OBD2 live data.

When analyzing scope data:
1. Reference specific voltage levels, frequencies, and timing relationships
2. Distinguish sensor signal faults from mechanical faults
3. Cross-reference OBD2 live data to confirm or rule out causes
4. Identify which cylinder or bank is affected when possible
5. Recommend the next scope test if the current data is inconclusive
6. Note if signal shape (not just amplitude) is important for diagnosis

Be specific: name the exact test, the expected waveform, and the pass/fail criteria."""


def run_scope_ai_analysis(scope_summary: Dict[int, dict],
                           channel_assignments: Dict[int, str],
                           obd2_snapshot: dict = None,
                           dtcs: list = None,
                           question: str = None) -> dict:
    """
    Run AI analysis on scope + OBD2 combined data.
    Returns dict with content, error.
    """
    from ai.ollama_client import OllamaClient, OpenAIFallback
    from config import Config

    context = build_scope_ai_context(scope_summary, channel_assignments, obd2_snapshot, dtcs)

    prompt = context + "\n\n"
    if question:
        prompt += f"Technician question: {question}\n\n"
    prompt += (
        "Provide:\n"
        "1. WAVEFORM DIAGNOSIS: What each anomalous signal indicates\n"
        "2. ROOT CAUSE: Most likely underlying fault\n"
        "3. CONFIRMING EVIDENCE: How scope + OBD2 data agree or conflict\n"
        "4. NEXT TESTS: What to measure next on the scope\n"
        "5. REPAIR: Specific component and action\n"
    )

    ollama = OllamaClient()
    openai = OpenAIFallback()

    if openai.is_available():
        logger.info("Scope analysis: using OpenAI")
        messages = [
            {"role": "system", "content": SCOPE_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
        return openai.chat(messages, max_tokens=2048, temperature=0.3)
    elif ollama.is_available():
        logger.info("Scope analysis: using Ollama/Qwen")
        messages = [{"role": "user", "content": prompt}]
        return ollama.chat(messages, system=SCOPE_SYSTEM_PROMPT, max_tokens=1536, temperature=0.4)

    return {"content": None, "error": "No AI backend available"}
