"""Playbooks técnicos multi-disciplina para auditoría y traducción en tiempo de ejecución.

Destila el conocimiento de los especialistas (.agents/agents/) para inyectarlo
dinámicamente según la disciplina detectada en el reporte o fragmento.
"""

from typing import Any, Dict, List, Optional

DISCIPLINES: Dict[str, Dict[str, Any]] = {
    "SLICKLINE": {
        "label": "Slickline / Línea de acero & PCE",
        "agent": "slickline",
        "auditor_playbook": (
            "Especialidad SLICKLINE & PCE (API Spec 9A / API 53):\n"
            "- Exige calibre y metalurgia de alambre (ej. 0.125\" IPS/EIPS, 316L, Incoloy) y su límite seguro <= 60% MBL (0.125\" IPS ~1,676 lb de 2,794 lb).\n"
            "- Verifica prueba física del alambre (torsion test para carbono, wrap test >= 8 vueltas para inoxidable/aleación), corte preventivo (~5 ft) y pull test del rope socket.\n"
            "- Verifica PCE: Tree Connection, Pump-In/QTS, Wireline BOP, Lubricadores (longitud > longitud BHA), Stuffing Box/Packoff; válvulas de árbol cerradas y prueba en baja (250-350 psi) + alta (x min, 0 caída).\n"
            "- Verifica sarta (rope socket, swivel, stem, knuckle joint, spang/hydraulic jars, pulling/shifting tool, gauge ring, paraffin cutter, LIB, bailer), velocidades de corrida (ft/hr y ft/min), pesos en Martin Decker y ciclos de martilleo/shear pin.\n"
            "- CONSERVA SIEMPRE el tipo exacto de herramienta (ej. 'paraffin cutter 7.25\"', nunca lo acortes a solo '7.25\"').\n"
            "- Pull test: SOW < SW < PUW siempre (inversión = error crítico de dato). Si las lecturas quedan ~0.55-0.65x del modelo (alambre boyante + BHA), sugiere cero de la celda, calibre mal reportado o ángulo de polea (F = 2·T·sin(θ/2)). Barra sólida 1-7/8\" ≈ 9.40 lb/ft.\n"
            "- Velocidades de corrida y paradas de seguridad son PRÁCTICA DE LA OPERADORA, no norma API: cítalas como tal.\n"
            "- Para series de Pull Test multi-profundidad usa formato compacto: `Pull tests (PUW / SW / SOW):` seguido de `3,000 ft: 270 / 180 / 140 lb` por línea, dejando cualquier observación técnica (cero/ángulo de polea o caída de SOW) en `agent_findings` (Caja 3) y no dentro del texto limpio del reporte."
        ),
        "translator_glossary": (
            "Slickline IADC terms: Rigged up Slickline unit, 0.125\" IPS/EIPS wire, torsion/wrap/pull test, wire cut, rope socket knot, "
            "lubricator, stuffing box, wireline BOP, pulling tool (SB/JDC/GS), shifting tool (D-2), spang/hydraulic jars, stem, knuckle joint, "
            "gauge ring, lead impression block (LIB), bailer, sheared pin, Martin Decker weight indicator, 0 psi bleed-off."
        ),
    },
    "WIRELINE": {
        "label": "Wireline Eléctrico / Cañoneo / Registros",
        "agent": "wireline",
        "auditor_playbook": (
            "Especialidad WIRELINE ELÉCTRICO, CAÑONEO Y REGISTROS (API RP 67):\n"
            "- Exige tipo de cable/herramienta (cañón, spf, fase/phasing, cargas, o sonda CBL-VDL/PLT/USIT/MFL), profundidad correlacionada con CCL y referencia.\n"
            "- Para cañoneo: verifica weak point, tensión de línea antes y después del disparo, confirmación de detonación 100% en superficie y protocolo de silencio radial / voltaje parásito.\n"
            "- Weak point: peso de sarta en fluido < weak point < 50% de la ruptura del cable; overpull > 80% del weak point = alerta.\n"
            "- Puerta HERO antes de armar detonadores: silencio radial, protección catódica apagada, voltaje parásito < 0.05 V. Disparos fallidos = crítico.\n"
            "- Para PCE: prueba de lubricador y cabeza de inyección de grasa (baja 250-350 psi x 5-10 min + alta al MASP x 10-15 min, 0 caída)."
        ),
        "translator_glossary": (
            "Wireline IADC terms: Electric wireline, casing gun, spf, phasing, Casing Collar Locator (CCL) correlation pass, "
            "CBL-VDL, PLT, USIT, weak point, line tension before/after firing, 100% detonation verified at surface, grease injection head."
        ),
    },
    "CEMENT_PLUG": {
        "label": "Cementación / Tapones / Squeeze / P&A",
        "agent": "cementing",
        "auditor_playbook": (
            "Especialidad CEMENTACIÓN, SQUEEZE Y P&A (NORSOK D-010 / API RP 96 / API Spec 10A):\n"
            "- Exige intervalo exacto (base a tope en ft MD) y que la resta coincida con el espesor reportado.\n"
            "- Exige preflujo (bbl), volumen de lechada (bbl), densidad (ppg), sacos (sx) y rendimiento (cu.ft/sk), clase de cemento, tasa (bpm), presión (psi) y desplazamiento (bbl).\n"
            "- Verifica WOC (8-12 h o fraguado confirmado), toque de cemento (TOC) con 10-15 klb, backflow/succión y 2-3 testigos de superficie.\n"
            "- Tapón balanceado: h_bal = V_lechada / (Cap_anular + Cap_tubería) y V_desplazamiento = (Prof_stinger - h_bal) x Cap_tubería. Usar la longitud final del tapón en lugar de h_bal SOBREDESPLAZA el tapón.\n"
            "- Longitud mínima del tapón: la del programa aprobado / regulación nacional (Colombia: ANH / MinEnergía). Si no se indica, referencia NORSOK D-010: 100 m MD (~328 ft) sin base, 50 m MD (~164 ft) sobre base mecánica/cemento verificada. Indica cuál aplicaste.\n"
            "- Squeeze por hesitación: prueba de inyectividad, ciclos de 1-2 bbl con pausas de 10-20 min, presión final por debajo de estallido/retenedor/fractura y 15 min sin caída."
        ),
        "translator_glossary": (
            "Cementing/P&A IADC terms: Spotted balanced cement plug from X ft to Y ft MD (Z ft thickness), pre-flush, Class G cement slurry @ X ppg (sx, yield cu.ft/sk), "
            "displaced w/ X bbl, observed backflow suction, caught surface witness samples, WOC, tagged TOC w/ X klb."
        ),
    },
    "HMBP": {
        "label": "Tapones Puente / Empacaduras (HMBP / CIBP / RBP)",
        "agent": "well-control",
        "auditor_playbook": (
            "Especialidad TAPONES PUENTE Y BARRERAS MECÁNICAS (NORSOK D-010):\n"
            "- Exige OD, tipo (HMBP/CIBP/RBP), profundidad (ft MD), método y presión de asentamiento (escalones + corte).\n"
            "- Verifica prueba mecánica de anclaje (sobretensión/overpull en klb x 5-10 min, <= 80% de la cedencia mínima del tubular, y compresión/slack-off 5-10 klb), vueltas de liberación (10-12 RH) e integridad hidráulica (500-1,000 psi x 15 min, 0 caída, carta Barton)."
        ),
        "translator_glossary": (
            "Bridge plug IADC terms: Set X\" Hydro-Mechanical Bridge Plug (HMBP) @ X ft MD, stepped pressure to X psi (sheared ball seat), "
            "verified anchor w/ X klb overpull x X min, slacked off X klb, released w/ X RH turns, pressure tested integrity to X psi x X min (0 psi bleed-off)."
        ),
    },
    "BOP_TEST": {
        "label": "Control de Pozo / BOP / Cabezal",
        "agent": "bop",
        "auditor_playbook": (
            "Especialidad CONTROL DE POZO & BOP (API Standard 53 / API 16A):\n"
            "- Toda prueba de BOP/árbol/choque exige prueba en baja (250-350 psi x >= 5 min) y prueba en alta (MASP/rating x min) con 0 caída o criterio exacto.\n"
            "- Si la baja pasó de 500 psi debe purgarse a 0 psi y reiniciarse (la alta energiza elastómeros y oculta fugas en baja).\n"
            "- Prueba inicial (arme/mantenimiento): arietes y múltiple al 100% del RWP más bajo; anular al 70% de su RWP. Subsecuente (<= 21 días): MASP o presión del programa.\n"
            "- Koomey (API 53 / API 16D): precarga típica 1,000 psi ±10% en sistemas de 3,000 psi; cierre de arietes <= 30 s, anular < 18-3/4\" <= 30 s, anular >= 18-3/4\" <= 45 s; recarga con bombas <= 15 min (NO 5 min), <= 30 min con una fuente fuera.\n"
            "- Rating de BOP/árbol/cabezal API 6A en psi o kpsi (5,000 psi = 5 kpsi), NUNCA en klb. SCSSV (API RP 14B): fuga máx. 400 cc/min líquido o 15 scf/min gas."
        ),
        "translator_glossary": (
            "BOP/Well Control IADC terms: Tested annular preventer / pipe rams / blind rams / choke manifold low to X psi x X min and high to X psi x X min (0 psi bleed-off), Koomey accumulator."
        ),
    },
    "POOH": {
        "label": "Tubulares / Viaje de Sarta (POOH / RIH / Tally)",
        "agent": "tally",
        "auditor_playbook": (
            "Especialidad TUBULARES, BHA Y TALLY (API Spec 5CT / IADC):\n"
            "- Exige descripción del tubular (OD, peso lb/ft, grado, rosca), BHA, intervalo (desde ft hasta ft), avance de juntas (cur/tot y %), velocidad (jts/h o ft/h) y pesos PUW/SOW/ROTW/arrastre (klb).\n"
            "- Para tubería con inspección EMI: registrar conteo acumulado (Class II + Repairable + Mechanical Damage), 3 mediciones de diámetro de cable, Twin Stop y Crown-O-Matic.\n"
            "- Verifica que los cálculos cur/tot vs % y los pesos en klb (no '68000 klb') sean coherentes.\n"
            "- Llenado del pozo al sacar: bbl bombeados vs ft sacados x desplazamiento de acero ((OD²-ID²)/1029.4, +3-5% por upsets). 3-1/2\" 9.3#: 0.00320 bbl/ft. Llenado insuficiente = riesgo de swab/caída de nivel.\n"
            "- Unidades de velocidad: no reportar std/hr si se saca en sencillos (jts/hr); dobles = 2 jts/std, triples = 3 jts/std.\n"
            "- EMI: Clase I/II + Reparable + Chatarra = acumulado inspeccionado; stock en torre = medidas - bajadas."
        ),
        "translator_glossary": (
            "Tubulars IADC terms: POOH / RIH BHA w/ 3-1/2\" 9.3# L-80 EUE tubing singles from X ft to Y ft MD (cur/tot jts, X% progress), "
            "running speed X jts/hr (X ft/hr), PUW X klb, SOW X klb, ROTW X klb, drag X klb."
        ),
    },
    "RIH": {
        "label": "Tubulares / Bajada de Sarta (RIH / Tally)",
        "agent": "tally",
        "auditor_playbook": (
            "Especialidad TUBULARES, BHA Y TALLY (API Spec 5CT / IADC):\n"
            "- Exige descripción del tubular (OD, peso lb/ft, grado, rosca), BHA, intervalo (desde ft hasta ft), avance de juntas (cur/tot y %), velocidad (jts/h o ft/h) y pesos PUW/SOW/ROTW/arrastre (klb)."
        ),
        "translator_glossary": (
            "Tubulars IADC terms: RIH BHA w/ 3-1/2\" 9.3# L-80 EUE tubing from X ft to Y ft MD, running speed X jts/hr (X ft/hr), PUW X klb, SOW X klb, torque X ft-lb."
        ),
    },
    "ESP": {
        "label": "Levantamiento Artificial (ESP / PCP / Gas Lift / Varillas)",
        "agent": "esp",
        "auditor_playbook": (
            "Especialidad LEVANTAMIENTO ARTIFICIAL (API RP 11S / 11B / IEEE 43):\n"
            "- Megger F-T (bandas continuas): >= 1 GΩ excelente; 100 MΩ-1 GΩ aceptable; 10-100 MΩ degradado; 1-10 MΩ pobre; < 1 MΩ falla a tierra. El aislamiento cae ~50% por cada +10 °C: una caída que coincide con el aumento de temperatura es física normal, NO daño de cable.\n"
            "- Para ESP: verificar aislamiento Megger (MΩ/GΩ fase-fase FF y fase-tierra FT), DAR (60s/30s >= 1.4), PI/IP (10m/1m 2.0-4.0; pierde validez si R_1min > 5 GΩ), resistencia trifásica F-F (A-B/B-C/C-A, balance <= 2-3%) y longitud real del carrete conectado.\n"
            "- Para sensores Phoenix / TERO Assure: no confundir CLP (mA, pasivo del sensor) con corriente de fuga Megger (µA). Validar PIP y PD contra hidrostática real (0.052 x ppg x TVD); con bomba apagada durante RIH debe cumplirse PD < PIP.\n"
            "- Secuencia de válvulas y capilares: diferenciar Drain/Bleeder Valve (pin de cizallamiento), Check Valve y Standing Valve en perfil F/R/X. Si bajan líneas capilares, exigir prueba de presión/continuidad, fluido de llenado y conteo acumulado de protectores OC (over-coupling) + MJ (mid-joint).\n"
            "- Para Gas Lift: mandriles SPM, profundidad, tipo de válvula (IPO/PPO/orificio/dummy), presión de domo y TRO = P_domo / (1 - R), y herramienta kickover.\n"
            "- Para Jet Pump: modelo, número de boquilla/garganta, camisa o niple de asiento, confirmación de asentamiento/desasentamiento por peso, fluido motriz (BPD) y presión de inyección.\n"
            "- Para Varillas/PCP: grado, OD, longitud, espaciamiento y torque/RPM."
        ),
        "translator_glossary": (
            "Artificial lift IADC terms: Electrical Submersible Pump (ESP), Motor Lead Extension (MLE), Megger test phase-to-phase (FF) / phase-to-ground (FT), "
            "DAR (60s/30s), PI (10m/1m), CLP (Current Leakage Passive, mA), PIP/PD (psi), TI/TM (°C), VBX (g), "
            "ESP cable sheave, cross-coupling cable protector fit test, superbands, capillary lines, drain/bleeder valve, check valve, standing valve, "
            "Y-tool, Side Pocket Mandrel (SPM), Gas Lift Valve (GLV), kickover tool, sucker rod string, PCP."
        ),
    },
    "FISHING": {
        "label": "Pesca y Molienda con Tubería",
        "agent": "tally",
        "auditor_playbook": (
            "Especialidad PESCA Y MOLIENDA (con sarta de trabajo):\n"
            "- Exige tope del pez (TOF en ft), herramienta de pesca (overshot + OD grapa, spear, junk basket, fresa/mill), tensión/overpull en klb, torque/RPM/WOB en molienda y recuperación en superficie."
        ),
        "translator_glossary": (
            "Fishing/Milling IADC terms: Top of Fish (TOF) @ X ft MD, overshot w/ X\" grapple, fishing jar, jarred/pulled X klb overpull, latched and recovered fish to surface; milled @ X RPM, X klb WOB."
        ),
    },
    "MILLING": {
        "label": "Molienda / Fresado",
        "agent": "tally",
        "auditor_playbook": (
            "Especialidad MOLIENDA / FRESADO:\n"
            "- Exige tipo y OD de fresa/molino, intervalo molido (ft), parámetros (WOB klb, RPM, tasa de bombeo bpm, presión psi) y descripción de retornos/viruta."
        ),
        "translator_glossary": (
            "Milling IADC terms: Milled w/ X\" flat bottom / tapered mill from X ft to Y ft MD @ X klb WOB, X RPM, X bpm / X psi, clean metal cuttings at shakers."
        ),
    },
    "STIMULATION": {
        "label": "Estimulación / Acidificación / Bombeo Hidráulico",
        "agent": "well-control",
        "auditor_playbook": (
            "Especialidad ESTIMULACIÓN E HIDRÁULICA:\n"
            "- Exige fluido/ácido (tipo, %, volumen bbl), etapas/preflujo, tasa (bpm), presión de inyección/ruptura (psi), ISIP y retornos/flowback.\n"
            "- Presión máx. en superficie = (G_frac x TVD) - P_hidrostática + fricción - margen (200-500 psi), sin exceder estallido de tubería ni rating del empaque.\n"
            "- HSE con HCl / HF: EPP químico, ducha/lavaojos y gel de gluconato de calcio en locación."
        ),
        "translator_glossary": (
            "Stimulation IADC terms: Matrix acidizing / stimulation w/ X bbl X% HCl @ X bpm / X psi, breakdown pressure X psi, ISIP X psi, flowed back X bbl."
        ),
    },
    "COILED_TUBING": {
        "label": "Coiled Tubing (Tubería Flexible)",
        "agent": "conveyance",
        "auditor_playbook": (
            "Especialidad COILED TUBING (API RP 5C7):\n"
            "- Exige OD/grado de CT, profundidad alcanzada (ft), tasa de bombeo / N2, presión de circulación, peso de sarta/arrastre y fatiga del carrete (%).\n"
            "- Velocidad anular = 1029.4 x Q_bpm / (ID_csg² - OD_CT²) ft/min; debe superar el deslizamiento de arena (~90-120 ft/min en fluido claro).\n"
            "- Fatiga local del carrete > 80% = crítico. Espuma: calidad 65-80% en fondo."
        ),
        "translator_glossary": (
            "Coiled Tubing IADC terms: RIH X\" Coiled Tubing (CTU) to X ft MD, washed sand / N2 lifting @ X bpm / X scf/min, WHP X psi, circulating pressure X psi."
        ),
    },
    "CIRCULATION": {
        "label": "Circulación / Acondicionamiento de Pozo",
        "agent": "well-control",
        "auditor_playbook": (
            "Especialidad CIRCULACIÓN Y CONTROL DE FLUIDOS:\n"
            "- Exige sentido (directa/reversa), fluido/píldora (tipo, densidad ppg, volumen bbl), tasa (bpm), presión (psi) y condición de retornos.\n"
            "- Salmueras: densidad, TCT por debajo de la temperatura mínima, turbidez (NTU). Hidrostática = 0.052 x ppg x TVD. Fluido de control: KFD = SITP / (0.052 x TVD) + densidad actual + margen."
        ),
        "translator_glossary": (
            "Circulation IADC terms: Forward / reverse circulated X bbl X ppg brine / cleanout pill @ X bpm / X psi to clean returns. "
            "NEVER write 'direct circulation' (circulación en directa = forward circulation)."
        ),
    },
    "RIG_MOVE": {
        "label": "Movilización / Arme / Desarme (Rig Move)",
        "agent": "rig-move",
        "auditor_playbook": (
            "Especialidad MOVILIZACIÓN, ARME, IZAJE Y LOGÍSTICA (API RP 4G / API RP 2D):\n"
            "- Exige avance R/D, R/M, R/U (%), conciliación de cargas (movidas/totales) y hora exacta de recibo/liberación de equipo para corte de tarifa.\n"
            "- VIENTOS DE TORRE / GUY WIRES: exige pretensión en lb o klb medida con dinamómetro, verificación de templadores/grapas y prueba de anclas (API RP 4G). NUNCA uses ni pidas 'torque' en vientos de torre (el torque aplica a roscas y bridas, no a cables de retenida).\n"
            "- IZAJE / GRÚAS / BRAZO ARTICULADO: exige capacidad, peso de la carga, permiso de izaje crítico/plan de izaje y prueba preoperacional."
        ),
        "translator_glossary": (
            "Rig Move IADC terms: Rig Down (R/D) X%, Rig Move (R/M) X% (cur/tot loads), Rig Up (R/U) X%, rig acceptance / handover @ HH:MM hrs, lump sum / day rate, "
            "guy wire pretension X lb / klb (measured w/ dynamometer, NEVER 'applied torque'), anchor pull test (API RP 4G), mast safety dogs pinned, lifting plan."
        ),
    },
    "NPT": {
        "label": "Tiempo No Productivo (NPT) / Seguridad (HSE)",
        "agent": "hse",
        "auditor_playbook": (
            "Especialidad HSE & NPT:\n"
            "- Clasificar NPT con código (convención RigMind, adaptar a la lista de la operadora): NPT-WTR (clima / nivel de tormenta), NPT-SAF (parada de seguridad), NPT-MEC (falla del taladro), NPT-3P (falla de tercero: ESP, slickline, wireline, cementación), NPT-WOO (espera de órdenes/logística). Comidas/descansos contractuales = CREW (no NPT salvo contrato).\n"
            "- Productivas + NPT + CREW = horas del lapso. Eficiencia = productivas / lapso x 100.\n"
            "- El tema del PJSM debe corresponder a la siguiente maniobra (detectar temas copiados de turnos anteriores)."
        ),
        "translator_glossary": (
            "HSE/NPT IADC terms: Non-Productive Time (NPT) due to Weather (Level III electrical storm) / Mechanical breakdown / Third-party equipment failure / Waiting on orders; "
            "crew meal and rest break (toma de alimentos); Pre-Job Safety Meeting (PJSM), JSA, PTW."
        ),
    },
}


