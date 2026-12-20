"""Memoria local de ejemplos aprobados y reglas aprendidas por el ingeniero."""

from datetime import datetime
import json
import os
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

BASE_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")
MEMORY_FILE = os.path.join(BASE_DATA_DIR, "learning_memory.json")
RULES_FILE = os.path.join(BASE_DATA_DIR, "learned_rules.json")

DEFAULT_LEARNED_RULES: List[Dict[str, Any]] = [
    {
        "id": "rule-001",
        "kind": "terminology",
        "trigger": ["vientos de torre", "tensionar vientos", "vientos", "guy wire", "guy lines", "templadores"],
        "avoid": "torque aplicado",
        "prefer": "pretensión de vientos (lb o klb) y ángulo/prueba de anclaje (API RP 4G)",
        "discipline": "RIG_MOVE",
        "scope": "global",
        "well": "",
        "note": "Al tensionar vientos de torre no se aplica torque sino pretensión (lb/klb). En inglés usar 'guy wire pretension', no 'applied torque'.",
        "active": True,
        "hits": 0,
        "created_at": "2026-12-19",
    }
]


def _normalize(text: str) -> str:
    s = unicodedata.normalize("NFKD", (text or "").lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s).strip()


def _tokens(text: str) -> set:
    return set(re.findall(r"[a-z0-9]{3,}", _normalize(text)))


# ---------------------------------------------------------------------------
# 1. Ejemplos Dorados (Memoria de estilo)
# ---------------------------------------------------------------------------
def load_memory() -> List[Dict[str, Any]]:
    if not os.path.exists(MEMORY_FILE):
        return []
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_to_memory(exemplar: Dict[str, Any]) -> bool:
    memory = load_memory()
    exemplar = dict(exemplar)
    existing_nums = []
    for m in memory:
        mid = str(m.get("id") or "")
        if mid.startswith("gold-") and mid[5:].isdigit():
            existing_nums.append(int(mid[5:]))
    next_num = max(existing_nums, default=len(memory)) + 1
    exemplar["id"] = f"gold-{next_num:03d}"
    memory.append(exemplar)
    try:
        os.makedirs(os.path.dirname(MEMORY_FILE), exist_ok=True)
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(memory, f, indent=2, ensure_ascii=False)
        return True
    except Exception:
        return False


def delete_from_memory(item_id: str) -> bool:
    memory = load_memory()
    new_memory = [m for m in memory if str(m.get("id") or "") != str(item_id)]
    if len(new_memory) == len(memory):
        return False
    try:
        os.makedirs(os.path.dirname(MEMORY_FILE), exist_ok=True)
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(new_memory, f, indent=2, ensure_ascii=False)
        return True
    except Exception:
        return False


def select_relevant_examples(
    text: str,
    ops: Optional[List[str]] = None,
    limit: int = 2,
) -> List[Dict[str, Any]]:
    """
    Devuelve hasta `limit` ejemplos aprobados ordenados por similitud léxica
    normalizada (sin tildes) y coincidencia de operaciones detectadas.
    """
    memory = load_memory()
    if not memory or limit <= 0:
        return []
    query_toks = _tokens(text)
    op_toks = {_normalize(o.replace("_", " ")) for o in (ops or [])}
    scored = []
    for item in memory:
        if not isinstance(item, dict):
            continue
        es = item.get("spanish_exemplar") or ""
        en = item.get("english_iadc") or ""
        op_name = item.get("operation") or ""
        if not es and not en:
            continue
        doc_toks = _tokens(f"{op_name} {es} {en}")
        overlap = len(query_toks & doc_toks)
        op_norm = _normalize(op_name)
        es_norm = _normalize(es)
        op_bonus = sum(3 for ot in op_toks if ot and (ot in op_norm or ot in es_norm))
        score = overlap + op_bonus
        if score > 0:
            scored.append((score, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:limit]]


# ---------------------------------------------------------------------------
# 2. Reglas Aprendidas desde Retroalimentación (Caja 3 -> Motor)
# ---------------------------------------------------------------------------
def _write_rules(rules: List[Dict[str, Any]]) -> bool:
    try:
        os.makedirs(os.path.dirname(RULES_FILE), exist_ok=True)
        with open(RULES_FILE, "w", encoding="utf-8") as f:
            json.dump(rules, f, indent=2, ensure_ascii=False)
        return True
    except Exception:
        return False


