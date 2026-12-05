"""
Toyota 2AZ-FE (2.4L 4-cyl, 2006 Camry/RAV4/Solara/Scion) 
Electrical-Cause Rich Fuel Trim Diagnostic Engine

Targets:
  - Rich STFT/LTFT caused by water intrusion in engine harness
  - Faulty engine ground paths causing sensor reference voltage errors
  - Specific to the 2006 4-cylinder 2.4L 2AZ-FE
"""

import logging
from typing import Optional, Dict, List, Any

logger = logging.getLogger("bluetunth.ai.toyota_2azfe")

# ─── 2AZ-FE Specific Thresholds ──────────────────────────────────────────────
# The 2AZ-FE is a SINGLE-BANK engine (inline 4). No Bank 2.
# All fuel trim focus is on Bank 1 only.

RICH_THRESHOLD_MILD    = -5.0   # % LTFT — mild enrichment
RICH_THRESHOLD_MOD     = -10.0  # % LTFT — moderate (likely electrical)
RICH_THRESHOLD_SEVERE  = -18.0  # % LTFT — severe (likely flooding/injector)

# ECT sensor ground-fault signature: coolant reads implausibly low or high
ECT_GROUND_FAULT_COLD  = -20.0  # °C — reads colder than ambient
ECT_GROUND_FAULT_HOT   = 140.0  # °C — reads hotter than reality when warmed

# MAF sensor: 2AZ-FE at idle should be ~3.0–6.0 g/s fully warm
# If a ground is bad, MAF reads HIGH (more air = ECU adds MORE fuel = rich)
# If water in harness shorts MAF signal, can read high or erratically
MAF_IDLE_NORMAL_LO = 2.5
MAF_IDLE_NORMAL_HI = 7.0
MAF_GROUND_FAULT_HI = 10.0  # suspiciously high at idle = over-reading

# O2 sensor: if ground is compromised, O2 may stick HIGH (rich signal) biasing fuel trims
O2_STUCK_RICH = 0.80  # V — if B1S1 stays above this = rich bias or ground issue
O2_STUCK_LEAN = 0.15  # V — if B1S1 stays below this = lean bias or open circuit

# Battery/charging: bad grounds often show as low or noisy voltage
VOLTAGE_BAD_GROUND_SIGN = 13.5  # V — below this with engine running = ground suspect

# IAT sensor: if reading implausibly — can indicate harness water intrusion
IAT_IMPLAUSIBLY_COLD = -10.0   # °C when ambient is warm
IAT_IMPLAUSIBLY_HOT  = 80.0    # °C at idle cold start


# ─── Known 2AZ-FE Electrical Trouble Spots ───────────────────────────────────