def get_discipline_stack(primary: Optional[str], text: str = "", limit: int = 3) -> List[Dict[str, Any]]:
    """Disciplina principal + hasta (limit-1) secundarias detectadas en el texto.

    Un turno real mezcla maniobras (ESP + RIH + prueba de presión); inyectar
    solo la primera pierde los playbooks de las demás. Se deduplican perfiles
    que comparten playbook (POOH/RIH) o que caen al mismo fallback.
    """
    codes: List[str] = []
    if primary:
        codes.append(primary)
    if text:
        try:
            from src.engine.completeness import detect_ops  # import tardío: evita ciclos
            codes.extend(detect_ops(text))
        except Exception:
            pass
    stack: List[Dict[str, Any]] = []
    seen_playbooks = set()
    for c in codes:
        prof = get_discipline_profile(c)
        key = prof["auditor_playbook"][:80]
        if key in seen_playbooks:
            continue
        seen_playbooks.add(key)
        stack.append(prof)
        if len(stack) >= max(1, limit):
            break
    if not stack:
        stack.append(get_discipline_profile(None))
    return stack


def build_playbook_block(primary: Optional[str], text: str = "", lang: str = "es", limit: int = 3) -> str:
    """Texto listo para el prompt: playbook principal + secundarios."""
    stack = get_discipline_stack(primary, text, limit=limit)
    field = "auditor_playbook" if lang == "es" else "translator_glossary"
    parts: List[str] = []
    for i, prof in enumerate(stack):
        if lang == "es":
            head = "Disciplina principal detectada" if i == 0 else "Disciplina secundaria en el mismo texto"
        else:
            head = "DISCIPLINE FOCUS" if i == 0 else "SECONDARY DISCIPLINE"
        parts.append(f"{head}: {prof['label']}\n{prof[field]}")
    return "\n\n".join(parts)


