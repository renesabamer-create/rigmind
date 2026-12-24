"""
Reglas de texto compartidas por el auditor y el traductor.

Una sola fuente de verdad para:
  - Glosario ES -> EN petrolero (se inyecta en el prompt de traducción).
  - Correcciones de tipeo de campo (solo casos inequívocos).
  - Detección de frases vacías ("se continúa", "ok" suelto...).
  - Extracción de pares número+unidad (para verificar paridad real).
  - Detección de español residual (para no decir "certificado" sin evidencia).
"""

import re
from typing import Dict, List, Tuple

# ---------------------------------------------------------------------------
# 1. GLOSARIO ES -> EN (términos y siglas que el reporte debe usar)
#    Orden: de más específico a más general. Se inyecta en el prompt de IA y
#    se usa para verificar que la traducción conserve las siglas.
# ---------------------------------------------------------------------------
GLOSSARY: List[Tuple[str, str]] = [
    ("toma de alimentos", "crew meal and rest break"),
    ("personal toma de alimentos y descanso", "crew meal and rest break"),
    ("personal tomando alimentos", "crew meal break"),
    ("reunión preoperacional", "pre-job safety meeting (PJSM)"),
    ("charla preoperacional", "pre-job safety meeting (PJSM)"),
    ("charla de seguridad", "safety meeting"),
    ("checklist diario", "daily tools and equipment inspection"),
    ("pup joint de manejo", "handling pup joint"),
    ("llaves hidráulicas", "hydraulic power tongs"),
    ("manifold de choque", "choke manifold"),
    ("conexiones de líneas", "plumbed surface lines"),
    ("circulación en directa", "forward circulation"),
    ("circulación en reversa", "reverse circulation"),
    ("píldora de limpieza", "cleanout pill"),
    ("goma xántica", "xanthan gum"),
    ("agua industrial", "industrial water"),
    ("agua fresca", "fresh water"),
    ("lechada de cemento", "cement slurry"),
    ("cemento clase g", "Class G cement"),
    ("tapón de fondo", "bottom cement plug"),
    ("tapón balanceado", "balanced cement plug"),
    ("tapón de cemento", "cement plug"),
    ("tapón puente", "bridge plug"),
    ("preflujo", "preflush"),
    ("espesor", "thickness"),
    ("desplazamiento", "displacement"),
    ("retorno limpio", "clean returns"),
    ("pozo lleno", "well full"),
    ("testigos", "surface witness samples"),
    ("succión en backflow", "backflow suction / U-tubing effect"),
    ("bridge plug hidromecánico", "hydro-mechanical bridge plug (HMBP)"),
    ("bola de asentamiento", "setting ball"),
    ("presurizó", "pressured up"),
    ("prueba de integridad", "pressure integrity test"),
    ("carta barton", "Barton circular pressure chart recorder"),
    ("bomba de cementación", "cementing unit"),
    ("preventoras", "BOP stack"),
    ("árbol de producción", "production tree (X-tree)"),
    ("cabeza de pozo", "wellhead"),
    ("tormenta eléctrica", "electrical storm"),
    ("sobretensión", "overpull"),
    ("vueltas a la derecha", "right-hand (RH) turns"),
    ("liberó del hmbp", "released from HMBP"),
    ("sin arrastre", "w/o drag"),
    ("peso neutro", "neutral weight"),
    ("tubería combinada", "tapered workstring"),
    ("tubería llena", "wet string (tubing full)"),
    ("tubería seca", "dry string"),
    ("a rack", "to pipe racks"),
    ("quebrando", "breaking out"),
    ("sencillos", "singles (sgls)"),
    ("parada de seguridad", "safety stand-down"),
    ("parada operativa", "operational shutdown"),
    ("parada por clima", "weather shutdown (NPT-WTR)"),
    ("paradas", "stands (stds)"),
    ("parada", "stand (std)"),
    ("dobles", "doubles (dbls)"),
    ("tubo corto", "pup joint (pup)"),
    ("reducción", "crossover (XO)"),
    ("rosca 8 hilos", "8RD"),
    ("ancla de enganche", "latch anchor (WLA)"),
    ("subestructura", "substructure (sub)"),
    ("cabeza de descarga", "discharge head (disch head)"),
    ("centralizador", "centralizer (cent)"),
    ("etapas", "stages (stg)"),
    ("inferior", "lower (Lwr)"),
    ("superior", "upper (Upr)"),
    ("cable de potencia", "power cable (cbl)"),
    ("conector de motor", "pothead"),
    ("válvula de pie", "standing valve (SV)"),
    ("carrete cabezal", "tubing head spool (THS)"),
    ("válvula hidráulica de choque", "hydraulic choke valve (HCR)"),
    ("válvula de seguridad de tubería", "TIW safety valve"),
    ("base de cemento", "bottom of cement (BOC)"),
    ("tapón puente de hierro fundido", "cast iron bridge plug (CIBP)"),
    ("longitud", "length (Len)"),
    ("acumulado", "cumulative (cum)"),
    ("restante", "remaining (rem)"),
    ("dañado", "damaged (dmg)"),
    ("cada uno", "each (ea)"),
    ("promedio", "average (avg)"),
    ("avance", "progress"),
    ("juntas", "joints (jts)"),
    ("empacadura", "packer"),
    ("válvula de seguridad", "SCSSV"),
    ("niple de asiento", "landing nipple"),
    ("camisa deslizante", "sliding sleeve (SSD)"),
    ("mandril de bolsillo", "side pocket mandrel (SPM)"),
    ("válvula de gas lift", "gas lift valve (GLV)"),
    ("bomba electrosumergible", "electrical submersible pump (ESP)"),
    ("bomba de cavidad progresiva", "progressing cavity pump (PCP)"),
    ("varilla pulida", "polished rod"),
    ("sarta de varillas", "sucker rod string"),
    ("cable mle", "motor lead extension (MLE)"),
    ("superbandas", "superbands"),
    ("overcoupling", "overcoupling"),
    ("megger", "megger test"),
    ("aislamiento", "insulation resistance"),
    ("fase-tierra", "phase-to-ground (FT)"),
    ("fase-fase", "phase-to-phase (FF)"),
    ("dado electromagnético", "wellhead EMI scan"),
    ("dado electromagnetico", "wellhead EMI scan"),
    ("guide wheel", "ESP cable sheave"),
    ("polea de guía de cable", "ESP cable sheave"),
    ("over coupling protector test", "cross-coupling cable protector fit test"),
    ("se quebró tubería", "B/O & L/D tubing"),
    ("se quebro tuberia", "B/O & L/D tubing"),
    ("línea capilar", "capillary line"),
    ("linea capilar", "capillary line"),
    ("líneas capilares", "capillary lines"),
    ("válvula de drenaje", "drain/bleeder valve"),
    ("valvula de drenaje", "drain/bleeder valve"),
    ("válvula de cheque", "check valve"),
    ("standing valve", "standing valve"),
    ("torre", "derrick"),
    ("cañón de casing", "casing gun"),
    ("disparó", "perforated"),
    ("lubricador", "lubricator"),
    ("caja prensaestopa", "stuffing box"),
    ("línea de acero", "slickline"),
    ("alambre", "slickline wire"),
    ("anillo calibrador", "gauge ring"),
    ("impresión de plomo", "lead impression block (LIB)"),
    ("achicador", "bailer"),
    ("martillo hidráulico", "hydraulic jars"),
    ("martillo mecánico", "mechanical jars"),
    ("barra de peso", "stem"),
    ("unión articulada", "knuckle joint"),
    ("pasador de corte", "shear pin"),
    ("prueba de enrollado", "wrap test"),
    ("prueba de torsión", "torsion test"),
    ("prueba de tensión", "pull test"),
    ("corte de cable", "wire cut"),
    ("nudo en rope socket", "rope socket knot"),
    ("cuello de pesca", "fishing neck"),
    ("tomas de peso estático", "static weight checks"),
    ("cizallar pin", "shear pin"),
    ("válvula swab", "swab valve"),
    ("bomba jet", "jet pump"),
    ("sensores de fondo", "downhole memory gauges"),
    ("preventor anular", "annular preventer"),
    ("arietes", "rams"),
    ("prueba en baja", "low-pressure test"),
    ("prueba en alta", "high-pressure test"),
    ("acumulador koomey", "Koomey accumulator unit"),
    ("desarme", "rig down (R/D)"),
    ("arme", "rig up (R/U)"),
    ("movilización", "rig move"),
    ("cargas", "loads"),
    ("recibo de equipo", "rig acceptance / handover"),
    ("tarifa", "day rate"),
    ("reconocimiento de horas", "hour credit adjustment"),
    ("pozo", "well"),
    ("sarta", "string"),
    ("tubería", "tubing"),
    ("peso", "weight"),
    ("presión", "pressure"),
    ("caudal", "rate"),
    ("volumen", "volume"),
    ("densidad", "density"),
    ("profundidad", "depth"),
    ("velocidad", "speed"),
    ("arrastre", "drag"),
    ("tensionar vientos de torre", "pretensioned mast guy wires (API RP 4G)"),
    ("vientos de torre", "mast guy wires"),
    ("cuello de pesca od", "fishing neck OD (F/N OD)"),
    ("testigos de cemento", "surface witness cement samples"),
    ("carta bartón", "Barton circular pressure chart recorder"),
    ("direct circulation", "forward circulation"),
    ("electromagnetic die", "wellhead EMI scan"),
    ("cota", "depth (MD)"),
]

