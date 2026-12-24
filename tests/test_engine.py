"""Pruebas del motor: cronología, aritmética, completitud, diff y traducción.

Ejecutar:  python -m pytest -q
"""

import re

from src.engine.auditor import run_audit
from src.engine.completeness import evaluate, detect_ops
from src.engine.period import parse_period
from src.engine.translator import audit_translation_qaqc

SAMPLE = """POZO: Yopo-1
FECHA: 24-Nov-2026
EQUIPO: ERR TSW-01

07:00 - 08:00: Reunión de seguridad con todo el personal.
08:00 - 09:30: Continuó RIH BHA No. 1 con TBG 3 1/2" 9.3 lb/ft N-80 EUE en sencillos desde 5473 ft hasta 5720 ft, SWU 45 klb, SWD 39.5 klb, vel 10 jtas/h.
09:30 - 11:00: Sentó Bridge Plug hidromecánico de 7" @ 5720 ft. Presurizó hasta 3200 psi con caída a 0 psi. Verificó anclaje con 40 klb x 5 min.
11:00 - 12:00: Liberó del HMBP con 10 vueltas a la derecha bajo 48 klb. Probó integridad con 500 psi x 15 min.
12:00 - 13:00: Personal tomando alimentos.
13:00 - 16:00: Circuló píldora de limpieza: 5 bbl surfactante @ 1.5 bpm. Desplazó con 220 bbl agua @ 3 bpm con 200 psi.
16:00 - 18:30: NPT Clima: Suspendió operaciones por tormenta eléctrica N-III.
18:30 - 20:00: Mezcló cemento y realizó tapón de fondo de 5720 ft a 5331 ft, 146 ft de espesor. 16 bbl de lechada 15.8 ppg Clase G a 3 bpm con 80 psi. Desplazó con 36 bbl. WOC 10 h. Recogió 3 testigos.
"""


# --------------------------------------------------------------------------
# Cronología de un lapso (no 24 h forzadas)
# --------------------------------------------------------------------------
def test_period_full_coverage_without_gaps():
    rep = parse_period(SAMPLE, "07:00", "20:00")
    assert rep.coverage_pct == 100.0
    assert rep.gaps() == []
    assert rep.documented_hours == 13.0
    assert len(rep.events) == 8


def test_period_detects_gap():
    txt = "07:00 - 08:00: A.\n10:00 - 11:00: B."
    rep = parse_period(txt, "07:00", "11:00")
    assert rep.coverage_pct < 60
    gaps = rep.gaps()
    assert len(gaps) == 1
    assert gaps[0]["from"] == "08:00" and gaps[0]["to"] == "10:00"
    assert gaps[0]["hours"] == 2.0


def test_period_detects_overlap():
    txt = "07:00 - 09:00: A.\n08:30 - 10:00: B."
    rep = parse_period(txt, "07:00", "10:00")
    overlaps = rep.overlaps()
    assert len(overlaps) == 1
    assert overlaps[0]["hours"] == 0.5
    assert rep.repeated_hours == 0.5


def test_period_sequential_mode_infers_end_times():
    txt = "06:00: Inició RIH.\n07:00: Siguió RIH.\n08:00: Terminó RIH."
    rep = parse_period(txt, "06:00", "08:00")
    assert [e.end for e in rep.events] == ["07:00", "08:00", "08:00"]
    assert rep.events[0].duration_h == 1.0
    assert rep.mode if hasattr(rep, "mode") else True


def test_period_starting_late_is_info_not_error():
    txt = "07:00 - 08:00: A."
    rep = parse_period(txt, "00:00", "24:00")
    codes = [i["code"] for i in rep.issues]
    assert "inicio_tardio" in codes
    assert all(i["severity"] != "critical" for i in rep.issues)


# --------------------------------------------------------------------------
# Aritmética demostrable
# --------------------------------------------------------------------------
def test_cement_thickness_error_is_corrected_in_text():
    r = run_audit(SAMPLE, "07:00", "24:00", use_ai=False)
    assert "389 ft de espesor" in r["corrected_spanish"]
    assert "146 ft de espesor" not in r["corrected_spanish"]
    crit = [f for f in r["agent_findings"] if f["severity"] == "critical"]
    assert any("ESPESOR" in f["badge"] for f in crit)
    assert any(f.get("applied") for f in crit)


def test_tally_progress_error():
    txt = "07:00 - 08:00: POOH 4/150 jtas, avance 5.0%."
    r = run_audit(txt, "07:00", "08:00", use_ai=False)
    assert "avance: 2.7%" in r["corrected_spanish"]
    assert any("AVANCE" in f["badge"] for f in r["agent_findings"])


