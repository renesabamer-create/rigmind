"""
Distribución de tiempo por código de fase y coherencia del PJSM.

Los códigos son una convención de RigMind alineada con la práctica IADC
(no una lista publicada por IADC). Si la operadora entrega su propia lista,
se mapea a ella.
"""

import re
from typing import Any, Dict, List, Optional

from src.engine.completeness import detect_ops

PHASE_LABELS: Dict[str, str] = {
    "COMP": "Completamiento", "ALFT": "Levantamiento artificial", "TRI": "Viaje de tubería",
    "CIR": "Circulación", "BOP": "BOP / cabezal / pruebas", "SL": "Slickline", "WL": "Wireline",
    "PERF": "Cañoneo", "CTU": "Coiled tubing", "STIM": "Estimulación", "FISH": "Pesca",
    "MILL": "Molienda", "CMT": "Cementación", "SQZ": "Squeeze", "PNA": "Abandono (P&A)",
    "SWAB": "Suaveo / swabbing", "RIG": "Rig up / down / move", "SFT": "Seguridad (PJSM)",
    "CREW": "Comida / descanso contractual",
    "NPT-WTR": "NPT clima", "NPT-SAF": "NPT seguridad", "NPT-MEC": "NPT falla del taladro",
    "NPT-3P": "NPT falla de tercero", "NPT-WOO": "NPT espera de órdenes / logística",
    "NPT": "NPT sin clasificar", "OTR": "Otro / sin clasificar",
}

OP_TO_PHASE = {
    "POOH": "TRI", "RIH": "TRI", "BOP_TEST": "BOP", "WELLHEAD": "BOP", "FISHING": "FISH",
    "MILLING": "MILL", "STIMULATION": "STIM", "COILED_TUBING": "CTU", "SWABBING": "SWAB",
    "SLICKLINE": "SL", "WIRELINE": "WL", "RIG_MOVE": "RIG", "ESP": "ALFT",
    "CIRCULATION": "CIR", "SAFETY": "SFT",
}

CREW_RX = re.compile(r"alimentos|almuerzo|cena\b|desayuno|descanso\s+(?:del\s+)?personal|\bmeal\b|rest\s+break", re.IGNORECASE)
NPT_RX = re.compile(r"\bnpt\b|tiempo\s+no\s+productivo|stand\s*-?\s*by|suspendi[oó]|en\s+espera|esperando", re.IGNORECASE)
WOC_RX = re.compile(r"\bwoc\b|esperando\s+(?:el\s+)?fraguado", re.IGNORECASE)

NPT_SUBTYPES = [
    ("NPT-WTR", r"clima|lluvia|tormenta|el[eé]ctrica\s+n|rayos|viento|weather"),
    ("NPT-SAF", r"seguridad|incidente|accidente|investigaci|stop\s*work|parada\s+de\s+seguridad"),
    ("NPT-3P", r"tercero|compa[ñn][ií]a\s+de\s+servicio|contratista|proveedor|"
               r"falla\s+(?:de|del|en)\s+(?:la\s+)?(?:unidad\s+de\s+)?(?:slickline|wireline|esp|cementadora|coiled|bomba\s+de\s+cementaci)"),
    ("NPT-MEC", r"falla|da[ñn]o|reparaci|aver[ií]a|mec[aá]nic"),
    ("NPT-WOO", r"espera|esperando|[oó]rdenes|aprobaci|permiso|log[ií]stic|transporte|cami[oó]n"),
]


def _pa_context(text: str, profile: Optional[Dict[str, Any]]) -> bool:
    if re.search(r"abandon|\bp\s*&\s*a\b|taponamiento\s+definitivo", text or "", re.IGNORECASE):
        return True
    op_type = str((profile or {}).get("operation_type", ""))
    return bool(re.search(r"p&a|abandon", op_type, re.IGNORECASE))