# ---------------------------------------------------------------------------
# 2. SIGLAS que un DOR en inglés debe conservar (para verificación objetiva)
# ---------------------------------------------------------------------------
ACRONYMS: Dict[str, str] = {
    "POOH": "Pulled Out Of Hole",
    "RIH": "Ran In Hole",
    "M/U": "Made Up",
    "B/O": "Broke Out",
    "L/D": "Laid Down",
    "N/U": "Nippled Up",
    "N/D": "Nippled Down",
    "R/U": "Rigged Up",
    "R/D": "Rigged Down",
    "R/M": "Rig Move",
    "WOC": "Waiting On Cement",
    "TOC": "Top Of Cement",
    "HMBP": "Hydro-Mechanical Bridge Plug",
    "BHA": "Bottom Hole Assembly",
    "PJSM": "Pre-Job Safety Meeting",
    "NPT": "Non-Productive Time",
    "PUW": "Pick-Up Weight",
    "SOW": "Slack-Off Weight",
    "ROTW": "Rotating Weight",
    "TBG": "Tubing",
    "CSG": "Casing",
    "CCL": "Casing Collar Locator",
    "PLT": "Production Logging Tool",
    "CBL": "Cement Bond Log",
    "ESP": "Electrical Submersible Pump",
    "PCE": "Pressure Control Equipment",
    "BOP": "Blowout Preventer",
    "SCSSV": "Surface Controlled Subsurface Safety Valve",
    "GLV": "Gas Lift Valve",
    "SPM": "Side Pocket Mandrel",
    "PCP": "Progressing Cavity Pump",
    "SSD": "Sliding Side Door",
    "MLE": "Motor Lead Extension",
    "LIB": "Lead Impression Block",
    "MBL": "Minimum Breaking Load",
    "DAR": "Dielectric Absorption Ratio (60s/30s)",
    "PI": "Polarization Index (10m/1m)",
    "CLP": "Current Leakage Passive (Phoenix, mA)",
    "PIP": "Pump Intake Pressure",
    "PD": "Pump Discharge Pressure",
    "EMI": "Electromagnetic Inspection",
    "kpsi": "Thousand psi",
}