HARNESS_TROUBLE_SPOTS = [
    {
        "location": "Driver-side firewall grommet (engine harness pass-through)",
        "issue": "Grommet cracks or is not seated; water wicks into main engine harness",
        "sensors_affected": ["MAF", "ECT", "IAT", "TPS", "O2 upstream"],
        "symptom": "Multiple sensor fluctuations, rich trims, P0XXX codes change or clear themselves",
        "test": "With engine off, shine flashlight into grommet area. Look for discoloration, moisture, or salt deposits on harness wrap",
    },
    {
        "location": "ECT (coolant temp sensor) connector — rear of head, passenger side",
        "issue": "2AZ-FE ECT connector is exposed to coolant drips from upper hose; corrodes",
        "sensors_affected": ["ECT", "indirectly IAT via shared 5V ref"],
        "symptom": "Erratic coolant temp readings, engine stays rich during warm-up, rich trims cure themselves when engine cools",
        "test": "Wiggle ECT connector with engine at idle. Watch coolant temp PID in real-time — a bad connection will show a spike. Unplug and inspect pins for green oxide.",
    },
    {
        "location": "MAF sensor connector and housing",
        "issue": "Condensation inside airbox travels up intake tube to MAF housing; water on hot-wire element causes over-reading",
        "sensors_affected": ["MAF"],
        "symptom": "MAF reads 10+ g/s at idle, STFT goes strongly negative immediately at start",
        "test": "At idle, watch MAF g/s live. Normal 2AZ-FE idle: 3–6 g/s. Disconnect MAF — ECU defaults to MAP/TPS table. If rich condition improves = MAF over-reading. Check inside airbox for standing water.",
    },
    {
        "location": "Engine block ground strap (battery negative to block)",
        "issue": "2006 Camry/RAV4 block ground strap corrodes at block-side eyelet; high-resistance ground causes all sensor reference voltages to float",
        "sensors_affected": ["All analog sensors: MAF, ECT, IAT, TPS, MAP, O2"],
        "symptom": "Sensors all slightly off, rich trims, electrical gremlins (radio reset, gauges erratic), alternator whine in stereo",
        "test": "Measure resistance from battery negative post to bare metal on engine block. Should be <0.1 Ohm. >0.5 Ohm = clean/replace ground strap eyelet.",
    },
    {
        "location": "Chassis/body ground strap (battery negative to body)",
        "issue": "The 2AZ-FE ECU ground returns through body, not exclusively block. Corroded body ground corrupts ECU sensor signal return",
        "sensors_affected": ["ECU reference ground", "O2 heater circuit"],
        "symptom": "O2 readiness monitor incomplete, rich trims only at certain loads, intermittent P0135/P0141 (O2 heater)",
        "test": "Measure from battery negative to chassis rail near ECU location (under glove box for Camry/under seat RAV4). Should be <0.1 Ohm.",
    },
    {
        "location": "EVAP purge solenoid and harness (intake manifold area)",
        "issue": "Purge solenoid stuck open or harness chafed against hot manifold causes excessive fuel vapor delivery",
        "sensors_affected": ["Fuel trim indirectly"],
        "symptom": "Rich trims worse during light throttle cruise; improves at idle with engine hot; P0441 or P0446 may be present",
        "test": "Disconnect EVAP purge solenoid vacuum hose at intake manifold port. Plug the port. Recheck fuel trims. If rich condition improves = purge valve stuck open.",
    },
    {
        "location": "Upstream O2 sensor connector (pre-cat, firewall side on 2AZ-FE)",
        "issue": "The 4-wire O2 sensor connector sits near engine block and collects moisture; pin 3 (signal ground) corrodes causing rich bias",
        "sensors_affected": ["O2 B1S1 (upstream)"],
        "symptom": "O2 voltage stuck HIGH (>0.8V), STFT goes negative immediately, LTFT builds negative over days",
        "test": "Unplug O2 sensor. Measure resistance from O2 signal ground pin to battery negative. Should be <1 Ohm. Check connector for green/white corrosion.",
    },
]

# ─── Diagnostic Test Procedures ──────────────────────────────────────────────