def classify_event(text: str, pa_ctx: bool = False) -> str:
    t = text or ""
    if CREW_RX.search(t) and not re.search(r"\d+\s*(?:psi|bbl|bpm|klb)", t, re.IGNORECASE):
        return "CREW"
    if WOC_RX.search(t):
        return "PNA" if pa_ctx else "CMT"
    if NPT_RX.search(t):
        for code, rx in NPT_SUBTYPES:
            if re.search(rx, t, re.IGNORECASE):
                return code
        return "NPT"
    ops = detect_ops(t)
    if not ops:
        return "OTR"
    op = ops[0]
    if op == "CEMENT_PLUG":
        if re.search(r"squeeze|forzad|retenedor", t, re.IGNORECASE):
            return "SQZ"
        return "PNA" if pa_ctx else "CMT"
    if op == "HMBP":
        return "PNA" if pa_ctx else "COMP"
    if op == "WIRELINE" and re.search(r"ca[ñn][oó]n|dispar|perfor", t, re.IGNORECASE):
        return "PERF"
    if op == "NPT":
        return "NPT"
    return OP_TO_PHASE.get(op, "OTR")


def build_time_breakdown(events: List[Any], raw_text: str = "", window_hours: Optional[float] = None,
                         profile: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    pa = _pa_context(raw_text, profile)
    rows: Dict[str, Dict[str, Any]] = {}
    per_event = []
    for ev in events or []:
        hrs = float(getattr(ev, "duration_h", 0) or 0)
        if hrs <= 0:
            continue
        code = classify_event(getattr(ev, "text", ""), pa)
        r = rows.setdefault(code, {"code": code, "label": PHASE_LABELS.get(code, code), "hours": 0.0, "events": 0})
        r["hours"] += hrs
        r["events"] += 1
        per_event.append({"from": ev.start, "to": ev.end, "hours": round(hrs, 2), "code": code})
    total = sum(r["hours"] for r in rows.values())
    npt = sum(r["hours"] for c, r in rows.items() if c.startswith("NPT"))
    crew = rows.get("CREW", {}).get("hours", 0.0)
    productive = total - npt - crew
    out_rows = []
    for r in sorted(rows.values(), key=lambda x: -x["hours"]):
        out_rows.append({**r, "hours": round(r["hours"], 2),
                         "pct": round(100.0 * r["hours"] / total, 1) if total else 0.0})
    return {
        "rows": out_rows,
        "events": per_event,
        "total_hours": round(total, 2),
        "window_hours": round(window_hours, 2) if window_hours is not None else None,
        "productive_hours": round(productive, 2),
        "npt_hours": round(npt, 2),
        "crew_hours": round(crew, 2),
        "efficiency_pct": round(100.0 * productive / total, 1) if total else None,
        "convention": "Códigos de fase RigMind (alineados con práctica IADC; adaptables a la lista de la operadora)",
    }


# ---------------------------------------------------------------------------
# Coherencia del PJSM con la maniobra siguiente
# ---------------------------------------------------------------------------
PJSM_RX = re.compile(r"\bpjsm\b|charla|reuni[oó]n\s+(?:de\s+)?seguridad|reuni[oó]n\s+preoperacional|\bats\b|\bjsa\b", re.IGNORECASE)


def check_pjsm_coherence(events: List[Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    evs = list(events or [])
    for i, ev in enumerate(evs[:-1]):
        t = getattr(ev, "text", "") or ""
        if not PJSM_RX.search(t):
            continue
        topic = [o for o in detect_ops(t) if o not in ("SAFETY", "NPT")]
        if not topic:
            continue
        nxt = evs[i + 1]
        nxt_ops = [o for o in detect_ops(getattr(nxt, "text", "") or "") if o not in ("SAFETY", "NPT")]
        if not nxt_ops or set(topic) & set(nxt_ops):
            continue
        out.append({
            "agent": "hse", "severity": "warning", "badge": "🟠 TEMA DEL PJSM NO COINCIDE",
            "message": (f"El PJSM de {ev.start}–{ev.end} trata sobre {', '.join(topic)}, pero la maniobra siguiente "
                        f"({nxt.start}–{nxt.end}) es {', '.join(nxt_ops)}. Puede ser un tema copiado de otro turno."),
            "evidence": {"line": getattr(ev, "line_start", 0) + 1, "quote": re.sub(r"\s+", " ", t)[:140]},
            "standard": "Gestión HSE (PJSM pertinente a la tarea)",
            "suggestion": "Registre el tema real del PJSM para la maniobra que sigue.",
            "op": "SAFETY", "autofix": None,
        })
    return out
