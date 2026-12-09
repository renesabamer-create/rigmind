import os
import json
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Optional

from src.engine.auditor import PROFILES_FILE, load_well_profile, run_audit
from src.engine.disciplines import list_selectable_disciplines
from src.engine.translator import audit_translation_qaqc, translate_to_iadc_english
from src.engine.llm_network import test_ai_provider_connection, detect_provider
from src.engine.learning_memory import delete_from_memory, load_memory, save_to_memory
from src.engine import store
from src.engine.export import build_docx, build_xlsx

app = FastAPI(title="RigMind - Asistente de reportes de pozo")
app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")), name="static")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _key_paths():
    """Ruta principal fuera de OneDrive; ruta legada para no perder la clave existente."""
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".rigmind")
    return [
        os.path.join(local, "RigMind", "api_key"),
        os.path.join(BASE_DIR, "data", ".api_key"),
    ]


def server_api_key() -> Optional[str]:
    for env_k in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY"):
        v = os.environ.get(env_k)
        if v and v.strip():
            return v.strip()
    for path in _key_paths():
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
            except Exception:
                continue
            if not content:
                continue
            if ":" in content:
                _, content = content.split(":", 1)
            return content.strip() or None
    return None


def _persist_api_key(key: str, provider: str) -> Optional[str]:
    try:
        path = _key_paths()[0]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"{provider}:{key}")
        try:
            os.chmod(path, 0o600)
        except Exception:
            pass
        return path
    except Exception as e:
        return f"ERROR: {e}"


def _apply_api_key(key: str, provider: str) -> str:
    prov = detect_provider(key, requested=provider)
    env = {
        "deepseek": "DEEPSEEK_API_KEY",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "groq": "GROQ_API_KEY",
        "gemini": "GEMINI_API_KEY",
    }.get(prov, "GEMINI_API_KEY")
    for k in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY"):
        os.environ.pop(k, None)
    os.environ[env] = key
    return prov


if server_api_key():
    _apply_api_key(server_api_key(), "auto")


class ApiKeyConfigRequest(BaseModel):
    api_key: str
    provider: Optional[str] = "auto"

class TestApiKeyRequest(BaseModel):
    api_key: str
    provider: Optional[str] = "auto"

class AuditRequest(BaseModel):
    raw_text: str
    well_name: Optional[str] = "Yopo-1"
    period_start: Optional[str] = "00:00"
    period_end: Optional[str] = "24:00"
    api_key: Optional[str] = None
    provider: Optional[str] = "auto"
    use_ai: Optional[bool] = True
    persist_well_state: Optional[bool] = False
    baseline_text: Optional[str] = None
    mode: Optional[str] = "auto"
    discipline_override: Optional[str] = None
    context_hint: Optional[str] = None

class TranslateRequest(BaseModel):
    polished_spanish: str
    well_name: Optional[str] = "Yopo-1"
    api_key: Optional[str] = None
    provider: Optional[str] = "auto"
    discipline: Optional[str] = None
    style: Optional[str] = "iadc"

class VerifyTranslationRequest(BaseModel):
    english_text: str
    spanish_text: str

class SaveMemoryRequest(BaseModel):
    category: str
    operation: str
    spanish_exemplar: str
    english_iadc: str
    learning_tip: str

class ReportPayload(BaseModel):
    well: Optional[str] = "Well"
    report_date: Optional[str] = None
    period_start: Optional[str] = "00:00"
    period_end: Optional[str] = "24:00"
    raw_text: Optional[str] = ""
    spanish: str = ""
    english: Optional[str] = ""
    findings: Optional[list] = []
    completeness: Optional[int] = 0
    completeness_data: Optional[dict] = {}
    checklist_state: Optional[dict] = {}
    operations: Optional[list] = []

def _server_key_provider() -> Optional[str]:
    for prov, env_k in (
        ("deepseek", "DEEPSEEK_API_KEY"),
        ("openai", "OPENAI_API_KEY"),
        ("anthropic", "ANTHROPIC_API_KEY"),
        ("groq", "GROQ_API_KEY"),
        ("gemini", "GEMINI_API_KEY"),
    ):
        v = os.environ.get(env_k)
        if v and v.strip():
            return prov
    k = server_api_key()
    return detect_provider(k, requested="auto") if k else None


@app.get("/api/config/api-key-status")
async def get_api_key_status():
    k = server_api_key()
    return {"has_key": bool(k), "provider": _server_key_provider() if k else None}


@app.post("/api/config/test-server-key")
async def api_test_server_key():
    k = server_api_key()
    if not k:
        return JSONResponse({"success": False, "error": "No hay clave guardada en el servidor."}, status_code=400)
    return test_ai_provider_connection(k, provider=_server_key_provider() or "auto")

@app.post("/api/config/test-api-key")
async def api_test_key(req: TestApiKeyRequest):
    key = req.api_key.strip()
    if not key:
        return JSONResponse({"success": False, "error": "La clave no puede estar vacía."}, status_code=400)
    return test_ai_provider_connection(key, provider=req.provider or "auto")

@app.post("/api/config/api-key")
async def save_api_key(req: ApiKeyConfigRequest):
    key = req.api_key.strip()
    if not key:
        return JSONResponse({"error": "La clave no puede estar vacía."}, status_code=400)
    prov = _apply_api_key(key, req.provider or "auto")
    res = _persist_api_key(key, prov)
    if isinstance(res, str) and res.startswith("ERROR"):
        return JSONResponse({"error": f"No se pudo guardar la clave: {res[7:]}"}, status_code=500)
    return {"status": "ok", "has_key": True, "provider": prov, "stored_in": res}

