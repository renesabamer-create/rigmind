"""
Orquestador de auditoría para el flujo del asistente personal:

    reporte de un lapso  ->  auditoría (IA + reglas)  ->  texto corregido
    + hallazgos con evidencia + completitud por operación + sugerencias

Principios:
  - El texto del usuario NUNCA se inyecta crudo en HTML (se escapa).
  - Solo se corrige lo que se puede demostrar (aritmética, fechas inválidas,
    unidades absurdas, tipeo inequívoco). Lo demás se sugiere.
  - No se inventan fechas ni datos: se señalan y se proponen opciones.
  - Ningún hallazgo sin evidencia (línea + cita) cuando es verificable.
"""

import html
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from src.engine.completeness import detect_ops, evaluate as evaluate_completeness
from src.engine.disciplines import get_discipline_profile
from src.engine.learning_memory import filter_findings_with_rules
from src.engine.period import (
    append_completion_markers,
    append_completion_markers_by_line,
    extract_paragraph_blocks,
    parse_period,
)
from src.engine.store import extract_well_state_from_text, get_well_state, upsert_well_state
from src.engine.text_rules import TYPO_RULES, VAGUE_PHRASES, normalize_field_contractions, spanish_residue
from src.engine.engineering_checks import (
    check_balanced_plug,
    check_decimal_commas,
    check_emi_tally,
    check_fill_up_balance,
    check_koomey,
    check_low_test_restart,
    check_megger_bands_thermal,
    check_plug_min_length,
    check_trip_speed_units,
)
from src.engine.time_breakdown import build_time_breakdown, check_pjsm_coherence

PROFILES_FILE = os.path.join(os.path.dirname(__file__), "..", "..", "data", "well_profiles.json")

SEV_ORDER = {"critical": 0, "warning": 1, "info": 2, "success": 3}


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def _line_of(text: str, needle: str) -> Optional[int]:
    if not needle:
        return None
    idx = text.find(needle)
    if idx < 0:
        return None
    return text.count("\n", 0, idx) + 1


def _quote(text: str, start: int, end: int, pad: int = 60) -> str:
    a = max(0, start - pad)
    b = min(len(text), end + pad)
    return _norm(text[a:b])