def get_discipline_profile(op_code: Optional[str]) -> Dict[str, Any]:
    """Devuelve el playbook de la disciplina (con fallback general)."""
    code = (op_code or "").upper().strip()
    if code in DISCIPLINES:
        return {"code": code, **DISCIPLINES[code]}
    if code in ("SWABBING", "WELLHEAD", "SAFETY"):
        fallback = "BOP_TEST" if code == "WELLHEAD" else ("NPT" if code == "SAFETY" else "CIRCULATION")
        return {"code": code, **DISCIPLINES[fallback]}
    return {
        "code": "GENERAL",
        "label": "Intervención de Pozos (General)",
        "agent": "lead-intervention",
        "auditor_playbook": (
            "Especialidad INTERVENCIÓN GENERAL DE POZOS (Workover / Completions):\n"
            "- Verifica maniobra principal, herramientas/OD, profundidades (desde/hasta ft MD), presiones (psi x min), volúmenes (bbl), tasas (bpm) y pesos/tensiones."
        ),
        "translator_glossary": (
            "Use standard IADC/SPE terminology: POOH, RIH, M/U, B/O, L/D, N/U, N/D, R/U, R/D, PJSM, PUW, SOW, ROTW, MD, TVD."
        ),
    }


def list_selectable_disciplines() -> List[Dict[str, str]]:
    """Lista ordenada para el selector de disciplina en la UI."""
    order = [
        "SLICKLINE", "WIRELINE", "CEMENT_PLUG", "HMBP", "BOP_TEST",
        "POOH", "ESP", "FISHING", "MILLING", "STIMULATION",
        "COILED_TUBING", "CIRCULATION", "RIG_MOVE", "NPT",
    ]
    return [{"code": c, "label": DISCIPLINES[c]["label"]} for c in order if c in DISCIPLINES]