@app.delete("/api/config/api-key")
async def delete_api_key():
    for k in ["GEMINI_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY"]:
        os.environ.pop(k, None)
    for path in _key_paths():
        if os.path.exists(path):
            try:
                os.remove(path)
            except Exception:
                pass
    return {"status": "ok", "has_key": False}

@app.post("/api/audit")
async def api_audit(req: AuditRequest):
    """
    Etapa 1: audita el reporte de un lapso, lo sanea y devuelve la completitud
    por operación con hallazgos verificables (evidencia + norma + sugerencia).
    """
    raw_text = req.raw_text.strip()
    if not raw_text:
        return JSONResponse({"error": "El texto de entrada está vacío."}, status_code=400)
    if len(raw_text) > 60000:
        return JSONResponse({"error": "El reporte supera 60.000 caracteres. Divídalo por día o por turno."}, status_code=413)

    effective_key = (req.api_key or "").strip() or server_api_key()
    return run_audit(
        raw_text,
        period_start=req.period_start or "00:00",
        period_end=req.period_end or "24:00",
        api_key=effective_key,
        provider=req.provider or "auto",
        well_name=req.well_name if req.well_name is not None else "Yopo-1",
        use_ai=True if req.use_ai is None else bool(req.use_ai),
        use_well_state=True,
        persist_well_state=bool(req.persist_well_state),
        baseline_text=req.baseline_text,
        mode=req.mode or "auto",
        discipline_override=req.discipline_override or None,
        context_hint=req.context_hint or None,
    )

@app.post("/api/translate")
async def api_translate(req: TranslateRequest):
    """
    Etapa 2: traduce el texto en español YA revisado y completado por el usuario
    al inglés técnico IADC, y devuelve la verificación objetiva de la traducción.
    """
    text = req.polished_spanish.strip()
    if not text:
        return JSONResponse({"error": "El reporte saneado para traducir está vacío."}, status_code=400)

    effective_key = (req.api_key or "").strip() or server_api_key()
    english_translation, engine_source, trans_qaqc = translate_to_iadc_english(
        text, api_key=effective_key, provider=req.provider or "auto",
        well_name=req.well_name or "Well",
        discipline=req.discipline or None,
        style=req.style or "iadc",
    )
    return {
        "english_iadc": english_translation,
        "engine_source": engine_source,
        "translation_qaqc": trans_qaqc,
    }

@app.get("/api/disciplines")
async def api_disciplines():
    return {"disciplines": list_selectable_disciplines()}

@app.post("/api/translate/verify")
async def api_translate_verify(req: VerifyTranslationRequest):
    if not req.english_text.strip() or not req.spanish_text.strip():
        return JSONResponse({"error": "Se requiere texto en español e inglés para verificar."}, status_code=400)
    return {"translation_qaqc": audit_translation_qaqc(req.english_text, req.spanish_text)}

@app.post("/api/memory/save")
async def api_save_memory(req: SaveMemoryRequest):
    success = save_to_memory(req.model_dump())
    return {"success": success}

@app.delete("/api/memory/{item_id}")
async def api_delete_memory(item_id: str):
    return {"ok": delete_from_memory(item_id)}

def _export_response(blob: bytes, fmt: str, well: str, report_date: str) -> Response:
    safe_well = "".join(c for c in (well or "Well") if c.isalnum() or c in "-_") or "Well"
    safe_date = (report_date or "").replace("/", "-") or "report"
    filename = f"DOR_{safe_well}_{safe_date}.{fmt}"
    media = {
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }[fmt]
    return Response(content=blob, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/reports")
async def api_reports():
    return {"reports": store.list_reports()}


@app.get("/api/report/{report_id}")
async def api_report_get(report_id: int):
    rep = store.get_report(report_id)
    if not rep:
        return JSONResponse({"error": "Reporte no encontrado."}, status_code=404)
    return rep


@app.post("/api/report/save")
async def api_report_save(req: ReportPayload):
    if not req.spanish.strip():
        return JSONResponse({"error": "No hay reporte en español para guardar."}, status_code=400)
    payload = req.model_dump()
    new_id = store.save_report(payload)
    extracted = store.extract_well_state_from_text(req.spanish)
    if extracted and (req.well or "").strip():
        store.upsert_well_state(req.well, extracted)
    return {"ok": True, "id": new_id}


@app.put("/api/report/{report_id}")
async def api_report_update(report_id: int, req: ReportPayload):
    payload = req.model_dump()
    ok = store.update_report(report_id, payload)
    if ok:
        extracted = store.extract_well_state_from_text(req.spanish)
        if extracted and (req.well or "").strip():
            store.upsert_well_state(req.well, extracted)
    return {"ok": ok}


@app.delete("/api/report/{report_id}")
async def api_report_delete(report_id: int):
    return {"ok": store.delete_report(report_id)}


@app.get("/api/wells")
async def api_wells():
    wells = []
    try:
        with open(PROFILES_FILE, "r", encoding="utf-8") as f:
            wells.extend(list(json.load(f).keys()))
    except Exception:
        pass
    for w in store.list_known_wells():
        if w not in wells:
            wells.append(w)
    return {"wells": wells}


@app.get("/api/well/{well_name}/state")
async def api_well_state(well_name: str):
    return {
        "well": well_name,
        "profile": load_well_profile(well_name),
        "state": store.get_well_state(well_name),
        "last_report": store.get_last_report_for_well(well_name),
    }


@app.delete("/api/well/{well_name}/state")
async def api_well_state_delete(well_name: str):
    return {"ok": store.delete_well_state(well_name)}


@app.post("/api/report/export/{fmt}")
async def api_export_current(fmt: str, req: ReportPayload):
    if fmt not in ("docx", "xlsx"):
        return JSONResponse({"error": "Formato no soportado (use docx o xlsx)."}, status_code=400)
    data = req.model_dump()
    try:
        blob = build_docx(data) if fmt == "docx" else build_xlsx(data)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)
    return _export_response(blob, fmt, data.get("well") or "Well", data.get("report_date") or "")