ELECTRICAL_TESTS = [
    {
        "id": "ground_resistance",
        "name": "Ground Resistance Test (Block + Body)",
        "tool": "Digital multimeter, Ohms setting",
        "steps": [
            "Engine OFF, key OUT",
            "Set multimeter to Ohms (200 Ohm scale)",
            "Probe 1 on battery NEGATIVE terminal post",
            "Probe 2 on bare metal of ENGINE BLOCK (not painted, not bolt head — use a wire brush spot)",
            "Record reading — PASS: <0.1Ω | WARN: 0.1–0.5Ω | FAIL: >0.5Ω",
            "Move probe 2 to chassis rail near ECU/firewall",
            "Record reading — same criteria",
            "If either fails: clean/replace ground strap, retest",
        ],
        "expected_pass": "Both measurements <0.1 Ohm",
        "expected_fail_sign": "High reading with rich trims = ground is the primary cause",
    },
    {
        "id": "maf_disconnect_test",
        "name": "MAF Disconnect Fuel Trim Test",
        "tool": "OBD2 scanner (live data), hands",
        "steps": [
            "Engine at operating temperature (coolant 80°C+), at idle",
            "Note current STFT B1 and LTFT B1 values",
            "Disconnect MAF sensor electrical connector",
            "Engine should continue to run (ECU uses fallback map)",
            "Watch STFT B1: if it moves POSITIVE (toward 0 or above) = MAF was over-reading = RICH CAUSE FOUND",
            "Watch STFT B1: if it moves MORE negative = MAF was not the cause",
            "Reconnect MAF",
        ],
        "expected_pass": "STFT improves (goes toward 0%) after disconnect = MAF over-reading confirmed",
        "note": "2AZ-FE uses a hot-wire MAF. Water contamination causes over-reading. A rich trim cured by disconnect = MAF issue.",
    },
    {
        "id": "ect_wiggle_test",
        "name": "ECT Connector Wiggle Test",
        "tool": "OBD2 scanner live data, hands",
        "steps": [
            "Engine at operating temp, idle",
            "Watch ECT (coolant temp) PID on live data",
            "Firmly grasp ECT connector (rear of head, near firewall on 2AZ-FE) and wiggle/push/pull",
            "Any spike, drop, or jitter in coolant temp reading = bad connection",
            "Also wiggle the main engine harness near the firewall grommet — same observation",
            "A temperature spike during wiggle causes ECU to think engine is cold = adds fuel = rich",
        ],
        "expected_fail_sign": "Coolant temp value changes during wiggle = connector or harness fault",
    },
    {
        "id": "o2_voltage_monitor",
        "name": "Upstream O2 Sensor Voltage Monitor",
        "tool": "OBD2 scanner (live data, 250ms refresh)",
        "steps": [
            "Engine fully warm, idle in Park/Neutral",
            "Watch O2 B1S1 voltage — should oscillate between 0.1V and 0.9V rapidly (5–8 times/10sec)",
            "If voltage is STUCK above 0.7V continuously = sensor sending rich signal = possible ground fault or failed sensor",
            "If voltage is stuck LOW (<0.2V) = lean signal = different issue (vacuum leak, sensor dead)",
            "With engine idling, watch STFT vs O2 voltage: if O2 stuck rich AND STFT negative = O2 telling ECU to cut fuel = fuel trim is correct response to a faulty O2 reading",
        ],
        "expected_pass": "O2 B1S1 oscillates actively between 0.1–0.9V",
        "expected_fail_sign": "Sustained >0.8V with STFT <-5% = O2 or its ground is the primary cause",
    },
    {
        "id": "voltage_drop_running",
        "name": "System Voltage + Alternator Drop Test",
        "tool": "Multimeter or OBD2 PID 0142",
        "steps": [
            "Engine running, warm, all accessories ON (AC, headlights, blower max)",
            "Read system voltage from OBD2 PID 0142 OR from battery terminals",
            "NORMAL: 13.8–14.7V | LOW: <13.5V (charging fault or high-resistance ground)",
            "LOW voltage with rich trims: all sensors share the same 5V reference generated from battery voltage — low or noisy supply distorts all analog sensors simultaneously",
            "Turn off all accessories and recheck: if voltage rises above 13.8V = alternator is OK, ground/draw is the issue",
        ],
        "expected_pass": ">13.8V with accessories on",
    },
    {
        "id": "harness_visual_inspection",
        "name": "Engine Harness Water Intrusion Visual",
        "tool": "Flashlight, mirror, compressed air",
        "steps": [
            "Engine OFF, cool",
            "Locate main engine harness where it passes through firewall grommet (driver side on 2006 Camry; similar on RAV4)",
            "Inspect grommet: cracks, gaps, not fully seated = water path",
            "Trace harness toward rear of engine — look for white salt deposits on black harness tape = dried water trail",
            "Inspect ECT connector (rear of cylinder head): green/white corrosion on pins",
            "Inspect MAF connector: push pins with jeweler's screwdriver to test tension; corroded pins have reduced spring tension",
            "Inspect upstream O2 sensor connector (4-pin, firewall side): corrosion on any pin",
            "Blow compressed air into suspected connectors to dislodge moisture before cleaning",
        ],
    },
    {
        "id": "evap_purge_isolation",
        "name": "EVAP Purge Valve Isolation",
        "tool": "Vacuum plugs, OBD2 scanner",
        "steps": [
            "Engine at operating temp, idle",
            "Note STFT and LTFT",
            "Locate EVAP purge solenoid — on intake manifold, has a vacuum hose to manifold and a hose to EVAP canister",
            "Disconnect the VACUUM hose at the INTAKE MANIFOLD port and plug the manifold port",
            "Watch STFT: if it moves toward 0 (less rich) = purge valve was delivering excess vapor = EVAP cause",
            "Also try: disconnect purge solenoid ELECTRICAL connector with hose still connected — if solenoid was leaking electrically (stuck open), this stops it",
        ],
        "expected_fail_sign": "Rich trims improve with purge hose disconnected = stuck purge valve",
    },
]