# ---------------------------------------------------------------------------
# 3. CORRECCIONES DE TIPEO DE CAMPO (solo casos inequívocos)
#    (patrón, reemplazo, etiqueta para el hallazgo)
# ---------------------------------------------------------------------------
TYPO_RULES: List[Tuple[str, str, str]] = [
    (r"\bpup\s+joi\s*t(?:\s+de\s+manejo)?\b", "pup joint de manejo", "pup joint"),
    (r"\bxequipos\b", "equipos de superficie", "xequipos"),
    (r"\bmls\s+joints?\b", "MLE (Motor Lead Extension)", "mls joints"),
    (r"\bovercoupling\b", "overcouplings con superbandas", "overcoupling"),
    (r"\bcheck\s*list\b", "checklist", "check list"),
    (r"\blineas\b", "líneas", "lineas"),
    (r"\btuberia\b", "tubería", "tuberia"),
    (r"\brealizo\b", "realizó", "realizó"),
    (r"\bcontinuan\b", "continúan", "continúan"),
    (r"\bcirculacion\b", "circulación", "circulación"),
    (r"\btension[oó]?\s+con\s+(\d+(?:\.\d+)?)\s*klbs?\b", r"tensionó la sarta a \1 klb", "tensionó con"),
]

# Frases vacías que un auditor debe señalar (no se corrigen solas: se sugiere)
VAGUE_PHRASES: List[Tuple[str, str]] = [
    (r"\bse\s+contin[uú]a(?:ron)?\s+(?:con\s+)?(?:las\s+)?(?:operaciones|actividades|trabajos)\b",
     "Reemplace 'se continúa con las operaciones' por la maniobra concreta con cotas, juntas o presiones."),
    (r"\bse\s+realizaron?\s+(?:las\s+)?(?:actividades|trabajos|operaciones)\b",
     "Reemplace 'se realizaron actividades' por la operación específica y su parámetro medible."),
    (r"\b(?:varios|varias|algunos|algunas)\s+(?:jtas?|juntas?|bbl|psi|vueltas?)\b",
     "Cuantifique: un DOR no acepta 'varios' ni 'algunos'."),
    (r"\baprox(?:imadamente)?\.?\s*\d", "Reemplace 'aprox.' por el valor medido exacto."),
    (r"\b(?:qued[oó]|est[aá])\s+ok\b|\bok\s*[,.]?\s*$",
     "Cambie 'ok' suelto por el criterio de aceptación (ej. '0 psi de caída en 15 min')."),
]

