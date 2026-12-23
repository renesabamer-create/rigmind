"""
Verificaciones de ingeniería deterministas (v3 de los especialistas).

Cada función recibe texto (o eventos) y, cuando aplica, la ficha del pozo
(`data/well_profiles.json`), y devuelve hallazgos con el mismo contrato que
`auditor._finding`. Reglas:

  - Solo se calcula con datos presentes en el texto o en la ficha del pozo.
    Si falta un dato (ID del casing, tubular...), el chequeo NO se ejecuta:
    nunca se asume un valor.
  - Todo resultado calculado se marca "(calc.)" y muestra la fórmula.
  - Solo hay autofix cuando la corrección es inequívoca (coma decimal 9,2 ppg).
"""

import re
from typing import Any, Dict, List, Optional, Tuple

BBL_FACTOR = 1029.4  # in² -> bbl/ft

# OD (in) -> {peso lb/ft: ID (in)}  (API 5CT, valores nominales)
TUBULAR_ID: Dict[float, Dict[float, float]] = {
    2.375: {4.6: 1.995, 4.7: 1.995, 5.95: 1.867},
    2.875: {6.4: 2.441, 6.5: 2.441, 8.7: 2.259},
    3.5: {9.2: 2.992, 9.3: 2.992, 10.2: 2.922, 12.7: 2.750, 12.95: 2.750},
    4.5: {11.6: 4.000, 12.6: 3.958, 12.75: 3.958, 13.5: 3.920},
    5.5: {15.5: 4.950, 17.0: 4.892, 20.0: 4.778, 23.0: 4.670},
    7.0: {20.0: 6.456, 23.0: 6.366, 26.0: 6.276, 29.0: 6.184, 32.0: 6.094},
    9.625: {36.0: 8.921, 40.0: 8.835, 43.5: 8.755, 47.0: 8.681, 53.5: 8.535},
}

OD_RX = r"(\d{1,2}(?:\s*-\s*|\s+)\d/\d{1,2}|\d{1,2}(?:\.\d+)?)"
SPEC_RX = re.compile(
    OD_RX + r"\s*(?:\"|”|''|in\b|pulg\.?)?\s*(?:x\s*)?(\d{1,2}(?:\.\d{1,2})?)\s*(?:#|lb/ft|lbs?/ft|ppf)",
    re.IGNORECASE,
)