def test_absurd_klb_units():
    txt = "07:00 - 08:00: Tensionó con 68000 klbs el peso de la sarta."
    r = run_audit(txt, "07:00", "08:00", use_ai=False)
    assert "68 klb (68,000 lb)" in r["corrected_spanish"]


def test_bop_low_pressure_out_of_range():
    txt = "07:00 - 08:00: Prueba de BOP anular en baja con 500 psi x 5 min."
    r = run_audit(txt, "07:00", "08:00", use_ai=False)
    assert any("BAJA FUERA DE RANGO" in f["badge"] for f in r["agent_findings"])


def test_invalid_date_is_flagged_but_not_invented():
    txt = "07:00 - 08:00: Reporte del 31/11/2026."
    r = run_audit(txt, "07:00", "08:00", use_ai=False)
    assert "31/11/2026" in r["corrected_spanish"]
    assert any("FECHA INEXISTENTE" in f["badge"] for f in r["agent_findings"])


# --------------------------------------------------------------------------
# Completitud por operación
# --------------------------------------------------------------------------
def test_operation_detection_priority():
    assert detect_ops("Sentó Bridge Plug hidromecánico de 7\" a 5720 ft")[0] == "HMBP"
    assert detect_ops("Charla preoperacional para balancear tapón de cemento")[0] == "SAFETY"
    assert detect_ops("Circuló píldora de limpieza con 5 bbl")[0] == "CIRCULATION"


def test_hmbp_spanning_two_events_is_grouped():
    comp = evaluate(
        [
            {"id": 1, "from": "09:30", "to": "11:00",
             "text": "Sentó HMBP 7\" @ 5720 ft. Presurizó a 3200 psi. Verificó anclaje con 40 klb x 5 min.", "line": 1},
            {"id": 2, "from": "11:00", "to": "12:00",
             "text": "Liberó del HMBP con 10 vueltas a la derecha bajo 48 klb. Probó integridad con 500 psi x 15 min.", "line": 2},
        ],
        "HMBP 7\" 5720 ft",
        {"pozo": "Yopo-1"},
    )
    hm = [o for o in comp["by_operation"] if o["op"] == "HMBP"]
    assert len(hm) == 1
    assert hm[0]["span_events"] == 2
    assert hm[0]["score"] >= 85


def test_markers_only_for_required_fields():
    r = run_audit(SAMPLE, "07:00", "24:00", use_ai=False)
    markers = re.findall(r"\[completar: ([^\]]+)\]", r["corrected_spanish"])
    assert markers, "debe haber al menos un campo obligatorio faltante"
    for m in markers:
        assert "carta Barton" not in m  # recomendado, no va al texto


def test_complete_report_scores_high():
    txt = (
        "POZO: Yopo-1\nFECHA: 24-Nov-2026\nEQUIPO: ERR TSW-01\nOPERADORA: Sabana / CONTRATISTA: TSW\n"
        "FLUIDO: 9.2 ppg KCl\nDÍA: 4 de 8\n\n"
        "06:00 - 07:00: Reunión de seguridad (PJSM) con todo el personal, checklist diario y JSA firmados.\n"
        "07:00 - 08:00: RIH sarta con TBG 3-1/2\" 9.3 lb/ft N-80 EUE en sencillos desde superficie hasta 5720 ft, 26/150 jtas, avance 17.3%, SWU 45 klb, SWD 39.5 klb, velocidad 10 jtas/h.\n"
        "08:00 - 10:00: Sentó HMBP 7\" @ 5720 ft. Presurizó a 3200 psi con caída a 0 psi. Verificó anclaje con 40 klb x 5 min. Aplicó 7 klb. Liberó con 10 vueltas a la derecha. Probó integridad con 500 psi x 15 min y registró carta Barton.\n"
        "10:00 - 12:00: Mezcló cemento y realizó tapón de fondo de 5720 ft a 5331 ft, 389 ft de espesor. 5 bbl de preflujo, 16 bbl de lechada Clase G a 15.8 ppg a 3 bpm con 80 psi. Desplazó con 36 bbl. WOC 10 h. Verificó TOC con 10 klb. Recogió 3 testigos.\n"
    )
    r = run_audit(txt, "06:00", "12:00", use_ai=False)
    assert r["completeness"]["score"] >= 80, r["completeness"]["by_operation"]
    assert not [f for f in r["agent_findings"] if f["severity"] == "critical"]


# --------------------------------------------------------------------------
# Seguridad y traducción
# --------------------------------------------------------------------------
def test_diff_escapes_user_html():
    r = run_audit('07:00 - 08:00: <img src=x onerror="alert(1)"> & <script>alert(2)</script>')
    html = r["visual_diff_html"]
    assert "<img src=x" not in html
    assert "<script>" not in html
    assert "&lt;img" in html