# ---------------------------------------------------------------------------
# 4. NÚMEROS + UNIDAD (para paridad real y validaciones)
# ---------------------------------------------------------------------------
UNIT_ALIASES = {
    "ft": "ft", "pies": "ft", "pie": "ft",
    "m": "m", "mts": "m",
    "psi": "psi", "lppc": "psi",
    "bbl": "bbl", "bbls": "bbl",
    "bpm": "bpm",
    "ppg": "ppg",
    "klb": "klb", "klbs": "klb",
    "lb": "lb", "lbs": "lb", "lb/ft": "lb/ft", "#": "lb/ft",
    "min": "min", "minutos": "min", "mins": "min",
    "h": "h", "hr": "h", "hrs": "h", "horas": "h",
    "jtas": "jtas", "juntas": "jtas", "jts": "jtas", "jt": "jtas",
    "sx": "sx", "sacos": "sx",
    "gal": "gal",
    "°f": "°F", "°c": "°C",
    "f": "°F", "c": "°C",
    "gohm": "GΩ", "gω": "GΩ",
    "mohm": "MΩ", "mω": "MΩ",
    "ohm": "Ω", "ω": "Ω",
    "ua": "µA", "µa": "µA",
    "%": "%",
}

NUMBER_UNIT_RE = re.compile(
    r"(?<![\w/])(\d+(?:[.,]\d+)?)\s*"
    r"(lb/ft|klbs?|bbls?|bpm|ppg|psi|ft|pies|mins?|minutos|hrs?|horas?|"
    r"jtas?|juntas|jts?|sx|sacos|gal|°f|°c|gohms?|mohms?|ohms?|gω|mω|ω|µa|ua|"
    r"(?<=[\d\s])(?:f|c)\b|%|m|mts|lbs?|#|h)\b",
    re.IGNORECASE,
)


def to_openwells_ascii(text: str) -> str:
    """Convierte Unicode tipográfico/técnico a ASCII puro seguro para OpenWells."""
    out = text or ""
    if not out:
        return out
    replacements = [
        ("½", "-1/2"), ("¼", "-1/4"), ("¾", "-3/4"),
        ("⅛", "-1/8"), ("⅜", "-3/8"), ("⅝", "-5/8"), ("⅞", "-7/8"),
        ("“", '"'), ("”", '"'), ("″", '"'), ("‘", "'"), ("’", "'"),
        ("—", "-"), ("–", "-"), ("−", "-"),
        ("GΩ", "GOhm"), ("MΩ", "MOhm"), ("Ω", "Ohm"),
        ("µA", "uA"), ("μA", "uA"),
        ("°C", " C"), ("°F", " F"), ("ºC", " C"), ("ºF", " F"),
        ("°", " deg "), ("×", "x"), ("→", "->"),
        (" ", " "),
    ]
    for old, new in replacements:
        out = out.replace(old, new)
    # Compacta espacios dobles creados por reemplazos de grados (ej. "40  C" -> "40 C")
    out = re.sub(r"(\d)\s{2,}(C|F|deg)\b", r"\1 \2", out)
    # Limpia dobles guiones en fracciones tipo "3--1/2"
    out = re.sub(r"(\d)--(\d/\d)", r"\1-\2", out)
    return out


