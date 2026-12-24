import os
import json
import base64
import uuid
import urllib.request
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Any, Optional

from src.engine.auditor import PROFILES_FILE, load_well_profile, run_audit
from src.engine.disciplines import list_selectable_disciplines
from src.engine.translator import audit_translation_qaqc, translate_to_iadc_english
from src.engine.llm_network import test_ai_provider_connection, detect_provider, get_ssl_context
from src.engine.learning_memory import (
    delete_from_memory,
    delete_learned_rule,
    import_learned_rules,
    load_learned_rules,
    load_memory,
    save_learned_rule,
    save_to_memory,
    toggle_learned_rule,
)
from src.engine import store
from src.engine.export import build_docx, build_xlsx

app = FastAPI(title="RigMind - Asistente de reportes de pozo")
app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")), name="static")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_VERSION = "0.03.21"


def _key_paths():
    """Ruta principal fuera de OneDrive; ruta legada para no perder la clave existente."""
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".rigmind")
    return [
        os.path.join(local, "RigMind", "api_key"),
        os.path.join(BASE_DIR, "data", ".api_key"),
    ]


def server_api_key() -> Optional[str]:
    for env_k in ("DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY"):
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
        "openrouter": "OPENROUTER_API_KEY",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "groq": "GROQ_API_KEY",
        "gemini": "GEMINI_API_KEY",
    }.get(prov, "GEMINI_API_KEY")
    for k in ("DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY"):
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
    style: Optional[str] = "openwells"

class VerifyTranslationRequest(BaseModel):
    english_text: str
    spanish_text: str

class TTSRequest(BaseModel):
    text: str
    lang: Optional[str] = "es"
    voice: Optional[str] = ""
    rate: Optional[float] = 1.0

class STTRequest(BaseModel):
    audio_base64: str
    mime_type: Optional[str] = "audio/webm"
    lang: Optional[str] = "es"
    api_key: Optional[str] = None
    provider: Optional[str] = "auto"

class SaveMemoryRequest(BaseModel):
    category: str
    operation: str
    spanish_exemplar: str
    english_iadc: str
    learning_tip: str

class SaveRuleRequest(BaseModel):
    id: Optional[str] = None
    kind: Optional[str] = "terminology"
    trigger: Any = []
    avoid: Optional[str] = ""
    prefer: Optional[str] = ""
    discipline: Optional[str] = ""
    scope: Optional[str] = "global"
    well: Optional[str] = ""
    note: str = ""
    active: Optional[bool] = True

class ImportRulesRequest(BaseModel):
    rules: list = []
    replace: Optional[bool] = False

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
        ("openrouter", "OPENROUTER_API_KEY"),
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


_TTS_VOICES = {
    "es": {"es-CO-GonzaloNeural", "es-CO-SalomeNeural", "es-MX-JorgeNeural", "es-ES-AlvaroNeural"},
    "en": {"en-US-GuyNeural", "en-US-AriaNeural", "en-US-JennyNeural", "en-GB-RyanNeural"},
}