# ─── OBD2 PID Monitoring Plan for this Diagnosis ────────────────────────────

MONITORING_PIDS = {
    "0106": {"name": "STFT Bank 1", "unit": "%", "rich_threshold": -5, "watch": True},
    "0107": {"name": "LTFT Bank 1", "unit": "%", "rich_threshold": -5, "watch": True},
    "0105": {"name": "Coolant Temp", "unit": "°C", "watch": True},
    "010F": {"name": "Intake Air Temp", "unit": "°C", "watch": True},
    "0110": {"name": "MAF Flow Rate", "unit": "g/s", "idle_normal": [2.5, 7.0], "watch": True},
    "010B": {"name": "MAP Pressure", "unit": "kPa", "watch": True},
    "010C": {"name": "Engine RPM", "unit": "rpm", "watch": True},
    "0114": {"name": "O2 B1S1 Voltage", "unit": "V", "watch": True},
    "0115": {"name": "O2 B1S2 Voltage", "unit": "V", "watch": True},
    "010E": {"name": "Timing Advance", "unit": "°", "watch": True},
    "0142": {"name": "Control Module Voltage", "unit": "V", "watch": True},
    "010D": {"name": "Vehicle Speed", "unit": "km/h", "watch": True},
    "0111": {"name": "Throttle Position", "unit": "%", "watch": True},
}


# ─── Electrical Cause Scoring Engine ─────────────────────────────────────────