def extract_number_units(text: str) -> List[Tuple[str, str]]:
    """Devuelve [(valor_normalizado, unidad_normalizada)] en orden de aparición."""
    out: List[Tuple[str, str]] = []
    for m in NUMBER_UNIT_RE.finditer(text or ""):
        val = m.group(1).replace(",", ".")
        unit = UNIT_ALIASES.get(m.group(2).lower(), m.group(2).lower())
        out.append((val, unit))
    return out


# ---------------------------------------------------------------------------
# 5. ESPAÑOL RESIDUAL (para QA de traducción, sin falsos negativos burdos)
# ---------------------------------------------------------------------------
SPANISH_RESIDUE_RE = re.compile(
    r"\b(?:"
    r"del|de\s+la|de\s+los|para|por|con\s+el|con\s+la|hacia|hasta|desde|entre|"
    r"alimentos|descanso|conexiones|lineas|líneas|tuber[ií]a|manejo|equipos|"
    r"sacando|primeras|juntas|tension[oó]|corte|arme|desarme|bajo|sobre|"
    r"verific[oó]|baj[oó]|circul[oó]|desplaz[oó]|aplic[oó]|realiz[oó]|"
    r"presuriz[oó]|liber[oó]|sent[oó]|mezcl[oó]|recogi[oó]|evidenci[oó]|"
    r"llen[oó]|aplic[oó]|qued[oó]|inici[oó]|continu[oó]|suspendi[oó]|"
    r"retom[oó]|abri[oó]|cerr[oó]|subi[oó]|baj[oó]|peso|presi[oó]n|caudal|"
    r"volumen|densidad|profundidad|velocidad|arrastre|cota|avance|sarta|"
    r"pozo|equipo|taladro|cemento|lechada|tap[oó]n|espesor|preflujo|"
    r"agua|fresca|industrial|retorno|limpio|lleno|niple|camisa|varilla|"
    r"empacadura|válvula|preventor|ariete|prueba|integridad|acumulador|"
    r"recibo|tarifa|cargas|movilizaci[oó]n|tormenta|el[eé]ctrica|"
    r"clase|grado|rosca|pi[lda]|bola|asentamiento|anclaje|sobretensi[oó]n|"
    r"vueltas|derecha|izquierda|sin|cabeza|pozo|superficie|"
    r"qiny|piny|pcab|pfon|arriba|neutro|abajo"
    r")\b",
    re.IGNORECASE,
)