def test_translation_qaqc_flags_spanish_residue():
    q = audit_translation_qaqc("Verificó anclaje con 40 klb de sobretensión. Bajó sarta.", "texto")
    assert q["status"] == "REVISAR_ESPANOL"
    assert "verificó" in q["flagged_tokens"]


def test_translation_qaqc_passes_clean_english():
    es = "07:00 - 08:00: RIH tubería hasta 5720 ft con 45 klb."
    en = "07:00 - 08:00: RIH tubing to 5720 ft with 45 klb."
    q = audit_translation_qaqc(en, es)
    assert q["status"] == "VERIFICADO"
    assert q["data_parity_pct"] == 100.0


def test_translation_qaqc_detects_missing_numbers():
    es = "Bombeó 60 bbl a 3 bpm con 200 psi."
    en = "Pumped fluid at 3 bpm."
    q = audit_translation_qaqc(en, es)
    assert q["status"] == "REVISAR_DATOS"
    assert any("60 bbl" in x for x in q["missing_numbers"])


def test_new_operations_completeness_detected():
    from src.engine.completeness import detect_ops
    assert "FISHING" == detect_ops('Bajó overshot 5-3/4" en pesca @ 5410 ft')[0]
    assert "MILLING" == detect_ops('Molió tapón con molino plano 6-1/8" desde 5330 ft hasta 5385 ft')[0]
    assert "STIMULATION" == detect_ops("Realizó acidificación con 30 bbl HCl 15% a 2.5 bpm con 1850 psi")[0]
    assert "COILED_TUBING" == detect_ops('Bajó coiled tubing 1-3/4" hasta 6150 ft bombeando a 1.8 bpm con 2400 psi')[0]
    assert "SWABBING" == detect_ops("Realizó 8 corridas de swabbing hasta 4200 ft recuperando 28 bbl")[0]


def test_learning_memory_selects_relevant():
    from src.engine.learning_memory import select_relevant_examples
    exs = select_relevant_examples("Asentó bridge plug HMBP 7 pulgadas a 5720 ft con 3200 psi", limit=2)
    assert isinstance(exs, list)
    assert len(exs) >= 1


def test_block_depth_continuity_flags_jump_and_direction():
    txt = (
        "08:00 - 10:00: RIH BHA No. 1 desde 5000 ft hasta 5720 ft.\n"
        "10:00 - 12:00: POOH sarta desde 3200 ft hasta 4500 ft.\n"
    )
    res = run_audit(txt, period_start="08:00", period_end="12:00", use_ai=False)
    badges = [f["badge"] for f in res["agent_findings"]]
    assert any("SALTO DE PROFUNDIDAD ENTRE BLOQUES" in b for b in badges)
    assert any("DIRECCIÓN DE VIAJE INCONSISTENTE (POOH)" in b for b in badges)


def test_block_depth_continuity_passes_coherent_trips():
    txt = (
        "08:00 - 10:00: RIH BHA No. 1 desde 5000 ft hasta 5720 ft.\n"
        "10:00 - 12:00: POOH sarta desde 5720 ft hasta 4900 ft.\n"
    )
    res = run_audit(txt, period_start="08:00", period_end="12:00", use_ai=False)
    badges = [f["badge"] for f in res["agent_findings"]]
    assert not any("SALTO DE PROFUNDIDAD" in b for b in badges)
    assert not any("DIRECCIÓN DE VIAJE" in b for b in badges)


def test_normalize_dates_and_times_en():
    from src.engine.translator import normalize_dates_and_times_en
    raw = "Rig released on 04/12/2026 at 14:30 h; handover 05 de enero de 2026 @ 07:00 horas; 24-Dic-2026."
    norm = normalize_dates_and_times_en(raw)
    assert "04-Dec-2026" in norm
    assert "05-Jan-2026" in norm
    assert "24-Dec-2026" in norm
    assert "14:30 hrs" in norm
    assert "07:00 hrs" in norm


def test_slickline_detection_does_not_require_detonation():
    txt = (
        "POZO: Yopo-1\nFECHA: 05-Dec-2026\n"
        '07:00 - 09:00: Armó lubricador y stuffing box, probó PCE en baja 300 psi x 5 min y alta 3500 psi x 15 min, 0 psi caída. '
        'Realizó wrap test y pull test al alambre 0.125" IPS. Bajó sarta con gauge ring 2.25" hasta 5700 ft, tensión máx 950 lb.\n'
    )
    res = run_audit(txt, period_start="07:00", period_end="09:00", use_ai=False)
    assert "SLICKLINE" in res["completeness"]["ops_detected"]
    missing_keys = {m["key"] for m in res["completeness"]["missing_required"]}
    assert "detonacion" not in missing_keys
    assert any("TENSIÓN DE ALAMBRE EN RANGO SEGURO" in f["badge"] for f in res["agent_findings"])


