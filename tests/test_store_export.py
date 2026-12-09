"""Pruebas de historial SQLite y exportación a .docx / .xlsx."""

import os
import tempfile

from src.engine import store
from src.engine.export import build_docx, build_xlsx

PAYLOAD = {
    "well": "Yopo-1",
    "report_date": "2026-11-24",
    "period_start": "07:00",
    "period_end": "24:00",
    "spanish": "07:00 - 08:00: Reunión de seguridad.\n08:00 - 09:30: RIH hasta 5720 ft.",
    "english": "07:00 - 08:00: Safety meeting.\n08:00 - 09:30: RIH to 5720 ft.",
    "findings": [{
        "severity": "critical", "badge": "🔴 ERROR", "agent": "cementing",
        "message": "5720 - 5331 = 389 ft", "evidence": {"line": 3, "quote": "146 ft de espesor"},
        "standard": "NORSOK D-010", "suggestion": "Escriba 389 ft",
    }],
    "completeness": 78,
    "operations": [{"from": "08:00", "to": "09:30", "label": "RIH", "score": 80,
                    "missing": [{"label": "tally"}]}],
}


def _temp_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    store.DB_PATH = path
    return path


def test_store_roundtrip():
    path = _temp_db()
    try:
        rid = store.save_report(PAYLOAD)
        assert rid > 0
        rows = store.list_reports()
        assert rows[0]["id"] == rid
        assert rows[0]["well"] == "Yopo-1"
        assert rows[0]["completeness"] == 78
        assert rows[0]["has_english"] is True

        rep = store.get_report(rid)
        assert rep["spanish"].startswith("07:00")
        assert len(rep["findings"]) == 1
        assert rep["findings"][0]["evidence"]["line"] == 3

        assert store.update_report(rid, {**PAYLOAD, "english": "updated", "completeness": 90})
        assert store.get_report(rid)["english"] == "updated"
        assert store.get_report(rid)["completeness"] == 90

        assert store.delete_report(rid)
        assert store.get_report(rid) is None
    finally:
        os.remove(path)


def test_docx_is_valid_zip():
    blob = build_docx(PAYLOAD)
    assert blob[:2] == b"PK"
    assert len(blob) > 5000


def test_xlsx_is_valid_zip():
    blob = build_xlsx(PAYLOAD)
    assert blob[:2] == b"PK"
    assert len(blob) > 5000


def test_export_without_findings():
    data = dict(PAYLOAD, findings=[], english="", operations=[])
    assert build_docx(data)[:2] == b"PK"
    assert build_xlsx(data)[:2] == b"PK"


def test_well_state_continuity_across_audits():
    from src.engine.auditor import run_audit
    path = _temp_db()
    try:
        r1 = run_audit(
            "POZO: Test-Continuidad\nFECHA: 24-Nov-2026\nFLUIDO: 9.2 ppg KCl\n"
            '07:00 - 09:00: POOH TBG 3-1/2" EU 9.3 lb/ft quebrando en sencillos desde 5720 ft hasta 4944 ft (25/180 jtas), avance: 13.9%, SWU 45 klb, SWD 39 klb.',
            period_start="07:00", period_end="09:00", well_name="Test-Continuidad",
            use_ai=False, use_well_state=True,
        )
        assert r1["well_state"]["total_joints"] == 180
        assert "3-1/2" in (r1["well_state"]["tubular"] or "")

        r2 = run_audit(
            "POZO: Test-Continuidad\nFECHA: 24-Nov-2026\n"
            "09:00 - 11:00: POOH quebrando en sencillos desde 4944 ft hasta 4100 ft (52/180 jtas), avance: 28.9%, SWU 41 klb, SWD 36 klb.",
            period_start="09:00", period_end="11:00", well_name="Test-Continuidad",
            use_ai=False, use_well_state=True,
        )
        assert any("CONTINUIDAD DEL POZO" in f["badge"] for f in r2["agent_findings"])
        missing_keys = {m["key"] for m in r2["completeness"]["missing_required"]}
        assert "tubular" not in missing_keys
    finally:
        os.remove(path)


def test_audit_without_persist_well_state_does_not_pollute():
    from src.engine.auditor import run_audit
    path = _temp_db()
    try:
        run_audit(
            "POZO: Borrador-1\nFECHA: 25-Nov-2026\nFLUIDO: 9.0 ppg KCl\n"
            '07:00 - 09:00: POOH TBG 3-1/2" EU 9.3 lb/ft desde 5000 ft hasta 4500 ft.',
            period_start="07:00", period_end="09:00", well_name="Borrador-1",
            use_ai=False, use_well_state=True, persist_well_state=False,
        )
        assert store.get_well_state("Borrador-1") is None
    finally:
        os.remove(path)


def test_store_raw_text_completeness_and_well_helpers():
    path = _temp_db()
    try:
        rid = store.save_report({
            **PAYLOAD,
            "raw_text": "texto crudo original",
            "completeness_data": {"score": 78, "level": "En revisión", "by_operation": PAYLOAD["operations"]},
        })
        rep = store.get_report(rid)
        assert rep["raw_text"] == "texto crudo original"
        assert rep["completeness_data"]["score"] == 78
        assert "Yopo-1" in store.list_known_wells()
        last = store.get_last_report_for_well("Yopo-1")
        assert last is not None and last["period_end"] == "24:00"

        store.upsert_well_state("Yopo-1", {"tubular": 'TBG 3-1/2"'})
        assert store.get_well_state("Yopo-1") is not None
        assert store.delete_well_state("Yopo-1") is True
        assert store.get_well_state("Yopo-1") is None
    finally:
        os.remove(path)


def test_learning_memory_delete_roundtrip():
    from src.engine import learning_memory
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    orig = learning_memory.MEMORY_FILE
    learning_memory.MEMORY_FILE = path
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("[]")
        assert learning_memory.save_to_memory({
            "category": "test", "operation": "HMBP",
            "spanish_exemplar": "Sentó HMBP 7\"", "english_iadc": "Set 7\" HMBP",
            "learning_tip": "ok",
        })
        items = learning_memory.load_memory()
        assert len(items) == 1
        assert learning_memory.delete_from_memory(items[0]["id"]) is True
        assert learning_memory.load_memory() == []
    finally:
        learning_memory.MEMORY_FILE = orig
        os.remove(path)


def test_checklist_state_roundtrip_and_export_with_status():
    path = _temp_db()
    try:
        chk = {"f|08:00-09:30|cementing": {"status": "dismissed", "reason": "No aplica"}}
        findings_with_status = [{**PAYLOAD["findings"][0], "review_status": "Descartado: No aplica"}]
        rid = store.save_report({
            **PAYLOAD,
            "findings": findings_with_status,
            "checklist_state": chk,
        })
        rep = store.get_report(rid)
        assert rep["checklist_state"] == chk
        assert store.update_report(rid, {
            **PAYLOAD,
            "checklist_state": {"f|08:00-09:30|cementing": {"status": "done"}},
        })
        assert store.get_report(rid)["checklist_state"]["f|08:00-09:30|cementing"]["status"] == "done"
        assert build_docx({**PAYLOAD, "findings": findings_with_status})[:2] == b"PK"
        assert build_xlsx({**PAYLOAD, "findings": findings_with_status})[:2] == b"PK"
    finally:
        os.remove(path)