def score_electrical_cause(snapshot: Dict[str, Any]) -> dict:
    """
    Score the likelihood that the rich fuel trim on a 2AZ-FE is caused by
    an electrical fault (water/ground) vs a mechanical/fuel cause.
    
    Returns: {
        "electrical_score": 0-100,
        "mechanical_score": 0-100,
        "likely_cause": str,
        "evidence": list,
        "top_suspect": str
    }
    """
    electrical_score = 0
    mechanical_score = 0
    evidence = []

    def _v(pid):
        e = snapshot.get(pid)
        if not e or not isinstance(e, dict):
            return None
        return e.get("value")

    stft = _v("0106")
    ltft = _v("0107")
    coolant = _v("0105")
    iat = _v("010F")
    maf = _v("0110")
    o2_up = _v("0114")
    volts = _v("0142")
    timing = _v("010E")
    rpm = _v("010C")
    map_p = _v("010B")
    tps = _v("0111")

    combined_trim = (stft or 0) + (ltft or 0)

    # ── Electrical indicators ──

    # 1. MAF over-reading at idle — classic water-contaminated MAF
    if maf is not None and rpm is not None and rpm < 1200:
        if maf > MAF_GROUND_FAULT_HI:
            electrical_score += 35
            evidence.append({
                "type": "electrical",
                "weight": "HIGH",
                "sensor": "MAF",
                "detail": f"MAF reads {maf:.1f} g/s at idle ({rpm:.0f} rpm) — 2AZ-FE normal is 3–6 g/s. Over-reading strongly suggests water contamination or bad ground reference on MAF sensor.",
            })
        elif maf > MAF_IDLE_NORMAL_HI:
            electrical_score += 18
            evidence.append({
                "type": "electrical",
                "weight": "MEDIUM",
                "sensor": "MAF",
                "detail": f"MAF slightly elevated ({maf:.1f} g/s at idle) — marginal over-reading. Could be early-stage water contamination.",
            })

    # 2. O2 sensor stuck rich — ground or sensor fault
    if o2_up is not None:
        if o2_up > O2_STUCK_RICH:
            electrical_score += 30
            evidence.append({
                "type": "electrical",
                "weight": "HIGH",
                "sensor": "O2 B1S1",
                "detail": f"Upstream O2 reads {o2_up:.3f}V — sustained above 0.80V is a rich-biased signal. On the 2AZ-FE, the O2 signal ground connector corrodes easily. A floating ground causes O2 to output falsely high voltage, driving rich fuel trims.",
            })
        elif o2_up > 0.65:
            electrical_score += 12
            evidence.append({
                "type": "electrical",
                "weight": "LOW",
                "sensor": "O2 B1S1",
                "detail": f"O2 B1S1 ({o2_up:.3f}V) on the high side — monitor for sustained rich bias.",
            })

    # 3. Voltage below normal — high-resistance ground
    if volts is not None:
        if volts < 13.0:
            electrical_score += 25
            evidence.append({
                "type": "electrical",
                "weight": "HIGH",
                "sensor": "System Voltage",
                "detail": f"Control module voltage is {volts:.1f}V — significantly low with engine running. Corroded ground straps cause voltage drop. All sensor 5V references are derived from system voltage; a sagging supply corrupts analog readings across the board.",
            })
        elif volts < VOLTAGE_BAD_GROUND_SIGN:
            electrical_score += 12
            evidence.append({
                "type": "electrical",
                "weight": "MEDIUM",
                "sensor": "System Voltage",
                "detail": f"System voltage ({volts:.1f}V) marginally low. Combined with rich trims, inspect ground straps.",
            })

    # 4. ECT implausible readings
    if coolant is not None:
        if coolant < ECT_GROUND_FAULT_COLD and coolant > -40:
            electrical_score += 20
            evidence.append({
                "type": "electrical",
                "weight": "HIGH",
                "sensor": "ECT",
                "detail": f"Coolant temp reads {coolant}°C — implausibly cold. A corroded ECT connector on the 2AZ-FE causes high resistance = sensor appears cold = ECU adds extra fuel = rich trim.",
            })
        elif coolant is not None and iat is not None:
            if abs(coolant - iat) > 40 and coolant < iat:
                electrical_score += 15
                evidence.append({
                    "type": "electrical",
                    "weight": "MEDIUM",
                    "sensor": "ECT vs IAT",
                    "detail": f"Coolant ({coolant}°C) is much colder than IAT ({iat}°C) — possible ECT connector resistance issue or thermostat stuck open. Cold ECT reading causes rich fueling.",
                })

    # 5. IAT implausible
    if iat is not None and coolant is not None:
        if iat < IAT_IMPLAUSIBLY_COLD and coolant > 40:
            electrical_score += 15
            evidence.append({
                "type": "electrical",
                "weight": "MEDIUM",
                "sensor": "IAT",
                "detail": f"IAT reads {iat}°C but coolant is {coolant}°C — IAT implausibly cold for a warm engine. Suspect water in intake/MAF harness affecting IAT signal. A falsely cold IAT = ECU adds extra fuel.",
            })

    # 6. Timing not retarded (rules out knock protection from rich condition)
    if timing is not None and combined_trim < -8:
        if timing > 10:
            electrical_score += 8
            evidence.append({
                "type": "electrical",
                "weight": "LOW",
                "sensor": "Timing",
                "detail": f"Timing advance is {timing}° with rich trims — ECU is NOT seeing knock. Rich condition from sensor error rather than protection mode.",
            })

    # ── Mechanical indicators ──

    # Low MAP at idle = vacuum leak (lean not rich) — reduces electrical score confidence
    if map_p is not None and map_p < 25 and combined_trim < -5:
        mechanical_score += 10
        evidence.append({
            "type": "mechanical",
            "weight": "LOW",
            "sensor": "MAP",
            "detail": f"MAP low ({map_p} kPa) — could indicate vacuum source issue. Low MAP + rich trim is unusual (vacuum leaks cause lean). Consider EVAP purge stuck open.",
        })

    # If trims are severely rich and MAF is normal — suggests injectors or EVAP
    if maf is not None and MAF_IDLE_NORMAL_LO <= maf <= MAF_IDLE_NORMAL_HI and combined_trim < -15:
        mechanical_score += 25
        evidence.append({
            "type": "mechanical",
            "weight": "HIGH",
            "sensor": "Fuel Delivery",
            "detail": f"MAF normal ({maf:.1f} g/s) but trims severely rich ({combined_trim:.1f}%). ECU is cutting fuel correctly for excess fuel input — likely source is injectors (leaking), fuel pressure too high, or EVAP purge stuck open.",
        })

    # Normal voltage = electrical ground less suspect
    if volts is not None and volts > 13.8:
        mechanical_score += 10
        evidence.append({
            "type": "mechanical",
            "weight": "LOW",
            "sensor": "System Voltage",
            "detail": f"Voltage healthy ({volts:.1f}V) — reduces likelihood of ground-strap fault.",
        })

    # Determine top suspect
    top_suspect = "Unknown"
    if electrical_score >= 50:
        if maf is not None and maf > MAF_GROUND_FAULT_HI:
            top_suspect = "MAF sensor water contamination or MAF ground fault"
        elif o2_up is not None and o2_up > O2_STUCK_RICH:
            top_suspect = "Upstream O2 sensor ground/connector fault (pin 3 corrosion)"
        elif volts is not None and volts < 13.0:
            top_suspect = "Engine or chassis ground strap high resistance"
        elif coolant is not None and coolant < 0:
            top_suspect = "ECT sensor connector corrosion (rear of cylinder head)"
        else:
            top_suspect = "Water intrusion in engine harness — inspect firewall grommet and sensor connectors"
    elif mechanical_score >= electrical_score:
        top_suspect = "Mechanical fuel delivery issue — check EVAP purge valve, injectors, fuel pressure"
    else:
        top_suspect = "Insufficient data — run electrical tests with multimeter to confirm"

    total = electrical_score + mechanical_score or 1
    return {
        "electrical_score": min(electrical_score, 100),
        "mechanical_score": min(mechanical_score, 100),
        "electrical_pct": round(electrical_score * 100 / max(electrical_score + mechanical_score, 1)),
        "mechanical_pct": round(mechanical_score * 100 / max(electrical_score + mechanical_score, 1)),
        "likely_cause": "electrical" if electrical_score > mechanical_score else "mechanical",
        "confidence": "HIGH" if abs(electrical_score - mechanical_score) > 25 else "MEDIUM" if abs(electrical_score - mechanical_score) > 10 else "LOW",
        "evidence": evidence,
        "top_suspect": top_suspect,
    }