def test_slickline_wire_overload_and_jarring_flagged():
    txt = (
        "POZO: Yopo-1\nFECHA: 05-Dec-2026\n"
        '08:00 - 10:00: Slickline alambre 0.125" IPS con pulling tool hasta 5500 ft, martilló por 30 min, tensión máx 3200 lb.\n'
    )
    res = run_audit(txt, period_start="08:00", period_end="10:00", use_ai=False)
    badges = [f["badge"] for f in res["agent_findings"]]
    assert any("TENSIÓN EXCEDE RUPTURA DEL ALAMBRE" in b for b in badges)
    assert any("MARTILLEO EN SLICKLINE" in b for b in badges)


def test_slickline_lubricator_shorter_than_bha_flagged():
    txt = (
        "POZO: Coralillo-1\nFECHA: 05-Dec-2026\n"
        '07:00 - 09:00: Armó lubricador de 20 ft, sarta BHA longitud: 26.6 ft, alambre 0.125" EIPS, tensión máx 1800 lb.\n'
    )
    res = run_audit(txt, period_start="07:00", period_end="09:00", use_ai=False)
    badges = [f["badge"] for f in res["agent_findings"]]
    assert any("LUBRICADOR MÁS CORTO QUE LA SARTA" in b for b in badges)
    assert any("TENSIÓN DE ALAMBRE EN RANGO SEGURO" in b for b in badges)


def test_fragment_mode_without_hours_and_isolated_well():
    txt = (
        'Realizó pesca de bomba jet con pulling tool SB 2-1/2" en sarta de slickline con alambre 0.125" IPS '
        'y probó BOP de slickline a 3000 psi hasta 11981 ft.'
    )
    res = run_audit(txt, well_name="Aislado", use_ai=False, use_well_state=True)
    assert res["mode"] == "fragment"
    assert res["detected_discipline"]["code"] == "SLICKLINE"
    assert "SLICKLINE" in res["completeness"]["ops_detected"]
    badges = [f["badge"] for f in res["agent_findings"]]
    assert not any("SIN EVENTOS" in b or "HUECO" in b or "PBTD" in b for b in badges)
    assert "[completar:" in res["corrected_spanish"]


def test_discipline_override_and_playbooks():
    from src.engine.disciplines import get_discipline_profile, list_selectable_disciplines
    assert len(list_selectable_disciplines()) >= 10
    prof = get_discipline_profile("SLICKLINE")
    assert "API Spec 9A" in prof["auditor_playbook"]

    txt = "Corrió herramienta hasta 5000 ft con lubricador."
    res = run_audit(txt, well_name="Aislado", use_ai=False, discipline_override="WIRELINE")
    assert res["detected_discipline"]["code"] == "WIRELINE"
    assert "WIRELINE" in res["completeness"]["ops_detected"]


def test_single_paragraph_audit_with_context_hint():
    para = '09:30 - 11:00: Sentó HMBP 7" @ 5720 ft, presurizó a 3200 psi, verificó anclaje 40 klb x 5 min.'
    res = run_audit(
        para,
        period_start="07:00",
        period_end="24:00",
        well_name="Yopo-1",
        use_ai=False,
        context_hint="POZO: Yopo-1 | FLUIDO: 9.2 ppg KCl",
    )
    assert "HMBP" in res["completeness"]["ops_detected"]
    assert "9.2 ppg KCl" not in res["corrected_spanish"]
    assert "5720 ft" in res["corrected_spanish"]


def test_translation_paragraph_spacing():
    from src.engine.translator import translate_to_iadc_english

    txt = (
        "06:00 - 06:30: Realizó charla preoperacional y de seguridad.\n"
        "06:30 - 08:00: Probó lubricador de slickline a 3000 psi x 10 min OK."
    )
    en, src, qaqc = translate_to_iadc_english(txt, well_name="Yopo-1", force_offline=True)
    assert "\n\n06:30 - 08:00:" in en


def test_compact_contractions_and_pull_test_validation():
    from src.engine.translator import translate_to_iadc_english

    txt_ok = "10:00 - 11:00: Pull test @ 10000 ft, arriba 615 lb / neutro 540 lb / abajo 300 lb; Piny 3200 psi, Qiny 3927 BPD, Long 1.27 ft."
    res_ok = run_audit(txt_ok, well_name="Aislado", use_ai=False)
    assert "PUW 615 lb" in res_ok["corrected_spanish"]
    assert "SW 540 lb" in res_ok["corrected_spanish"]
    assert "SOW 300 lb" in res_ok["corrected_spanish"]
    assert "Pinj" in res_ok["corrected_spanish"]
    assert "Qinj" in res_ok["corrected_spanish"]
    assert "L 1.27 ft" in res_ok["corrected_spanish"]
    assert not any("PULL TEST" in f["badge"] for f in res_ok["agent_findings"])

    txt_bad = "10:00 - 11:00: Pull test @ 10000 ft, arriba 300 lb / neutro 540 lb / abajo 615 lb."
    res_bad = run_audit(txt_bad, well_name="Aislado", use_ai=False)
    assert any("ERROR FÍSICO EN PULL TEST" in f["badge"] for f in res_bad["agent_findings"])

    en_iadc, _, _ = translate_to_iadc_english(txt_ok, well_name="Aislado", force_offline=True, style="iadc")
    assert "PUW 615 lb" in en_iadc and "Pinj" in en_iadc and "Qinj" in en_iadc

    en_nar, _, _ = translate_to_iadc_english(txt_ok, well_name="Aislado", force_offline=True, style="narrative")
    assert "pick-up weight 615 lb" in en_nar and "injection pressure (Pinj)" in en_nar