def _finding(agent: str, severity: str, badge: str, message: str,
             evidence_line: Optional[int] = None, evidence_quote: Optional[str] = None,
             standard: Optional[str] = None, suggestion: Optional[str] = None,
             op: Optional[str] = None, autofix: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    return {
        "agent": agent, "severity": severity, "badge": badge, "message": message,
        "evidence": ({"line": evidence_line, "quote": evidence_quote}
                     if evidence_line or evidence_quote else None),
        "standard": standard, "suggestion": suggestion, "op": op, "autofix": autofix,
    }


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def _line_no(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _quote(text: str, start: int, end: int, pad: int = 40) -> str:
    return _norm(text[max(0, start - pad):min(len(text), end + pad)])


# ---------------------------------------------------------------------------
# Tubulares
# ---------------------------------------------------------------------------
def parse_od(s: str) -> Optional[float]:
    s = (s or "").strip()
    m = re.match(r"^(\d{1,2})(?:\s*-\s*|\s+)(\d)/(\d{1,2})$", s)
    if m:
        return int(m.group(1)) + int(m.group(2)) / int(m.group(3))
    try:
        return float(s)
    except ValueError:
        return None


def lookup_id(od: float, weight: float) -> Optional[float]:
    for k_od, table in TUBULAR_ID.items():
        if abs(k_od - od) < 0.01:
            for k_w, idv in table.items():
                if abs(k_w - weight) < 0.06:
                    return idv
    return None


def _spec_near(text: str, anchor_rx: str, window: int = 40) -> Optional[Dict[str, Any]]:
    for a in re.finditer(anchor_rx, text or "", re.IGNORECASE):
        seg = text[a.end():a.end() + window]
        m = SPEC_RX.search(seg)
        if m:
            od = parse_od(m.group(1))
            wt = float(m.group(2))
            if od:
                idv = lookup_id(od, wt)
                if idv:
                    return {"od": od, "id": idv, "weight": wt, "label": _norm(m.group(0)), "source": "texto"}
    return None


def _spec_from_string(s: str) -> Optional[Tuple[float, float]]:
    m = SPEC_RX.search(s or "")
    if not m:
        return None
    od = parse_od(m.group(1))
    return (od, float(m.group(2))) if od else None


def resolve_tubing(text: str, profile: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    spec = _spec_near(text, r"\b(?:tbg|tuber[ií]a|tubing|sarta|workstring)\b")
    if spec:
        return spec
    if profile:
        if profile.get("tubing_od") and profile.get("tubing_id"):
            return {"od": float(profile["tubing_od"]), "id": float(profile["tubing_id"]),
                    "label": f"{profile['tubing_od']}\" (ficha)", "source": "ficha del pozo"}
        p = _spec_from_string(profile.get("production_tubing", ""))
        if p:
            idv = lookup_id(*p)
            if idv:
                return {"od": p[0], "id": idv, "weight": p[1],
                        "label": profile.get("production_tubing"), "source": "ficha del pozo"}
    return None


def resolve_casing(text: str, profile: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    spec = _spec_near(text, r"\b(?:casing|csg|revestimiento|revestidor)\b")
    if spec:
        return spec
    if profile:
        if profile.get("casing_id"):
            return {"id": float(profile["casing_id"]), "label": f"ID {profile['casing_id']}\" (ficha)",
                    "source": "ficha del pozo"}
        p = _spec_from_string(profile.get("casing_string", ""))
        if p:
            idv = lookup_id(*p)
            if idv:
                return {"od": p[0], "id": idv, "weight": p[1],
                        "label": profile.get("casing_string"), "source": "ficha del pozo"}
    return None


# ---------------------------------------------------------------------------
# P1 · Coma decimal
# ---------------------------------------------------------------------------
_UNITS = r"ppg|bpm|bbl|klb|lb|psi|kpsi|ft|in|gal|min|hrs?|h|%|°C|°F|GΩ|MΩ|gohm|mohm"
DEC_COMMA_RX = re.compile(rf"(?<![\d,.])(\d{{1,4}}),(\d{{1,2}})(?![\d,])\s*({_UNITS})(?![A-Za-z])", re.IGNORECASE)
ZERO_COMMA_RX = re.compile(r"(?<![\d,.])0,(\d{3,4})(?![\d,])")
AMBIG_PPG_RX = re.compile(r"(?<![\d,.])(\d{1,2}),(\d{3})(?![\d,])\s*ppg\b", re.IGNORECASE)


def check_decimal_commas(text: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for m in DEC_COMMA_RX.finditer(text or ""):
        new = f"{m.group(1)}.{m.group(2)} {m.group(3)}"
        out.append(_finding(
            "oilfield-editor", "info", "🔵 COMA DECIMAL NORMALIZADA",
            f"«{m.group(0)}» usa coma decimal (coma seguida de 1-2 cifras no puede ser separador de miles). "
            f"Se normaliza a «{new}».",
            evidence_line=_line_no(text, m.start()), evidence_quote=_quote(text, m.start(), m.end(), 20),
            standard="Normalización numérica IADC/SPE (punto decimal)",
            suggestion="Use punto decimal y coma solo para miles (10,800 ft).",
            autofix={"old": m.group(0), "new": new},
        ))
    for m in ZERO_COMMA_RX.finditer(text or ""):
        new = f"0.{m.group(1)}"
        out.append(_finding(
            "oilfield-editor", "info", "🔵 COMA DECIMAL NORMALIZADA",
            f"«{m.group(0)}» es un decimal (un separador de miles nunca empieza en 0). Se normaliza a «{new}».",
            evidence_line=_line_no(text, m.start()), evidence_quote=_quote(text, m.start(), m.end(), 20),
            standard="Normalización numérica IADC/SPE (punto decimal)",
            autofix={"old": m.group(0), "new": new},
        ))
    for m in AMBIG_PPG_RX.finditer(text or ""):
        out.append(_finding(
            "oilfield-editor", "warning", "🟠 CIFRA AMBIGUA (COMA)",
            f"«{m.group(0)}»: como miles serían {m.group(1)}{m.group(2)} ppg (imposible) y como decimal "
            f"{m.group(1)}.{m.group(2)} ppg. No se corrige sola para no cambiar un dato.",
            evidence_line=_line_no(text, m.start()), evidence_quote=_quote(text, m.start(), m.end(), 20),
            standard="Cero invención: no se reescriben cifras ambiguas",
            suggestion=f"Confirme la densidad y escríbala con punto decimal (p. ej. {m.group(1)}.{m.group(2).rstrip('0') or '0'} ppg).",
        ))
    return out


# ---------------------------------------------------------------------------
# P1 · API 53: baja > 500 psi sin purgar a 0, Koomey
# ---------------------------------------------------------------------------
LOW_TEST_RX = re.compile(r"en\s+baja[^.\n]{0,40}?(\d{2,4})\s*psi", re.IGNORECASE)


def check_low_test_restart(text: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for m in LOW_TEST_RX.finditer(text or ""):
        psi = int(m.group(1))
        if psi <= 500:
            continue
        line_start = text.rfind("\n", 0, m.start()) + 1
        line_end = text.find("\n", m.end())
        line = text[line_start:line_end if line_end >= 0 else len(text)]
        if re.search(r"(?:purg|desfog|despresuriz|bleed|liber[oó]\s+presi)[^.\n]{0,30}\b0\s*psi", line, re.IGNORECASE):
            continue
        out.append(_finding(
            "bop", "warning", "🟠 PRUEBA EN BAJA > 500 PSI SIN REINICIO",
            f"La prueba en baja llegó a {psi} psi (> 500). Debe purgarse a 0 psi y reiniciarse en 250-350 psi: "
            "la presión alta energiza los elastómeros y puede ocultar fugas en baja.",
            evidence_line=_line_no(text, m.start()), evidence_quote=_quote(text, m.start(), m.end(), 20),
            standard="API Standard 53 (prueba en baja)", op="BOP_TEST",
            suggestion="Registre la purga a 0 psi y la nueva prueba en baja dentro de 250-350 psi.",
        ))
    return out


def check_koomey(text: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    t = text or ""
    if not re.search(r"koomey|acumulador|accumulator|cierre\s+de\s+(?:los\s+)?(?:arietes|anular|rams)", t, re.IGNORECASE):
        return out
    for m in re.finditer(r"recarg\w*[^.\n]{0,50}?(\d+(?:\.\d+)?)\s*(?:min|minutos)\b", t, re.IGNORECASE):
        mins = float(m.group(1))
        line_start = t.rfind("\n", 0, m.start()) + 1
        line = t[line_start:t.find("\n", m.end()) if t.find("\n", m.end()) >= 0 else len(t)]
        one_pump = bool(re.search(r"una\s+(?:sola\s+)?bomba|bomba\s+(?:el[eé]ctrica|neum[aá]tica)\s+(?:fuera|sola)|fuera\s+de\s+servicio", line, re.IGNORECASE))
        limit = 30.0 if one_pump else 15.0
        if mins > limit:
            out.append(_finding(
                "bop", "critical", "🔴 RECARGA DEL KOOMEY FUERA DE LÍMITE",
                f"Recarga reportada en {mins:g} min; el límite es {limit:g} min "
                f"({'con una fuente de potencia fuera de servicio' if one_pump else 'con el sistema de bombas completo'}).",
                evidence_line=_line_no(t, m.start()), evidence_quote=_quote(t, m.start(), m.end(), 25),
                standard="API Standard 53 / API Spec 16D", op="BOP_TEST",
                suggestion="Revise bombas del acumulador antes de continuar; registre la nueva prueba de recarga.",
            ))
    big_bore = bool(re.search(r"18\s*-?\s*3/4|20\s*-?\s*3/4|21\s*-?\s*1/4", t))
    rx_close = re.compile(
        r"cierr\w*\s+(?:de\s+|del\s+)?(?:los\s+|la\s+|el\s+)?(arietes?(?:\s+\w+)?|pipe\s*rams?|blind\s*rams?|shear\s*rams?|"
        r"(?:preventor\s+)?anular)[^.\n]{0,30}?(\d+(?:\.\d+)?)\s*(?:s|seg|segundos)\b",
        re.IGNORECASE,
    )
    for m in rx_close.finditer(t):
        comp = m.group(1).lower()
        secs = float(m.group(2))
        is_ann = "anular" in comp
        limit = 45.0 if (is_ann and big_bore) else 30.0
        if secs > limit:
            suffix = ' (anular >= 18-3/4")' if (is_ann and big_bore) else ""
            out.append(_finding(
                "bop", "critical", "🔴 TIEMPO DE CIERRE EXCEDIDO",
                f"Cierre de {m.group(1)} en {secs:g} s; el máximo en superficie es {limit:g} s{suffix}.",
                evidence_line=_line_no(t, m.start()), evidence_quote=_quote(t, m.start(), m.end(), 25),
                standard="API Standard 53 (tiempos de cierre, BOP de superficie)", op="BOP_TEST",
                suggestion="Revise presión del acumulador, válvulas de control y líneas hidráulicas; repita la prueba de función.",
            ))
    return out


# ---------------------------------------------------------------------------
# P2 · Balance de llenado al sacar tubería
# ---------------------------------------------------------------------------
DEPTH_RANGE_RX = re.compile(
    r"(?:desde\s+)?(\d{3,5}(?:\.\d+)?)\s*ft\s*(?:a|hasta|-|→)\s*(\d{3,5}(?:\.\d+)?)\s*(?:ft)?", re.IGNORECASE)
FILL_RX = re.compile(
    r"(?:llen[oó]|llenado|llenando|reposici[oó]n|repuso|trip\s*tank|tanque\s+de\s+viaje|bombe[oó]\s+para\s+llenar)"
    r"[^.\n]{0,40}?(\d+(?:\.\d+)?)\s*bbl", re.IGNORECASE)


def check_fill_up_balance(events: List[Any], text: str, profile: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    tubing = resolve_tubing(text, profile)
    if not tubing or not events:
        return out
    steel = (tubing["od"] ** 2 - tubing["id"] ** 2) / BBL_FACTOR
    closed = tubing["od"] ** 2 / BBL_FACTOR
    for ev in events:
        t = getattr(ev, "text", "") or ""
        if not re.search(r"\bpooh\b|sacando|sac[oó]\s+tuber|quebrando", t, re.IGNORECASE):
            continue
        d = DEPTH_RANGE_RX.search(t)
        f = FILL_RX.search(t)
        if not d or not f:
            continue
        top, bottom = float(d.group(1)), float(d.group(2))
        pulled = top - bottom
        if pulled <= 0:
            continue
        actual = float(f.group(1))
        wet = bool(re.search(r"tuber[ií]a\s+llena|\bwet\b|h[uú]meda", t, re.IGNORECASE))
        exp_min = pulled * steel
        exp_max = pulled * (closed if wet else steel) * 1.05
        line = getattr(ev, "line_start", 0) + 1
        calc = (f"{pulled:,.0f} ft × {steel:.5f} bbl/ft (({tubing['od']:g}² − {tubing['id']:g}²)/1029.4"
                f", {tubing['source']})")
        if actual < 0.9 * exp_min:
            out.append(_finding(
                "well-control", "critical", "🔴 LLENADO INSUFICIENTE AL SACAR",
                f"Se sacaron {pulled:,.0f} ft y se repusieron {actual:g} bbl; el desplazamiento de acero mínimo es "
                f"{exp_min:.1f} bbl (calc.: {calc}). Un pozo sub-llenado pierde hidrostática (riesgo de swab/influjo).",
                evidence_line=line, evidence_quote=_norm(f.group(0)),
                standard="API RP 59 / control de pozo en viajes", op="POOH",
                suggestion="Verifique nivel en trip tank y lecturas de llenado; confirme que no hay influjo.",
            ))
        elif actual > 1.5 * exp_max and actual - exp_max > 2.0:
            out.append(_finding(
                "well-control", "warning", "🟠 SOBRE-LLENADO AL SACAR (¿PÉRDIDAS?)",
                f"Se repusieron {actual:g} bbl para {pulled:,.0f} ft; lo esperado es {exp_min:.1f}–{exp_max:.1f} bbl "
                f"(calc.: {calc}{', tubería llena' if wet else ''}). El exceso puede indicar pérdidas a la formación.",
                evidence_line=line, evidence_quote=_norm(f.group(0)),
                standard="API RP 59 / balance de viaje", op="POOH",
                suggestion="Registre la tasa de pérdida (bbl/h) o explique el exceso (limpieza de superficie, etc.).",
            ))
        else:
            out.append(_finding(
                "well-control", "success", "🟢 BALANCE DE LLENADO COHERENTE",
                f"{actual:g} bbl repuestos para {pulled:,.0f} ft (esperado {exp_min:.1f}–{exp_max:.1f} bbl, calc.: {calc}).",
                evidence_line=line, evidence_quote=_norm(f.group(0)), standard="API RP 59", op="POOH",
            ))
    return out


# ---------------------------------------------------------------------------
# P2 · Tapón balanceado (h_bal) y longitud mínima
# ---------------------------------------------------------------------------
PLUG_INTERVAL_RX = re.compile(r"\bde\s+(\d{3,5}(?:\.\d+)?)\s*ft\s+a\s+(\d{3,5}(?:\.\d+)?)\s*ft", re.IGNORECASE)
SLURRY_RX = re.compile(r"(\d+(?:\.\d+)?)\s*bbl\s+(?:de\s+)?(?:lechada|cemento|slurry)|lechada[^.\n]{0,20}?(\d+(?:\.\d+)?)\s*bbl", re.IGNORECASE)
DISP_RX = re.compile(r"desplaz(?:[oó]|amiento)[^.\n]{0,15}?(\d+(?:\.\d+)?)\s*bbl", re.IGNORECASE)
STINGER_RX = re.compile(r"(?:punta\s+de\s+(?:tuber[ií]a|stinger)|stinger|eot)\s*(?:@|a|en)?\s*(\d{3,5}(?:\.\d+)?)\s*ft", re.IGNORECASE)


def _plug_lines(text: str) -> List[Tuple[int, str, re.Match]]:
    res = []
    for i, line in enumerate((text or "").splitlines()):
        if re.search(r"tap[oó]n|plug", line, re.IGNORECASE) and re.search(r"lechada|cement|slurry", line, re.IGNORECASE):
            m = PLUG_INTERVAL_RX.search(line)
            if m:
                res.append((i + 1, line, m))
    return res


def check_balanced_plug(text: str, profile: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    lines = _plug_lines(text)
    if not lines:
        return out
    tubing = resolve_tubing(text, profile)
    casing = resolve_casing(text, profile)
    if not tubing or not casing:
        return out
    cap_tbg = tubing["id"] ** 2 / BBL_FACTOR
    cap_ann = (casing["id"] ** 2 - tubing["od"] ** 2) / BBL_FACTOR
    cap_csg = casing["id"] ** 2 / BBL_FACTOR
    if cap_ann <= 0:
        return out
    for ln, line, m in lines:
        s = SLURRY_RX.search(line)
        dsp = DISP_RX.search(line)
        if not s or not dsp:
            continue
        v_slurry = float(s.group(1) or s.group(2))
        disp = float(dsp.group(1))
        a, b = float(m.group(1)), float(m.group(2))
        st = STINGER_RX.search(line)
        depth = float(st.group(1)) if st else max(a, b)
        h_bal = v_slurry / (cap_ann + cap_tbg)
        v_disp = (depth - h_bal) * cap_tbg
        l_out = v_slurry / cap_csg
        calc = (f"h_bal = {v_slurry:g} / ({cap_ann:.5f} + {cap_tbg:.5f}) = {h_bal:,.0f} ft; "
                f"V_disp = ({depth:,.0f} − {h_bal:,.0f}) × {cap_tbg:.5f} = {v_disp:.1f} bbl "
                f"[tubería {tubing['source']}, casing {casing['source']}]")
        q = _norm(dsp.group(0))
        if disp > v_disp + max(0.5, 0.03 * v_disp):
            out.append(_finding(
                "cementing", "critical", "🔴 TAPÓN SOBREDESPLAZADO",
                f"Se desplazó con {disp:g} bbl y el desplazamiento balanceado es {v_disp:.1f} bbl (calc.: {calc}). "
                f"El exceso ({disp - v_disp:.1f} bbl) empuja el cemento al anular y deja el tope por debajo del programado.",
                evidence_line=ln, evidence_quote=q, standard="API RP 96 / balance de tapón", op="CEMENT_PLUG",
                suggestion="Verifique el TOC con peso antes de continuar; revise el cálculo de desplazamiento.",
            ))
        elif disp < v_disp - max(2.0, 0.10 * v_disp):
            left_ft = (v_disp - disp) / cap_tbg
            out.append(_finding(
                "cementing", "warning", "🟠 TAPÓN SUB-DESPLAZADO",
                f"Se desplazó con {disp:g} bbl frente a {v_disp:.1f} bbl balanceados (calc.: {calc}). Quedarían "
                f"~{left_ft:,.0f} ft de cemento dentro de la tubería (se suele sub-desplazar solo 0.5–2 bbl).",
                evidence_line=ln, evidence_quote=q, standard="API RP 96 / balance de tapón", op="CEMENT_PLUG",
                suggestion="Confirme el volumen real desplazado y si se reversó el exceso; revise la cota del stinger.",
            ))
        else:
            out.append(_finding(
                "cementing", "success", "🟢 DESPLAZAMIENTO BALANCEADO",
                f"{disp:g} bbl desplazados vs {v_disp:.1f} bbl calculados (calc.: {calc}).",
                evidence_line=ln, evidence_quote=q, standard="API RP 96", op="CEMENT_PLUG",
            ))
        reported = abs(a - b)
        if reported and abs(l_out - reported) / reported > 0.15:
            out.append(_finding(
                "cementing", "info", "🔵 LONGITUD TEÓRICA DEL TAPÓN (CALC.)",
                f"Con {v_slurry:g} bbl en casing ID {casing['id']:g}\" el tapón sin tubería mide "
                f"{l_out:,.0f} ft (= {v_slurry:g} / {cap_csg:.5f}); se reporta {reported:,.0f} ft.",
                evidence_line=ln, evidence_quote=_norm(m.group(0)), standard="Balance de tapón", op="CEMENT_PLUG",
                suggestion="Confirme el intervalo con el toque de TOC o revise el volumen de lechada.",
            ))
    return out


def check_plug_min_length(text: str, profile: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    lines = _plug_lines(text)
    if not lines:
        return out
    on_base = bool(re.search(r"\bhmbp\b|\bcibp\b|bridge\s*plug|retenedor|tap[oó]n\s+mec[aá]nico", text or "", re.IGNORECASE))
    prof = profile or {}
    configured = prof.get("min_plug_ft")
    std = prof.get("pna_standard") or "Programa de abandono"
    for ln, line, m in lines:
        length = abs(float(m.group(1)) - float(m.group(2)))
        if configured:
            req = float(prof.get("min_plug_on_base_ft") or configured) if on_base else float(configured)
            if length < req:
                out.append(_finding(
                    "cementing", "warning", "🟠 TAPÓN MÁS CORTO QUE EL MÍNIMO",
                    f"El tapón mide {length:,.0f} ft; el mínimo configurado es {req:,.0f} ft "
                    f"({'sobre base mecánica' if on_base else 'sin base mecánica'}, {std}).",
                    evidence_line=ln, evidence_quote=_norm(m.group(0)), standard=std, op="CEMENT_PLUG",
                    suggestion="Confirme el intervalo con el programa aprobado o justifique la excepción.",
                ))
        else:
            ref = 164.0 if on_base else 328.0
            if length < ref:
                out.append(_finding(
                    "cementing", "info", "🔵 LONGITUD DE TAPÓN · REFERENCIA NORSOK",
                    f"El tapón mide {length:,.0f} ft. Como referencia, NORSOK D-010 pide {ref:,.0f} ft "
                    f"({'50 m sobre base' if on_base else '100 m sin base'}). La ficha del pozo no tiene norma "
                    "de abandono configurada, así que no se marca como error.",
                    evidence_line=ln, evidence_quote=_norm(m.group(0)), standard="NORSOK D-010 (referencia)",
                    op="CEMENT_PLUG",
                    suggestion="Configure pna_standard / min_plug_ft en data/well_profiles.json (ANH, operadora o NORSOK).",
                ))
    return out


# ---------------------------------------------------------------------------
# P2 · Megger: bandas F-T y decaimiento térmico
# ---------------------------------------------------------------------------
R_RX = re.compile(r"(\d+(?:\.\d+)?)\s*(g|m)\s*(?:ohms?|Ω)", re.IGNORECASE)
T_RX = re.compile(r"(\d+(?:\.\d+)?)\s*(?:°|º|deg\s*)\s*([CF])\b", re.IGNORECASE)


def check_megger_bands_thermal(text: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    series: List[Tuple[float, float, int, str]] = []  # (MΩ, °C, línea, cita)
    for i, line in enumerate((text or "").splitlines()):
        if not re.search(r"megger|aislamiento|fase\s*-?\s*tierra|\bf\s*-\s*t\b|phase-to-ground", line, re.IGNORECASE):
            continue
        if re.search(r"fase\s*-?\s*fase|\bf\s*-\s*f\b", line, re.IGNORECASE) and not re.search(r"fase\s*-?\s*tierra|\bf\s*-\s*t\b", line, re.IGNORECASE):
            continue
        r = R_RX.search(line)
        if not r:
            continue
        mohm = float(r.group(1)) * (1000.0 if r.group(2).lower() == "g" else 1.0)
        q = _norm(line[max(0, r.start() - 30):r.end() + 20])
        if mohm < 1.0:
            out.append(_finding("esp", "critical", "🔴 FALLA A TIERRA (MEGGER < 1 MΩ)",
                                f"Aislamiento F-T = {mohm:g} MΩ (< 1 MΩ): falla a tierra.",
                                evidence_line=i + 1, evidence_quote=q, standard="IEEE 43 / práctica ESP", op="ESP",
                                suggestion="Detenga la corrida o recupere el equipo; evalúe con el proveedor."))
        elif mohm < 10.0:
            out.append(_finding("esp", "warning", "🟠 AISLAMIENTO POBRE (1-10 MΩ)",
                                f"Aislamiento F-T = {mohm:g} MΩ: pobre. Evaluar con el proveedor antes de seguir.",
                                evidence_line=i + 1, evidence_quote=q, standard="IEEE 43 / práctica ESP", op="ESP"))
        elif mohm < 100.0:
            out.append(_finding("esp", "warning", "🟠 AISLAMIENTO DEGRADADO (10-100 MΩ)",
                                f"Aislamiento F-T = {mohm:g} MΩ: degradado. Registre tendencia y temperatura.",
                                evidence_line=i + 1, evidence_quote=q, standard="IEEE 43 / práctica ESP", op="ESP"))
        t = T_RX.search(line)
        if t:
            tc = float(t.group(1))
            if t.group(2).upper() == "F":
                tc = (tc - 32.0) * 5.0 / 9.0
            series.append((mohm, tc, i + 1, q))
    for (r1, t1, _, _), (r2, t2, ln2, q2) in zip(series, series[1:]):
        if t2 <= t1 or r2 >= r1:
            continue
        expected = r1 * 0.5 ** ((t2 - t1) / 10.0)
        calc = f"{r1:,.0f} × 0.5^(({t2:.0f} − {t1:.0f})/10) = {expected:,.0f} MΩ"
        if r2 >= 0.7 * expected:
            out.append(_finding("esp", "info", "🔵 CAÍDA DE AISLAMIENTO COHERENTE CON TEMPERATURA",
                                f"Bajó de {r1:,.0f} a {r2:,.0f} MΩ con +{t2 - t1:.0f} °C; lo esperado por temperatura es "
                                f"~{expected:,.0f} MΩ (calc.: {calc}). Es física normal, no indica daño del cable.",
                                evidence_line=ln2, evidence_quote=q2, standard="IEEE 43 (corrección por temperatura)", op="ESP"))
        elif r2 < 0.5 * expected:
            out.append(_finding("esp", "warning", "🟠 CAÍDA DE AISLAMIENTO MAYOR QUE LA TÉRMICA",
                                f"Bajó de {r1:,.0f} a {r2:,.0f} MΩ con +{t2 - t1:.0f} °C; por temperatura se esperaban "
                                f"~{expected:,.0f} MΩ (calc.: {calc}). La diferencia sugiere humedad o daño.",
                                evidence_line=ln2, evidence_quote=q2, standard="IEEE 43 (corrección por temperatura)", op="ESP",
                                suggestion="Revise empalmes/MLE y repita la lectura; compare con el registro anterior."))
    return out


# ---------------------------------------------------------------------------
# P2 · Unidades de velocidad de viaje e inventario EMI
# ---------------------------------------------------------------------------
def check_trip_speed_units(text: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for i, line in enumerate((text or "").splitlines()):
        if not re.search(r"\bsencillos\b|\bsingles\b", line, re.IGNORECASE):
            continue
        m = re.search(r"\d+(?:\.\d+)?\s*(?:stds?|paradas)\s*/\s*h(?:r|ora)?\b", line, re.IGNORECASE)
        if m:
            out.append(_finding(
                "tally", "warning", "🟠 UNIDAD DE VELOCIDAD INCOHERENTE",
                f"Se maniobra en sencillos pero la velocidad se reporta como «{m.group(0)}» (paradas/hora).",
                evidence_line=i + 1, evidence_quote=_norm(m.group(0)), standard="IADC DOR (jts/hr para sencillos)",
                suggestion="Reporte la velocidad en jts/h y ft/h cuando se maniobra en sencillos.", op="POOH",
            ))
    return out


def _num_after(rx: str, s: str) -> Optional[int]:
    m = re.search(rf"(?:{rx})[^\d\n]{{0,12}}(\d+)", s, re.IGNORECASE)
    return int(m.group(1)) if m else None


def check_emi_tally(text: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for i, line in enumerate((text or "").splitlines()):
        if not re.search(r"\bemi\b|inspecci[oó]n\s+electromagn", line, re.IGNORECASE):
            continue
        c1 = _num_after(r"clase\s*i(?!i)\b|class\s*i(?!i)\b", line)
        c2 = _num_after(r"clase\s*ii\b|class\s*ii\b", line)
        rep = _num_after(r"reparables?|repairable", line)
        scrap = _num_after(r"chatarra|scrap|descart\w*|rechazad\w*", line)
        total = _num_after(r"total|acumulad\w*|inspeccionad\w*", line)
        parts = [v for v in (c1, c2, rep, scrap) if v is not None]
        if total is None or len(parts) < 2:
            continue
        s = sum(parts)
        if s != total:
            out.append(_finding(
                "tally", "warning", "🟠 CONTEO EMI NO CUADRA",
                f"Las clases suman {s} juntas pero el total reportado es {total}.",
                evidence_line=i + 1, evidence_quote=_norm(line)[:160], standard="Inspección EMI / tally",
                suggestion="Concilie Clase I/II + Reparable + Chatarra con el acumulado inspeccionado.", op="POOH",
            ))
    return out