def get_ordered_test_plan(score_result: dict) -> list:
    """Return an ordered list of tests based on scoring results."""
    if score_result["electrical_score"] > 30:
        # Lead with quick electrical tests
        order = ["ground_resistance", "voltage_drop_running", "maf_disconnect_test",
                 "o2_voltage_monitor", "ect_wiggle_test", "harness_visual_inspection",
                 "evap_purge_isolation"]
    else:
        # Lead with EVAP/mechanical, then electrical
        order = ["evap_purge_isolation", "maf_disconnect_test", "o2_voltage_monitor",
                 "ground_resistance", "ect_wiggle_test", "harness_visual_inspection",
                 "voltage_drop_running"]

    test_map = {t["id"]: t for t in ELECTRICAL_TESTS}
    return [test_map[tid] for tid in order if tid in test_map]


def build_vehicle_context() -> dict:
    """Return 2AZ-FE engine context for display."""
    return {
        "engine": "2AZ-FE 2.4L DOHC 16V Inline-4",
        "displacement": "2362cc",
        "compression": "9.8:1",
        "fuel_system": "SFI (Sequential Fuel Injection)",
        "aspiration": "Naturally Aspirated",
        "banks": 1,
        "o2_sensors": "2 (B1S1 pre-cat, B1S2 post-cat)",
        "maf_type": "Hot-wire MAF (Karman vortex style on some variants)",
        "ect_location": "Rear of cylinder head, passenger side near thermostat housing",
        "o2_upstream_location": "Exhaust manifold, forward face, pre-catalytic converter",
        "ground_strap_primary": "Battery negative to engine block (driver side firewall area)",
        "ground_strap_secondary": "Engine block to chassis rail",
        "harness_grommet": "Driver-side firewall, main engine harness pass-through",
        "known_issues": [
            "Oil consumption (piston rings) — check for hydrocarbon fouling of O2 sensor",
            "VVT-i (Variable Valve Timing) oil pressure issues — can affect idle quality and trims at low RPM",
            "Coolant hose failure at rear of head near ECT — common coolant drip onto ECT connector",
            "Firewall harness grommet degradation on 2004–2008 models",
        ],
        "fuel_trim_normal": {"stft": [-5, 5], "ltft": [-5, 5], "combined_ok": 10},
        "idle_specs": {
            "rpm": "650–750 rpm in gear",
            "maf": "3.0–6.0 g/s",
            "map": "28–40 kPa",
            "timing": "8–14° BTDC at idle",
            "o2_switch_rate": "5–10 crosses per 10 seconds",
        }
    }