def test_openrouter_provider_detection():
    from src.engine.llm_network import detect_provider

    assert detect_provider("sk-or-v1-abcdef123456") == "openrouter"
    assert detect_provider("sk-ant-api03-abcdef") == "anthropic"
    assert detect_provider("gsk_abcdef123456") == "groq"
    assert detect_provider("AIzaSyAbCdEf") == "gemini"


def test_learned_rules_selection_prompt_and_filter():
    import os
    import tempfile
    import src.engine.learning_memory as lm

    orig_path = lm.RULES_FILE
    with tempfile.TemporaryDirectory() as td:
        lm.RULES_FILE = os.path.join(td, "learned_rules.json")
        try:
            rules = lm.load_learned_rules()
            assert len(rules) >= 1 and rules[0]["id"] == "rule-001"

            # Terminology rule selection & prompt formatting
            hits = lm.select_relevant_rules(
                "Al tensionar vientos de torre se registra torque aplicado",
                discipline="RIG_MOVE",
                well="Yopo-1",
            )
            assert any("pretensión" in (r.get("prefer") or "") for r in hits)
            prompt_es = lm.format_rules_for_prompt(hits, lang="es")
            assert "REGLAS CORREGIDAS POR EL INGENIERO" in prompt_es
            assert "torque aplicado" in prompt_es

            # Local finding annotation for terminology rule
            findings = [{"badge": "INFO", "message": "Registrar torque aplicado en vientos", "suggestion": ""}]
            annotated = lm.filter_findings_with_rules(findings, "tensionar vientos de torre", discipline="RIG_MOVE")
            assert len(annotated) == 1
            assert "Regla aprendida" in annotated[0]["suggestion"]

            # False positive suppression rule
            fp = lm.save_learned_rule({
                "kind": "false_positive",
                "trigger": ["prueba de grua"],
                "avoid": "certificado de alambre",
                "scope": "global",
                "note": "No aplica en izaje",
            })
            assert fp["id"].startswith("rule-")
            fp_findings = [{"badge": "FALTA", "message": "Falta certificado de alambre en prueba de grua"}]
            filtered = lm.filter_findings_with_rules(fp_findings, "prueba de grua")
            assert filtered == []

            # Toggle & import deduplication
            toggled = lm.toggle_learned_rule(fp["id"])
            assert toggled is not None and toggled["active"] is False
            imp = lm.import_learned_rules([fp], replace=False)
            assert imp["added"] == 0
            assert lm.delete_learned_rule(fp["id"]) is True
        finally:
            lm.RULES_FILE = orig_path


def test_internal_consistency_checks():
    from src.engine.auditor import check_internal_consistency

    # Guy wires + torque -> pretension warning
    f1 = check_internal_consistency("Al tensionar vientos de torre se registra torque aplicado de 500 ft-lb.")
    assert any("PRETENSIÓN VS TORQUE" in x["badge"] for x in f1)

    # Contradictory wire gauges
    f2 = check_internal_consistency("08:00-10:00: Arma slickline 0.125\". 10:00-12:00: Baja alambre 0.108\".")
    assert any("CALIBRES DE ALAMBRE" in x["badge"] for x in f2)

    # Contradictory fluid densities without change/pill/cement
    f3 = check_internal_consistency("08:00-10:00: Fluido 8.6 ppg en tanque. 10:00-12:00: Circula con 9.4 ppg.")
    assert any("DENSIDAD DE FLUIDO" in x["badge"] for x in f3)

    # Valid cement slurry vs brine should NOT flag
    f4 = check_internal_consistency("Circula salmuera 8.6 ppg y bombea lechada de cemento 15.8 ppg.")
    assert not any("DENSIDAD DE FLUIDO" in x["badge"] for x in f4)