@app.get("/api/report/{report_id}/export/{fmt}")
async def api_export_saved(report_id: int, fmt: str):
    if fmt not in ("docx", "xlsx"):
        return JSONResponse({"error": "Formato no soportado (use docx o xlsx)."}, status_code=400)
    rep = store.get_report(report_id)
    if not rep:
        return JSONResponse({"error": "Reporte no encontrado."}, status_code=404)
    data = {
        "well": rep["well"], "report_date": rep["report_date"],
        "period_start": rep["period_start"], "period_end": rep["period_end"],
        "spanish": rep["spanish"], "english": rep["english"],
        "findings": rep["findings"], "completeness": rep["completeness"],
    }
    try:
        blob = build_docx(data) if fmt == "docx" else build_xlsx(data)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)
    return _export_response(blob, fmt, rep["well"], rep["report_date"] or "")


@app.get("/api/memory")
async def api_get_memory():
    return load_memory()

@app.get("/api/sample")
async def api_sample():
    sample_text = """POZO: Yopo-1
FECHA: 24-Nov-2026
EQUIPO: ERR TSW-01
OPERADORA: Sabana Resources / CONTRATISTA: TSW
FLUIDO: 9.2 ppg KCl
DÍA: 4 de 8

07:00 - 08:00: Realizó reunión de seguridad y preoperacional con todo el personal, revisó procedimiento para retomar operaciones. SWU: 42.5 klb y SWD: 37.7 klb, ok.
08:00 - 09:30: Continuó RIH BHA No. 1 BPHM CSG 7" con TBG 3 1/2" EU 9.3 lb/ft en sencillos desde 5473 ft hasta 5720 ft, SWU 45 klb, SWD: 39.5 klb, vel: 10 jtas/h = 313 ft/h.
09:30 - 11:00: Sentó Bridge Plug hidromecánico de 7" @ 5720 ft: bombeó a 1.5 bpm con bola de 1.25", presurizó hasta 3200 psi observando caída súbita a 0 psi. Verificó anclaje con 40 klb de sobretensión (86 klb total) x 5 min. Bajó sarta y aplicó 7 klb sobre el HMBP. Aplicó tensión nuevamente hasta 86 klb x 10 min.
11:00 - 12:00: Liberó del HMBP con 10 vueltas a la derecha bajo 48 klb de tensión. Bombeó 10 bbl agua industrial pozo lleno y probó integridad del HMBP 7" con 500 psi x 15 min con bomba de cementación, ok.
12:00 - 13:00: Personal tomando alimentos (almuerzo).
13:00 - 16:00: Circuló píldora de limpieza: 5 bbl surfactante @ 1.5 bpm + 5 bbl goma xántica @ 1.5 bpm. Desplazó con 220 bbl agua @ 3 bpm con 200 psi.
16:00 - 16:30: Charla preoperacional para balanceo de tapón de cemento de fondo.
16:30 - 18:00: NPT Clima: Suspendió operaciones por tormenta eléctrica N-III.
18:00 - 18:30: Retomó charla de seguridad antes de cementar.
18:30 - 20:00: Mezcló cemento y realizó tapón de fondo de 5720 ft a 5331 ft, 146 ft de espesor así: 5 bbl preflujo agua fresca, 16 bbl lechada cemento 15.8 ppg Clase G Holcim ____ a 3 bpm con 80 psi. Desplazó con 36 bbl de agua. Evidenció succión en backflow. Recogió 3 testigos.
20:00 - 22:00: POOH BHA No. 1 con tubería combinada quebrando 25 jtas a racks desde 5720 ft hasta 4944 ft. SWU 40 klb sin arrastre.
22:00 - 22:30: Conectó cabeza y reversó 60 bbl hasta retorno limpio. POOH hasta 4788 ft. Inició tiempo de WOC.
22:30 - 24:00: WOC (1.5/10 h), avance 15%."""
    return {"sample_text": sample_text}

