# RIGMIND BLUEPRINT — Arquitectura, Reglas Petroleras y Guía de Adopción

Este documento condensa todo el conocimiento técnico, arquitectura y patrones desarrollados en **RigMind** para que **Antigravity** pueda revisarlos y adoptar únicamente lo que aporte valor real en otro proyecto.

---

## 1. Propósito y Flujo Core (2 Etapas)

RigMind es un asistente técnico para reportes operacionales de **intervención a pozos petroleros (Workover, Completions, Artificial Lift, P&A)** sobre **lapsos de tiempo arbitrarios** (no solo 00:00–24:00):

1. **Etapa 1 — Auditar, sanear y medir completitud (Español)**:
   * Recibe texto crudo de campo de un lapso (`period_start` → `period_end`).
   * Analiza cronología (intervalos `HH:MM - HH:MM` o modo secuencial solo con hora de inicio), huecos, solapes y cruces de medianoche.
   * Ejecuta auditoría híbrida: **IA (multi-proveedor)** + **reglas deterministas verificables**.
   * **Regla de oro**: *Cero omisión, cero invención*. Solo corrige automáticamente lo demostrable (tipeo inequívoco, aritmética de tapones/juntas/cargas, unidades imposibles). Lo faltante se señala con evidencia (`línea + cita`) y marcadores `[completar: ...]` al final de la línea afectada.
   * Permite **re-auditar** tras editar el texto corregido sin perder redacción manual.
2. **Etapa 2 — Traducir a Inglés IADC/SPE + QA/QC objetivo**:
   * Traduce el reporte ya revisado usando glosario obligatorio ES→EN y siglas estándar de la industria.
   * Verifica objetivamente la salida: paridad numérica (`extract_number_units`), conservación de siglas (`ACRONYMS`) y detección de español residual (`SPANISH_RESIDUE_RE`).
   * Si la IA falla o no hay clave, entrega un borrador marcado explícitamente como offline (nunca falla en silencio).

---

## 2. Mapa de Módulos (`src/engine/`)

| Archivo | Responsabilidad | Dependencias externas |
| :--- | :--- | :--- |
| `src/engine/period.py` | Parseo de lapsos (`parse_period`), unión de intervalos, huecos, solapes, modo secuencial y marcadores `[completar: ...]`. | Solo stdlib |
| `src/engine/text_rules.py` | Única fuente de verdad: `GLOSSARY` (ES→EN), `ACRONYMS` IADC, `TYPO_RULES`, `VAGUE_PHRASES`, `NUMBER_UNIT_RE`, `SPANISH_RESIDUE_RE`. | Solo stdlib |
| `src/engine/completeness.py` | Evaluación por operación (17 operaciones) y puntaje ponderado (70% operaciones + 30% encabezado). | Solo stdlib |
| `src/engine/auditor.py` | Orquestador de Etapa 1: aritmética verificable, diff HTML escapado (`generate_diff_html`), perfiles de pozo y continuidad. | Solo stdlib |
| `src/engine/qaqc_auditor.py` | `AUDIT_SYSTEM_PROMPT` y llamadas a LLM (DeepSeek, OpenAI, Anthropic, Groq, Gemini). | `llm_network`, `learning_memory` |
| `src/engine/translator.py` | `ELITE_IADC_SYSTEM_PROMPT`, traductores LLM + diccionario offline + `audit_translation_qaqc()`. | `llm_network`, `learning_memory`, `text_rules` |
| `src/engine/llm_network.py` | Cliente HTTP/SSL unificado multi-proveedor (`execute_llm_request`, `detect_provider`, `test_ai_provider_connection`). | Solo stdlib (+ `certifi` opcional) |
| `src/engine/store.py` | Persistencia SQLite (`reports` y `well_state` para continuidad entre lapsos). | `sqlite3` (stdlib) |
| `src/engine/learning_memory.py` | Ejemplos dorados aprobados (`data/learning_memory.json`) y selector `select_relevant_examples()` para few-shot dinámico. | Solo stdlib |
| `src/engine/disciplines.py` | Playbooks v3 destilados y `get_discipline_stack()` / `build_playbook_block()` (1–3 disciplinas activas por turno). | Solo stdlib |
| `src/engine/engineering_checks.py` | Chequeos deterministas v3: comas decimales seguras, baja > 500 psi, Koomey (15/30 min, cierre 30/45 s), balance de llenado, tapón balanceado (`h_bal`), longitud mínima configurable, Megger F-T y decaimiento térmico, unidades de velocidad e inventario EMI. | Solo stdlib |
| `src/engine/time_breakdown.py` | Distribución de tiempos por código de fase (incluye `NPT-3P`, `CREW`), eficiencia operativa y coherencia del `PJSM`. | Solo stdlib |
| `src/engine/export.py` | Generación opcional de `.docx` y `.xlsx`. | `python-docx`, `openpyxl` |

---

## 3. Reglas de Negocio y Verificaciones Clave