def test_pull_test_series_slope_sow_dip_and_gross_speed():
    from src.engine.auditor import check_gross_run_speed, check_pull_test_weights

    report = (
        '18:00 - 19:30: Realizó RIH del BHA #1 (paraffin cutter 7.25") para calibrar pozo; corrió desde superficie hasta 10,800 ft. Realizó pull test:\n'
        "- A 3,000 ft: up 270 lb / neutral 180 lb / down 140 lb.\n"
        "- A 6,000 ft: up 340 lb / neutral 200 lb / down 100 lb.\n"
        "- A 8,000 ft: up 400 lb / neutral 230 lb / down 150 lb.\n"
        "- A 10,000 ft: up 470 lb / neutral 260 lb / down 160 lb.\n"
        "- A 10,650 ft: up 490 lb / neutral 300 lb / down 180 lb.\n"
        "- A 10,800 ft: up 500 lb / neutral 310 lb / down 200 lb."
    )
    pt = check_pull_test_weights(report)
    assert any("PENDIENTE NEUTRA BAJA" in f["badge"] for f in pt)
    assert any("CAÍDA PUNTUAL DE SOW" in f["badge"] and "6,000" in f["message"] for f in pt)

    spd = check_gross_run_speed(report)
    assert any("7,200 ft/hr" in f["message"] and "120 ft/min" in f["message"] for f in spd)

    # Compact tabular format also supported
    compact = (
        "Pull tests (PUW / SW / SOW):\n"
        "3,000 ft: 270 / 180 / 140 lb\n"
        "6,000 ft: 340 / 200 / 100 lb\n"
        "8,000 ft: 400 / 230 / 150 lb"
    )
    pt_c = check_pull_test_weights(compact)
    assert any("CAÍDA PUNTUAL DE SOW" in f["badge"] for f in pt_c)


def test_v2_esp_sensors_and_terminology_checks():
    from src.engine.auditor import (
        check_buoyancy_context,
        check_esp_and_sensors,
        check_event_stop_timestamps,
        check_terminology_and_structure,
    )
    from src.engine.period import parse_period

    esp_txt = (
        "RIH completamiento ESP con sensor Phoenix. DAR: 1.22, R1min: 6.5 GOhm, PI: 1.5. "
        "F-F A-B: 1.50 Ohm, B-C: 1.52 Ohm, C-A: 1.65 Ohm. CLP: 120 uA. "
        "PIP 1200 psi, PD 1350 psi."
    )
    f_esp = check_esp_and_sensors(esp_txt)
    badges = [f["badge"] for f in f_esp]
    assert any("DAR BAJO" in b for b in badges)
    assert any("PI / IP REFERENCIAL" in b for b in badges)
    assert any("DESBALANCE FASE-FASE" in b for b in badges)
    assert any("CLP" in b for b in badges)
    assert any("PD > PIP" in b for b in badges)

    term_txt = (
        "Prueba de cabezal 5 klb x 15 min.\n"
        "Slickline con herramienta longitud 1.75\" en sarta.\n"
        "Se corrió Joint #1 y luego se instaló Joint #3 en el pozo.\n"
        "Continuó bajando tubería 3-1/2\" 9.3 lb/ft N-80 sin novedad hasta 4500 ft MD.\n"
        "Continuó bajando tubería 3-1/2\" 9.3 lb/ft N-80 sin novedad hasta 4500 ft MD."
    )
    f_term = check_terminology_and_structure(term_txt)
    t_badges = [f["badge"] for f in f_term]
    assert any("KPSI" in b for b in t_badges)
    assert any("F/N OD" in b for b in t_badges)
    assert any("SALTO EN NUMERACIÓN" in b for b in t_badges)
    assert any("DUPLICADA" in b for b in t_badges)

    rep = parse_period("15:00 - 18:00: Parada operativa registrada a las 18:10 por ajuste de cable.", "15:00", "18:00")
    f_ts = check_event_stop_timestamps(rep.events)
    assert any("FUERA DEL BLOQUE" in f["badge"] for f in f_ts)

    f_bf = check_buoyancy_context("RIH tubería con fluido KCl 8.40 ppg.", "")
    assert any("FLOTACIÓN" in f["badge"] and "0.8718" in f["message"] for f in f_bf)


# --------------------------------------------------------------------------
# Mejoras v3: multi-disciplina, P1, P2 y tabla por fase / PJSM
# --------------------------------------------------------------------------
def test_v3_multidiscipline_stack_and_bop_detect():
    from src.engine.disciplines import build_playbook_block, get_discipline_stack

    txt = (
        "08:00 - 10:00: RIH ESP con cable y sensor Phoenix, megger FT 2.5 GOhm. "
        "10:00 - 11:00: Prueba BOP en baja 300 psi x 5 min, koomey ok."
    )
    stack = get_discipline_stack("ESP", txt, limit=3)
    codes = [p["code"] for p in stack]
    assert "ESP" in codes
    assert "BOP_TEST" in codes
    block = build_playbook_block("ESP", txt, lang="es", limit=3)
    assert "Disciplina principal" in block and "Disciplina secundaria" in block