def load_learned_rules() -> List[Dict[str, Any]]:
    if not os.path.exists(RULES_FILE):
        _write_rules(DEFAULT_LEARNED_RULES)
        return [dict(r) for r in DEFAULT_LEARNED_RULES]
    try:
        with open(RULES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _parse_triggers(raw_trigger: Any) -> List[str]:
    if isinstance(raw_trigger, list):
        return [str(t).strip() for t in raw_trigger if str(t).strip()]
    if isinstance(raw_trigger, str):
        return [p.strip() for p in re.split(r"[,;\n]+", raw_trigger) if p.strip()]
    return []


def _next_rule_id(rules: List[Dict[str, Any]]) -> str:
    nums = []
    for r in rules:
        rid = str(r.get("id") or "")
        if rid.startswith("rule-") and rid[5:].isdigit():
            nums.append(int(rid[5:]))
    return f"rule-{max(nums, default=len(rules)) + 1:03d}"


def save_learned_rule(rule: Dict[str, Any]) -> Dict[str, Any]:
    """Crea o actualiza una regla aprendida. Devuelve el objeto guardado."""
    rules = load_learned_rules()
    rid = str(rule.get("id") or "").strip()
    triggers = _parse_triggers(rule.get("trigger"))
    note = str(rule.get("note") or "").strip()
    avoid = str(rule.get("avoid") or "").strip()
    prefer = str(rule.get("prefer") or "").strip()
    kind = str(rule.get("kind") or "terminology").strip().lower()
    if kind not in ("terminology", "false_positive", "missing_field", "translation"):
        kind = "terminology"
    scope = "well" if str(rule.get("scope") or "").strip().lower() == "well" else "global"
    well = str(rule.get("well") or "").strip() if scope == "well" else ""
    discipline = str(rule.get("discipline") or "").strip().upper()
    active = bool(rule.get("active", True))

    entry = {
        "id": rid or _next_rule_id(rules),
        "kind": kind,
        "trigger": triggers,
        "avoid": avoid,
        "prefer": prefer,
        "discipline": discipline,
        "scope": scope,
        "well": well,
        "note": note,
        "active": active,
        "hits": int(rule.get("hits") or 0),
        "created_at": str(rule.get("created_at") or datetime.now().strftime("%Y-%m-%d")),
    }

    existing_idx = next((i for i, r in enumerate(rules) if str(r.get("id")) == entry["id"]), -1)
    if existing_idx >= 0:
        rules[existing_idx] = entry
    else:
        rules.insert(0, entry)

    _write_rules(rules)
    return entry


def toggle_learned_rule(rule_id: str) -> Optional[Dict[str, Any]]:
    rules = load_learned_rules()
    for r in rules:
        if str(r.get("id") or "") == str(rule_id):
            r["active"] = not bool(r.get("active", True))
            _write_rules(rules)
            return r
    return None


def delete_learned_rule(rule_id: str) -> bool:
    rules = load_learned_rules()
    new_rules = [r for r in rules if str(r.get("id") or "") != str(rule_id)]
    if len(new_rules) == len(rules):
        return False
    return _write_rules(new_rules)


def import_learned_rules(incoming: List[Dict[str, Any]], replace: bool = False) -> Dict[str, Any]:
    """Importa reglas desde un respaldo JSON evitando duplicados por (kind, trigger, avoid, note)."""
    if not isinstance(incoming, list):
        return {"ok": False, "added": 0, "total": len(load_learned_rules())}
    current = [] if replace else load_learned_rules()
    seen = {
        (
            str(r.get("kind") or ""),
            tuple(sorted(_normalize(t) for t in _parse_triggers(r.get("trigger")))),
            _normalize(r.get("avoid") or ""),
            _normalize(r.get("note") or ""),
        )
        for r in current
        if isinstance(r, dict)
    }
    added = 0
    for raw in incoming:
        if not isinstance(raw, dict):
            continue
        triggers = _parse_triggers(raw.get("trigger"))
        sig = (
            str(raw.get("kind") or "terminology"),
            tuple(sorted(_normalize(t) for t in triggers)),
            _normalize(raw.get("avoid") or ""),
            _normalize(raw.get("note") or ""),
        )
        if sig in seen:
            continue
        seen.add(sig)
        entry = {
            "id": _next_rule_id(current),
            "kind": str(raw.get("kind") or "terminology"),
            "trigger": triggers,
            "avoid": str(raw.get("avoid") or "").strip(),
            "prefer": str(raw.get("prefer") or "").strip(),
            "discipline": str(raw.get("discipline") or "").strip().upper(),
            "scope": "well" if str(raw.get("scope") or "").lower() == "well" else "global",
            "well": str(raw.get("well") or "").strip(),
            "note": str(raw.get("note") or "").strip(),
            "active": bool(raw.get("active", True)),
            "hits": int(raw.get("hits") or 0),
            "created_at": str(raw.get("created_at") or datetime.now().strftime("%Y-%m-%d")),
        }
        current.append(entry)
        added += 1
    _write_rules(current)
    return {"ok": True, "added": added, "total": len(current)}


def _rule_matches_scope(rule: Dict[str, Any], well: Optional[str]) -> bool:
    if str(rule.get("scope") or "global") != "well":
        return True
    rw = _normalize(rule.get("well") or "")
    qw = _normalize(well or "")
    return bool(rw and qw and rw == qw)


def select_relevant_rules(
    text: str,
    discipline: Optional[str] = None,
    well: Optional[str] = None,
    limit: int = 8,
) -> List[Dict[str, Any]]:
    """Selecciona reglas activas aplicables al texto, disciplina y pozo."""
    rules = load_learned_rules()
    if not rules or limit <= 0:
        return []
    q_norm = _normalize(text)
    q_toks = _tokens(text)
    d_norm = (discipline or "").strip().upper()

    scored: List[Tuple[int, Dict[str, Any]]] = []
    for r in rules:
        if not isinstance(r, dict) or not r.get("active", True):
            continue
        if not _rule_matches_scope(r, well):
            continue
        score = 0
        triggers = [_normalize(t) for t in _parse_triggers(r.get("trigger"))]
        for t in triggers:
            if not t:
                continue
            if t in q_norm:
                score += 10
            elif len(q_toks & _tokens(t)) > 0:
                score += 2
        rd = str(r.get("discipline") or "").strip().upper()
        if rd and d_norm and rd == d_norm:
            score += 4
        avoid_norm = _normalize(r.get("avoid") or "")
        if avoid_norm and avoid_norm in q_norm:
            score += 6
        if score > 0:
            scored.append((score, r))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [r for _, r in scored[:limit]]


def format_rules_for_prompt(rules: List[Dict[str, Any]], lang: str = "es") -> str:
    """Formatea reglas aprendidas como bloque obligatorio para prompts de IA."""
    if not rules:
        return ""
    lines = []
    for r in rules:
        kind = str(r.get("kind") or "terminology")
        trig = ", ".join(_parse_triggers(r.get("trigger"))) or "general"
        avoid = str(r.get("avoid") or "").strip()
        prefer = str(r.get("prefer") or "").strip()
        note = str(r.get("note") or "").strip()
        parts = [f"[{kind.upper()} · {trig}]"]
        if avoid:
            parts.append(("EVITAR: " if lang == "es" else "AVOID: ") + f'"{avoid}"')
        if prefer:
            parts.append(("USAR: " if lang == "es" else "USE: ") + f'"{prefer}"')
        if note:
            parts.append(note)
        lines.append("- " + " | ".join(parts))

    if lang == "en":
        header = "ENGINEER-CORRECTED MANDATORY RULES (highest priority — NEVER violate):"
    else:
        header = "REGLAS CORREGIDAS POR EL INGENIERO (OBLIGATORIAS — máxima prioridad sobre supuestos genéricos):"
    return header + "\n" + "\n".join(lines) + "\n\n"


def filter_findings_with_rules(
    findings: List[Dict[str, Any]],
    text: str,
    discipline: Optional[str] = None,
    well: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Aplica reglas aprendidas localmente sobre los hallazgos de Caja 3:
    - Oculta falsos positivos aprendidos.
    - Anota correcciones de terminología cuando un hallazgo menciona un término prohibido.
    """
    rules = select_relevant_rules(text, discipline=discipline, well=well, limit=25)
    if not rules or not findings:
        return findings

    out: List[Dict[str, Any]] = []
    for f in findings:
        blob = _normalize(
            f"{f.get('badge') or ''} {f.get('message') or ''} {f.get('suggestion') or ''} {(f.get('evidence') or {}).get('quote') or ''}"
        )
        suppressed = False
        updated = dict(f)
        for r in rules:
            kind = str(r.get("kind") or "terminology")
            triggers = [_normalize(t) for t in _parse_triggers(r.get("trigger")) if _normalize(t)]
            avoid_n = _normalize(r.get("avoid") or "")
            prefer = str(r.get("prefer") or "").strip()
            note = str(r.get("note") or "").strip()

            trig_hit = any(t in blob for t in triggers) if triggers else False
            avoid_hit = bool(avoid_n and avoid_n in blob)

            if kind == "false_positive" and (avoid_hit or (trig_hit and not avoid_n)):
                suppressed = True
                break

            if kind in ("terminology", "translation") and avoid_hit:
                extra = []
                if prefer:
                    extra.append(f"usar «{prefer}» en lugar de «{r.get('avoid')}»")
                if note:
                    extra.append(note)
                if extra:
                    tip_line = "🧠 Regla aprendida: " + " · ".join(extra)
                    prev_sug = (updated.get("suggestion") or "").strip()
                    if tip_line not in prev_sug:
                        updated["suggestion"] = (prev_sug + "\n" + tip_line).strip() if prev_sug else tip_line
        if not suppressed:
            out.append(updated)
    return out
