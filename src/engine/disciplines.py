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
            "- Para PCE: prueba de lubricador y cabeza de inyección de grasa (baja 250-350 psi + alta al MASP)."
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
            "- Verifica WOC (horas), toque de cemento (TOC) con peso en klb, backflow/succión y testigos de superficie."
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
            "- Verifica prueba mecánica de anclaje (sobretensión/overpull en klb x min y compresión/slack-off), vueltas de liberación e integridad hidráulica (psi x min, 0 caída)."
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
            "- Diferenciar preventor anular vs arietes (ciegos, tubería, corte) y verificar tiempos de cierre Koomey."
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
            "- Verifica que los cálculos cur/tot vs % y los pesos en klb (no '68000 klb') sean coherentes."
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
            "- Para ESP: verificar aislamiento Megger (MΩ/GΩ fase-fase FF y fase-tierra FT), DAR (60s/30s >= 1.4), PI/IP (10m/1m 2.0-4.0; pierde validez si R_1min > 5 GΩ), resistencia trifásica F-F (A-B/B-C/C-A, balance <= 2-3%) y longitud real del carrete conectado.\n"
            "- Para sensores Phoenix / TERO Assure: no confundir CLP (mA, pasivo del sensor) con corriente de fuga Megger (µA). Validar PIP y PD contra hidrostática real (0.052 x ppg x TVD); con bomba apagada durante RIH debe cumplirse PD < PIP.\n"
            "- Secuencia de válvulas y capilares: diferenciar Drain/Bleeder Valve (pin de cizallamiento), Check Valve y Standing Valve en perfil F/R/X. Si bajan líneas capilares, exigir prueba de presión/continuidad, fluido de llenado y conteo acumulado de protectores OC (over-coupling) + MJ (mid-joint).\n"
            "- Para Gas Lift: mandriles SPM, profundidad, tipo de válvula (IPO/orificio/dummy) y herramienta kickover.\n"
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
            "- Exige fluido/ácido (tipo, %, volumen bbl), etapas/preflujo, tasa (bpm), presión de inyección/ruptura (psi), ISIP y retornos/flowback."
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
            "- Exige OD/grado de CT, profundidad alcanzada (ft), tasa de bombeo / N2, presión de circulación, peso de sarta/arrastre y fatiga del carrete (%)."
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
            "- Exige sentido (directa/reversa), fluido/píldora (tipo, densidad ppg, volumen bbl), tasa (bpm), presión (psi) y condición de retornos."
        ),
        "translator_glossary": (
            "Circulation IADC terms: Forward / reverse circulated X bbl X ppg brine / cleanout pill @ X bpm / X psi to clean returns."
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
            "- Clasificar causa raíz del NPT (Clima / Nivel tormenta, Falla mecánica, Espera de órdenes/logística, Seguridad), impacto en horas y acciones de mitigación/PJSM."
        ),
        "translator_glossary": (
            "HSE/NPT IADC terms: Non-Productive Time (NPT) due to Weather (Level III electrical storm) / Mechanical breakdown / Waiting on orders; Pre-Job Safety Meeting (PJSM), JSA."
        ),
    },
}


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