### A. Verificaciones Deterministas (`auditor.py`)
* **`check_cement_thickness`**: Valida `|prof_1 - prof_2| == espesor` (tolerancia `1.0 ft`). Corrige aritmética y reporta evidencia.
* **`check_tally_progress`**: Valida `(cur/tot jtas)` vs `avance %` (tolerancia `1.0%`) e imposibilidad `cur > tot`.
* **`check_rig_move`**: Valida `R/M %` contra `cargas_movidas / total_cargas`.
* **`check_units`**: Detecta pesos imposibles como `68000 klb` (1 klb = 1,000 lb) y sugiere `68.0 klb (68,000 lb)`.
* **`check_pressure_tests`**: API 53 prueba en baja (`250–350 psi`) y tiempo mínimo de estabilización (`>= 5 min`).
* **`check_dates`**: Detecta fechas inexistentes (ej. `31/11/2026`), **sin** corregirlas automáticamente para no alterar cortes de facturación.
* **`check_sacks`**: Verifica volumen de lechada (`bbl`) + densidad (`15.8 ppg`, `1.15 cu.ft/sk`) vs sacos (`sx`) bajo API Spec 10A.
* **`check_vague`**: Señala frases sin contenido técnico (`"se continúan operaciones"`, `"ok"` suelto, `"varios"`).
* **`check_well_profile`**: Cruza profundidades contra `pbtd` y presiones de alta contra `bop_rating` en `data/well_profiles.json`.

### B. Operaciones Cubiertas en Completitud (`completeness.py`)
`HMBP` (con variantes `set` / `release`), `CEMENT_PLUG`, `BOP_TEST`, `FISHING`, `MILLING`, `STIMULATION`, `COILED_TUBING`, `SWABBING`, `WIRELINE`, `RIG_MOVE`, `ESP`, `POOH`, `RIH`, `WELLHEAD`, `CIRCULATION`, `NPT`, `SAFETY`.

### C. Continuidad del Pozo + Memoria Few-Shot
* **`well_state` (`store.py`)**: Extrae y persiste por pozo `tubular`, `total_joints`, `bha`, `last_depth_ft`, `fluid`. En lapsos posteriores del mismo pozo, `completeness.py` hereda `tubular`/`fluid` para no pedirlos de nuevo.
* **`learning_memory.py`**: `select_relevant_examples()` busca hasta 2 ejemplos aprobados por coincidencia léxica y los inyecta en los prompts de auditoría y traducción.

---

## 4. Estructura de Hallazgos y Contratos JSON

Todo hallazgo sigue una estructura uniforme y trazable:

```json
{
  "agent": "tally | cementing | bop | well-control | chrono | esp | wireline | hse | rig-move | completeness",
  "severity": "critical | warning | info | success",
  "badge": "🔴 TÍTULO CORTO",
  "message": "Qué ocurrió con cifras y criterio",
  "evidence": { "line": 4, "quote": "fragmento del texto original" },
  "standard": "API Standard 53 / NORSOK D-010 / API Spec 5CT / null",
  "suggestion": "Acción concreta para el usuario",
  "autofix": { "old": "...", "new": "..." }
}
```

---

## 5. Los 10 Agentes Especialistas (`.agents/agents/*.md`, arquitectura v3)

Si la otra app usa Antigravity y desea invocarlos como subagentes nativos, copie la carpeta `.agents/agents/` a la raíz del proyecto destino (los retirados quedaron en `.agents/archive/`):

1. `lead-intervention-director`: Orquestador general, auditoría por lapso configurable, cero invención y compilación del DOR.
2. `tally-mechanics-engineer`: Tubulares, BHA, cotas, velocidades (`jts/h`, `std/h`, `ft/h`), `PUW/SW/SOW`, 3D Johancsik, EMI y molienda.
3. `well-control-pna-specialist`: Fluidos, densidades (`ppg`), tapones balanceados (`h_bal`), `WOC`, estimulación y barreras P&A (NORSOK D-010 / ANH / operadora; absorbe `pna-barrier-certifier`).
4. `well-integrity-bop-specialist`: Pruebas BOP/PCE (API 53 inicial/subsecuente, baja `250–350 psi`, Koomey `<= 15 min` API 16D, SCSSV API 14B, API 6A `kpsi`).
5. `artificial-lift-systems-specialist`: Sistemas ESP/BES, cable `MLE`, IEEE 43 (`F-T`, `DAR`, `PI`, decaimiento térmico), sensores `Phoenix/TERO`, capilares, Jet Pumps, PCP, Gas Lift (`TRO`) y varillas.
6. `slickline-pce-specialist`: Cable sólido (`API 9A`), `F/N OD`, *pull tests* (`PUW/SW/SOW`), ángulo *hay pulley* y PCE unificado.
7. `conveyance-pce-specialist`: E-Line, cañoneo (`WL/TCP`/`HERO`), registros (`PLT/CBL-VDL/USIT`) y Coiled Tubing (`CTU`).
8. `rig-move-logistics-specialist`: Movilización (`R/D`, `R/M`, `R/U`), conciliación de cargas, pretensión de vientos (`API RP 4G`), tarifas y recibo de equipo.
9. `hse-npt-compliance-auditor`: Clasificación `NPT` (`NPT-WTR/SAF/MEC/3P/WOO`), `CREW`, eficiencia operativa, `PJSM`, `JSA`, químicos e incidentes.
10. `oilfield-translator-editor`: Conversión ES→EN técnico petrolero con diccionario maestro, 4 compuertas QA/QC y cero Spanglish (absorbe `iadc-translation-qaqc-auditor`).

---

## 6. Principios de Diseño UI/UX Aplicados
* **Nunca inyectar HTML crudo** del usuario en diffs (`html.escape` obligatorio).
* **Claves de IA fuera del repositorio**: persistir fuera de carpetas sincronizadas (`LOCALAPPDATA`) con verificación en vivo (`/api/config/test-api-key`) y sin `data/.api_key` en Git.
* **Responsive móvil**: barra rápida de navegación inferior, inputs `16px` (sin auto-zoom), `flex-wrap` en cabeceras y controles táctiles `>= 40px`.