@app.post("/api/tts")
async def synthesize_speech(req: TTSRequest):
    txt = (req.text or "").strip()[:3500]
    if not txt:
        return JSONResponse(status_code=400, content={"error": "Texto vacío"})
    lang = "en" if (req.lang or "").lower().startswith("en") else "es"
    allowed = _TTS_VOICES[lang]
    default_voice = "en-US-GuyNeural" if lang == "en" else "es-CO-GonzaloNeural"
    voice = req.voice if req.voice in allowed else default_voice
    rate_val = max(0.7, min(1.4, float(req.rate or 1.0)))
    pct = int(round((rate_val - 1.0) * 100))
    rate_str = f"{pct:+d}%"
    try:
        import edge_tts
        communicate = edge_tts.Communicate(txt, voice=voice, rate=rate_str)
        audio_chunks = []
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                audio_chunks.append(chunk["data"])
        audio_bytes = b"".join(audio_chunks)
        if not audio_bytes:
            raise RuntimeError("Sin audio devuelto por edge-tts")
        return Response(content=audio_bytes, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
    except Exception as e:
        return JSONResponse(status_code=503, content={"fallback": "browser", "error": str(e)})


@app.post("/api/stt")
async def transcribe_speech(req: STTRequest):
    raw_key = (req.api_key or "").strip() or (server_api_key() or "")
    if not raw_key:
        return JSONResponse(status_code=503, content={"fallback": "browser", "error": "Sin clave API"})
    prov = detect_provider(raw_key, requested=req.provider or "auto")
    if prov not in ("groq", "openai"):
        return JSONResponse(status_code=503, content={"fallback": "browser", "error": "Whisper disponible con Groq u OpenAI"})
    try:
        b64 = req.audio_base64.split(",", 1)[-1]
        audio_bytes = base64.b64decode(b64)
        ext = "ogg" if "ogg" in (req.mime_type or "") else ("mp4" if "mp4" in (req.mime_type or "") else "webm")
        model = "whisper-large-v3-turbo" if prov == "groq" else "whisper-1"
        url = (
            "https://api.groq.com/openai/v1/audio/transcriptions"
            if prov == "groq"
            else "https://api.openai.com/v1/audio/transcriptions"
        )
        boundary = f"----RigMindBoundary{uuid.uuid4().hex}"
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n{model}\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"language\"\r\n\r\n{(req.lang or 'es')[:2]}\r\n".encode(),
            (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"dictado.{ext}\"\r\n"
                f"Content-Type: {req.mime_type or 'audio/webm'}\r\n\r\n"
            ).encode(),
            audio_bytes,
            f"\r\n--{boundary}--\r\n".encode(),
        ]
        body = b"".join(parts)
        http_req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Authorization": f"Bearer {raw_key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "User-Agent": "RigMind/2.0",
            },
        )
        with urllib.request.urlopen(http_req, context=get_ssl_context(), timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return {"text": data.get("text", ""), "engine": f"Whisper ({prov})"}
    except Exception as e:
        return JSONResponse(status_code=503, content={"fallback": "browser", "error": str(e)})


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
    for k in ["GEMINI_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY"]:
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
        style=req.style or "openwells",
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

@app.get("/api/rules")
async def api_get_rules():
    return load_learned_rules()

@app.post("/api/rules/save")
async def api_save_rule(req: SaveRuleRequest):
    saved = save_learned_rule(req.model_dump())
    return {"ok": True, "rule": saved}

@app.post("/api/rules/{rule_id}/toggle")
async def api_toggle_rule(rule_id: str):
    updated = toggle_learned_rule(rule_id)
    if not updated:
        return JSONResponse({"error": "Regla no encontrada"}, status_code=404)
    return {"ok": True, "rule": updated}

@app.delete("/api/rules/{rule_id}")
async def api_delete_rule(rule_id: str):
    return {"ok": delete_learned_rule(rule_id)}

@app.post("/api/rules/import")
async def api_import_rules(req: ImportRulesRequest):
    return import_learned_rules(req.rules, replace=bool(req.replace))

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

@app.get("/api/version")
async def get_app_version():
    return JSONResponse(
        content={"version": APP_VERSION},
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@app.get("/manifest.webmanifest")
async def pwa_manifest():
    manifest = {
        "name": "RigMind — Reportes de Pozo IADC",
        "short_name": "RigMind",
        "description": "Auditoría técnica de operaciones de pozo y traducción IADC/SPE.",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "any",
        "background_color": "#0B0F14",
        "theme_color": "#0B0F14",
        "icons": [
            {
                "src": f"/static/favicon.svg?v={APP_VERSION}",
                "sizes": "any",
                "type": "image/svg+xml",
                "purpose": "any maskable",
            }
        ],
    }
    return JSONResponse(
        content=manifest,
        media_type="application/manifest+json",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/sw.js")
async def pwa_service_worker():
    sw_js = f"""const CACHE_NAME = 'rigmind-v{APP_VERSION}';
const SHELL_ASSETS = [
  '/',
  '/static/app.css?v={APP_VERSION}',
  '/static/app.js?v={APP_VERSION}',
  '/static/logo-mark.svg?v={APP_VERSION}',
  '/static/favicon.svg?v={APP_VERSION}'
];

self.addEventListener('install', (event) => {{
  self.skipWaiting();
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS)).catch(() => {{}})
  );
}});

self.addEventListener('activate', (event) => {{
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
}});

self.addEventListener('fetch', (event) => {{
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.pathname.startsWith('/api/')) return;

  if (req.mode === 'navigate' || url.pathname === '/') {{
    event.respondWith(
      fetch(req).then((res) => {{
        const copy = res.clone();
        caches.open(CACHE_NAME).then((c) => c.put(req, copy)).catch(() => {{}});
        return res;
      }}).catch(() => caches.match(req))
    );
    return;
  }}

  event.respondWith(
    caches.match(req).then((cached) => cached || fetch(req).then((res) => {{
      const copy = res.clone();
      caches.open(CACHE_NAME).then((c) => c.put(req, copy)).catch(() => {{}});
      return res;
    }}))
  );
}});
"""
    return Response(
        content=sw_js,
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate", "Service-Worker-Allowed": "/"},
    )


@app.get("/", response_class=HTMLResponse)
async def index():
    html_content = """<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="theme-color" content="#0B0F14">
    <meta name="apple-mobile-web-app-capable" content="yes">
    <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
    <meta name="apple-mobile-web-app-title" content="RigMind">
    <title>RigMind | Asistente de reportes de pozo</title>
    <link rel="manifest" href="/manifest.webmanifest">
    <link rel="apple-touch-icon" href="/static/favicon.svg?v=__APP_VERSION__">
    <link rel="icon" type="image/svg+xml" href="/static/favicon.svg?v=__APP_VERSION__">
    <link rel="shortcut icon" href="/static/favicon.svg?v=__APP_VERSION__">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&family=Space+Grotesk:wght@500;600;700&family=Hanken+Grotesk:wght@400;500;600&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="/static/app.css?v=__APP_VERSION__">
</head>
<body>
    <svg class="svg-sprite" style="display:none;" aria-hidden="true">
        <symbol id="i-sun" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></symbol>
        <symbol id="i-moon" viewBox="0 0 24 24"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></symbol>
        <symbol id="i-help" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><path d="M12 17h.01"/></symbol>
        <symbol id="i-columns" viewBox="0 0 24 24"><rect width="18" height="18" x="3" y="3" rx="2"/><path d="M12 3v18"/></symbol>
        <symbol id="i-grid" viewBox="0 0 24 24"><rect width="7" height="7" x="3" y="3" rx="1"/><rect width="7" height="7" x="14" y="3" rx="1"/><rect width="7" height="7" x="14" y="14" rx="1"/><rect width="7" height="7" x="3" y="14" rx="1"/></symbol>
        <symbol id="i-chart" viewBox="0 0 24 24"><path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/></symbol>
        <symbol id="i-compass" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/></symbol>
        <symbol id="i-skip" viewBox="0 0 24 24"><polygon points="5 4 15 12 5 20 5 4"/><line x1="19" x2="19" y1="5" y2="19"/></symbol>
        <symbol id="i-folder" viewBox="0 0 24 24"><path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13c0 1.1.9 2 2 2Z"/></symbol>
        <symbol id="i-trash" viewBox="0 0 24 24"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></symbol>
        <symbol id="i-target" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/></symbol>
        <symbol id="i-zap" viewBox="0 0 24 24"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></symbol>
        <symbol id="i-file" viewBox="0 0 24 24"><path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/><polyline points="14 2 14 8 20 8"/><line x1="16" x2="8" y1="13" y2="13"/><line x1="16" x2="8" y1="17" y2="17"/></symbol>
        <symbol id="i-edit" viewBox="0 0 24 24"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/></symbol>
        <symbol id="i-search" viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></symbol>
        <symbol id="i-globe" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/></symbol>
        <symbol id="i-layers" viewBox="0 0 24 24"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></symbol>
        <symbol id="i-refresh" viewBox="0 0 24 24"><path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/></symbol>
        <symbol id="i-send" viewBox="0 0 24 24"><path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/></symbol>
        <symbol id="i-save" viewBox="0 0 24 24"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/></symbol>
        <symbol id="i-copy" viewBox="0 0 24 24"><rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></symbol>
        <symbol id="i-download" viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/></symbol>
        <symbol id="i-star" viewBox="0 0 24 24"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></symbol>
        <symbol id="i-key" viewBox="0 0 24 24"><circle cx="7.5" cy="15.5" r="5.5"/><path d="m21 2-9.6 9.6"/><path d="m15.5 7.5 3 3L22 7l-3-3"/></symbol>
        <symbol id="i-lock" viewBox="0 0 24 24"><rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></symbol>
        <symbol id="i-chevron-l" viewBox="0 0 24 24"><path d="m15 18-6-6 6-6"/></symbol>
        <symbol id="i-check" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></symbol>
        <symbol id="i-mic" viewBox="0 0 24 24"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/></symbol>
        <symbol id="i-volume" viewBox="0 0 24 24"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></symbol>
        <symbol id="i-pause" viewBox="0 0 24 24"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></symbol>
        <symbol id="i-play" viewBox="0 0 24 24"><polygon points="6 3 20 12 6 21 6 3"/></symbol>
        <symbol id="i-square" viewBox="0 0 24 24"><rect x="5" y="5" width="14" height="14" rx="2"/></symbol>
        <symbol id="i-skip-back" viewBox="0 0 24 24"><polygon points="19 20 9 12 19 4 19 20"/><line x1="5" x2="5" y1="19" y2="5"/></symbol>
        <symbol id="i-skip-fwd" viewBox="0 0 24 24"><polygon points="5 4 15 12 5 20 5 4"/><line x1="19" x2="19" y1="5" y2="19"/></symbol>
        <symbol id="i-undo" viewBox="0 0 24 24"><path d="M3 7v6h6"/><path d="M21 17a9 9 0 0 0-9-9 9 9 0 0 0-6 2.3L3 13"/></symbol>
    </svg>

    <!-- TOP TELEMETRY BAR (STICKY ULTRA-COMPACT) -->
    <header class="top-sticky-header">
        <div class="header-row">
            <div class="logo-area" title="RigMind · Asistente de reportes de pozo">
                <img src="/static/logo-mark.svg?v=__APP_VERSION__" alt="RigMind" class="brand-logo">
                <div class="logo-title"><span class="brand-rig">Rig</span><span class="brand-mind">Mind</span></div>
                <button type="button" class="version-pill" id="appVersionBadge" data-version="__APP_VERSION__" onclick="checkAppUpdates()" title="Clic para buscar actualizaciones"><span class="version-dot"></span>v__APP_VERSION__</button>
            </div>

            <div class="meta-controls">
                <label class="hdr-lbl">Pozo:</label>
                <input type="text" id="wellNameInput" list="wellSuggestions" class="meta-input" value="Aislado" style="width:84px" onchange="refreshWellContextBadge()" title="Escriba el pozo o deje 'Aislado' para fragmentos independientes">
                <datalist id="wellSuggestions"><option value="Aislado"></option></datalist>
                <button class="btn btn-ghost btn-compact" id="btnWellContext" onclick="openWellContextModal()" title="Ver perfil y estado heredado del pozo"><svg class="ui-ico"><use href="#i-compass"/></svg></button>
                <button class="btn btn-ghost btn-compact" id="btnNextShift" onclick="startNextShift()" title="Iniciar siguiente turno del pozo conservando el estado vivo"><svg class="ui-ico"><use href="#i-skip"/></svg></button>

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
                <button class="btn btn-ghost btn-compact" id="btnDeleteReport" onclick="deleteSelectedReport()" style="display:none; color:#F87171;" title="Eliminar reporte seleccionado del historial"><svg class="ui-ico"><use href="#i-trash"/></svg></button>
                <button class="btn btn-ghost btn-compact" id="btnLoadSample" onclick="loadSampleData()" title="Cargar reporte de ejemplo Yopo-1"><svg class="ui-ico"><use href="#i-folder"/></svg></button>
            </div>

            <div class="header-right">
                <button class="btn btn-ghost btn-compact" id="btnInstallPwa" onclick="installPwaApp()" style="display:none; color:var(--cyan); border-color:rgba(0,210,180,0.4);" title="Instalar RigMind como app en este dispositivo"><svg class="ui-ico"><use href="#i-download"/></svg> Instalar</button>
                <button class="btn btn-ghost btn-compact" id="btnFindReplace" onclick="openFindReplaceBar()" title="Buscar y reemplazar texto (Ctrl+H o Ctrl+F en editor)"><svg class="ui-ico"><use href="#i-search"/></svg> Buscar</button>
                <div class="menu-wrap">
                    <button type="button" class="btn btn-ghost btn-compact" onclick="toggleDropdown('editToolsMenu', event)" title="Herramientas rápidas de edición"><svg class="ui-ico"><use href="#i-edit"/></svg> Edición ▾</button>
                    <div id="editToolsMenu" class="dropdown-menu" onclick="event.stopPropagation()">
                        <button type="button" onclick="undoLastEditorChange(); closeDropdowns();">↩️ Deshacer cambio</button>
                        <button type="button" onclick="cleanActiveEditorText(); closeDropdowns();">🧹 Limpiar texto pegado</button>
                        <button type="button" onclick="openFindReplaceBar(); closeDropdowns();">🔍 Buscar y reemplazar (Ctrl+H)</button>
                    </div>
                </div>
                <button class="btn btn-ghost btn-compact" id="btnThemeToggle" onclick="toggleTheme()" title="Cambiar entre Modo Oscuro y Modo Claro"><svg class="ui-ico"><use href="#i-sun"/></svg></button>
                <button class="btn btn-ghost btn-compact" id="btnHelpModal" onclick="openHelpModal()" title="Guía rápida de uso y atajos de teclado"><svg class="ui-ico"><use href="#i-help"/></svg> Ayuda</button>
                <button class="btn btn-ghost btn-compact" id="btnLayoutMode" onclick="cycleLayoutMode()" title="Cambiar distribución: Horizontal (Carril) | 2×2 Clásica | Enfoque Revisión (2+3) | Enfoque Traducción (2+4)"><svg class="ui-ico"><use href="#i-columns"/></svg> Horizontal</button>
                <div class="completeness-pill" id="completenessPill" title="Pegue el reporte y presione 'Auditar' para ver completitud">
                    <svg class="ui-ico"><use href="#i-chart"/></svg>
                    <span id="tierLabel" style="color:var(--text-muted)">Sin analizar</span>
                </div>
                <div id="apiVaultContainer" class="vault-wrapper"></div>
            </div>
        </div>
        <div class="tabs-bar" id="tabsBar"></div>
        <div id="noApiBanner" class="no-api-banner" style="display:none;">
            <span class="no-api-msg"><svg class="ui-ico"><use href="#i-key"/></svg> <b>Sin clave de IA:</b> RigMind audita con reglas locales. Para auditoría y traducción con IA, pega tu API Key en <b>Conectar IA ▾</b> (arriba a la derecha ↗).</span>
            <div class="no-api-actions">
                <button type="button" class="btn btn-compact no-api-cta" onclick="openApiVaultFromBanner(event)"><svg class="ui-ico"><use href="#i-key"/></svg> Ingresar clave</button>
                <button type="button" class="btn btn-ghost btn-compact" onclick="openHelpModal('ai')"><svg class="ui-ico"><use href="#i-help"/></svg> Ver tutorial</button>
                <button type="button" class="no-api-close" onclick="dismissNoApiBanner()" title="Ocultar aviso en esta sesión">✕</button>
            </div>
        </div>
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
            <button type="button" class="btn btn-ghost btn-compact h-pair-btn active" data-pair="1-2" onclick="focusHorizontalPair('1-2')" title="Ver Caja 1 y Caja 2 lado a lado"><svg class="ui-ico"><use href="#i-file"/></svg> 1 ↔ 2 Auditar</button>
            <button type="button" class="btn btn-ghost btn-compact h-pair-btn" data-pair="2-3" onclick="focusHorizontalPair('2-3')" title="Ver Caja 2 y Caja 3 lado a lado"><svg class="ui-ico"><use href="#i-edit"/></svg> 2 ↔ 3 Completar</button>
            <button type="button" class="btn btn-ghost btn-compact h-pair-btn" data-pair="2-4" onclick="focusHorizontalPair('2-4')" title="Colapsar Caja 3 y comparar Caja 2 ↔ Caja 4 lado a lado"><svg class="ui-ico"><use href="#i-send"/></svg> 2 ↔ 4 Traducir</button>
            <button type="button" class="btn btn-ghost btn-compact h-pair-btn" data-pair="all" onclick="focusHorizontalPair('all')" title="Expandir las 4 cajas en carril horizontal"><svg class="ui-ico"><use href="#i-columns"/></svg> Ver las 4</button>
        </div>
        <span class="h-rail-hint">Carril horizontal · Use ◀ en cada caja para colapsar o expandir</span>
    </div>
    <div class="grid-4box">

        <!-- CAJA 1: ENTRADA CRUDA (ESPAÑOL) -->
        <div class="card" id="box1Card" onclick="if(this.classList.contains('is-collapsed')) toggleBoxCollapse('box1Card', event)">
            <div class="card-header">
                <div class="card-title"><button type="button" class="btn-collapse-box" onclick="toggleBoxCollapse('box1Card', event)" title="Colapsar / expandir Caja 1"><svg class="ui-ico"><use href="#i-chevron-l"/></svg></button><svg class="ui-ico"><use href="#i-file"/></svg> CAJA 1: Entrada Cruda (Español)</div>
                <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
                    <select id="auditModeSelect" class="meta-input" style="padding:3px 6px; font-size:0.72rem;" title="Auto detecta si hay horas; Nota libre analiza fragmentos sin horas">
                        <option value="auto">🤖 Auto (Horas / Nota)</option>
                        <option value="fragment">📝 Nota libre (sin horas)</option>
                        <option value="timed">🕒 Turno con horas</option>
                    </select>
                    <button class="btn btn-ghost" id="btnDictateRaw" onclick="toggleDictation()" title="Dictar por voz con micrófono (normaliza unidades y horas)"><svg class="ui-ico"><use href="#i-mic"/></svg> Dictar</button>
                    <button class="btn btn-ghost" id="btnAuditParagraph" onclick="auditActiveParagraph()" title="Auditar solo el párrafo/bloque donde está el cursor y actualizarlo en Caja 2 sin sobrescribir los demás"><svg class="ui-ico"><use href="#i-target"/></svg> Auditar párrafo</button>
                    <button class="btn" id="btnAuditStage1" onclick="runStage1Audit()" title="Auditar todo el texto (Ctrl+Enter)"><svg class="ui-ico"><use href="#i-zap"/></svg> 1. Auditar Reporte</button>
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
                <div class="card-title"><button type="button" class="btn-collapse-box" onclick="toggleBoxCollapse('box2Card', event)" title="Colapsar / expandir Caja 2"><svg class="ui-ico"><use href="#i-chevron-l"/></svg></button><svg class="ui-ico"><use href="#i-edit"/></svg> CAJA 2: Reporte Saneado & Auditoría (Español)</div>
                <div style="display:flex; gap:6px; flex-wrap:wrap;">
                    <button class="btn btn-ghost" id="btnSpeakBox2" onclick="speakFromEditor('box2')" title="Leer en voz alta en español interpretando siglas petroleras"><svg class="ui-ico"><use href="#i-volume"/></svg> Leer</button>
                    <button class="btn btn-ghost" id="btnNextPlaceholder" onclick="focusNextPlaceholder()" style="color:var(--amber); border-color:rgba(245, 158, 11, 0.4);" title="Saltar y seleccionar el siguiente campo pendiente [___] (o presione Tab dentro del editor)"><svg class="ui-ico"><use href="#i-target"/></svg> Llenar [___]</button>
                    <button class="btn btn-ghost" id="btnToggleBlocks" onclick="toggleBlocksMode()" title="Alternar entre texto completo y edición por bloques horarios"><svg class="ui-ico"><use href="#i-layers"/></svg> Por bloques</button>
                    <button class="btn btn-ghost" id="btnReauditBox2" onclick="reauditBox2()" title="Re-evaluar el texto ya editado en la Caja 2 (sin usar IA, instantáneo)"><svg class="ui-ico"><use href="#i-refresh"/></svg> Re-auditar</button>
                    <button class="btn btn-ghost" id="btnToggleDiff" onclick="toggleDiffMode()" title="Alternar entre modo editor interactivo y vista comparativa diff"><svg class="ui-ico"><use href="#i-search"/></svg> Ver Diff</button>
                    <button class="btn btn-emerald" id="btnTranslateStage2" onclick="runStage2Translate()" style="font-weight:700;" title="Traducir a inglés de operaciones usando la IA seleccionada"><svg class="ui-ico"><use href="#i-send"/></svg> 2. Traducir a Inglés IADC</button>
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
                <div class="card-title"><button type="button" class="btn-collapse-box" onclick="toggleBoxCollapse('box3Card', event)" title="Colapsar / expandir Caja 3"><svg class="ui-ico"><use href="#i-chevron-l"/></svg></button><svg class="ui-ico"><use href="#i-search"/></svg> CAJA 3: Lista de chequeo y hallazgos</div>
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
                <div class="card-title"><button type="button" class="btn-collapse-box" onclick="toggleBoxCollapse('box4Card', event)" title="Colapsar / expandir Caja 4"><svg class="ui-ico"><use href="#i-chevron-l"/></svg></button><svg class="ui-ico"><use href="#i-globe"/></svg> CAJA 4: Traducción a inglés</div>
                <div style="display:flex; gap:4px; flex-wrap:wrap; align-items:center;">
                    <select id="translationStyleSelect" class="meta-input" style="padding:3px 6px; font-size:0.71rem;" title="Estilo de salida en inglés técnico">
                        <option value="openwells" selected>🗜️ Telegráfico (OpenWells)</option>
                        <option value="iadc">⚡ IADC</option>
                        <option value="narrative">📄 Narrativo</option>
                    </select>
                    <button class="btn btn-ghost" id="btnSpeakBox4" onclick="speakFromEditor('box4')" title="Read aloud in English interpreting oilfield acronyms"><svg class="ui-ico"><use href="#i-volume"/></svg> Read</button>
                    <button class="btn btn-ghost" id="btnRetranslateParagraph" onclick="retranslateActiveParagraph()" title="Re-traducir solo el párrafo activo sin regenerar todo el reporte"><svg class="ui-ico"><use href="#i-target"/></svg> Re-traducir párrafo</button>
                    <button class="btn btn-ghost" id="btnToggleAligned" onclick="toggleAlignedView()" title="Ver tabla comparativa hora a hora (Español ↔ Inglés)"><svg class="ui-ico"><use href="#i-columns"/></svg> Alineada</button>
                    <button class="btn btn-emerald" id="btnUpdateReport" onclick="updateCurrentReport()" style="display:none;" title="Actualizar el reporte cargado en el historial (Ctrl+S)"><svg class="ui-ico"><use href="#i-save"/></svg> Actualizar</button>
                    <button class="btn btn-ghost" id="btnSaveReport" onclick="saveReport()" title="Guardar como nuevo reporte en el historial local (Ctrl+S)"><svg class="ui-ico"><use href="#i-save"/></svg> Guardar</button>
                    <button class="btn btn-ghost" onclick="copyEnglishTranslation()" title="Copiar texto en inglés"><svg class="ui-ico"><use href="#i-copy"/></svg> Copiar</button>
                    <div class="menu-wrap">
                        <button type="button" class="btn btn-ghost" onclick="toggleDropdown('exportMenu', event)" title="Exportar Word, Excel o DOR Bilingüe"><svg class="ui-ico"><use href="#i-download"/></svg> Exportar ▾</button>
                        <div id="exportMenu" class="dropdown-menu" onclick="event.stopPropagation()">
                            <button type="button" onclick="exportReport('docx'); closeDropdowns();">⬇ Word (.docx)</button>
                            <button type="button" onclick="exportReport('xlsx'); closeDropdowns();">⬇ Excel (.xlsx)</button>
                            <button type="button" onclick="copyBilingualDOR(); closeDropdowns();">📑 Copiar DOR Bilingüe</button>
                        </div>
                    </div>
                    <div class="menu-wrap">
                        <button type="button" class="btn btn-ghost" onclick="toggleDropdown('memoryMenu', event)" title="Guardar ejemplo o consultar Memoria Dorada"><svg class="ui-ico"><use href="#i-star"/></svg> Memoria ▾</button>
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

    <!-- MODAL: MEMORIA DORADA & REGLAS APRENDIDAS -->
    <div id="memoryModal" class="modal-backdrop" style="display:none;" onclick="if(event.target===this) closeModal('memoryModal')">
        <div class="modal-card modal-card-wide">
            <div class="modal-head">
                <span>🧠 Memoria y Reglas Aprendidas</span>
                <button class="btn btn-ghost btn-compact" onclick="closeModal('memoryModal')">✕</button>
            </div>
            <div class="help-tabs-row">
                <button type="button" class="help-tab-btn active" id="memTabRules" onclick="switchMemoryTab('rules')">🧠 Reglas Aprendidas</button>
                <button type="button" class="help-tab-btn" id="memTabExemplars" onclick="switchMemoryTab('exemplars')">⭐ Ejemplos Dorados</button>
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
                <span>❓ Guía Rápida — RigMind v__APP_VERSION__</span>
                <button class="btn btn-ghost btn-compact" onclick="closeModal('helpModal')">✕</button>
            </div>
            <div class="help-tabs-row">
                <button type="button" class="help-tab-btn active" data-tab="flow" onclick="switchHelpTab('flow')">🚀 Inicio rápido</button>
                <button type="button" class="help-tab-btn" data-tab="tips" onclick="switchHelpTab('tips')">🖱️ Edición y Voz</button>
                <button type="button" class="help-tab-btn" data-tab="faq" onclick="switchHelpTab('faq')">🆘 ¿Qué hago si...?</button>
                <button type="button" class="help-tab-btn" data-tab="keys" onclick="switchHelpTab('keys')">⌨️ Atajos</button>
                <button type="button" class="help-tab-btn" data-tab="ai" onclick="switchHelpTab('ai')">🔑 APIs y App</button>
            </div>
            <div class="modal-body help-modal-body">
                <div class="help-pane active" id="helpPane-flow">
                    <div class="help-quickstart-banner">
                        <div>
                            <b>👋 ¿Primera vez? Empieza en 30 segundos</b>
                            <div class="help-quickstart-sub">Prueba con un reporte real o conecta tu clave de IA (sin clave también funciona la auditoría local).</div>
                        </div>
                        <div class="help-quickstart-actions">
                            <button type="button" class="btn btn-compact btn-primary" onclick="closeModal('helpModal'); loadSampleData();">🧪 Cargar ejemplo</button>
                            <button type="button" class="btn btn-compact" onclick="closeModal('helpModal'); openApiVaultFromBanner(event);">🔑 Configurar API</button>
                        </div>
                    </div>
                    <div class="help-step"><b>1. Pega o dicta tu reporte en Caja 1:</b> Pega el turno completo (<code>00:00 - 24:00</code>), una nota corta sin horas, o dicta con <b>🎙️ Dictar</b>. Al pegar, RigMind separa los párrafos automáticamente.</div>
                    <div class="help-step"><b>2. Audita (<code>1. Auditar Reporte</code>):</b> Detecta la operación (Slickline, Wireline, Coiled Tubing, ESP, P&amp;A, etc.), normaliza abreviaturas (<code>Qiny→Qinj</code>, <code>Piny→Pinj</code>, <code>Long→L</code>, <code>arriba/neutro/abajo→PUW/SW/SOW</code>), revisa pesos de <i>Pull Test</i> y lista pendientes en <b>Caja 3</b>.</div>
                    <div class="help-step"><b>3. Completa o salta desde Caja 3:</b> Haz clic sobre cualquier etiqueta amarilla <code>[completar: ...]</code> en Caja 2 para llenarla ahí mismo, o haz clic en una tarjeta de <b>Caja 3</b> para ir directo a esa línea.</div>
                    <div class="help-step"><b>4. Traduce, escucha y exporta (<code>2. Traducir</code>):</b> Genera inglés técnico <b>IADC</b> o <b>Narrativo</b> en <b>Caja 4</b>, escúchalo con <b>🔊 Read</b> y descarga en Word, Excel o DOR bilingüe.</div>
                </div>
                <div class="help-pane" id="helpPane-tips">
                    <div class="help-step"><b>🖱️ Clic derecho en cualquier caja:</b> Abre el menú rápido con <b>Deshacer</b>, <b>Limpiar texto pegado</b>, <b>¶ Separar párrafos</b>, <b>Buscar y reemplazar</b>, <b>Auditar / Re-traducir un párrafo</b> y <b>Leer desde aquí</b>. <i>(Usa <code>Shift + Clic derecho</code> si necesitas el menú normal del navegador).</i></div>
                    <div class="help-step"><b>¶ Separar párrafos en Caja 1:</b> Si abres una línea nueva debajo de un párrafo y escribes una hora (ej. <code>08:00</code>), se separa solo. Para notas sin horas, usa <b>clic derecho → ¶ Separar párrafos</b>.</div>
                    <div class="help-step"><b>✍️ Cuadro rápido sobre <code>[completar: ...]</code>:</b> Haz clic dentro de una etiqueta amarilla (o pulsa <code>Tab</code>), escribe el dato y presiona <code>Enter</code>, usa las sugerencias rápidas o bórralo con <b>🗑️ Quitar</b> si no aplica.</div>
                    <div class="help-step"><b>🎙️ Dictado y 🔊 Lectura en voz alta (ES / EN):</b> Interpreta siglas petroleras (<i>POOH, HMBP, PCE, psi, klb</i>), permite elegir voz natural, velocidad, modo <code>Todo / 1 Párrafo</code>, saltar haciendo clic en otro párrafo y se pausa sola al editar.</div>
                </div>
                <div class="help-pane" id="helpPane-faq">
                    <div class="help-step"><b>❓ ¿Me equivoqué al editar o borrar algo?</b><br>Haz <b>clic derecho</b> dentro de la caja → <b>↩️ Deshacer cambio</b> (o usa <code>Edición → Deshacer</code>).</div>
                    <div class="help-step"><b>❓ ¿Solo tengo una nota suelta sin horas?</b><br>Deja <b>Pozo: Aislado</b> o pega la nota directa en Caja 1. RigMind audita y traduce el fragmento sin exigirte las 24 horas del día.</div>
                    <div class="help-step"><b>❓ ¿Los párrafos quedaron pegados en Caja 1?</b><br>Haz <b>clic derecho → ¶ Separar párrafos</b> (o <b>🧹 Limpiar texto pegado</b>) para dividirlos automáticamente.</div>
                    <div class="help-step"><b>❓ ¿La IA dice "sin saldo" o da error?</b><br>Si guardaste más de una clave, RigMind cambia automáticamente a la siguiente. Si no, abre el botón de IA arriba a la derecha y elige o pega otra clave.</div>
                    <div class="help-step"><b>❓ ¿Cambié un solo párrafo y no quiero rehacer todo?</b><br>Ubica el cursor en ese párrafo y haz <b>clic derecho → Auditar solo este párrafo</b> (o en Caja 4, <b>Re-traducir este párrafo</b>). Las líneas editadas muestran borde ámbar para avisarte.</div>
                </div>
                <div class="help-pane" id="helpPane-keys">
                    <div class="help-kbd-grid">
                        <div class="help-kbd-row"><kbd>Ctrl</kbd> + <kbd>Enter</kbd><span>Auditar reporte completo (desde Caja 1)</span></div>
                        <div class="help-kbd-row"><kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>Enter</kbd><span>Traducir a Inglés IADC (desde Caja 2)</span></div>
                        <div class="help-kbd-row"><kbd>Ctrl</kbd> + <kbd>H</kbd> / <kbd>Ctrl</kbd> + <kbd>F</kbd><span>Abrir Buscar y reemplazar en la caja activa</span></div>
                        <div class="help-kbd-row"><kbd>Tab</kbd> / <kbd>Alt</kbd> + <kbd>N</kbd><span>Saltar al siguiente <code>[completar: ...]</code></span></div>
                        <div class="help-kbd-row"><kbd>Enter</kbd><span>Aplicar valor dentro del cuadro de completar</span></div>
                        <div class="help-kbd-row"><kbd>Esc</kbd><span>Detener lectura de voz, cerrar menú o ventana</span></div>
                        <div class="help-kbd-row"><kbd>Ctrl</kbd> + <kbd>S</kbd><span>Guardar o actualizar el reporte en el historial</span></div>
                    </div>
                    <div class="help-step"><b>🔗 Vistas rápidas y sincronización:</b> Usa <code>1↔2 | 2↔3 | 2↔4 | Ver las 4</code> arriba del carril y <code>◀</code> en cada caja para colapsar o expandir.</div>
                </div>
                <div class="help-pane" id="helpPane-ai">
                    <div class="help-step"><b>🔑 Bóveda Multi-API + Respaldo automático:</b> Guarda <b>varias claves a la vez</b> en el botón de IA arriba a la derecha y cambia entre ellas con 1 clic. Si tu IA activa falla o se queda sin saldo, RigMind prueba automáticamente la siguiente clave guardada.</div>
                    <div class="help-step"><b>Obtén una API Key (6 proveedores compatibles):</b>
                        <ul class="help-api-list">
                            <li><b>Google Gemini</b> (gratis): <code>aistudio.google.com</code> → <i>Get API key</i> (<code>AIza...</code>).</li>
                            <li><b>Groq / Llama 3.3 + Dictado HD</b> (rápido, gratis): <code>console.groq.com</code> → <i>API Keys</i> (<code>gsk_...</code>).</li>
                            <li><b>DeepSeek V3/R1</b> (muy económico): <code>platform.deepseek.com</code> → <i>API keys</i> (<code>sk-...</code>).</li>
                            <li><b>OpenRouter</b> (varios modelos + respaldo <code>:free</code>): <code>openrouter.ai/keys</code> (<code>sk-or-v1-...</code>).</li>
                            <li><b>OpenAI (GPT-4o)</b> o <b>Anthropic (Claude 3.5)</b>: <code>platform.openai.com/api-keys</code> / <code>console.anthropic.com</code>.</li>
                        </ul>
                    </div>
                    <div class="help-step"><b>🎨 Tema, 📲 App y 🔄 Actualizaciones:</b> Cambia entre modo día y noche con <b>☀️ / 🌙</b>, instala RigMind en PC o celular con <b>📲 Instalar</b> (en iPhone: Safari → <i>Compartir → Agregar a inicio</i>) y haz clic en la versión (<code>v__APP_VERSION__</code>) arriba para buscar actualizaciones.</div>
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

    <!-- BARRA FLOTANTE BUSCAR Y REEMPLAZAR -->
    <div id="findReplaceBar" class="find-replace-bar" style="display:none;" role="dialog" aria-label="Buscar y reemplazar texto" onclick="event.stopPropagation()">
        <div class="find-bar-head">
            <div class="find-target-pills">
                <button type="button" class="find-target-btn" data-box="box1" onclick="setFindTargetBox('box1')">Caja 1</button>
                <button type="button" class="find-target-btn active" data-box="box2" onclick="setFindTargetBox('box2')">Caja 2</button>
                <button type="button" class="find-target-btn" data-box="box4" onclick="setFindTargetBox('box4')">Caja 4</button>
            </div>
            <span id="findMatchCount" class="find-match-count">0/0</span>
            <button type="button" class="blank-pop-close" onclick="closeFindReplaceBar()" title="Cerrar (Esc)">✕</button>
        </div>
        <div class="find-bar-row">
            <input type="text" id="findQueryInput" class="blank-pop-input" placeholder="Buscar..." autocomplete="off">
            <button type="button" class="btn btn-ghost speech-opt-btn" id="btnFindCase" onclick="toggleFindCase()" title="Coincidir mayúsculas/minúsculas">Aa</button>
            <button type="button" class="btn btn-ghost speech-opt-btn" onclick="findStep(-1)" title="Coincidencia anterior (Shift+Enter)">↑</button>
            <button type="button" class="btn btn-ghost speech-opt-btn" onclick="findStep(1)" title="Siguiente coincidencia (Enter)">↓</button>
        </div>
        <div class="find-bar-row">
            <input type="text" id="replaceQueryInput" class="blank-pop-input" placeholder="Reemplazar por..." autocomplete="off">
            <button type="button" class="btn btn-ghost speech-opt-btn" onclick="replaceCurrentMatch()" title="Reemplazar coincidencia actual">Reemplazar</button>
            <button type="button" class="btn btn-emerald speech-opt-btn" onclick="replaceAllMatches()" title="Reemplazar todas las coincidencias en esta caja">Todas</button>
        </div>
    </div>

    <!-- MINI REPRODUCTOR DE VOZ SINCRONIZADO -->
    <div id="speechPlayerBar" class="speech-player-bar" style="display:none;" role="region" aria-label="Reproductor de lectura en voz alta">
        <div class="speech-top-row">
            <span id="speechStatusText" class="speech-status-text"><svg class="ui-ico"><use href="#i-volume"/></svg> Leyendo...</span>
            <div class="speech-transport">
                <button type="button" class="btn btn-ghost speech-tbtn" onclick="stepSpeechBlock(-1)" title="Párrafo anterior"><svg class="ui-ico"><use href="#i-skip-back"/></svg></button>
                <button type="button" class="btn speech-tbtn speech-tbtn-play" id="btnSpeechPause" onclick="toggleSpeechPause()" title="Pausar o reanudar"><svg class="ui-ico"><use href="#i-pause"/></svg></button>
                <button type="button" class="btn btn-ghost speech-tbtn" onclick="stepSpeechBlock(1)" title="Siguiente párrafo"><svg class="ui-ico"><use href="#i-skip-fwd"/></svg></button>
                <button type="button" class="btn btn-ghost speech-tbtn speech-tbtn-stop" onclick="stopSpeech()" title="Detener lectura (Esc)"><svg class="ui-ico"><use href="#i-square"/></svg></button>
            </div>
        </div>
        <div class="speech-options-row">
            <select id="speechVoiceSelect" class="meta-input speech-voice-select" onchange="onSpeechVoiceChange()" title="Elegir voz neuronal o navegador offline"></select>
            <button type="button" class="btn btn-ghost speech-opt-btn" id="btnSpeechScope" onclick="toggleSpeechScope()" title="Leer todo el reporte continuo o detenerse al terminar este párrafo">Todo</button>
            <button type="button" class="btn btn-ghost speech-opt-btn" id="btnSpeechAcronymMode" onclick="toggleSpeechAcronymMode()" title="Alternar entre interpretar significado de siglas o deletrearlas">Siglas: Interpretar</button>
            <button type="button" class="btn btn-ghost speech-opt-btn" id="btnSpeechRate" onclick="cycleSpeechRate()" title="Cambiar velocidad de lectura">1.0×</button>
        </div>
    </div>

    <!-- MENÚ CONTEXTUAL (CLIC DERECHO EN EDITORES) -->
    <div id="editorContextMenu" class="ctx-menu" style="display:none;" role="menu" onclick="event.stopPropagation()"></div>

    <div id="toastContainer" class="toast-container"></div>

    <script src="/static/app.js?v=__APP_VERSION__"></script>
</body>
</html>"""
    return HTMLResponse(
        content=html_content.replace("__APP_VERSION__", APP_VERSION),
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0"
        }
    )
