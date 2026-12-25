#!/usr/bin/env python3
"""
scripts/task_manager.py - Automated Multi-Task Lifecycle & Feature Purpose Gate.

Uses ticket markdown YAML frontmatter in quant-architecture/tasks/{features,enhancements,bugs}/{active,completed}/*.md
as the Single Source of Truth (SSOT) and deterministically regenerates BOARD.md.

Zero external dependencies - standard library only.
"""

import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
TICKET_ID_RE = re.compile(r"^(FEAT|ENH|BUG)-[A-Z0-9-]+$", re.IGNORECASE)

CATEGORIES = {
    "feature": "features",
    "enhancement": "enhancements",
    "bug": "bugs",
}
DIR_TO_CATEGORY = {v: k for k, v in CATEGORIES.items()}
PREFIX_TO_CATEGORY = {
    "FEAT": "feature",
    "ENH": "enhancement",
    "BUG": "bug",
}
PURPOSE_FIELDS = ("problem_statement", "expected_impact", "usage_frequency", "maintenance_cost")
VALID_FREQUENCIES = ("daily", "weekly", "monthly", "one-off")
VALID_VERDICTS = ("SHIP", "DEFER", "KILL", "PENDING")


def get_tasks_dir(workspace_root: Path) -> Path:
    return workspace_root / "quant-architecture" / "tasks"


