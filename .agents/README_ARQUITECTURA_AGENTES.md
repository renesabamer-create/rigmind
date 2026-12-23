# Arquitectura Multi-Agente v3.0 — Auditoría Hora a Hora y Traducción IADC/SPE

Guía de integración para aplicaciones de auditoría y traducción de reportes petroleros compatibles con múltiples motores de IA (**Gemini, Claude, OpenAI/ChatGPT, DeepSeek, Llama**).

---

## 1. Consolidación recomendada: de 12 → 10 agentes (Cero Solapamientos)

| # | Archivo `.md` final (v3.0) | Nivel de modelo (`model_tier`) | Python (`run_command`) | Cambio respecto a los 12 archivos originales |
| :---: | :--- | :---: | :---: | :--- |
| 1 | `lead-intervention-director.md` | `reasoning_high` (`pro`) | Sí | Orquestador principal; mapa de delegación actualizado a los 9 especialistas reales + reglas de higiene Excel y timestamps. |
| 2 | `tally-mechanics-engineer.md` | `reasoning_high` (`pro`) | Sí | Añade modelo 3D Johancsik, desplazamiento de acero (`bbl/ft`), `std/hr` vs. `sgl/hr`, stock en torre, EMI y desgaste de cable API 9B. |
| 3 | `artificial-lift-systems-specialist.md` | `reasoning_high` (`pro`) | Sí | Añade IEEE 43 (`DAR/PI`), decaimiento térmico, lazo `F-F` con carrete, sensores `Phoenix/TERO` (`PIP/PD/CLP/TI/TM`), capilares, lógica de válvulas y **Jet Pumps**. |
| 4 | `well-integrity-bop-specialist.md` | `reasoning_high` (`pro`) | Sí | Corrige recarga Koomey (`15 min`, API Spec 16D), diferencia prueba inicial vs. subsecuente (`API Std 53`), separa `API RP 14B` (`SCSSV`) y `API 6A` (`kpsi`). |
| 5 | `well-control-pna-specialist.md` | `reasoning_high` (`pro`) | Sí | **Absorbe `pna-barrier-certifier.md`**. Corrige desplazamiento de tapón balanceado (`h_bal`), corrige `NORSOK D-010` Rev. 5 (`100 m / 50 m MD`) y elimina `direct circulation`. |
| 6 | `slickline-pce-specialist.md` | `reasoning_high` (`pro`) | Sí | Exclusivo para cable sólido (`API 9A`), `F/N OD`, *pull tests* (`PUW/SW/SOW`), ángulo *hay pulley* y PCE unificado. |
| 7 | `conveyance-pce-specialist.md` | `reasoning_high` (`pro`) | Sí | Exclusivo para **E-Line, cañoneo (`WL/TCP`/`HERO`), registros (`PLT/CBL-VDL/USIT`) y Coiled Tubing (`CTU`)**; sin duplicar slickline. |
| 8 | `rig-move-logistics-specialist.md` | `fast_structured` (`flash`) | Sí | Limpio de fechas/horas fijas de pozos previos; añade `run_command` y pretensión de vientos `API RP 4G` (nunca *torque*). |
| 9 | `hse-npt-compliance-auditor.md` | `fast_structured` (`flash`) | Sí | Limpio de referencias históricas de incidentes; añade `NPT-3P`, `CREW`, verificación de coherencia de `PJSM` y `run_command`. |
| 10 | `oilfield-translator-editor.md` | `fast_structured` (`flash`) | No | **Absorbe `iadc-translation-qaqc-auditor.md`**. Fuente única de verdad: 4 compuertas QA/QC, glosario completo y puntaje `0-100%`. |

*Archivos retirados por redundancia:* `pna-barrier-certifier.md` (fusionado en #5) e `iadc-translation-qaqc-auditor.md` (fusionado en #10).

---

## 2. Cómo hacer que tu aplicación funcione igual de bien en diversas IA

### A. Mapeo del campo `model_tier` en tu app
En lugar de depender solo de `model: pro / flash` (propio de Gemini), lee `model_tier` desde el frontmatter YAML:
- `reasoning_high` → **Gemini Pro** / **Claude Sonnet u Opus** / **OpenAI GPT-4.1, GPT-5 u o3** / **DeepSeek-R1**.
- `fast_structured` → **Gemini Flash** / **Claude Haiku o Sonnet** / **OpenAI GPT-4o-mini o GPT-5-mini**.

### B. Flujo recomendado dentro de tu aplicación (4 pasos)
1. **Ficha Fija del Pozo (Contexto Persistente)**: Guarda un JSON/Markdown por pozo con `fluido (ppg)`, `tubería (OD/ID/lb/ft)`, `profundidad objetivo`, `survey (MD/Incl/Azm/TVD)`, `BHA activo` y `estado de cierre del turno anterior`. Inyéctalo siempre antes de correr el auditor.
2. **Enrutamiento Dinámico (ahorro de tokens y precisión)**: Carga siempre `lead-intervention-director.md` + solo los 1–3 especialistas activos según palabras clave del turno (ej.: `ESP/Megger/Tero` → `artificial-lift` + `tally-mechanics`; `BOP/Koomey/psi` → `well-integrity-bop`; `SL/0.125/jar` → `slickline-pce`).
3. **Ejecución Determinística en Python/JS (Clave de Calidad)**: Si tu app usa APIs sin intérprete integrado, agrega una función local determinística de cálculo (cierre `24.0 hr`, `BF`, `Steel_Disp`, `h_bal`, 3D Johancsik, `S = sqrt(3)*V*I`, `0.052*ppg*TVD`) para que ningún modelo haga aritmética mental.
4. **Compuerta Final de Traducción (`oilfield-translator-editor.md`)**: Pasa la narrativa ya auditada por este agente al final para garantizar cero Spanglish, decimales con punto y siglas IADC/SPE uniformes.

### C. Ventajas de este formato `.md` agnóstico
- **Fórmulas en texto plano ejecutable** (sin LaTeX pesado que rompa modelos ligeros o parsers web).
- **Cero contaminación de pozos históricos** (sin nombres de campos, números de incidente ni fechas fijas).
- **Reglas explícitas `SI -> ENTONCES -> SEVERIDAD`** (`CRITICAL / HIGH / WARNING / INFO`) y protocolo estricto `[TBC]` / `(calc.)`.