def test_v3_decimal_commas_never_break_thousands():
    from src.engine.engineering_checks import check_decimal_commas

    txt = "Fluido 9,2 ppg a 5,400 ft MD, factor 0,9965. Densidad rara 9,200 ppg."
    findings = check_decimal_commas(txt)
    fixes = {f["autofix"]["old"]: f["autofix"]["new"] for f in findings if f.get("autofix")}
    assert fixes.get("9,2 ppg") == "9.2 ppg"
    assert fixes.get("0,9965") == "0.9965"
    assert "5,400" not in fixes  # separador de miles intacto
    assert any(f["severity"] == "warning" and "AMBIGUA" in f["badge"] for f in findings)


def test_v3_low_test_restart_and_koomey():
    from src.engine.engineering_checks import check_koomey, check_low_test_restart

    f1 = check_low_test_restart("Prueba en baja a 600 psi x 5 min sin caída.")
    assert any("500 PSI" in f["badge"] for f in f1)
    f2 = check_low_test_restart("Prueba en baja a 600 psi; purgó a 0 psi y reinició en 300 psi x 5 min.")
    assert f2 == []

    fk1 = check_koomey("Acumulador Koomey: recarga de bombas en 18 min. Cierre de pipe rams en 35 s.")
    badges = [f["badge"] for f in fk1]
    assert any("RECARGA DEL KOOMEY" in b for b in badges)
    assert any("TIEMPO DE CIERRE" in b for b in badges)

    fk2 = check_koomey("Koomey: una bomba fuera de servicio, recarga en 25 min. Cierre de arietes en 24 s.")
    assert fk2 == []


def test_v3_fill_up_balance():
    from src.engine.engineering_checks import check_fill_up_balance

    prof = {"production_tubing": '3-1/2" 9.3# N-80 EUE'}
    rep_low = parse_period("08:00 - 10:00: POOH desde 5000 ft hasta 2000 ft. Llenó trip tank con 3 bbl.", "08:00", "10:00")
    f_low = check_fill_up_balance(rep_low.events, rep_low.events[0].text, prof)
    assert any(f["severity"] == "critical" and "LLENADO INSUFICIENTE" in f["badge"] for f in f_low)

    rep_ok = parse_period("08:00 - 10:00: POOH desde 5000 ft hasta 2000 ft. Llenó trip tank con 10 bbl.", "08:00", "10:00")
    f_ok = check_fill_up_balance(rep_ok.events, rep_ok.events[0].text, prof)
    assert any(f["severity"] == "success" and "COHERENTE" in f["badge"] for f in f_ok)


def test_v3_balanced_plug_and_min_length():
    from src.engine.engineering_checks import check_balanced_plug, check_plug_min_length

    prof = {
        "production_tubing": '3-1/2" 9.3# N-80 EUE',
        "casing_string": 'Casing 7" 26# L-80 EUE',
        "pna_standard": "Programa Operadora",
        "min_plug_ft": 200,
    }
    # Con 16 bbl en 7" 26# / 3-1/2" 9.3#, h_bal ~ 456 ft, V_disp ~ (5720-456)*0.00870 ~ 45.8 bbl
    over = "Tapón de cemento de 5720 ft a 5331 ft, 16 bbl de lechada 15.8 ppg. Desplazó con 50 bbl."
    f_over = check_balanced_plug(over, prof)
    assert any(f["severity"] == "critical" and "SOBREDESPLAZADO" in f["badge"] for f in f_over)

    ok_txt = "Tapón de cemento de 5720 ft a 5331 ft, 16 bbl de lechada 15.8 ppg. Desplazó con 45.5 bbl."
    f_ok = check_balanced_plug(ok_txt, prof)
    assert any(f["severity"] == "success" and "BALANCEADO" in f["badge"] for f in f_ok)

    short_txt = "Tapón de cemento de 5720 ft a 5600 ft, 5 bbl de lechada 15.8 ppg."
    f_short = check_plug_min_length(short_txt, prof)
    assert any("MÁS CORTO" in f["badge"] for f in f_short)


def test_v3_megger_bands_and_thermal_decay():
    from src.engine.engineering_checks import check_megger_bands_thermal

    txt_ok = (
        "Megger F-T: 4.7 GOhm @ 24 °C.\n"
        "Megger F-T: 1.9 GOhm @ 40 °C."
    )
    f_ok = check_megger_bands_thermal(txt_ok)
    assert any(f["severity"] == "info" and "TEMPERATURA" in f["badge"] for f in f_ok)
    assert not any(f["severity"] in ("warning", "critical") for f in f_ok)

    txt_bad = (
        "Megger F-T: 500 MOhm @ 20 °C.\n"
        "Megger F-T: 50 MOhm @ 30 °C."
    )
    f_bad = check_megger_bands_thermal(txt_bad)
    assert any("DEGRADADO" in f["badge"] for f in f_bad)
    assert any("MAYOR QUE LA TÉRMICA" in f["badge"] for f in f_bad)