def is_ticket_id(task_id: Optional[str]) -> bool:
    if not task_id:
        return False
    return bool(TICKET_ID_RE.match(task_id.strip()))


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _strip_quotes(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
        return val[1:-1]
    return val


def parse_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    """Parse minimal YAML frontmatter (scalars + simple lists) without PyYAML."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text

    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return {}, text

    meta: Dict[str, Any] = {}
    current_list_key: Optional[str] = None
    for raw in lines[1:end_idx]:
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        if re.match(r"^\s*-\s+", raw) and current_list_key:
            item = _strip_quotes(re.sub(r"^\s*-\s+", "", raw))
            meta.setdefault(current_list_key, []).append(item)
            continue

        if ":" not in raw:
            continue
        key, val = raw.split(":", 1)
        key = key.strip()
        val = val.strip()
        current_list_key = None
        if not val:
            meta[key] = []
            current_list_key = key
        elif val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            meta[key] = [_strip_quotes(p) for p in inner.split(",") if p.strip()] if inner else []
        else:
            meta[key] = _strip_quotes(val)

    body = "\n".join(lines[end_idx + 1:])
    if text.endswith("\n"):
        body += "\n"
    return meta, body


def _format_scalar(val: Any) -> str:
    s = str(val)
    if any(ch in s for ch in (":", "#", '"', "'", "[", "]", "{", "}")):
        return json.dumps(s)
    return s


def render_frontmatter(meta: Dict[str, Any], body: str) -> str:
    out = ["---"]
    preferred_order = [
        "id",
        "title",
        "category",
        "priority",
        "status",
        "components",
        "impact",
        "effort",
        "target_release",
        "claimed_by",
        "claimed_branch",
        "claimed_at",
        "staged_sha",
        "staged_at",
        "completed_release",
        "completed_at",
        "problem_statement",
        "expected_impact",
        "usage_frequency",
        "maintenance_cost",
        "purpose_verdict",
        "purpose_notes",
        "created",
    ]
    keys = [k for k in preferred_order if k in meta] + [k for k in meta if k not in preferred_order]
    for k in keys:
        v = meta[k]
        if v is None or v == "":
            continue
        if isinstance(v, list):
            if not v:
                out.append(f"{k}: []")
            else:
                out.append(f"{k}:")
                for item in v:
                    out.append(f"  - {_format_scalar(item)}")
        else:
            out.append(f"{k}: {_format_scalar(v)}")
    out.append("---")
    clean_body = body.lstrip("\n")
    return "\n".join(out) + "\n\n" + clean_body


def _parse_legacy_metadata(path: Path, text: str) -> Dict[str, Any]:
    """Fallback parser for legacy tickets without YAML frontmatter (e.g., ENH-005)."""
    meta: Dict[str, Any] = {}
    h1 = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
    if h1:
        heading = h1.group(1).strip()
        heading = re.sub(r"^\[?[A-Z]+-[A-Z0-9-]+\]?:?\s*", "", heading)
        meta["title"] = heading

    for field, key in (
        ("ID", "id"),
        ("Priority", "priority"),
        ("Status", "status"),
        ("Target Release", "target_release"),
        ("Components", "components"),
    ):
        m = re.search(rf"^\s*-\s*\*\*{field}\*\*:\s*(.+)$", text, re.MULTILINE | re.IGNORECASE)
        if m:
            raw = re.sub(r"[`*_🟠🟡🟢🔴⚡🚀🛡️]", "", m.group(1)).strip()
            if key == "components":
                meta[key] = [p.strip() for p in raw.split(",") if p.strip()]
            else:
                meta[key] = raw

    if "id" not in meta:
        m = re.match(r"^((?:FEAT|ENH|BUG)-[A-Z0-9-]+)", path.stem, re.IGNORECASE)
        if m:
            meta["id"] = m.group(1).upper()
    return meta


def load_ticket(path: Path, tasks_dir: Path) -> Dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace")
    meta, body = parse_frontmatter(text)
    has_fm = bool(meta)
    if not has_fm:
        meta = _parse_legacy_metadata(path, text)

    rel = path.relative_to(tasks_dir)
    cat_dir = rel.parts[0] if len(rel.parts) >= 1 else "enhancements"
    lifecycle = rel.parts[1] if len(rel.parts) >= 2 else "active"

    category = meta.get("category") or meta.get("type") or DIR_TO_CATEGORY.get(cat_dir, "enhancement")
    category = str(category).lower()
    if "bug" in category:
        category = "bug"
    elif "feat" in category:
        category = "feature"
    else:
        category = "enhancement"

    tid = str(meta.get("id") or path.stem.split("-")[0]).upper()
    if not is_ticket_id(tid):
        m = re.match(r"^((?:FEAT|ENH|BUG)-[A-Z0-9]+)", path.stem, re.IGNORECASE)
        if m:
            tid = m.group(1).upper()

    default_status = "Completed" if lifecycle == "completed" else "Backlog"
    status = str(meta.get("status") or default_status)
    components = meta.get("components") or []
    if isinstance(components, str):
        components = [c.strip() for c in components.split(",") if c.strip()]

    return {
        "id": tid,
        "title": str(meta.get("title") or path.stem),
        "category": category,
        "category_dir": CATEGORIES[category],
        "lifecycle": lifecycle,
        "priority": str(meta.get("priority") or "P3"),
        "status": status,
        "components": components,
        "impact": str(meta.get("impact") or "-"),
        "effort": str(meta.get("effort") or "-"),
        "target_release": str(meta.get("target_release") or "-"),
        "completed_release": str(meta.get("completed_release") or meta.get("target_release") or "-"),
        "completed_at": str(meta.get("completed_at") or meta.get("created") or "-"),
        "path": str(path),
        "rel_link": str(rel).replace("\\", "/"),
        "has_frontmatter": has_fm,
        "meta": meta,
        "body": body,
    }


def list_all_tickets(workspace_root: Path) -> List[Dict[str, Any]]:
    tasks_dir = get_tasks_dir(workspace_root)
    tickets: List[Dict[str, Any]] = []
    if not tasks_dir.is_dir():
        return tickets
    for cat_dir in ("features", "enhancements", "bugs"):
        for lifecycle in ("active", "completed"):
            folder = tasks_dir / cat_dir / lifecycle
            if not folder.is_dir():
                continue
            for p in sorted(folder.glob("*.md")):
                tickets.append(load_ticket(p, tasks_dir))
    return tickets


def find_ticket(workspace_root: Path, task_id: str) -> Optional[Dict[str, Any]]:
    target = task_id.strip().upper()
    for t in list_all_tickets(workspace_root):
        if t["id"].upper() == target:
            return t
    return None


def _save_ticket_meta(ticket: Dict[str, Any], updates: Dict[str, Any], remove_keys: Tuple[str, ...] = ()) -> None:
    path = Path(ticket["path"])
    text = path.read_text(encoding="utf-8", errors="replace")
    meta, body = parse_frontmatter(text)
    if not meta:
        meta = dict(ticket["meta"])
        meta.setdefault("id", ticket["id"])
        meta.setdefault("title", ticket["title"])
        meta.setdefault("category", ticket["category"])
        meta.setdefault("priority", ticket["priority"])
        meta.setdefault("status", ticket["status"])
        if ticket["components"]:
            meta.setdefault("components", ticket["components"])
    for k in remove_keys:
        meta.pop(k, None)
    for k, v in updates.items():
        if v is None:
            meta.pop(k, None)
        else:
            meta[k] = v
    path.write_text(render_frontmatter(meta, body), encoding="utf-8")


def _priority_badge(p: str) -> str:
    p_up = str(p).upper()
    if "P1" in p_up or "P0" in p_up:
        return f"🔴 **{p_up}**"
    if "P2" in p_up:
        return f"🟠 **{p_up}**"
    if "P3" in p_up:
        return f"🟡 **{p_up}**"
    return f"🟢 **{p_up}**"


def _status_badge(s: str) -> str:
    low = str(s).lower()
    if "progress" in low:
        return f"🔨 {s}"
    if "staged" in low:
        return f"🧪 {s}"
    if "complete" in low or "done" in low:
        return f"✅ {s}"
    return s


def _sort_key_active(t: Dict[str, Any]) -> Tuple[int, str]:
    p = str(t["priority"]).upper()
    order = 0 if "P0" in p else 1 if "P1" in p else 2 if "P2" in p else 3 if "P3" in p else 4
    return (order, t["id"])


def generate_board(workspace_root: Path) -> Path:
    tasks_dir = get_tasks_dir(workspace_root)
    tasks_dir.mkdir(parents=True, exist_ok=True)
    tickets = list_all_tickets(workspace_root)

    active = [t for t in tickets if t["lifecycle"] == "active"]
    done = [t for t in tickets if t["lifecycle"] == "completed"]

    act_feat = sorted([t for t in active if t["category"] == "feature"], key=_sort_key_active)
    act_enh = sorted([t for t in active if t["category"] == "enhancement"], key=_sort_key_active)
    act_bug = sorted([t for t in active if t["category"] == "bug"], key=_sort_key_active)

    done_feat = sorted([t for t in done if t["category"] == "feature"], key=lambda x: x["id"], reverse=True)
    done_enh = sorted([t for t in done if t["category"] == "enhancement"], key=lambda x: x["id"], reverse=True)
    done_bug = sorted([t for t in done if t["category"] == "bug"], key=lambda x: x["id"], reverse=True)

    in_flight = sorted(
        [t for t in active if any(k in t["status"].lower() for k in ("progress", "staged"))],
        key=_sort_key_active,
    )

    lines = [
        "# Quant System Master Task Board",
        "",
        "> **AUTO-GENERATED BY `scripts/task_manager.py sync-board`.** Do not hand-edit tables; edit ticket YAML frontmatter or use `task_manager.py`.",
        "",
        "## Summary Metrics",
        "",
        "| Category | Features | Enhancements | Bugs | Total |",
        "| :--- | :---: | :---: | :---: | :---: |",
        f"| **Active / Backlog** | {len(act_feat)} | {len(act_enh)} | {len(act_bug)} | **{len(active)}** |",
        f"| **Completed / Done** | {len(done_feat)} | {len(done_enh)} | {len(done_bug)} | **{len(done)}** |",
        f"| **Total Tracked** | {len(act_feat)+len(done_feat)} | {len(act_enh)+len(done_enh)} | {len(act_bug)+len(done_bug)} | **{len(tickets)}** |",
        "",
        "---",
        "",
        "## In-Flight Work (Claimed / Staged)",
        "",
    ]

    if in_flight:
        lines.extend([
            "| Priority | ID | Status | Summary | Components | Branch / SHA | Ticket |",
            "| :---: | :---: | :---: | :--- | :--- | :--- | :--- |",
        ])
        for t in in_flight:
            comps = ", ".join(f"`{c}`" for c in t["components"]) or "-"
            ref = t["meta"].get("staged_sha") or t["meta"].get("claimed_branch") or "-"
            lines.append(
                f"| {_priority_badge(t['priority'])} | `{t['id']}` | {_status_badge(t['status'])} | {t['title']} | {comps} | `{ref}` | [{t['id']}]({t['rel_link']}) |"
            )
    else:
        lines.append("_No tasks currently claimed or staged._")

    lines.extend(["", "---", "", "## Active Backlog", ""])

    def _append_active_table(heading: str, items: List[Dict[str, Any]], show_verdict: bool = False):
        lines.append(f"### {heading}")
        if not items:
            lines.append("_None_")
            lines.append("")
            return
        if show_verdict:
            lines.append("| Priority | ID | Status | Summary | Components | Purpose Verdict | Ticket |")
            lines.append("| :---: | :---: | :---: | :--- | :--- | :---: | :--- |")
        else:
            lines.append("| Priority | ID | Status | Summary | Components | Impact / Effort | Ticket |")
            lines.append("| :---: | :---: | :---: | :--- | :--- | :---: | :--- |")
        for t in items:
            comps = ", ".join(f"`{c}`" for c in t["components"]) or "-"
            if show_verdict:
                extra = str(t["meta"].get("purpose_verdict") or "PENDING")
            else:
                extra = f"{t['impact']} / {t['effort']}"
            lines.append(
                f"| {_priority_badge(t['priority'])} | `{t['id']}` | {_status_badge(t['status'])} | {t['title']} | {comps} | {extra} | [{t['id']}]({t['rel_link']}) |"
            )
        lines.append("")

    _append_active_table("1. Features (`features/active/`)", act_feat, show_verdict=True)
    _append_active_table("2. Enhancements (`enhancements/active/`)", act_enh)
    _append_active_table("3. Bugs (`bugs/active/`)", act_bug)

    lines.extend(["---", "", "## Completed Archive", ""])

    def _append_done_table(heading: str, items: List[Dict[str, Any]]):
        lines.append(f"### {heading}")
        if not items:
            lines.append("_None_")
            lines.append("")
            return
        lines.append("| ID | Summary | Release | Date | Ticket |")
        lines.append("| :---: | :--- | :---: | :---: | :--- |")
        for t in items:
            lines.append(f"| `{t['id']}` | {t['title']} | `{t['completed_release']}` | {t['completed_at']} | [{t['id']}]({t['rel_link']}) |")
        lines.append("")

    _append_done_table("1. Completed Features (`features/completed/`)", done_feat)
    _append_done_table("2. Completed Enhancements (`enhancements/completed/`)", done_enh)
    _append_done_table("3. Completed Bugs (`bugs/completed/`)", done_bug)

    board_path = tasks_dir / "BOARD.md"
    board_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return board_path


def _next_ticket_id(workspace_root: Path, category: str) -> str:
    prefix = {"feature": "FEAT", "enhancement": "ENH", "bug": "BUG"}[category]
    max_num = 0
    for t in list_all_tickets(workspace_root):
        m = re.match(rf"^{prefix}-(\d+)$", t["id"].upper())
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"{prefix}-{max_num + 1:03d}"


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:48] or "task"


def check_purpose_gate(workspace_root: Path, task_id: str) -> Tuple[bool, str]:
    """Validate mandatory feature intention fields and SHIP verdict."""
    ticket = find_ticket(workspace_root, task_id)
    if not ticket:
        return False, f"Feature ticket '{task_id}' not found in {get_tasks_dir(workspace_root)}."
    if ticket["category"] != "feature":
        return True, f"Ticket '{task_id}' is category '{ticket['category']}' (Purpose Gate applies to features only)."

    meta = ticket["meta"]
    missing = [f for f in PURPOSE_FIELDS if not str(meta.get(f) or "").strip()]
    verdict = str(meta.get("purpose_verdict") or "PENDING").upper()
    if missing:
        return False, f"Missing mandatory intention fields on {task_id}: {', '.join(missing)}. Run: python scripts/task_manager.py judge --id {task_id} ..."
    if verdict != "SHIP":
        notes = meta.get("purpose_notes") or ""
        return False, f"Purpose Gate verdict for {task_id} is '{verdict}' (requires 'SHIP'). {notes}".strip()
    return True, f"Purpose Gate PASSED for {task_id} (verdict=SHIP)."


def cmd_create(args: argparse.Namespace) -> Dict[str, Any]:
    ws_root = Path(args.workspace_root).resolve()
    category = args.category.lower()
    tid = args.id.upper() if args.id else _next_ticket_id(ws_root, category)
    if find_ticket(ws_root, tid):
        return {"status": "error", "message": f"Ticket '{tid}' already exists."}

    tasks_dir = get_tasks_dir(ws_root)
    folder = tasks_dir / CATEGORIES[category] / "active"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{tid}-{_slugify(args.title)}.md"

    components = [c.strip() for c in (args.components or "").split(",") if c.strip()]
    meta: Dict[str, Any] = {
        "id": tid,
        "title": args.title,
        "category": category,
        "priority": args.priority.upper(),
        "status": "Backlog",
        "components": components,
        "created": _today(),
    }
    if category == "feature":
        meta["problem_statement"] = args.problem or ""
        meta["expected_impact"] = args.impact_text or ""
        meta["usage_frequency"] = args.frequency or ""
        meta["maintenance_cost"] = args.maintenance or ""
        meta["purpose_verdict"] = "PENDING"

    body = f"# {tid}: {args.title}\n\n## Summary\n{args.problem or '_Describe scope and concrete outcome._'}\n"
    path.write_text(render_frontmatter(meta, body), encoding="utf-8")
    generate_board(ws_root)
    return {"status": "success", "action": "created", "id": tid, "path": str(path)}


def cmd_claim(args: argparse.Namespace) -> Dict[str, Any]:
    ws_root = Path(args.workspace_root).resolve()
    ticket = find_ticket(ws_root, args.id)
    if not ticket:
        return {"status": "error", "message": f"Ticket '{args.id}' not found."}
    if ticket["lifecycle"] == "completed" and not args.force:
        return {"status": "error", "message": f"Ticket '{ticket['id']}' is already Completed."}

    existing_status = ticket["status"].lower()
    existing_branch = ticket["meta"].get("claimed_branch") or ticket["meta"].get("claimed_by")
    if "progress" in existing_status and existing_branch and existing_branch != (args.branch or existing_branch) and not args.force:
        return {
            "status": "error",
            "stage": "claim_collision",
            "message": f"Ticket '{ticket['id']}' is already In Progress ({existing_branch}). Use --force to override.",
        }
    if "progress" in existing_status and not args.force:
        return {
            "status": "error",
            "stage": "claim_collision",
            "message": f"Ticket '{ticket['id']}' is already claimed / In Progress. Use --force to override.",
        }

    _save_ticket_meta(ticket, {
        "status": "In Progress",
        "claimed_by": args.owner or os.environ.get("USERNAME") or "agent",
        "claimed_branch": args.branch or f"task/{ticket['id']}",
        "claimed_at": _now_iso(),
    })
    generate_board(ws_root)
    return {"status": "success", "action": "claimed", "id": ticket["id"], "branch": args.branch or f"task/{ticket['id']}"}


def cmd_release(args: argparse.Namespace) -> Dict[str, Any]:
    ws_root = Path(args.workspace_root).resolve()
    ticket = find_ticket(ws_root, args.id)
    if not ticket:
        return {"status": "error", "message": f"Ticket '{args.id}' not found."}
    _save_ticket_meta(ticket, {"status": args.status or "Backlog"}, remove_keys=("claimed_by", "claimed_branch", "claimed_at"))
    generate_board(ws_root)
    return {"status": "success", "action": "released", "id": ticket["id"]}


def cmd_stage(args: argparse.Namespace) -> Dict[str, Any]:
    ws_root = Path(args.workspace_root).resolve()
    ticket = find_ticket(ws_root, args.id)
    if not ticket:
        return {"status": "error", "message": f"Ticket '{args.id}' not found."}
    _save_ticket_meta(ticket, {
        "status": "Staged",
        "staged_sha": args.sha or "",
        "staged_at": _now_iso(),
    })
    generate_board(ws_root)
    return {"status": "success", "action": "staged", "id": ticket["id"], "sha": args.sha}


def cmd_complete(args: argparse.Namespace) -> Dict[str, Any]:
    ws_root = Path(args.workspace_root).resolve()
    ticket = find_ticket(ws_root, args.id)
    if not ticket:
        return {"status": "error", "message": f"Ticket '{args.id}' not found."}

    src = Path(ticket["path"])
    dst_dir = get_tasks_dir(ws_root) / ticket["category_dir"] / "completed"
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / src.name
    _save_ticket_meta(
        ticket,
        {
            "status": "Completed",
            "completed_release": args.release or "-",
            "completed_at": _today(),
        },
        remove_keys=("claimed_by", "claimed_branch", "claimed_at"),
    )
    if src.resolve() != dst.resolve():
        shutil.move(str(src), str(dst))
    generate_board(ws_root)
    return {"status": "success", "action": "completed", "id": ticket["id"], "path": str(dst)}


def cmd_judge(args: argparse.Namespace) -> Dict[str, Any]:
    ws_root = Path(args.workspace_root).resolve()
    ticket = find_ticket(ws_root, args.id)
    if not ticket:
        return {"status": "error", "message": f"Ticket '{args.id}' not found."}

    verdict = args.verdict.upper()
    if verdict not in VALID_VERDICTS:
        return {"status": "error", "message": f"Invalid verdict '{verdict}'. Must be one of {VALID_VERDICTS}."}

    updates: Dict[str, Any] = {"purpose_verdict": verdict}
    if args.problem is not None:
        updates["problem_statement"] = args.problem
    if args.impact_text is not None:
        updates["expected_impact"] = args.impact_text
    if args.frequency is not None:
        updates["usage_frequency"] = args.frequency.lower()
    if args.maintenance is not None:
        updates["maintenance_cost"] = args.maintenance
    if args.notes is not None:
        updates["purpose_notes"] = args.notes

    _save_ticket_meta(ticket, updates)
    generate_board(ws_root)
    return {"status": "success", "action": "judged", "id": ticket["id"], "purpose_verdict": verdict}


def cmd_check_purpose(args: argparse.Namespace) -> Dict[str, Any]:
    ws_root = Path(args.workspace_root).resolve()
    ok, msg = check_purpose_gate(ws_root, args.id)
    return {"status": "success" if ok else "error", "id": args.id.upper(), "message": msg}


def cmd_list(args: argparse.Namespace) -> Dict[str, Any]:
    ws_root = Path(args.workspace_root).resolve()
    tickets = list_all_tickets(ws_root)
    if args.lifecycle != "all":
        tickets = [t for t in tickets if t["lifecycle"] == args.lifecycle]
    return {
        "status": "success",
        "count": len(tickets),
        "tickets": [
            {
                "id": t["id"],
                "category": t["category"],
                "lifecycle": t["lifecycle"],
                "priority": t["priority"],
                "status": t["status"],
                "purpose_verdict": t["meta"].get("purpose_verdict"),
                "claimed_branch": t["meta"].get("claimed_branch"),
                "staged_sha": t["meta"].get("staged_sha"),
                "title": t["title"],
            }
            for t in sorted(tickets, key=_sort_key_active)
        ],
    }


def cmd_sync_board(args: argparse.Namespace) -> Dict[str, Any]:
    ws_root = Path(args.workspace_root).resolve()
    board_path = generate_board(ws_root)
    tickets = list_all_tickets(ws_root)
    return {
        "status": "success",
        "action": "sync-board",
        "board_path": str(board_path),
        "total_tickets": len(tickets),
        "active": sum(1 for t in tickets if t["lifecycle"] == "active"),
        "completed": sum(1 for t in tickets if t["lifecycle"] == "completed"),
    }


def main():
    parser = argparse.ArgumentParser(description="Quant System Task Lifecycle & Purpose Gate Engine")
    sub = parser.add_subparsers(dest="command", required=True)

    p_create = sub.add_parser("create")
    p_create.add_argument("--category", choices=["feature", "enhancement", "bug"], required=True)
    p_create.add_argument("--title", required=True)
    p_create.add_argument("--id", default=None)
    p_create.add_argument("--priority", default="P3")
    p_create.add_argument("--components", default="")
    p_create.add_argument("--problem", default="")
    p_create.add_argument("--impact-text", default="")
    p_create.add_argument("--frequency", default="")
    p_create.add_argument("--maintenance", default="")
    p_create.add_argument("--workspace-root", default=str(DEFAULT_WORKSPACE_ROOT))

    p_claim = sub.add_parser("claim")
    p_claim.add_argument("--id", required=True)
    p_claim.add_argument("--branch", default=None)
    p_claim.add_argument("--owner", default=None)
    p_claim.add_argument("--force", action="store_true")
    p_claim.add_argument("--workspace-root", default=str(DEFAULT_WORKSPACE_ROOT))

    p_rel = sub.add_parser("release")
    p_rel.add_argument("--id", required=True)
    p_rel.add_argument("--status", default="Backlog")
    p_rel.add_argument("--workspace-root", default=str(DEFAULT_WORKSPACE_ROOT))

    p_stage = sub.add_parser("stage")
    p_stage.add_argument("--id", required=True)
    p_stage.add_argument("--sha", default="")
    p_stage.add_argument("--workspace-root", default=str(DEFAULT_WORKSPACE_ROOT))

    p_comp = sub.add_parser("complete")
    p_comp.add_argument("--id", required=True)
    p_comp.add_argument("--release", default="-")
    p_comp.add_argument("--workspace-root", default=str(DEFAULT_WORKSPACE_ROOT))

    p_judge = sub.add_parser("judge")
    p_judge.add_argument("--id", required=True)
    p_judge.add_argument("--verdict", required=True)
    p_judge.add_argument("--problem", default=None)
    p_judge.add_argument("--impact-text", default=None)
    p_judge.add_argument("--frequency", default=None)
    p_judge.add_argument("--maintenance", default=None)
    p_judge.add_argument("--notes", default=None)
    p_judge.add_argument("--workspace-root", default=str(DEFAULT_WORKSPACE_ROOT))

    p_cp = sub.add_parser("check-purpose")
    p_cp.add_argument("--id", required=True)
    p_cp.add_argument("--workspace-root", default=str(DEFAULT_WORKSPACE_ROOT))

    p_list = sub.add_parser("list")
    p_list.add_argument("--lifecycle", choices=["active", "completed", "all"], default="active")
    p_list.add_argument("--workspace-root", default=str(DEFAULT_WORKSPACE_ROOT))

    p_sync = sub.add_parser("sync-board")
    p_sync.add_argument("--workspace-root", default=str(DEFAULT_WORKSPACE_ROOT))

    args = parser.parse_args()
    dispatch = {
        "create": cmd_create,
        "claim": cmd_claim,
        "release": cmd_release,
        "stage": cmd_stage,
        "complete": cmd_complete,
        "judge": cmd_judge,
        "check-purpose": cmd_check_purpose,
        "list": cmd_list,
        "sync-board": cmd_sync_board,
    }
    res = dispatch[args.command](args)
    print(json.dumps(res, indent=2))
    if res.get("status") == "error":
        sys.exit(1)


if __name__ == "__main__":
    main()