@app.get("/", response_class=HTMLResponse)
async def index():
    html_content = """<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>RigMind | Asistente de reportes de pozo</title>
    <link rel="icon" type="image/svg+xml" href="/static/favicon.svg?v=8">
    <link rel="shortcut icon" href="/static/favicon.svg?v=8">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&family=Space+Grotesk:wght@500;600;700&family=Hanken+Grotesk:wght@400;500;600&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="/static/app.css?v=23">
</head>
<body>

    <!-- TOP TELEMETRY BAR (STICKY ULTRA-COMPACT) -->
    <header class="top-sticky-header">
        <div class="header-row">
            <div class="logo-area" title="RigMind · Asistente de reportes de pozo">
                <img src="/static/favicon.svg?v=8" alt="RigMind" class="brand-logo">
                <div class="logo-title"><span class="brand-rig">Rig</span><span class="brand-mind">Mind</span></div>
            </div>

            <div class="meta-controls">
                <label class="hdr-lbl">Pozo:</label>
                <input type="text" id="wellNameInput" list="wellSuggestions" class="meta-input" value="Aislado" style="width:84px" onchange="refreshWellContextBadge()" title="Escriba el pozo o deje 'Aislado' para fragmentos independientes">
                <datalist id="wellSuggestions"><option value="Aislado"></option></datalist>
                <button class="btn btn-ghost btn-compact" id="btnWellContext" onclick="openWellContextModal()" title="Ver perfil y estado heredado del pozo">🧭</button>
                <button class="btn btn-ghost btn-compact" id="btnNextShift" onclick="startNextShift()" title="Iniciar siguiente turno del pozo conservando el estado vivo">⏭️</button>

                <span class="hdr-sep lapso-group">|</span>
                <label class="hdr-lbl lapso-group">Lapso:</label>
                <input type="text" id="periodStartInput" class="meta-input lapso-group" value="00:00" style="width:48px" title="Hora de inicio del lapso (HH:MM)">
                <span class="lapso-group" style="color:var(--text-muted);font-size:0.7rem;">→</span>
                <input type="text" id="periodEndInput" class="meta-input lapso-group" value="24:00" style="width:48px" title="Hora final del lapso (HH:MM o 24:00)">
                <span class="badge badge-amber" id="timeBalanceBadge" title="Cobertura del lapso">—</span>

                <span class="hdr-sep">|</span>
                <select id="historySelect" class="meta-input" style="max-width:165px" onchange="loadSelectedReport()" title="Historial de reportes guardados">
                    <option value="">— historial —</option>
                </select>
                <button class="btn btn-ghost btn-compact" id="btnDeleteReport" onclick="deleteSelectedReport()" style="display:none; color:#F87171;" title="Eliminar reporte seleccionado del historial">🗑️</button>
                <button class="btn btn-ghost btn-compact" id="btnLoadSample" onclick="loadSampleData()" title="Cargar reporte de ejemplo Yopo-1">📂</button>
            </div>

            <div class="header-right">
                <button class="btn btn-ghost btn-compact" id="btnThemeToggle" onclick="toggleTheme()" title="Cambiar entre Modo Oscuro y Modo Claro">☀️</button>
                <button class="btn btn-ghost btn-compact" id="btnHelpModal" onclick="openHelpModal()" title="Guía rápida de uso y atajos de teclado">❓ Ayuda</button>
                <button class="btn btn-ghost btn-compact" id="btnLayoutMode" onclick="cycleLayoutMode()" title="Cambiar distribución: Horizontal (Carril) | 2×2 Clásica | Enfoque Revisión (2+3) | Enfoque Traducción (2+4)">↔️ Horizontal</button>
                <div class="completeness-pill" id="completenessPill" title="Pegue el reporte y presione '⚡ 1. Auditar' para ver completitud">
                    <span>📊</span>
                    <span id="tierLabel" style="color:var(--text-muted)">Sin analizar</span>
                </div>
                <div id="apiVaultContainer" class="vault-wrapper"></div>
            </div>
        </div>
        <div class="tabs-bar" id="tabsBar"></div>
        <div class="header-progress-track">
            <div class="progress-bar" id="maturityProgressBar"></div>
        </div>
        <span id="missingTipsText" style="display:none;"></span>
        <span id="rigStatusBadge" style="display:none;"></span>
    </header>


    <!-- 4-BOX MAIN WORKSPACE -->
    <nav class="mobile-quick-nav" aria-label="Navegación rápida móvil">
        <a href="#box1Card">1. Crudo</a>
        <a href="#box2Card">2. Revisar</a>
        <a href="#box3Card">3. Hallazgos</a>
        <a href="#box4Card">4. Inglés</a>
    </nav>
    <div class="h-rail-bar" id="hRailBar" aria-label="Navegación horizontal de cajas">
        <div class="h-rail-pairs">
            <button type="button" class="btn btn-ghost btn-compact h-pair-btn active" data-pair="1-2" onclick="focusHorizontalPair('1-2')" title="Ver Caja 1 y Caja 2 lado a lado">📝 1 ↔ 2 Auditar</button>
            <button type="button" class="btn btn-ghost btn-compact h-pair-btn" data-pair="2-3" onclick="focusHorizontalPair('2-3')" title="Ver Caja 2 y Caja 3 lado a lado">✏️ 2 ↔ 3 Completar</button>
            <button type="button" class="btn btn-ghost btn-compact h-pair-btn" data-pair="2-4" onclick="focusHorizontalPair('2-4')" title="Colapsar Caja 3 y comparar Caja 2 ↔ Caja 4 lado a lado">🚀 2 ↔ 4 Traducir</button>
            <button type="button" class="btn btn-ghost btn-compact h-pair-btn" data-pair="all" onclick="focusHorizontalPair('all')" title="Expandir las 4 cajas en carril horizontal">↔️ Ver las 4</button>
        </div>
        <span class="h-rail-hint">Carril horizontal · Use ◀ en cada caja para colapsar o expandir</span>
    </div>
    <div class="grid-4box">

        <!-- CAJA 1: ENTRADA CRUDA (ESPAÑOL) -->
        <div class="card" id="box1Card" onclick="if(this.classList.contains('is-collapsed')) toggleBoxCollapse('box1Card', event)">
            <div class="card-header">
                <div class="card-title"><button type="button" class="btn-collapse-box" onclick="toggleBoxCollapse('box1Card', event)" title="Colapsar / expandir Caja 1">◀</button><span>📝</span> CAJA 1: Entrada Cruda (Español)</div>
                <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
                    <select id="auditModeSelect" class="meta-input" style="padding:3px 6px; font-size:0.72rem;" title="Auto detecta si hay horas; Nota libre analiza fragmentos sin horas">
                        <option value="auto">🤖 Auto (Horas / Nota)</option>
                        <option value="fragment">📝 Nota libre (sin horas)</option>
                        <option value="timed">🕒 Turno con horas</option>
                    </select>
                    <button class="btn btn-ghost" id="btnAuditParagraph" onclick="auditActiveParagraph()" title="Auditar solo el párrafo/bloque donde está el cursor y actualizarlo en Caja 2 sin sobrescribir los demás">🎯 Auditar párrafo</button>
                    <button class="btn" id="btnAuditStage1" onclick="runStage1Audit()" title="Auditar todo el texto (Ctrl+Enter)">⚡ 1. Auditar Reporte</button>
                </div>
            </div>
            <div class="card-body">
                <div class="editor-highlight-wrap" id="box1EditorWrap">
                    <div id="box1Backdrop" class="editor-backdrop" aria-hidden="true"></div>
                    <textarea id="rawTextInput" class="editor-box" placeholder="Pegue aquí un reporte completo (con horas) o cualquier fragmento/nota aislada de operaciones (sin horas)..."></textarea>
                </div>
                <div class="status-strip">
                    <span>Duración calculada: <b id="calcDurText">0.0 h</b></span>
                    <span id="gapNoticeText" style="color:var(--amber)"></span>
                </div>
            </div>
        </div>

        <!-- CAJA 2: REPORTE SANEADO & EDITOR INTERACTIVO (ESPAÑOL) -->
        <div class="card" id="box2Card" onclick="if(this.classList.contains('is-collapsed')) toggleBoxCollapse('box2Card', event)">
            <div class="card-header">
                <div class="card-title"><button type="button" class="btn-collapse-box" onclick="toggleBoxCollapse('box2Card', event)" title="Colapsar / expandir Caja 2">◀</button><span>✏️</span> CAJA 2: Reporte Saneado & Auditoría (Español)</div>
                <div style="display:flex; gap:6px; flex-wrap:wrap;">
                    <button class="btn btn-ghost" id="btnNextPlaceholder" onclick="focusNextPlaceholder()" style="color:var(--amber); border-color:rgba(245, 158, 11, 0.4);" title="Saltar y seleccionar el siguiente campo pendiente [___] (o presione Tab dentro del editor)">🎯 Llenar [___]</button>
                    <button class="btn btn-ghost" id="btnToggleBlocks" onclick="toggleBlocksMode()" title="Alternar entre texto completo y edición por bloques horarios">🧱 Por bloques</button>
                    <button class="btn btn-ghost" id="btnReauditBox2" onclick="reauditBox2()" title="Re-evaluar el texto ya editado en la Caja 2 (sin usar IA, instantáneo)">🔄 Re-auditar</button>
                    <button class="btn btn-ghost" id="btnToggleDiff" onclick="toggleDiffMode()" title="Alternar entre modo editor interactivo y vista comparativa diff">🔍 Ver Diff</button>
                    <button class="btn btn-emerald" id="btnTranslateStage2" onclick="runStage2Translate()" style="font-weight:700;" title="Traducir a inglés de operaciones usando la IA seleccionada">🚀 2. Traducir a Inglés IADC</button>
                </div>
            </div>
            <div class="card-body">
                <div class="editor-highlight-wrap" id="box2EditorWrap">
                    <div id="box2Backdrop" class="editor-backdrop" aria-hidden="true"></div>
                    <textarea id="polishedTextInput" class="editor-box" placeholder="Aquí aparecerá el reporte saneado tras presionar '⚡ 1. Auditar Reporte'. Complete aquí los campos resaltados [completar: ...] y luego traduzca."></textarea>
                </div>
                <div id="diffViewBox" class="diff-view-box" style="display:none;">Vista comparativa: rojo = lo que se corrigió, verde = la corrección, ámbar = campos por completar.</div>
                <div id="blocksEditorBox" class="blocks-editor-box" style="display:none;"></div>
                
                <!-- BARRA DE ESTADO DEL LAPSO Y DEL REPORTE -->
                <div class="preflight-strip" id="preflightStrip">
                    <span style="font-weight:700; color:var(--text-muted); text-transform:uppercase;">Estado:</span>
                    <span class="pf-chip" id="pfHoursChip">⏱️ Lapso: sin analizar</span>
                    <span class="pf-chip" id="pfMathChip">📐 Aritmética: sin analizar</span>
                    <span class="pf-chip" id="pfNormsChip">📏 Completitud: sin analizar</span>
                    <span class="pf-chip" id="pfBlanksChip">✍️ Campos faltantes: —</span>
                    <button type="button" class="pf-chip pf-tips-btn" id="btnToggleTips" onclick="toggleTipsDrawer()" style="display:none; cursor:pointer;" title="Mostrar u ocultar consejos del auditor">💡 Consejos ▾</button>
                </div>

                <ul class="tips-list" id="tipsListContainer" style="display:none;"></ul>
            </div>
        </div>

        <!-- CAJA 3: AUDITORÍA TÉCNICA -->
        <div class="card" id="box3Card" onclick="if(this.classList.contains('is-collapsed')) toggleBoxCollapse('box3Card', event)">
            <div class="card-header">
                <div class="card-title"><button type="button" class="btn-collapse-box" onclick="toggleBoxCollapse('box3Card', event)" title="Colapsar / expandir Caja 3">◀</button><span>🔎</span> CAJA 3: Lista de chequeo y hallazgos</div>
                <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
                    <select id="disciplineSelect" class="meta-input" style="padding:2px 6px; font-size:0.71rem; max-width:210px;" onchange="onDisciplineChange()" title="Disciplina detectada automáticamente (puede cambiarla si el texto es ambiguo)">
                        <option value="">🧭 Disciplina: Auto</option>
                    </select>
                    <span class="badge badge-cyan" id="findingsCountBadge">Sin analizar</span>
                </div>
            </div>
            <div class="card-body">
                <div class="chk-filter-bar" id="chkFilterBar" style="display:none;">
                    <button type="button" class="chk-filter-btn active" data-filter="all" onclick="setChecklistFilter('all')">Todos <span id="cntAll">0</span></button>
                    <button type="button" class="chk-filter-btn" data-filter="pending" onclick="setChecklistFilter('pending')">⏳ Pendientes <span id="cntPending">0</span></button>
                    <button type="button" class="chk-filter-btn" data-filter="done" onclick="setChecklistFilter('done')">✅ Resueltos <span id="cntDone">0</span></button>
                    <button type="button" class="chk-filter-btn" data-filter="dismissed" onclick="setChecklistFilter('dismissed')">🚫 Descartados <span id="cntDismissed">0</span></button>
                </div>
                <div class="findings-list" id="findingsListContainer">
                    <div style="font-size:0.8rem; color:var(--text-muted); padding:10px;">
                        Al auditar verá aquí, en orden de gravedad:
                        <br>• <b>Errores demostrables</b> (restas de tapón, avance de juntas, cargas, presiones fuera de norma) con la línea y la cita.
                        <br>• <b>Qué falta completar</b> por operación: POOH/RIH, HMBP, tapón de cemento, prueba de BOP, circulación, wireline, rig move, ESP, NPT.
                        <br>• <b>Sugerencias de redacción</b> para frases sin contenido técnico.
                        <br>Todo hallazgo indica la norma o práctica aplicable y cómo corregirlo en la Caja 2.
                    </div>
                </div>
            </div>
        </div>

        <!-- CAJA 4: TRADUCCIÓN EN INGLÉS -->
        <div class="card" id="box4Card" onclick="if(this.classList.contains('is-collapsed')) toggleBoxCollapse('box4Card', event)">
            <div class="card-header">
                <div class="card-title"><button type="button" class="btn-collapse-box" onclick="toggleBoxCollapse('box4Card', event)" title="Colapsar / expandir Caja 4">◀</button><span>🇬🇧</span> CAJA 4: Traducción a inglés</div>
                <div style="display:flex; gap:4px; flex-wrap:wrap; align-items:center;">
                    <select id="translationStyleSelect" class="meta-input" style="padding:3px 6px; font-size:0.71rem;" title="Estilo de salida en inglés técnico">
                        <option value="iadc">⚡ IADC</option>
                        <option value="narrative">📄 Narrativo</option>
                    </select>
                    <button class="btn btn-ghost" id="btnRetranslateParagraph" onclick="retranslateActiveParagraph()" title="Re-traducir solo el párrafo activo sin regenerar todo el reporte">🎯 Re-traducir párrafo</button>
                    <button class="btn btn-ghost" id="btnToggleAligned" onclick="toggleAlignedView()" title="Ver tabla comparativa hora a hora (Español ↔ Inglés)">🔀 Alineada</button>
                    <button class="btn btn-emerald" id="btnUpdateReport" onclick="updateCurrentReport()" style="display:none;" title="Actualizar el reporte cargado en el historial (Ctrl+S)">💾 Actualizar</button>
                    <button class="btn btn-ghost" id="btnSaveReport" onclick="saveReport()" title="Guardar como nuevo reporte en el historial local (Ctrl+S)">💾 Guardar</button>
                    <button class="btn btn-ghost" onclick="copyEnglishTranslation()" title="Copiar texto en inglés">📋 Copiar</button>
                    <div class="menu-wrap">
                        <button type="button" class="btn btn-ghost" onclick="toggleDropdown('exportMenu', event)" title="Exportar Word, Excel o DOR Bilingüe">⬇ Exportar ▾</button>
                        <div id="exportMenu" class="dropdown-menu" onclick="event.stopPropagation()">
                            <button type="button" onclick="exportReport('docx'); closeDropdowns();">⬇ Word (.docx)</button>
                            <button type="button" onclick="exportReport('xlsx'); closeDropdowns();">⬇ Excel (.xlsx)</button>
                            <button type="button" onclick="copyBilingualDOR(); closeDropdowns();">📑 Copiar DOR Bilingüe</button>
                        </div>
                    </div>
                    <div class="menu-wrap">
                        <button type="button" class="btn btn-ghost" onclick="toggleDropdown('memoryMenu', event)" title="Guardar ejemplo o consultar Memoria Dorada">⭐ Memoria ▾</button>
                        <div id="memoryMenu" class="dropdown-menu" onclick="event.stopPropagation()">
                            <button type="button" onclick="saveToGoldenMemory(); closeDropdowns();">⭐ Guardar ejemplo</button>
                            <button type="button" onclick="openMemoryModal(); closeDropdowns();">📚 Ver Memoria Dorada</button>
                        </div>
                    </div>
                </div>
            </div>
            <div class="card-body">
                <div class="editor-highlight-wrap" id="box4EditorWrap">
                    <div id="box4Backdrop" class="editor-backdrop" aria-hidden="true"></div>
                    <textarea id="englishOutputBox" class="editor-box english-box" placeholder="Aquí aparecerá el texto en inglés después del Paso 2 (editable antes de copiar o exportar)..."></textarea>
                </div>
                <div id="alignedViewBox" class="aligned-view-box" style="display:none;"></div>
                <div style="display:flex; justify-content:space-between; align-items:center; font-size:0.75rem; color:var(--text-muted); margin-top:4px; flex-wrap:wrap; gap:6px;">
                    <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
                        <span>⚡ <b id="translationEngineBadge" style="color:var(--amber)">En espera del Paso 2</b></span>
                        <span id="translationAuditBadge" class="badge badge-cyan" style="display:none;">Verificación</span>
                        <span id="dataParityBadge" class="badge badge-cyan" style="display:none;">Datos</span>
                        <button class="btn btn-ghost btn-compact" id="btnVerifyEnglish" onclick="verifyEnglishBox()" title="Re-verificar números, siglas y español residual sin gastar IA">✓ Verificar QA/QC</button>
                    </div>
                    <span id="copyConfirmNotice" style="color:var(--emerald)"></span>
                </div>
            </div>
        </div>


    </div>

    <!-- MODAL: CONTEXTO Y ESTADO VIVO DEL POZO -->
    <div id="wellContextModal" class="modal-backdrop" style="display:none;" onclick="if(event.target===this) closeModal('wellContextModal')">
        <div class="modal-card">
            <div class="modal-head">
                <span>🧭 Contexto del Pozo: <b id="modalWellTitle">—</b></span>
                <button class="btn btn-ghost btn-compact" onclick="closeModal('wellContextModal')">✕</button>
            </div>
            <div class="modal-body" id="wellContextBody">Cargando...</div>
        </div>
    </div>

    <!-- MODAL: MEMORIA DORADA (FEW-SHOT) -->
    <div id="memoryModal" class="modal-backdrop" style="display:none;" onclick="if(event.target===this) closeModal('memoryModal')">
        <div class="modal-card modal-card-wide">
            <div class="modal-head">
                <span>📚 Memoria Dorada (Ejemplos aprobados)</span>
                <button class="btn btn-ghost btn-compact" onclick="closeModal('memoryModal')">✕</button>
            </div>
            <div class="modal-body" id="memoryModalBody">Cargando...</div>
        </div>
    </div>

    <!-- MODAL: GUARDAR EN MEMORIA DORADA -->
    <div id="saveMemoryModal" class="modal-backdrop" style="display:none;" onclick="if(event.target===this) closeModal('saveMemoryModal')">
        <div class="modal-card">
            <div class="modal-head">
                <span>⭐ Guardar ejemplo en Memoria Dorada</span>
                <button class="btn btn-ghost btn-compact" onclick="closeModal('saveMemoryModal')">✕</button>
            </div>
            <div class="modal-body">
                <label class="hdr-lbl">Nombre de la operación (ej. Asentamiento HMBP 7" / Slickline 0.125"):</label>
                <input type="text" id="saveMemoryOpInput" class="meta-input" value="Operación estándar" style="width:100%;" onkeydown="if(event.key==='Enter') confirmSaveGoldenMemory()">
                <div style="display:flex; justify-content:flex-end; gap:8px; margin-top:6px;">
                    <button type="button" class="btn btn-ghost btn-compact" onclick="closeModal('saveMemoryModal')">Cancelar</button>
                    <button type="button" class="btn btn-emerald btn-compact" onclick="confirmSaveGoldenMemory()">⭐ Guardar</button>
                </div>
            </div>
        </div>
    </div>

    <!-- MODAL: AYUDA Y GUÍA RÁPIDA -->
    <div id="helpModal" class="modal-backdrop" style="display:none;" onclick="if(event.target===this) closeModal('helpModal')">
        <div class="modal-card help-modal-card">
            <div class="modal-head">
                <span>❓ Guía Rápida — RigMind</span>
                <button class="btn btn-ghost btn-compact" onclick="closeModal('helpModal')">✕</button>
            </div>
            <div class="help-tabs-row">
                <button type="button" class="help-tab-btn active" data-tab="flow" onclick="switchHelpTab('flow')">🚀 Flujo (4 pasos)</button>
                <button type="button" class="help-tab-btn" data-tab="tips" onclick="switchHelpTab('tips')">🎯 Trucos del editor</button>
                <button type="button" class="help-tab-btn" data-tab="keys" onclick="switchHelpTab('keys')">⌨️ Atajos</button>
                <button type="button" class="help-tab-btn" data-tab="ai" onclick="switchHelpTab('ai')">🔑 IA y Exportación</button>
            </div>
            <div class="modal-body help-modal-body">
                <div class="help-pane active" id="helpPane-flow">
                    <div class="help-step"><b>1. Pega tu reporte o nota libre en Caja 1:</b> Puedes pegar un turno completo con horas (<code>00:00 - 24:00</code>) o una nota suelta sin horas (el modo <i>Auto</i> lo detecta solo).</div>
                    <div class="help-step"><b>2. Audita (<code>⚡ 1. Auditar Reporte</code>):</b> RigMind detecta automáticamente la disciplina (Slickline, Wireline, Workover, HMBP, Bombeo, P&amp;A, etc.), corrige redacción en <b>Caja 2</b> y lista errores/pendientes en <b>Caja 3</b>.</div>
                    <div class="help-step"><b>3. Completa o descarta en Caja 2 y 3:</b> Llena los marcadores ámbar <code>[completar: ...]</code> o quítalos con un clic si no aplican al bloque.</div>
                    <div class="help-step"><b>4. Traduce y exporta (<code>🚀 2. Traducir</code>):</b> Convierte Caja 2 a inglés técnico IADC o Narrativo en <b>Caja 4</b>, verifica QA/QC numérico y exporta a Word, Excel o DOR bilingüe.</div>
                </div>
                <div class="help-pane" id="helpPane-tips">
                    <div class="help-step"><b>✍️ Popover sobre <code>[completar: ...]</code>:</b> Haz clic dentro de cualquier marcador naranja o salta con <code>Tab</code>. Podrás escribir el dato y presionar <code>Enter</code>, usar chips rápidos (<code>0.125"</code>, <code>3000 psi...</code>) o eliminarlo con <b>🗑️ Quitar</b>.</div>
                    <div class="help-step"><b>🎯 Auditar / Re-traducir un solo párrafo:</b> Si editas solo un bloque horario, usa <b>🎯 Auditar párrafo</b> (Caja 1) o <b>🎯 Re-traducir párrafo</b> (Caja 4) para actualizar solo ese bloque sin regenerar todo el reporte.</div>
                    <div class="help-step"><b>🔗 Sincronización triple (1 ↔ 2 ↔ 4):</b> Al hacer clic en un párrafo, las otras cajas resaltan en cian el bloque equivalente y hacen scroll automático.</div>
                    <div class="help-step"><b>↔️ Carril Horizontal y Acordeón:</b> Usa los accesos <code>1↔2</code>, <code>2↔3</code>, <code>2↔4</code> arriba de las cajas, o el botón <code>◀</code> en cualquier caja para colapsarla.</div>
                </div>
                <div class="help-pane" id="helpPane-keys">
                    <div class="help-kbd-grid">
                        <div class="help-kbd-row"><kbd>Ctrl</kbd> + <kbd>Enter</kbd><span>Auditar reporte completo (desde Caja 1)</span></div>
                        <div class="help-kbd-row"><kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>Enter</kbd><span>Traducir a Inglés IADC (desde Caja 2)</span></div>
                        <div class="help-kbd-row"><kbd>Tab</kbd> / <kbd>Alt</kbd> + <kbd>N</kbd><span>Saltar al siguiente <code>[completar: ...]</code> y abrir popover</span></div>
                        <div class="help-kbd-row"><kbd>Enter</kbd><span>Aplicar valor dentro del popover de completar</span></div>
                        <div class="help-kbd-row"><kbd>Esc</kbd><span>Cerrar popover o modal activo</span></div>
                        <div class="help-kbd-row"><kbd>Ctrl</kbd> + <kbd>S</kbd><span>Guardar o actualizar el reporte en el historial</span></div>
                    </div>
                </div>
                <div class="help-pane" id="helpPane-ai">
                    <div class="help-step"><b>🤖 5 Proveedores de IA soportados:</b> DeepSeek (V3/R1), OpenAI (GPT-4o), Anthropic (Claude 3.5), Groq (Llama 3.3) y Google Gemini. El botón <code>🔑 Conectar IA ▾</code> detecta el proveedor automáticamente por el formato de la clave.</div>
                    <div class="help-step"><b>🛡️ Modo sin clave (Offline):</b> Sin API key, RigMind sigue auditando reglas de ingeniería, cronología, aritmética de tapones/juntas y traduce con el diccionario técnico offline.</div>
                    <div class="help-step"><b>📑 Pestañas locales:</b> Puedes trabajar varios pozos o turnos en paralelo en la barra de pestañas; tu progreso se conserva en el navegador.</div>
                </div>
            </div>
        </div>
    </div>

    <!-- POPOVER FLOTANTE DE ACCIONES RÁPIDAS PARA [completar: ...] -->
    <div id="blankQuickPopover" class="blank-popover" style="display:none;" role="dialog" aria-label="Acciones rápidas para completar campo" onclick="event.stopPropagation()">
        <div class="blank-pop-head">
            <span id="blankPopLabel" class="blank-pop-label">✍️ Completar campo</span>
            <button type="button" class="blank-pop-close" onclick="hideBlankPopover()" title="Cerrar (Esc)">✕</button>
        </div>
        <div class="blank-pop-input-row">
            <input type="text" id="blankPopInput" class="blank-pop-input" placeholder="Escriba el dato y presione Enter..." autocomplete="off">
            <button type="button" class="btn btn-emerald btn-compact" onclick="applyBlankPopoverInput()">✓ Aplicar</button>
        </div>
        <div id="blankPopChips" class="blank-pop-chips"></div>
        <div class="blank-pop-actions">
            <button type="button" class="btn btn-ghost btn-compact" style="color:#F87171; border-color:rgba(248,113,113,0.35);" onclick="removeActiveBlankToken()" title="Eliminar este [completar: ...] del texto">🗑️ Quitar</button>
            <button type="button" class="btn btn-ghost btn-compact" onclick="nextBlankFromPopover()" title="Saltar al siguiente campo pendiente">⏭️ Siguiente</button>
        </div>
    </div>

    <div id="toastContainer" class="toast-container"></div>

    <script src="/static/app.js?v=23"></script>
</body>
</html>"""
    return HTMLResponse(
        content=html_content,
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0"
        }
    )