def normalize_field_contractions(text: str, mode: str = "es_compact") -> str:
    """
    Normalizes informal Spanish field shorthand (Qiny, Piny, Long, arriba/neutro/abajo)
    into compact international SPE/IADC notation (es_compact / en_iadc) or expanded
    narrative English (en_narrative).
    """
    out = text or ""
    if not out:
        return out

    if mode == "en_narrative":
        subs = [
            (r"\bQ\s*iny\b", "injection rate (Qinj)"),
            (r"\bP\s*iny\b", "injection pressure (Pinj)"),
            (r"\bP\s*cab\b", "tubing head pressure (THP)"),
            (r"\bP\s*an\b", "casing head pressure (CHP)"),
            (r"\bP\s*fon\b", "bottom hole pressure (BHP)"),
            (r"\bT\s*cab\b", "wellhead temperature (WHT)"),
            (r"\bT\s*fon\b", "bottom hole temperature (BHT)"),
            (r"\bLong\.?\s*(?=[:=]?\s*\d)", "length "),
            (r"\bProf\.?\s*(?=[:=]?\s*\d)", "measured depth "),
            (r"\bVol\.?\s*acum\.?\b", "cumulative volume"),
            (r"\bVol\.?\s*rec\.?\b", "recovered volume"),
            (r"\barriba\s*[:=]?\s*(\d+(?:[.,]\d+)?\s*(?:k?lbs?|lb))\b", r"pick-up weight \1"),
            (r"\bneutro\s*[:=]?\s*(\d+(?:[.,]\d+)?\s*(?:k?lbs?|lb))\b", r"neutral string weight \1"),
            (r"\babajo\s*[:=]?\s*(\d+(?:[.,]\d+)?\s*(?:k?lbs?|lb))\b", r"slack-off weight \1"),
        ]
    else:
        # Compact SPE/IADC standard for both es_compact and en_iadc
        subs = [
            (r"\bQ\s*iny\b", "Qinj"),
            (r"\bP\s*iny\b", "Pinj"),
            (r"\bP\s*cab\b", "THP"),
            (r"\bP\s*an\b", "CHP"),
            (r"\bP\s*fon\b", "BHP"),
            (r"\bT\s*cab\b", "WHT"),
            (r"\bT\s*fon\b", "BHT"),
            (r"\bSWU\b", "PUW"),
            (r"\bSWD\b", "SOW"),
            (r"\bLong\.?\s*(?=[:=]?\s*\d)", "L "),
            (r"\bProf\.?\s*(?=[:=]?\s*\d)", "MD "),
            (r"\barriba\s*[:=]?\s*(\d+(?:[.,]\d+)?\s*(?:k?lbs?|lb))\b", r"PUW \1"),
            (r"\bneutro\s*[:=]?\s*(\d+(?:[.,]\d+)?\s*(?:k?lbs?|lb))\b", r"SW \1"),
            (r"\babajo\s*[:=]?\s*(\d+(?:[.,]\d+)?\s*(?:k?lbs?|lb))\b", r"SOW \1"),
        ]
        if mode == "en_iadc":
            subs.extend([
                (r"\bVol\.?\s*acum\.?\b", "Cum Vol"),
                (r"\bVol\.?\s*rec\.?\b", "Rec Vol"),
            ])

    for pat, repl in subs:
        out = re.sub(pat, repl, out, flags=re.IGNORECASE)
    return out


# Términos en inglés prohibidos o Spanglish (v3 Gate 1/2) para verificar salida EN
PROHIBITED_EN_TERMS: List[Tuple[str, str]] = [
    (r"\bdirect\s+circulation\b", "forward circulation"),
    (r"\belectromagnetic\s+die\b", "wellhead EMI scan"),
    (r"\btoma\s+of\s+alimentos\b", "crew meal and rest break"),
    (r"\bcorte\s+of\s+cable\b", "cut ESP power cable"),
    (r"\bconexiones\s+of\s+l[ií]neas\b", "plumbed surface lines"),
    (r"\bover\s*-?\s*coupling\s+protector\s+tests?\b", "cross-coupling cable protector fit test"),
    (r"\bguide\s+wheel\b", "ESP cable sheave"),
    (r"\b(?:torque|torqued)\b[^.\n]{0,30}\bguy\s+wires?\b", "pretensioned guy wires (lb/klb, API RP 4G)"),
    (r"\bguy\s+wires?\b[^.\n]{0,30}\b(?:torque|torqued)\b", "pretensioned guy wires (lb/klb, API RP 4G)"),
    (r"\b(?:tero|megger)\s+stop\s*#?\s*\d+\b", "stand (std) — 'parada' = tubular stand, NOT 'stop'"),
    (r"\bat\s+stop\s*#?\s*\d+\b", "at stand (std) — 'parada' = tubular stand, NOT 'stop'"),
]


def check_prohibited_en_terms(text: str) -> List[Tuple[str, str]]:
    """Devuelve [(término encontrado, reemplazo recomendado)] en un texto en inglés."""
    hits: List[Tuple[str, str]] = []
    seen = set()
    for pat, repl in PROHIBITED_EN_TERMS:
        m = re.search(pat, text or "", re.IGNORECASE)
        if m:
            found = re.sub(r"\s+", " ", m.group(0)).strip()
            if found.lower() not in seen:
                seen.add(found.lower())
                hits.append((found, repl))
    return hits


def spanish_residue(text: str) -> List[str]:
    """Palabras en español detectadas en el texto (deduplicadas, orden de aparición)."""
    seen, out = set(), []
    for m in SPANISH_RESIDUE_RE.finditer(text or ""):
        w = m.group(0).lower()
        if w not in seen:
            seen.add(w)
            out.append(w)
    return out


def split_sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[.;:])\s+|\n+", text)
    return [p.strip() for p in parts if p and p.strip()]