def test_v3_trip_speed_units_and_emi_tally():
    from src.engine.engineering_checks import check_emi_tally, check_trip_speed_units

    f_spd = check_trip_speed_units("POOH en sencillos a 8 std/hr.")
    assert any("UNIDAD DE VELOCIDAD" in f["badge"] for f in f_spd)

    f_emi = check_emi_tally("EMI acumulado: total 50 jtas (Clase I: 30, Clase II: 10, Reparables: 4, Chatarra: 3).")
    assert any("EMI NO CUADRA" in f["badge"] for f in f_emi)


def test_v3_time_breakdown_and_pjsm_coherence():
    from src.engine.time_breakdown import build_time_breakdown, check_pjsm_coherence

    txt = (
        "07:00 - 08:00: PJSM para POOH en sencillos.\n"
        "08:00 - 11:00: RIH completamiento ESP con cable.\n"
        "11:00 - 12:00: Personal tomando alimentos.\n"
        "12:00 - 14:00: NPT por tormenta eléctrica N-III.\n"
        "14:00 - 15:00: NPT falla de la unidad de slickline."
    )
    rep = parse_period(txt, "07:00", "15:00")
    tb = build_time_breakdown(rep.events, txt, window_hours=8.0)
    by_code = {r["code"]: r["hours"] for r in tb["rows"]}
    assert by_code["CREW"] == 1.0
    assert by_code["NPT-WTR"] == 2.0
    assert by_code["NPT-3P"] == 1.0
    assert tb["npt_hours"] == 3.0
    assert tb["productive_hours"] == 4.0
    assert tb["efficiency_pct"] == 50.0

    pjsm = check_pjsm_coherence(rep.events)
    assert any("PJSM NO COINCIDE" in f["badge"] for f in pjsm)


def test_v3_prohibited_en_terms_detected():
    res = audit_translation_qaqc(
        "Performed direct circulation w/ 50 bbl @ 3 bpm and wellhead electromagnetic die.",
        "Realizó circulación en directa con 50 bbl a 3 bpm y dado electromagnético.",
    )
    assert any("NO ESTÁNDAR" in f["badge"] for f in res["findings"])
    assert any("forward circulation" in f["message"] for f in res["findings"])


def test_openwells_ascii_and_default_telegraphic_style():
    from src.engine.text_rules import extract_number_units, to_openwells_ascii
    from src.engine.translator import _translation_user_prompt

    raw = 'TBG 3½” — 1.9 GΩ, 3.68 Ω, 120 µA @ 40 °C / 104 °F → OK'
    clean = to_openwells_ascii(raw)
    assert '3-1/2"' in clean
    assert "GOhm" in clean and "Ohm" in clean and "uA" in clean
    assert "40 C" in clean and "104 F" in clean
    assert "—" not in clean and "°" not in clean and "½" not in clean and "Ω" not in clean

    es_units = extract_number_units("1.9 GΩ, 3.68 Ω, 120 µA, 40 °C, 104 °F")
    en_units = extract_number_units("1.9 GOhm, 3.68 Ohm, 120 uA, 40 C, 104 F")
    assert es_units == en_units

    prompt = _translation_user_prompt("Probó BOP en baja 300 psi x 5 min.", "Well-X")
    assert "OPENWELLS" in prompt.upper() and "TELEGRAPHIC" in prompt.upper()
    for leaked in ("Independence", "Meridian", "Sabana ALS", "SLB"):
        assert leaked not in prompt


def test_parada_translates_to_stand_not_stop_and_not_npt():
    from src.engine.text_rules import GLOSSARY

    # "parada 38" NO debe clasificarse como NPT
    assert "NPT" not in detect_ops("Medidas eléctricas en parada 38 (@2,535 ft).")
    # "parada de seguridad" SÍ debe clasificarse como NPT
    assert "NPT" in detect_ops("Se realizó parada de seguridad por tormenta.")

    # Glosario singular y plural
    g = dict(GLOSSARY)
    assert "stand" in g.get("parada", "").lower()
    assert "stand" in g.get("paradas", "").lower()

    # QA/QC marca "Tero Stop 38" como término no estándar
    res = audit_translation_qaqc("Tero Stop 38 (@2,535 ft): FT 1.9 GOhm.", "Medidas Tero en parada 38 (@2,535 ft): FT 1.9 GOhm.")
    assert any("NO ESTÁNDAR" in f["badge"] for f in res["findings"])
    assert any("stand" in f["message"].lower() for f in res["findings"])