def _finding(agent: str, severity: str, badge: str, message: str,
             evidence_line: Optional[int] = None, evidence_quote: Optional[str] = None,
             standard: Optional[str] = None, suggestion: Optional[str] = None,
             op: Optional[str] = None, autofix: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    return {
        "agent": agent,
        "severity": severity,
        "badge": badge,
        "message": message,
        "evidence": ({"line": evidence_line, "quote": evidence_quote}
                     if evidence_line or evidence_quote else None),
        "standard": standard,
        "suggestion": suggestion,
        "op": op,
        "autofix": autofix,
    }


def _find_iter_line(text: str, pattern: re.Pattern, group: int = 0) -> List[Tuple[re.Match, int]]:
    out = []
    for m in pattern.finditer(text):
        out.append((m, text.count("\n", 0, m.start(group)) + 1))
    return out


def load_well_profile(well_name: str) -> Optional[Dict[str, Any]]:
    try:
        with open(PROFILES_FILE, "r", encoding="utf-8") as f:
            profiles = json.load(f)
    except Exception:
        return None
    key = re.sub(r"[^a-z0-9]", "", (well_name or "").lower())
    for name, prof in profiles.items():
        if re.sub(r"[^a-z0-9]", "", name.lower()) == key:
            return prof
    return None


def check_internal_consistency(text: str) -> List[Dict[str, Any]]:
    """
    Detecta contradicciones internas y confusiones físicas frecuentes dentro del mismo reporte:
    - 'torque' aplicado a vientos de torre / guy wires (debe ser pretensión en lb/klb).
    - Calibres distintos de alambre slickline en el mismo turno sin indicar cambio de unidad/alambre.
    - Densidades de fluido (ppg) distintas sin mencionar cambio de fluido, píldora o lechada.
    """
    out: List[Dict[str, Any]] = []
    if not text:
        return out

    # 1. Vientos de torre + torque (error de terminología física)
    guy_torque_rx = re.compile(
        r"(?:vientos?\s+(?:de\s+(?:la\s+)?torre|del\s+m[aá]stil)|guy\s*wires?|templadores?)[^.\n]{0,70}\btorque\b|\btorque\b[^.\n]{0,70}(?:vientos?\s+(?:de\s+(?:la\s+)?torre|del\s+m[aá]stil)|guy\s*wires?|templadores?)",
        re.IGNORECASE,
    )
    for m in guy_torque_rx.finditer(text):
        line = text.count("\n", 0, m.start()) + 1
        out.append(_finding(
            "rig-move", "warning", "⚠️ PRETENSIÓN VS TORQUE",
            "En vientos de torre / guy wires no se aplica 'torque' sino 'pretensión' (medida en lb o klb con dinamómetro).",
            evidence_line=line,
            evidence_quote=_quote(text, m.start(), m.end(), 30),
            standard="API RP 4G",
            suggestion="Reemplazar 'torque' por 'pretensión de vientos (lb/klb)' y registrar el valor medido. En inglés: 'guy wire pretension'.",
            op="RIG_MOVE",
        ))

    # 2. Calibres de alambre slickline contradictorios en el mismo reporte
    wire_gauges = sorted(set(re.findall(r"\b(0\.092|0\.108|0\.125|0\.140|0\.150|0\.160)\s*(?:\"|in|pulg)", text, re.IGNORECASE)))
    if len(wire_gauges) >= 2 and not re.search(r"cambi[oó]\s+(?:de\s+)?alambre|reel|carrete|segunda\s+unidad|unidad\s+2", text, re.IGNORECASE):
        out.append(_finding(
            "slickline", "warning", "⚠️ CONSISTENCIA: CALIBRES DE ALAMBRE",
            f"Se mencionan múltiples calibres de alambre ({', '.join(g + chr(34) for g in wire_gauges)}) en el mismo reporte sin indicar cambio de carrete o unidad.",
            standard="API Spec 9A / QA-QC",
            suggestion="Confirmar si hubo cambio de carrete/alambre o corregir el calibre equivocado.",
            op="SLICKLINE",
        ))

    # 3. Densidades de fluido (ppg) contradictorias sin cambio de fluido/cemento
    ppg_vals = sorted({float(v) for v in re.findall(r"\b(\d{1,2}\.\d{1,2})\s*ppg\b", text, re.IGNORECASE) if 7.0 <= float(v) <= 18.0})
    has_cement_or_pill = bool(re.search(r"cemento|lechada|slurry|p[ií]ldora|pill|cambi[oó]\s+de\s+fluido|desplaz[oó]|spacer|preflujo", text, re.IGNORECASE))
    if len(ppg_vals) >= 2 and not has_cement_or_pill and (max(ppg_vals) - min(ppg_vals) >= 0.3):
        out.append(_finding(
            "well-control", "warning", "⚠️ CONSISTENCIA: DENSIDAD DE FLUIDO",
            f"Se reportan distintas densidades ({', '.join(f'{v:g} ppg' for v in ppg_vals)}) sin mencionar cambio de fluido o píldora.",
            standard="Control de pozo / QA-QC",
            suggestion="Verificar la densidad real del fluido en el sistema o documentar el cambio de fluido/píldora.",
        ))

    return out


def check_esp_and_sensors(text: str, well_name: str = "") -> List[Dict[str, Any]]:
    """
    Validaciones deterministas para completamientos ESP, IEEE 43 y sensores Phoenix / TERO Assure:
    - DAR (60s/30s) >= 1.4
    - PI/IP (10m/1m) 2.0-4.0 (pierde validez si R_1min > 5 GΩ)
    - Balance trifásico F-F (A-B, B-C, C-A) <= 3%
    - CLP (Phoenix, mA) vs corriente de fuga Megger (µA)
    - PIP vs PD durante RIH con bomba apagada (PD <= PIP)
    - Hidrostática de referencia contra perfil de pozo (0.052 * ppg * TVD)
    """
    out: List[Dict[str, Any]] = []
    if not text:
        return out

    # 1. DAR (60s/30s) >= 1.4
    for m in re.finditer(r"\bdar\b\s*[:=]?\s*(\d+(?:\.\d+)?)", text, re.IGNORECASE):
        dar = float(m.group(1))
        if dar < 1.4:
            line = text.count("\n", 0, m.start()) + 1
            out.append(_finding(
                "esp", "warning", "🟠 DAR BAJO (IEEE 43)",
                f"DAR reportado = {dar:.2f} (< 1.40). Indica posible humedad o contaminación en el aislamiento.",
                evidence_line=line, evidence_quote=_quote(text, m.start(), m.end(), 25),
                standard="IEEE 43",
                suggestion="Verificar humedad, limpieza de empalmes/MLE y repetir lectura tras estabilización.",
                op="ESP",
            ))

    # 2. PI / IP (10m/1m)
    r_1min_gohm: Optional[float] = None
    m_r1 = re.search(r"r\s*1\s*min\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(g(?:ohm|Ω)|m(?:ohm|Ω))", text, re.IGNORECASE)
    if m_r1:
        val = float(m_r1.group(1))
        r_1min_gohm = val if m_r1.group(2).lower().startswith("g") else val / 1000.0

    for m in re.finditer(r"\b(?:pi|ip)\b\s*[:=]?\s*(\d+(?:\.\d+)?)", text, re.IGNORECASE):
        # Evitar falsos positivos como "IP 68"
        if re.search(r"\bip\s*6[5-8]\b", m.group(0), re.IGNORECASE):
            continue
        pi_val = float(m.group(1))
        line = text.count("\n", 0, m.start()) + 1
        if r_1min_gohm is not None and r_1min_gohm > 5.0:
            out.append(_finding(
                "esp", "info", "🔵 PI / IP REFERENCIAL (R1min > 5 GΩ)",
                f"PI/IP = {pi_val:.2f} con R_1min = {r_1min_gohm:.2f} GΩ (> 5 GΩ). Bajo IEEE 43, el PI pierde validez diagnóstica en aislamientos tan altos.",
                evidence_line=line, evidence_quote=_quote(text, m.start(), m.end(), 25),
                standard="IEEE 43",
                suggestion="Registrar PI como referencial y evaluar tendencia de aislamiento absoluto.",
                op="ESP",
            ))
        elif 0.1 < pi_val < 2.0:
            out.append(_finding(
                "esp", "warning", "🟠 PI / IP BAJO (IEEE 43)",
                f"PI/IP reportado = {pi_val:.2f} (rango bueno típico: 2.0–4.0).",
                evidence_line=line, evidence_quote=_quote(text, m.start(), m.end(), 25),
                standard="IEEE 43",
                suggestion="Verificar condición dieléctrica del cable/motor y temperatura de prueba.",
                op="ESP",
            ))

    # 3. Balance trifásico F-F (A-B, B-C, C-A)
    ab = re.search(r"\ba\s*[-/]\s*b\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:ohm|Ω|ohms?)?", text, re.IGNORECASE)
    bc = re.search(r"\bb\s*[-/]\s*c\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:ohm|Ω|ohms?)?", text, re.IGNORECASE)
    ca = re.search(r"\bc\s*[-/]\s*a\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:ohm|Ω|ohms?)?", text, re.IGNORECASE)
    if ab and bc and ca:
        vals = [float(ab.group(1)), float(bc.group(1)), float(ca.group(1))]
        avg = sum(vals) / 3.0
        if avg > 0:
            unbal = ((max(vals) - min(vals)) / avg) * 100.0
            if unbal > 3.0:
                out.append(_finding(
                    "esp", "warning", "🟠 DESBALANCE FASE-FASE (F-F)",
                    f"Lecturas F-F (A-B={vals[0]:g}, B-C={vals[1]:g}, C-A={vals[2]:g}) presentan desbalance de {unbal:.2f}% (> 3%).",
                    standard="IEEE 43 / API RP 11S",
                    suggestion="Revisar conexiones, empalme MLE, longitud del carrete conectado y repetir medición.",
                    op="ESP",
                ))

    # 4. CLP (Phoenix) en µA en vez de mA
    for m in re.finditer(r"\bclp\b[^.\n]{0,25}?(\d+(?:\.\d+)?)\s*(?:µa|ua|microamp)", text, re.IGNORECASE):
        line = text.count("\n", 0, m.start()) + 1
        out.append(_finding(
            "esp", "warning", "⚠️ UNIDAD CLP VS FUGA MEGGER",
            "CLP (Current Leakage Passive del sensor Phoenix) se reporta en mA; no debe confundirse con corriente de fuga Megger (µA).",
            evidence_line=line, evidence_quote=_quote(text, m.start(), m.end(), 20),
            standard="TERO Assure / Phoenix",
            suggestion="Confirmar si el valor corresponde a CLP en mA o a corriente de fuga Megger en µA.",
            op="ESP",
        ))

    # 5. PIP vs PD durante RIH (bomba apagada)
    m_pip = re.search(r"\bpip\b\s*[:=]?\s*(\d+(?:\.\d+)?)\s*psi", text, re.IGNORECASE)
    m_pd = re.search(r"\bpd\b\s*[:=]?\s*(\d+(?:\.\d+)?)\s*psi", text, re.IGNORECASE)
    is_rih_ctx = bool(re.search(r"\b(rih|bajando|bajada)\b", text, re.IGNORECASE))
    if m_pip and m_pd and is_rih_ctx:
        pip_psi = float(m_pip.group(1))
        pd_psi = float(m_pd.group(1))
        if pd_psi > pip_psi + 15.0:
            out.append(_finding(
                "esp", "warning", "🟠 PD > PIP EN BAJADA (RIH)",
                f"Durante RIH con bomba apagada se reporta PD = {pd_psi:g} psi > PIP = {pip_psi:g} psi. Revisar calibración o lectura de sensores.",
                standard="TERO Assure / Phoenix",
                suggestion="Validar contra presión hidrostática real (0.052 × ppg × TVD) y estado estático del pozo.",
                op="ESP",
            ))

    # 6. Hidrostática de referencia desde el perfil del pozo si existe fluid_ppg y tvd
    prof = load_well_profile(well_name) if well_name else None
    if prof and m_pip:
        ppg = prof.get("fluid_ppg")
        tvd = prof.get("tvd")
        if ppg and tvd:
            hydro = 0.052 * float(ppg) * float(tvd)
            pip_psi = float(m_pip.group(1))
            if pip_psi < 30.0 and hydro > 300.0 and is_rih_ctx:
                out.append(_finding(
                    "esp", "warning", "🟠 PIP CERCANA A ATMOSFÉRICA",
                    f"PIP = {pip_psi:g} psi parece muy baja frente a la hidrostática teórica (~{hydro:,.0f} psi para {ppg} ppg @ {tvd:,.0f} ft TVD).",
                    standard=f"Perfil de pozo {well_name} (calc.)",
                    suggestion="Confirmar que el sensor no esté en superficie o con comunicación perdida.",
                    op="ESP",
                ))

    return out


def check_terminology_and_structure(text: str) -> List[Dict[str, Any]]:
    """
    Detecta errores frecuentes de terminología y estructura QA/QC:
    - Rating de cabezal/árbol/BOP/THS en klb en lugar de kpsi.
    - Slickline 'longitud 1.75\"' que usualmente corresponde a F/N OD 1.750\".
    - Líneas/párrafos largos duplicados.
    - Saltos en numeración consecutiva de juntas (Joint #1 -> #3).
    """
    out: List[Dict[str, Any]] = []
    if not text:
        return out

    # 1. Rating de presión en klb en vez de kpsi
    rating_klb_rx = re.compile(
        r"\b(bop|cabezal|wellhead|[aá]rbol|x-?tree|ths|preventor(?:a|es)?)\b[^.\n]{0,40}\b(\d+(?:\.\d+)?)\s*klbs?\b",
        re.IGNORECASE,
    )
    for m in rating_klb_rx.finditer(text):
        line = text.count("\n", 0, m.start()) + 1
        out.append(_finding(
            "bop", "warning", "⚠️ RATING EN KLB (DEBE SER KPSI)",
            f"El rating de presión de {m.group(1)} aparece en «{m.group(2)} klb». La presión nominal siempre se expresa en psi o kpsi.",
            evidence_line=line, evidence_quote=_quote(text, m.start(), m.end(), 20),
            standard="API 6A / API 53",
            suggestion=f"Cambiar «{m.group(2)} klb» por «{m.group(2)} kpsi» si corresponde a rating de presión.",
        ))

    # 2. Slickline: 'longitud 1.75"' -> F/N OD 1.750"
    fn_rx = re.compile(r"\blongitud\s+(1\.(?:375|500|750|75|875|25))\s*(?:\"|in|pulg)", re.IGNORECASE)
    if re.search(r"slickline|l[ií]nea\s+de\s+acero|\bsl\b|fishing\s*neck|cuello\s+de\s+pesca", text, re.IGNORECASE):
        for m in fn_rx.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            out.append(_finding(
                "slickline", "info", "🔵 VERIFICAR F/N OD VS LONGITUD",
                f"En herramientas Slickline, «longitud {m.group(1)}\"» suele ser el diámetro externo del cuello de pesca (F/N OD), no la longitud total.",
                evidence_line=line, evidence_quote=_quote(text, m.start(), m.end(), 20),
                standard="API Spec 9A / IADC",
                suggestion=f"Si corresponde al cuello de pesca, escribir «F/N OD {float(m.group(1)):.3f}\"».",
                op="SLICKLINE",
            ))

    # 3. Líneas / párrafos duplicados
    seen_lines: Dict[str, int] = {}
    for idx, raw_line in enumerate(text.splitlines(), start=1):
        norm_l = re.sub(r"\s+", " ", raw_line.strip().lower())
        if len(norm_l) < 40:
            continue
        if norm_l in seen_lines:
            out.append(_finding(
                "style", "warning", "🟠 PÁRRAFO / LÍNEA DUPLICADA",
                f"La línea {idx} repite exactamente el texto de la línea {seen_lines[norm_l]}.",
                evidence_line=idx, evidence_quote=raw_line.strip()[:90],
                suggestion="Eliminar el texto duplicado antes de emitir el reporte.",
            ))
        else:
            seen_lines[norm_l] = idx

    # 4. Saltos en numeración consecutiva de juntas (Joint #1 -> #3)
    jt_nums = [int(m.group(1)) for m in re.finditer(r"\b(?:joint|junta)\s*#?\s*(\d{1,4})\b", text, re.IGNORECASE)]
    for prev, curr in zip(jt_nums, jt_nums[1:]):
        if curr > prev + 1 and curr - prev <= 20:
            out.append(_finding(
                "tally", "warning", "🟠 SALTO EN NUMERACIÓN DE JUNTAS",
                f"Se detecta un salto en secuencia de juntas: #{prev} → #{curr}.",
                standard="Control de tally / QA-QC",
                suggestion=f"Verificar si falta registrar la(s) junta(s) entre #{prev} y #{curr}.",
            ))
            break

    return out


def check_event_stop_timestamps(events: List[Any]) -> List[Dict[str, Any]]:
    """Detecta horas HH:MM citadas dentro del texto de un bloque que caen fuera de su rango From-To."""
    out: List[Dict[str, Any]] = []
    if not events:
        return out

    def _to_min(hhmm: str) -> Optional[int]:
        m = re.match(r"^(\d{1,2}):(\d{2})$", (hhmm or "").strip())
        if not m:
            return None
        h, mi = int(m.group(1)), int(m.group(2))
        if h == 24 and mi == 0:
            return 1440
        if 0 <= h <= 23 and 0 <= mi <= 59:
            return h * 60 + mi
        return None

    for ev in events:
        s_min = _to_min(getattr(ev, "start", ""))
        e_min = _to_min(getattr(ev, "end", ""))
        if s_min is None or e_min is None or e_min <= s_min:
            continue
        ev_text = getattr(ev, "text", "") or ""
        for m in re.finditer(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", ev_text):
            # Ignorar si coincide con los extremos propios del bloque
            ts = f"{int(m.group(1)):02d}:{m.group(2)}"
            t_min = int(m.group(1)) * 60 + int(m.group(2))
            if t_min < s_min - 1 or t_min > e_min + 1:
                out.append(_finding(
                    "chrono", "warning", "🟠 MARCA DE TIEMPO FUERA DEL BLOQUE",
                    f"En el bloque {ev.start}–{ev.end} se cita la hora {ts}, que queda fuera de ese intervalo.",
                    evidence_line=getattr(ev, "line_start", 0) + 1,
                    evidence_quote=_quote(ev_text, m.start(), m.end(), 25),
                    standard="Cronología IADC",
                    suggestion="Ajustar el bloque From–To o corregir la hora citada dentro del evento.",
                ))
                break
    return out


def check_buoyancy_context(text: str, well_name: str = "") -> List[Dict[str, Any]]:
    """Calcula el factor de flotación (BF = 1 - ppg/65.5) cuando se reporta densidad y hay viaje de tubería."""
    out: List[Dict[str, Any]] = []
    if not text or not re.search(r"\b(pooh|rih|puw|sow|viaje|tuber[ií]a)\b", text, re.IGNORECASE):
        return out
    ppg: Optional[float] = None
    m_ppg = re.search(r"\b(\d{1,2}\.\d{1,2})\s*ppg\b", text, re.IGNORECASE)
    if m_ppg:
        ppg = float(m_ppg.group(1))
    else:
        prof = load_well_profile(well_name) if well_name else None
        if prof and prof.get("fluid_ppg"):
            ppg = float(prof["fluid_ppg"])
    if ppg and 7.5 <= ppg <= 18.0:
        bf = 1.0 - (ppg / 65.5)
        out.append(_finding(
            "tally", "info", "🔵 FACTOR DE FLOTACIÓN (CALC.)",
            f"Para fluido de {ppg:.2f} ppg: BF = 1 - {ppg:.2f}/65.5 = {bf:.4f} (calc.).",
            standard="Mecánica de sarta / QA-QC",
            suggestion="Úselo para contrastar el peso boyante real (lb/ft × BF) frente a las lecturas PUW/SOW.",
        ))
    return out


# ---------------------------------------------------------------------------
# 1. Correcciones deterministas (solo lo demostrable)
# ---------------------------------------------------------------------------
def apply_typo_rules(text: str) -> Tuple[str, List[Dict[str, Any]]]:
    findings: List[Dict[str, Any]] = []
    out = text
    for pattern, repl, label in TYPO_RULES:
        rx = re.compile(pattern, re.IGNORECASE)
        m = rx.search(out)
        if not m:
            continue
        before = m.group(0)
        after = m.expand(repl) if "\\" in repl else repl
        out = rx.sub(repl, out)
        findings.append(_finding(
            "oilfield-editor", "info", f"🔵 TIPEO: {label.upper()}",
            f"Se normalizó «{_norm(before)}» → «{_norm(after)}».",
            evidence_line=_line_of(text, before),
            evidence_quote=_norm(before),
            suggestion="Revise que el término normalizado corresponda a lo que ocurrió en campo.",
        ))
    return out, findings


# ---------------------------------------------------------------------------
# 2. Verificaciones numéricas con evidencia
# ---------------------------------------------------------------------------
def check_cement_thickness(text: str) -> List[Dict[str, Any]]:
    out = []
    rx = re.compile(
        r"(\d{3,5}(?:\.\d+)?)\s*ft\s*(?:a|hasta|-)\s*(\d{3,5}(?:\.\d+)?)\s*ft"
        r"[^.\n]{0,40}?(\d{1,4}(?:\.\d+)?)\s*ft\s*(?:de\s+)?espesor",
        re.IGNORECASE,
    )
    for m, line in _find_iter_line(text, rx):
        d1, d2, stated = float(m.group(1)), float(m.group(2)), float(m.group(3))
        calc = abs(d1 - d2)
        if abs(calc - stated) <= 1.0:
            out.append(_finding(
                "cementing", "success", "🟢 ESPESOR DE TAPÓN CONSISTENTE",
                f"{d1:.0f} ft − {d2:.0f} ft = {calc:.0f} ft; el reporte dice {stated:.0f} ft. Coincide.",
                evidence_line=line, evidence_quote=_norm(m.group(0)),
                standard="Aritmética de tapón (NORSOK D-010 / API RP 96)",
            ))
        else:
            out.append(_finding(
                "cementing", "critical", "🔴 ERROR ARITMÉTICO EN ESPESOR DE TAPÓN",
                f"{d1:.0f} ft − {d2:.0f} ft = {calc:.0f} ft de espesor, pero el reporte indica {stated:.0f} ft. "
                f"Diferencia: {abs(calc - stated):.0f} ft.",
                evidence_line=line, evidence_quote=_norm(m.group(0)),
                standard="Aritmética de tapón (NORSOK D-010 / API RP 96)",
                suggestion=f"Escriba «{d1:.0f} ft a {d2:.0f} ft, {calc:.0f} ft de espesor».",
                op="CEMENT_PLUG",
                autofix={"old": m.group(0), "new": m.group(0).replace(
                    f"{stated:.0f} ft de espesor", f"{calc:.0f} ft de espesor")},
            ))
    return out


def check_tally_progress(text: str) -> List[Dict[str, Any]]:
    out = []
    frac = re.compile(r"\(?\s*(\d+)\s*/\s*(\d+)\s*(?:jtas?|juntas?|jts?)\s*\)?", re.IGNORECASE)
    pct = re.compile(r"avance\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%", re.IGNORECASE)
    for m, line in _find_iter_line(text, frac):
        cur, tot = int(m.group(1)), int(m.group(2))
        if tot <= 0 or cur > tot:
            out.append(_finding(
                "tally", "critical", "🔴 FRACCIÓN DE JUNTAS IMPOSIBLE",
                f"La fracción ({cur}/{tot} jtas) no es válida: no se pueden sacar más juntas que el total de la sarta.",
                evidence_line=line, evidence_quote=_norm(m.group(0)),
                standard="Tally / IADC DOR",
                suggestion="Confirme el total de juntas de la sarta y el acumulado real.",
                op="POOH",
            ))
            continue
        calc = round(100 * cur / tot, 1)
        window = text[max(0, m.start() - 200): m.end() + 200]
        mp = pct.search(window)
        if mp:
            stated = float(mp.group(1))
            if abs(stated - calc) > 1.0:
                out.append(_finding(
                    "tally", "critical", "🔴 ERROR ARITMÉTICO EN AVANCE",
                    f"({cur}/{tot} jtas) = {calc}%, pero el reporte indica {stated}%. Diferencia: {abs(stated - calc):.1f} puntos.",
                    evidence_line=line, evidence_quote=_norm(m.group(0)),
                    standard="Tally / IADC DOR",
                    suggestion=f"Corrija a «avance: {calc}%».",
                    op="POOH",
                    autofix={"old": mp.group(0), "new": f"avance: {calc}%"},
                ))
            else:
                out.append(_finding(
                    "tally", "success", "🟢 AVANCE DE JUNTAS VERIFICADO",
                    f"({cur}/{tot} jtas) = {calc}% y el reporte indica {stated}%. Consistente.",
                    evidence_line=line, evidence_quote=_norm(m.group(0)),
                    standard="Tally / IADC DOR", op="POOH",
                ))
    return out


def check_rig_move(text: str) -> List[Dict[str, Any]]:
    out = []
    rx = re.compile(
        r"r/m\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%\s*[\(\[]?\s*(\d+)\s*/\s*(\d+)\s*(?:cargas?|loads)?",
        re.IGNORECASE,
    )
    for m, line in _find_iter_line(text, rx):
        stated, cur, tot = float(m.group(1)), int(m.group(2)), int(m.group(3))
        if tot <= 0:
            continue
        calc = round(100 * cur / tot, 1)
        if abs(stated - calc) > 1.0:
            out.append(_finding(
                "rig-move", "critical", "🔴 ERROR ARITMÉTICO EN R/M (CARGAS VS %)",
                f"{cur}/{tot} cargas = {calc}%, pero el reporte indica {stated}%.",
                evidence_line=line, evidence_quote=_norm(m.group(0)),
                standard="Contrato de movilización (lump sum / day rate)",
                suggestion=f"Corrija a «R/M: {calc}% ({cur}/{tot} cargas)».",
                op="RIG_MOVE",
                autofix={"old": m.group(0), "new": f"R/M: {calc}% ({cur}/{tot} cargas)"},
            ))
    return out


def check_units(text: str) -> List[Dict[str, Any]]:
    out = []
    rx = re.compile(r"\b(\d{4,6})\s*klbs?\b", re.IGNORECASE)
    for m, line in _find_iter_line(text, rx):
        val = int(m.group(1))
        if val < 1000:
            continue
        klb = round(val / 1000.0, 1)
        out.append(_finding(
            "tally", "critical", "🔴 UNIDAD IMPOSIBLE EN PESO",
            f"{val:,} klb equivale a {val/1000:.1f} millones de libras (1 klb = 1,000 lb). "
            f"Lo que se reportó en el indicador son {val:,} lb = {klb} klb.",
            evidence_line=line, evidence_quote=_norm(m.group(0)),
            standard="Unidades de campo (1 klb = 1,000 lb)",
            suggestion=f"Escriba «{klb:.1f} klb ({val:,} lb)».",
            autofix={"old": m.group(0), "new": f"{klb:g} klb ({val:,} lb)"},
        ))
    return out


def check_pressure_tests(text: str) -> List[Dict[str, Any]]:
    out = []
    low = re.compile(r"en\s+baja[^.\n]{0,40}?(\d{2,4})\s*psi(?:\s*[x×]\s*(\d+)\s*min)?", re.IGNORECASE)
    for m, line in _find_iter_line(text, low):
        psi = int(m.group(1))
        minutes = int(m.group(2)) if m.group(2) else None
        if not (250 <= psi <= 350):
            out.append(_finding(
                "bop", "critical" if psi > 400 else "warning", "🟠 PRUEBA EN BAJA FUERA DE RANGO",
                f"La prueba en baja se reportó a {psi} psi; API 53 exige 250-350 psi. "
                f"Un valor alto no detecta fugas de elastómeros; uno bajo no es representativo.",
                evidence_line=line, evidence_quote=_norm(m.group(0)),
                standard="API Standard 53 (prueba en baja 250-350 psi)",
                suggestion="Reporte la presión real de la prueba en baja dentro de 250-350 psi.",
                op="BOP_TEST",
            ))
        if minutes is not None and minutes < 5:
            out.append(_finding(
                "bop", "critical", "🔴 TIEMPO DE PRUEBA INSUFICIENTE",
                f"La prueba se sostuvo {minutes} min; el mínimo de estabilización es 5 min (10 recomendado).",
                evidence_line=line, evidence_quote=_norm(m.group(0)),
                standard="API Standard 53",
                suggestion="Registre el tiempo estabilizado real (mínimo 5 min).",
                op="BOP_TEST",
            ))
    return out


def check_dates(text: str) -> List[Dict[str, Any]]:
    out = []
    rx = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b")
    days_in_month = {1: 31, 2: 29, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}
    for m, line in _find_iter_line(text, rx):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        problem = None
        if not (1 <= mo <= 12):
            problem = f"el mes {mo} no existe"
        elif not (1 <= d <= days_in_month[mo]):
            problem = f"el mes {mo} tiene {days_in_month[mo]} días"
        if problem:
            out.append(_finding(
                "chrono", "critical", "🔴 FECHA INEXISTENTE",
                f"La fecha {m.group(0)} no existe: {problem}. No se corrige automáticamente porque "
                f"cambiar la fecha de un reporte altera el corte de facturación.",
                evidence_line=line, evidence_quote=_norm(m.group(0)),
                standard="Calendario / corte de facturación",
                suggestion="Confirme la fecha real con el taladro y corríjala manualmente.",
            ))
    return out


def check_pull_test_weights(text: str) -> List[Dict[str, Any]]:
    """
    Valida coherencia física de pesos en pull test:
    - Por punto: PUW (arriba/up) >= SW (neutro/static) >= SOW (abajo/down).
    - Serie multi-profundidad (formato largo o compacto `3,000 ft: 270 / 180 / 140 lb`):
      1. Pendiente de peso neutro (lb / 1,000 ft) sospechosamente baja (< 22 lb/1,000 ft en >= 2,000 ft).
      2. Caída puntual de SOW (>= 20 lb) al bajar de profundidad (fricción / dogleg / restricción).
    """
    out: List[Dict[str, Any]] = []
    rx_puw = re.compile(r"\b(?:arriba|up|puw|pick-?up(?:\s+weight)?)\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*(k?lbs?|lb)?\b", re.I)
    rx_sw = re.compile(r"\b(?:neutro|static|sw|neutral(?:\s+string\s+weight)?)\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*(k?lbs?|lb)?\b", re.I)
    rx_sow = re.compile(r"\b(?:abajo|down|sow|slack-?off(?:\s+weight)?)\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*(k?lbs?|lb)?\b", re.I)
    rx_depth = re.compile(r"(\d{1,2}[,\s]?\d{3}|\d{3,5})(?:\.\d+)?\s*ft\b", re.I)
    rx_compact = re.compile(
        r"(\d{1,2}[,\s]?\d{3}|\d{3,5})(?:\.\d+)?\s*ft(?:\s*MD)?\s*[:\-–]\s*(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)\s*(k?lbs?|lb)?\b",
        re.I,
    )

    def _to_lb_val(raw_val: str, unit_raw: Optional[str]) -> float:
        val = float(raw_val.replace(",", ""))
        unit = (unit_raw or "lb").lower()
        return val * 1000.0 if unit.startswith("k") else val

    def _to_lb(m: Optional[re.Match]) -> Optional[float]:
        return _to_lb_val(m.group(1), m.group(2)) if m else None

    def _to_depth(raw_d: str) -> float:
        return float(re.sub(r"[,\s]", "", raw_d))

    series: List[Tuple[float, Optional[float], Optional[float], Optional[float], int]] = []

    for idx, line in enumerate(text.splitlines(), 1):
        puw: Optional[float] = None
        sw: Optional[float] = None
        sow: Optional[float] = None
        depth_ft: Optional[float] = None

        cm = rx_compact.search(line)
        if cm:
            depth_ft = _to_depth(cm.group(1))
            unit = cm.group(5) or "lb"
            puw = _to_lb_val(cm.group(2), unit)
            sw = _to_lb_val(cm.group(3), unit)
            sow = _to_lb_val(cm.group(4), unit)
        else:
            puw = _to_lb(rx_puw.search(line))
            sw = _to_lb(rx_sw.search(line))
            sow = _to_lb(rx_sow.search(line))
            if sum(x is not None for x in (puw, sw, sow)) < 2:
                continue
            dm = rx_depth.search(line)
            if dm:
                depth_ft = _to_depth(dm.group(1))

        anomalies = []
        if puw is not None and sw is not None and puw < sw:
            anomalies.append(f"PUW ({puw:g} lb) < Neutro/SW ({sw:g} lb)")
        if sw is not None and sow is not None and sw < sow:
            anomalies.append(f"Neutro/SW ({sw:g} lb) < SOW ({sow:g} lb)")
        if puw is not None and sow is not None and puw < sow:
            anomalies.append(f"PUW ({puw:g} lb) < SOW ({sow:g} lb)")
        if anomalies:
            out.append(_finding(
                "tally",
                "critical",
                "ERROR FÍSICO EN PULL TEST",
                f"Inconsistencia en pesos de tensión (PUW / SW / SOW): {'; '.join(anomalies)}.",
                evidence_line=idx,
                evidence_quote=line.strip(),
                standard="Mecánica de sarta / Slickline (PUW >= SW >= SOW)",
                suggestion="Verifique si invirtió los valores de peso subiendo (PUW), neutro (SW) y bajando (SOW).",
                op="SLICKLINE",
            ))

        if depth_ft is not None and any(x is not None for x in (puw, sw, sow)):
            series.append((depth_ft, puw, sw, sow, idx))

    # Análisis multi-profundidad (solo lecturas en lb, rango slickline < 5,000 lb)
    if len(series) >= 3:
        series_sorted = sorted(series, key=lambda r: r[0])
        sw_pts = [(d, sw, ln) for d, _puw, sw, _sow, ln in series_sorted if sw is not None and sw < 5000]
        if len(sw_pts) >= 2:
            d0, sw0, ln0 = sw_pts[0]
            d1, sw1, _ln1 = sw_pts[-1]
            span_kft = (d1 - d0) / 1000.0
            if span_kft >= 2.0:
                slope = (sw1 - sw0) / span_kft
                if 0 < slope < 22.0:
                    out.append(_finding(
                        "slickline",
                        "info",
                        "ℹ️ PENDIENTE NEUTRA BAJA (PULL TEST)",
                        f"El peso neutro solo aumenta {slope:.1f} lb/1,000 ft entre {d0:,.0f} y {d1:,.0f} ft ({sw0:g} → {sw1:g} lb; referencia típica alambre 0.108\"–0.125\" flotado: ~26–36 lb/1,000 ft).",
                        evidence_line=ln0,
                        standard="API Spec 9A / Indicador Martin Decker",
                        suggestion="Verificar cero y calibración del indicador de peso, ángulo de polea o alta desviación del pozo (anotar observación en Caja 3 o al pie del turno).",
                        op="SLICKLINE",
                    ))

        sow_pts = [(d, sow, ln) for d, _puw, _sw, sow, ln in series_sorted if sow is not None and sow < 5000]
        for i in range(1, len(sow_pts)):
            dp, sp, _lnp = sow_pts[i - 1]
            dc, sc, lnc = sow_pts[i]
            if dc > dp and (sp - sc) >= 20.0:
                out.append(_finding(
                    "slickline",
                    "warning",
                    "⚠️ CAÍDA PUNTUAL DE SOW (ARRASTRE)",
                    f"Al bajar de {dp:,.0f} ft ({sp:g} lb) a {dc:,.0f} ft ({sc:g} lb), el peso bajando (SOW) cayó {sp - sc:g} lb en vez de aumentar.",
                    evidence_line=lnc,
                    standard="Mecánica de sarta / Slickline",
                    suggestion=f"Posible fricción puntual, dogleg o restricción (ej. parafina) cerca de {dc:,.0f} ft MD; verificar en carrera de repaso.",
                    op="SLICKLINE",
                ))
    return out


def check_gross_run_speed(text: str) -> List[Dict[str, Any]]:
    """Calcula duración (hr) y velocidad bruta (ft/hr y ft/min) en corridas RIH/POOH con rango horario."""
    out: List[Dict[str, Any]] = []
    if not text or re.search(r"ft/(?:hr|h|min)", text, re.I):
        return out
    rx_blk = re.compile(
        r"^\s*(\d{1,2}):(\d{2})\s*[-–]\s*(\d{1,2}):(\d{2})[^\n]{0,160}?\b(RIH|POOH|corri[oó]|baj[oó]|sac[oó])\b[^\n]{0,180}?(?:desde\s+(?:superficie|(\d{1,2}[,\s]?\d{3}|\d{3,5})\s*ft))?[^\n]{0,80}?hasta\s+(\d{1,2}[,\s]?\d{3}|\d{3,5})\s*ft",
        re.I | re.M,
    )
    for m in rx_blk.finditer(text):
        h1, m1, h2, m2 = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
        dur_min = (h2 * 60 + m2) - (h1 * 60 + m1)
        if dur_min <= 0 or dur_min > 12 * 60:
            continue
        start_ft = float(re.sub(r"[,\s]", "", m.group(6))) if m.group(6) else 0.0
        end_ft = float(re.sub(r"[,\s]", "", m.group(7)))
        dist = abs(end_ft - start_ft)
        if dist < 500:
            continue
        dur_hr = dur_min / 60.0
        ft_hr = dist / dur_hr
        ft_min = dist / dur_min
        line = text.count("\n", 0, m.start()) + 1
        out.append(_finding(
            "tally",
            "info",
            "ℹ️ VELOCIDAD BRUTA CALCULADA",
            f"Tramo {dist:,.0f} ft en {dur_hr:.2f} hr ({m.group(1)}:{m.group(2)}–{m.group(3)}:{m.group(4)}) → velocidad bruta: {ft_hr:,.0f} ft/hr ({ft_min:.0f} ft/min).",
            evidence_line=line,
            standard="Cálculo automático de viaje",
            suggestion=f"Puedes incluir «({dur_hr:g} hr · vel. bruta: {ft_hr:,.0f} ft/hr / {ft_min:.0f} ft/min)» si aplica.",
        ))
    return out


def check_sacks(text: str) -> List[Dict[str, Any]]:
    out = []
    rx = re.compile(
        r"(\d+(?:\.\d+)?)\s*bbl[^.\n]{0,60}?(\d+(?:\.\d+)?)\s*ppg[^.\n]{0,60}?(\d+(?:\.\d+)?)\s*(?:sx|sacos)",
        re.IGNORECASE,
    )
    for m, line in _find_iter_line(text, rx):
        bbl, ppg, sx = float(m.group(1)), float(m.group(2)), float(m.group(3))
        yield_cuft = 1.15 if abs(ppg - 15.8) <= 0.2 else None
        if not yield_cuft:
            continue
        expected = bbl * 5.615 / yield_cuft
        if abs(expected - sx) / expected > 0.08:
            out.append(_finding(
                "cementing", "warning", "🟠 SECTORES VS VOLUMEN DE LECHADA",
                f"Con {bbl} bbl de lechada a {ppg} ppg (rendimiento {yield_cuft} cu.ft/sx) se esperan "
                f"≈{expected:.0f} sx, pero el reporte indica {sx:.0f} sx.",
                evidence_line=line, evidence_quote=_norm(m.group(0)),
                standard="API Spec 10A (rendimiento de lechada)",
                suggestion="Verifique volumen bombeado o sacos despachados.",
                op="CEMENT_PLUG",
            ))
    return out


def check_vague(text: str) -> List[Dict[str, Any]]:
    out = []
    for pattern, suggestion in VAGUE_PHRASES:
        rx = re.compile(pattern, re.IGNORECASE | re.MULTILINE)
        for m, line in _find_iter_line(text, rx):
            out.append(_finding(
                "style", "warning", "🟠 FRASE SIN CONTENIDO TÉCNICO",
                f"«{_norm(m.group(0))}» no describe una maniobra verificable.",
                evidence_line=line, evidence_quote=_norm(m.group(0)),
                suggestion=suggestion,
            ))
            break  # una muestra por patrón para no saturar
    return out


def check_well_profile(text: str, well_name: str) -> List[Dict[str, Any]]:
    prof = load_well_profile(well_name)
    if not prof:
        return []
    out = []
    pbtd = prof.get("pbtd")
    if pbtd:
        depths = [float(x) for x in re.findall(r"(\d{3,5}(?:\.\d+)?)\s*ft", text)]
        if depths:
            dmax = max(depths)
            if dmax > float(pbtd) + 1:
                out.append(_finding(
                    "well", "warning", "🟠 PROFUNDIDAD MAYOR AL PBTD DEL POZO",
                    f"Se reporta {dmax:.0f} ft, pero el PBTD registrado para {well_name} es {pbtd:.0f} ft. "
                    f"Verifique la cota o el pozo.",
                    standard=f"Perfil de pozo {well_name}",
                    suggestion="Confirme si la profundidad es MD y si el PBTD está actualizado.",
                ))
    rating = prof.get("bop_rating") or ""
    m_rating = re.search(r"(\d[\d,]*)\s*psi", rating)
    if m_rating:
        rating_psi = int(m_rating.group(1).replace(",", ""))
        for m, line in _find_iter_line(text, re.compile(r"en\s+alta[^.\n]{0,30}?(\d{3,5})\s*psi", re.IGNORECASE)):
            tested = int(m.group(1))
            if tested > rating_psi:
                out.append(_finding(
                    "bop", "critical", "🔴 PRESIÓN DE PRUEBA SOBRE EL RATING DEL BOP",
                    f"Se probó a {tested} psi, pero el BOP de {well_name} es {rating} ({rating_psi} psi).",
                    evidence_line=line, evidence_quote=_norm(m.group(0)),
                    standard="API 16A / API 53",
                    suggestion="Corrija la presión de prueba o el rating del conjunto.",
                    op="BOP_TEST",
                ))
    return out


def check_block_depth_continuity(events: List[Any]) -> List[Dict[str, Any]]:
    """Valida coherencia de dirección y continuidad de profundidad entre viajes consecutivos."""
    out: List[Dict[str, Any]] = []
    trip_kw = re.compile(r"\b(rih|pooh|baj[oó]|sac[oó]|calibr[oó])\b", re.IGNORECASE)
    range_rx = re.compile(
        r"(?:desde|de)\s+(\d{3,5}(?:\.\d+)?)\s*ft\s+(?:hasta|a)\s+(\d{3,5}(?:\.\d+)?)\s*ft",
        re.IGNORECASE,
    )
    to_only_rx = re.compile(r"\b(?:rih|pooh|baj[oó]|sac[oó])\b[^.\n]{0,40}?\bhasta\s+(\d{3,5}(?:\.\d+)?)\s*ft", re.IGNORECASE)
    rih_kw = re.compile(r"\b(rih|baj[oó])\b", re.IGNORECASE)
    pooh_kw = re.compile(r"\b(pooh|sac[oó])\b", re.IGNORECASE)

    prev_depth: Optional[float] = None
    prev_range: Optional[str] = None

    for ev in events or []:
        txt = ev.text or ""
        if not trip_kw.search(txt):
            continue
        m = range_rx.search(txt)
        ev_range = f"{ev.start}-{ev.end}"
        if m:
            d_from, d_to = float(m.group(1)), float(m.group(2))
            if rih_kw.search(txt) and not pooh_kw.search(txt) and d_to < d_from - 5.0:
                out.append(_finding(
                    "tally", "warning", "🟠 DIRECCIÓN DE VIAJE INCONSISTENTE (RIH)",
                    f"En {ev_range} indica RIH/bajó de {d_from:g} ft a {d_to:g} ft (la profundidad disminuye).",
                    evidence_line=ev.line_start + 1, evidence_quote=_norm(m.group(0)),
                    standard="Continuidad de sarta / Tally",
                    suggestion="Verifique si la maniobra fue POOH o si las cotas están invertidas.",
                    op="RIH",
                ))
            elif pooh_kw.search(txt) and not rih_kw.search(txt) and d_to > d_from + 5.0:
                out.append(_finding(
                    "tally", "warning", "🟠 DIRECCIÓN DE VIAJE INCONSISTENTE (POOH)",
                    f"En {ev_range} indica POOH/sacó de {d_from:g} ft a {d_to:g} ft (la profundidad aumenta).",
                    evidence_line=ev.line_start + 1, evidence_quote=_norm(m.group(0)),
                    standard="Continuidad de sarta / Tally",
                    suggestion="Verifique si la maniobra fue RIH o si las cotas están invertidas.",
                    op="POOH",
                ))

            if prev_depth is not None and abs(d_from - prev_depth) > 5.0:
                out.append(_finding(
                    "tally", "warning", "🟠 SALTO DE PROFUNDIDAD ENTRE BLOQUES",
                    f"El viaje anterior ({prev_range}) terminó en {prev_depth:g} ft, pero {ev_range} inicia en {d_from:g} ft "
                    f"(diferencia de {abs(d_from - prev_depth):g} ft).",
                    evidence_line=ev.line_start + 1, evidence_quote=_norm(m.group(0)),
                    standard="Continuidad de sarta / Tally",
                    suggestion=f"Verifique si faltó registrar un viaje entre {prev_depth:g} ft y {d_from:g} ft.",
                    op="POOH" if pooh_kw.search(txt) else "RIH",
                ))
            prev_depth = d_to
            prev_range = ev_range
        else:
            m_to = to_only_rx.search(txt)
            if m_to:
                prev_depth = float(m_to.group(1))
                prev_range = ev_range
    return out


# Capacidades de referencia (API Spec 9A / valores típicos de fabricante en lb)
SLICKLINE_WIRE_SPECS: Dict[str, Dict[str, int]] = {
    "0.092": {"ips": 1547, "eips": 1830, "alloy": 1400},
    "0.108": {"ips": 2109, "eips": 2490, "alloy": 1920},
    "0.125": {"ips": 2794, "eips": 3300, "alloy": 2500},
    "0.140": {"ips": 3500, "eips": 4100, "alloy": 3150},
    "0.150": {"ips": 4000, "eips": 4650, "alloy": 3600},
    "0.160": {"ips": 4550, "eips": 5250, "alloy": 4050},
}


def check_slickline(text: str) -> List[Dict[str, Any]]:
    """Valida tensiones límite por calibre de alambre, martilleo, longitud de lubricador y pruebas de PCE."""
    out: List[Dict[str, Any]] = []
    sl_ctx = re.compile(
        r"slick\s*line|l[ií]nea\s+de\s+acero|alambre\s+(?:de\s+)?0\.\d+|gauge\s*ring|anillo\s+calibrador|"
        r"impresi[oó]n\s+de\s+plomo|\blib\b|bailer|pulling\s*tool|shifting\s*tool|stuffing\s*box|pack\s*off|"
        r"rope\s*socket|martin\s*decker|spa[mn]g?\s*jar|knuckle\s*joint|swivel\s*joint",
        re.IGNORECASE,
    )
    if not sl_ctx.search(text or ""):
        return out

    gauge_rx = re.compile(r"\b(0\.(?:092|108|125|140|150|160))\b")
    alloy_rx = re.compile(r"\b(316l?|incoloy|supa\s*75|mp35n|inox(?:idable)?|alloy|h2s)\b", re.IGNORECASE)
    eips_rx = re.compile(r"\beips\b", re.IGNORECASE)
    tens_rx = re.compile(r"(?:tensi[oó]n(?:\s+m[aá]x(?:ima)?)?|overpull|jal[oó]n|pull)\s*[:=]?\s*(\d{3,5})\s*lbs?\b|\b(\d{3,5})\s*lbs?\s+de\s+tensi[oó]n", re.IGNORECASE)

    global_gauge_m = gauge_rx.search(text)
    global_gauge = global_gauge_m.group(1) if global_gauge_m else None
    is_alloy_global = bool(alloy_rx.search(text))
    is_eips_global = bool(eips_rx.search(text))

    for m, line in _find_iter_line(text, tens_rx):
        line_txt = text.splitlines()[line - 1] if line - 1 < len(text.splitlines()) else ""
        if not (sl_ctx.search(line_txt) or global_gauge):
            continue
        val = int(m.group(1) or m.group(2))
        lm = gauge_rx.search(line_txt)
        gauge = lm.group(1) if lm else global_gauge
        if not gauge or gauge not in SLICKLINE_WIRE_SPECS:
            continue
        if alloy_rx.search(line_txt) or is_alloy_global:
            mat_key, mat_label = "alloy", "Aleación/316L"
        elif eips_rx.search(line_txt) or is_eips_global:
            mat_key, mat_label = "eips", "EIPS (acero al carbono)"
        else:
            mat_key, mat_label = "ips", "IPS (acero al carbono)"
        mbl = SLICKLINE_WIRE_SPECS[gauge][mat_key]
        safe = round(mbl * 0.60)
        if val >= mbl:
            out.append(_finding(
                "wireline", "critical", "🔴 TENSIÓN EXCEDE RUPTURA DEL ALAMBRE",
                f"Se reportó {val:,} lb en alambre {gauge}\" ({mat_label}); su ruptura mínima de referencia (MBL) es ~{mbl:,} lb "
                f"(límite seguro 60%: ~{safe:,} lb).",
                evidence_line=line, evidence_quote=_norm(m.group(0)),
                standard="API Spec 9A / límite de trabajo Slickline",
                suggestion="Verifique la lectura del Martin Decker, el calibre real del carrete y el certificado del fabricante.",
                op="SLICKLINE",
            ))
        elif val > safe:
            out.append(_finding(
                "wireline", "warning", "🟠 TENSIÓN SOBRE LÍMITE SEGURO (60% MBL)",
                f"Se reportó {val:,} lb en alambre {gauge}\" ({mat_label}), superando el 60% de MBL (~{safe:,} lb de {mbl:,} lb).",
                evidence_line=line, evidence_quote=_norm(m.group(0)),
                standard="API Spec 9A / práctica Slickline (≤ 60% MBL)",
                suggestion="Registre inspección/corte de punta de alambre y wrap/torsion/pull test tras la corrida.",
                op="SLICKLINE",
            ))
        else:
            out.append(_finding(
                "wireline", "success", "🟢 TENSIÓN DE ALAMBRE EN RANGO SEGURO",
                f"{val:,} lb en alambre {gauge}\" ({mat_label}) está dentro del 60% MBL (~{safe:,} lb).",
                evidence_line=line, evidence_quote=_norm(m.group(0)),
                standard="API Spec 9A / práctica Slickline",
                op="SLICKLINE",
            ))

    if re.search(r"\b(martill[eoó]|jarring|jars?)\b", text, re.IGNORECASE) and not re.search(
        r"corte\s+de\s+(?:alambre|cable|punta)|(?:pull|wrap|torsion)\s*test|prueba\s+de\s+alambre", text, re.IGNORECASE
    ):
        out.append(_finding(
            "wireline", "info", "🔵 MARTILLEO EN SLICKLINE: VERIFICAR ALAMBRE",
            "Se reporta operación con martillo (jars), pero no se registra corte de punta ni prueba de alambre (torsion/wrap/pull test).",
            standard="API Spec 9A / práctica recomendada de Slickline",
            suggestion="Indique si se realizó corte de alambre (ej. 5 ft) o prueba de rope socket antes/después del martilleo.",
            op="SLICKLINE",
        ))

    m_lub_len = re.search(r"lubricador(?:es)?[^.\n]{0,30}?(\d{1,3}(?:\.\d+)?)\s*(?:ft|pies)", text, re.IGNORECASE)
    m_bha_len = re.search(r"(?:sarta|bha)[^.\n]{0,30}?(?:long(?:itud)?\.?\s*[:=]?\s*)(\d{1,3}(?:\.\d+)?)\s*(?:ft|pies)", text, re.IGNORECASE)
    if m_lub_len and m_bha_len:
        lub_ft, bha_ft = float(m_lub_len.group(1)), float(m_bha_len.group(1))
        if lub_ft <= bha_ft:
            out.append(_finding(
                "wireline", "critical", "🔴 LUBRICADOR MÁS CORTO QUE LA SARTA (BHA)",
                f"Lubricador de {lub_ft:g} ft no aloja una sarta de {bha_ft:g} ft para poder cerrar la válvula swab.",
                evidence_line=_line_of(text, m_lub_len.group(0)),
                evidence_quote=_norm(m_lub_len.group(0)),
                standard="Seguridad de PCE / Slickline",
                suggestion=f"Agregue secciones de lubricador para superar {bha_ft:g} ft de longitud total de sarta.",
                op="SLICKLINE",
            ))

    lub_rx = re.compile(r"(?:lubricador|pce|stuffing\s*box)[^.\n]{0,60}?(\d{3,5})\s*psi", re.IGNORECASE)
    for m, line in _find_iter_line(text, lub_rx):
        line_txt = text.splitlines()[line - 1] if line - 1 < len(text.splitlines()) else ""
        has_low = bool(re.search(r"\b(?:baja|2[5-9]\d|3[0-5]\d)\s*psi", line_txt, re.IGNORECASE))
        has_time = bool(re.search(r"\d+\s*min", line_txt, re.IGNORECASE))
        if not has_time or not has_low:
            missing_bits = []
            if not has_low:
                missing_bits.append("prueba en baja (250–350 psi)")
            if not has_time:
                missing_bits.append("tiempo de estabilización (min)")
            out.append(_finding(
                "wireline", "warning", "🟠 PRUEBA DE LUBRICADOR / PCE INCOMPLETA",
                f"En la prueba de PCE/lubricador falta especificar: {' y '.join(missing_bits)}.",
                evidence_line=line, evidence_quote=_norm(line_txt[:100]),
                standard="API Standard 53 / práctica PCE",
                suggestion="Reporte baja (250–350 psi x 5–10 min) y alta al rating/MASP (x 10–15 min) con 0 psi de caída.",
                op="SLICKLINE",
            ))
    return out


# ---------------------------------------------------------------------------
# 3. Diff visual escapado
# ---------------------------------------------------------------------------
def generate_diff_html(raw_text: str, corrected_text: str) -> str:
    import difflib
    raw_tok = re.findall(r"\S+|\n|[^\S\n]+", raw_text or "")
    cor_tok = re.findall(r"\S+|\n|[^\S\n]+", corrected_text or "")
    matcher = difflib.SequenceMatcher(None, raw_tok, cor_tok)
    out: List[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            out.append(html.escape("".join(raw_tok[i1:i2])))
            continue
        if tag in ("replace", "delete"):
            old = html.escape("".join(raw_tok[i1:i2]))
            out.append(f'<span class="diff-del"><s>{old}</s></span>')
        if tag in ("replace", "insert"):
            new = html.escape("".join(cor_tok[j1:j2]))
            if "[" in new and "]" in new:
                out.append(f'<span class="diff-blank"><b>{new}</b></span>')
            else:
                out.append(f'<span class="diff-ins"><b>{new}</b></span>')
    return "".join(out)


# ---------------------------------------------------------------------------
# 4. Normalización de hallazgos de IA
# ---------------------------------------------------------------------------
def _norm_ai_findings(items: Any) -> List[Dict[str, Any]]:
    out = []
    if not isinstance(items, list):
        return out
    for f in items:
        if not isinstance(f, dict):
            continue
        sev = str(f.get("severity", "info")).lower()
        if sev not in SEV_ORDER:
            sev = "info"
        ev = f.get("evidence") if isinstance(f.get("evidence"), dict) else None
        rw = f.get("rewrite") if isinstance(f.get("rewrite"), dict) else None
        item = _finding(
            agent=str(f.get("agent", "ai-auditor")),
            severity=sev,
            badge=str(f.get("badge", "ℹ️ HALLAZGO")),
            message=str(f.get("message", "")).strip(),
            evidence_line=ev.get("line") if ev else f.get("line"),
            evidence_quote=ev.get("quote") if ev else None,
            standard=f.get("standard"),
            suggestion=f.get("suggestion"),
            op=f.get("op"),
        )
        if rw and rw.get("old") and rw.get("new"):
            item["rewrite"] = {"old": str(rw["old"]), "new": str(rw["new"])}
        out.append(item)
    return out


# ---------------------------------------------------------------------------
# 5. Orquestador
# ---------------------------------------------------------------------------
def _space_event_paragraphs(text: str) -> str:
    """Inserta una línea en blanco entre bloques horarios consecutivos para facilitar la lectura."""
    lines = (text or "").replace("\r\n", "\n").split("\n")
    time_start = re.compile(r"^\s*(?:de\s+)?\d{1,2}:\d{2}\b", re.IGNORECASE)
    out: List[str] = []
    for line in lines:
        if time_start.match(line) and out and out[-1].strip():
            out.append("")
        out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def run_audit(
    raw_text: str,
    period_start: str = "00:00",
    period_end: str = "24:00",
    api_key: Optional[str] = None,
    provider: str = "auto",
    well_name: str = "Yopo-1",
    use_ai: bool = True,
    use_well_state: bool = False,
    persist_well_state: Optional[bool] = None,
    baseline_text: Optional[str] = None,
    mode: str = "auto",
    discipline_override: Optional[str] = None,
    context_hint: Optional[str] = None,
) -> Dict[str, Any]:
    raw_text = (raw_text or "").strip()
    findings: List[Dict[str, Any]] = []
    tips: List[str] = []

    period = parse_period(raw_text, period_start, period_end)
    para_blocks = extract_paragraph_blocks(raw_text)
    if mode == "fragment":
        is_fragment = True
    elif mode == "timed":
        is_fragment = False
    else:
        is_fragment = (not period.events) and bool(para_blocks)

    effective_well = (period.meta.get("pozo") or period.meta.get("well") or well_name or "").strip()
    is_isolated_well = effective_well.lower() in ("", "aislado", "— aislado —", "ninguno", "none")

    detected_ops_raw = detect_ops(raw_text)
    primary_op = (discipline_override or (detected_ops_raw[0] if detected_ops_raw else None))
    disc_profile = get_discipline_profile(primary_op)

    # -- cronología (solo si NO es modo fragmento sin horas) ---------------
    if is_fragment:
        findings.append(_finding(
            "chrono", "info", f"📝 MODO FRAGMENTO · {disc_profile['label'].upper()}",
            f"Se analizaron {len(para_blocks) or 1} bloque(s) sin exigir horas ni encabezado completo.",
            suggestion="Puede cambiar la disciplina arriba en Caja 3 o agregar HH:MM - HH:MM si es un DOR completo.",
            op=primary_op,
        ))
    else:
        for g in period.gaps():
            findings.append(_finding(
                "chrono", "warning" if g["hours"] >= 0.5 else "info", "🟠 HUECO EN LA CRONOLOGÍA",
                f"Hay {g['hours']} h sin registro entre las {g['from']} y las {g['to']}. "
                f"En un DOR, ese tiempo debe clasificarse como operación, standby o NPT.",
                suggestion="Agregue el evento faltante o clasifique el tiempo como standby/NPT.",
            ))
        for o in period.overlaps():
            findings.append(_finding(
                "chrono", "warning", "🟠 OPERACIONES SOLAPADAS",
                f"{o['hours']} h de solape entre las {o['from']} y las {o['to']}. "
                f"Si fueron simultáneas, indíquelo; si no, hay un error de hora.",
                suggestion="Corrija la hora de fin del primer evento o la de inicio del segundo.",
            ))
        for iss in period.issues:
            if iss["code"] in ("solape", "sin_hora", "duracion_cero", "cruza_medianoche", "inicio_tardio"):
                if iss["code"] == "solape":
                    continue
                sev = {"warning": "warning", "info": "info", "critical": "critical"}.get(iss["severity"], "info")
                badge = {
                    "sin_hora": "🟠 EVENTO SIN HORA",
                    "duracion_cero": "🟠 DURACIÓN CERO",
                    "cruza_medianoche": "🔵 CRUZA MEDIANOCHE",
                    "inicio_tardio": "🔵 LAPSO PARCIAL",
                    "sin_eventos": "🔴 SIN EVENTOS",
                }.get(iss["code"], "ℹ️ CRONOLOGÍA")
                findings.append(_finding("chrono", sev, badge, iss["message"],
                                         evidence_line=iss.get("line")))
        if period.events and period.coverage_pct >= 99.5:
            findings.append(_finding(
                "chrono", "success", "🟢 LAPSO CUBIERTO",
                f"Los {period.documented_hours} h del reporte cubren el {period.coverage_pct}% del lapso "
                f"{period.as_dict()['window']['from']}-{period.as_dict()['window']['to']}, sin huecos.",
            ))

    # -- IA (opcional) ----------------------------------------------------
    ai_status = {"connected": False, "provider": provider, "engine": "Reglas locales", "error": None}
    corrected = raw_text
    if use_ai and api_key and provider != "none":
        try:
            from src.engine.qaqc_auditor import call_ai_spanish_audit
            ai_res = call_ai_spanish_audit(
                raw_text, api_key=api_key, provider=provider,
                well_name="Aislado" if is_isolated_well else effective_well,
                discipline=primary_op, fragment_mode=is_fragment,
                context_hint=context_hint,
            )
            if ai_res and isinstance(ai_res.get("corrected_spanish"), str) and ai_res["corrected_spanish"].strip():
                corrected = ai_res["corrected_spanish"].strip()
                findings.extend(_norm_ai_findings(ai_res.get("agent_findings")))
                tips.extend([str(t) for t in (ai_res.get("learning_tips") or []) if str(t).strip()])
                ai_status = {"connected": True, "provider": provider,
                             "engine": f"{provider.capitalize()} (IA)", "error": None}
            else:
                ai_status = {"connected": False, "provider": provider, "engine": "Reglas locales",
                             "error": f"El proveedor '{provider}' no devolvió un texto válido."}
        except Exception as e:
            ai_status = {"connected": False, "provider": provider, "engine": "Reglas locales",
                         "error": str(e)}
            findings.append(_finding(
                "ai", "warning", "🟠 IA NO DISPONIBLE",
                f"No se pudo usar {provider.upper()}: {str(e)[:200]}. Se auditó con las reglas locales; "
                f"revise el texto con más cuidado.",
                suggestion="Verifique la clave o cambie de proveedor en la barra superior.",
            ))

    # -- reescritura determinista del texto -------------------------------
    corrected, typo_findings = apply_typo_rules(corrected)
    findings.extend(typo_findings)
    corrected = normalize_field_contractions(corrected, mode="es_compact")

    # -- verificaciones sobre el texto corregido --------------------------
    well_prof = load_well_profile(effective_well) if not is_isolated_well else None
    checks = [
        check_decimal_commas(corrected),
        check_cement_thickness(corrected),
        check_tally_progress(corrected),
        check_rig_move(corrected),
        check_units(corrected),
        check_pressure_tests(corrected),
        check_low_test_restart(corrected),
        check_koomey(corrected),
        check_dates(corrected),
        check_sacks(corrected),
        check_vague(corrected),
        check_well_profile(corrected, effective_well) if not is_isolated_well else [],
        check_slickline(corrected),
        check_pull_test_weights(corrected),
        check_esp_and_sensors(corrected, "" if is_isolated_well else effective_well),
        check_megger_bands_thermal(corrected),
        check_balanced_plug(corrected, well_prof),
        check_plug_min_length(corrected, well_prof),
        check_trip_speed_units(corrected),
        check_emi_tally(corrected),
        check_terminology_and_structure(corrected),
        check_buoyancy_context(corrected, "" if is_isolated_well else effective_well),
    ]
    for group in checks:
        findings.extend(group)

    # -- aplicar correcciones demostrables al texto -----------------------
    for f in findings:
        fix = f.get("autofix")
        if fix and fix.get("old") and fix["old"] in corrected:
            corrected = corrected.replace(fix["old"], fix["new"], 1)
            f["applied"] = True

    # -- completitud + continuidad del pozo ------------------------------
    prior_state = get_well_state(effective_well) if (use_well_state and not is_isolated_well) else None
    time_breakdown = None
    if is_fragment:
        frag_blocks = extract_paragraph_blocks(corrected) or extract_paragraph_blocks(raw_text)
        events_for_completeness = [{
            "id": b["id"], "from": b["from"], "to": b["to"], "text": b["text"], "line": b["line"],
        } for b in frag_blocks]
        meta_ctx = dict(period.meta)
        if not is_isolated_well:
            meta_ctx.setdefault("pozo", effective_well)
        comp = evaluate_completeness(
            events_for_completeness, corrected, meta_ctx,
            well_state=prior_state, fragment_mode=True, discipline_override=discipline_override,
        )
        markers_by_line: Dict[int, List[str]] = {}
        for b in frag_blocks:
            if b["id"] in comp["markers"]:
                markers_by_line[b["line_end"]] = comp["markers"][b["id"]]
        corrected = append_completion_markers_by_line(corrected, markers_by_line)
    else:
        period_fixed = parse_period(corrected, period_start, period_end)
        base = period_fixed if period_fixed.events else period
        findings.extend(check_block_depth_continuity(base.events))
        findings.extend(check_event_stop_timestamps(base.events))
        findings.extend(check_fill_up_balance(base.events, corrected, well_prof))
        findings.extend(check_pjsm_coherence(base.events))
        win_h = max(0.0, (base.window_end - base.window_start) / 60.0) if hasattr(base, "window_end") else None
        time_breakdown = build_time_breakdown(base.events, corrected, window_hours=win_h, profile=well_prof)
        events_for_completeness = [{
            "id": e.idx, "from": e.start, "to": e.end, "text": e.text, "line": e.line_start + 1,
        } for e in base.events]

        meta_ctx = dict(period.meta)
        if not is_isolated_well:
            meta_ctx.setdefault("pozo", effective_well)
        comp = evaluate_completeness(
            events_for_completeness, corrected, meta_ctx,
            well_state=prior_state, fragment_mode=False, discipline_override=discipline_override,
        )
        corrected = append_completion_markers(corrected, comp["markers"])
        corrected = _space_event_paragraphs(corrected)

    updated_state = prior_state
    if use_well_state and not is_isolated_well:
        if prior_state:
            ctx_parts = []
            if prior_state.get("tubular"):
                ctx_parts.append(f"tubular: {prior_state['tubular']}")
            if prior_state.get("total_joints"):
                ctx_parts.append(f"total sarta: {prior_state['total_joints']} jtas")
            if prior_state.get("last_depth_ft") is not None:
                ctx_parts.append(f"última cota: {prior_state['last_depth_ft']:g} ft")
            if prior_state.get("fluid"):
                ctx_parts.append(f"fluido: {prior_state['fluid']}")
            if ctx_parts:
                findings.append(_finding(
                    "well", "info", f"🔵 CONTINUIDAD DEL POZO ({effective_well})",
                    "Se heredó contexto previo del pozo: " + " · ".join(ctx_parts) + ".",
                    standard="Continuidad operativa entre lapsos",
                ))
        should_persist = use_well_state if persist_well_state is None else bool(persist_well_state)
        extracted_state = extract_well_state_from_text(corrected)
        if extracted_state and should_persist:
            updated_state = upsert_well_state(effective_well, extracted_state)

    # Hallazgo resumen de completitud
    if comp["missing_required"]:
        grouped: Dict[str, List[str]] = {}
        for m in comp["missing_required"]:
            grouped.setdefault(m["label"], []).append(f"{m['from']}–{m['to']}")
        parts = [f"{label} ({', '.join(ranges)})" for label, ranges in list(grouped.items())[:6]]
        detail = "; ".join(parts)
        findings.append(_finding(
            "completeness", "warning", f"🟠 COMPLETITUD {comp['score']}% — FALTAN DATOS",
            f"Campos obligatorios faltantes: {detail}"
            + (" …" if len(grouped) > 6 else ""),
            suggestion="Complete los campos marcados en la Caja 2 con '[completar: ...]'.",
        ))
        for m in comp["missing_required"][:4]:
            tips.append(f"Falta {m['label']} en {m['from']}-{m['to']} — ejemplo: {m['hint']}")
    else:
        findings.append(_finding(
            "completeness", "success", f"🟢 COMPLETITUD {comp['score']}%",
            f"Todas las operaciones detectadas ({', '.join(comp['ops_detected']) or 'ninguna'}) tienen sus campos obligatorios.",
        ))

    if comp["header"]["missing"]:
        req = [h["label"] for h in comp["header"]["missing"] if h["priority"] == "requerido"]
        if req:
            findings.append(_finding(
                "completeness", "info", "🔵 ENCABEZADO DEL REPORTE INCOMPLETO",
                "Faltan en el encabezado: " + ", ".join(req) + ".",
                suggestion="Agregue pozo y fecha al inicio del reporte.",
            ))

    # -- consistencia interna (pretensión vs torque, calibres, ppg) ------
    for f_cons in check_internal_consistency(corrected):
        findings.append(f_cons)
    for f_spd in check_gross_run_speed(corrected):
        findings.append(f_spd)

    # -- filtro y enriquecimiento con reglas aprendidas del ingeniero -----
    final_op = discipline_override or (comp["ops_detected"][0] if comp["ops_detected"] else primary_op)
    final_disc = get_discipline_profile(final_op)
    findings = filter_findings_with_rules(findings, corrected, discipline=final_disc["code"], well=well_name)

    # -- diff y orden -----------------------------------------------------
    diff_html = generate_diff_html(baseline_text if baseline_text is not None else raw_text, corrected)
    findings.sort(key=lambda f: SEV_ORDER.get(f["severity"], 9))

    counters = {k: sum(1 for f in findings if f["severity"] == k) for k in SEV_ORDER}
    preflight = {
        "events": len(period.events),
        "coverage_pct": period.coverage_pct,
        "gaps_hours": round(sum(g["hours"] for g in period.gaps()), 2),
        "overlaps_hours": round(sum(o["hours"] for o in period.overlaps()), 2),
        "critical": counters["critical"],
        "warning": counters["warning"],
        "missing_required": len(comp["missing_required"]),
        "completeness": comp["score"],
    }

    if not tips:
        tips = [
            "Cada evento debe tener rango HH:MM-HH:MM, maniobra, herramienta y parámetro medible.",
            "Presiones de prueba: baja 250-350 psi y alta al rating; siempre con tiempo estabilizado.",
            "Cotas siempre con desde/hasta en ft MD y profundidad final del pozo.",
        ]

    return {
        "mode": "fragment" if is_fragment else "timed",
        "detected_discipline": {"code": final_disc["code"], "label": final_disc["label"]},
        "period": period.as_dict(),
        "visual_diff_html": diff_html,
        "corrected_spanish": corrected,
        "agent_findings": findings,
        "learning_tips": tips[:6],
        "completeness": {
            "score": comp["score"],
            "operation_score": comp["operation_score"],
            "header_score": comp["header_score"],
            "level": comp["level"],
            "ops_detected": comp["ops_detected"],
            "by_operation": comp["by_operation"],
            "header": comp["header"],
            "missing_required": comp["missing_required"],
        },
        "ai_status": ai_status,
        "preflight": preflight,
        "well_state": updated_state,
        "time_breakdown": time_breakdown,
    }
