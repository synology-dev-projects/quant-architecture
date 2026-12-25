#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scripts/system_map.py - Living System Map Compiler, Discovery Scanner & Drift Guard

Single Source of Truth: quant-architecture/system-map.yaml
Compiles to:
  - quant-architecture/docs/FEATURE_MAP.md
  - Auto-injected Mermaid topology blocks in README.md and ARCHITECTURE_OVERVIEW.md

Usage:
  python scripts/system_map.py bootstrap
  python scripts/system_map.py generate
  python scripts/system_map.py check [--schema-only] [--warn-only]
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path
from typing import Dict, List, Literal, Optional, Set, Tuple

import yaml
from pydantic import BaseModel, Field, ValidationError

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MAP_PATH = ROOT_DIR / "quant-architecture" / "system-map.yaml"

AUTO_TOPOLOGY_BEGIN = "<!-- BEGIN:AUTO_TOPOLOGY -->"
AUTO_TOPOLOGY_END = "<!-- END:AUTO_TOPOLOGY -->"

HTTP_METHODS = {"get", "post", "put", "delete", "patch", "options", "head"}


# ---------------------------------------------------------------------------
# Pydantic Schema Models
# ---------------------------------------------------------------------------
class RepoEntry(BaseModel):
    tier: int = Field(..., ge=0, le=4, description="0=meta/docs, 1=core lib, 2=pipeline, 3=app")
    kind: Literal["library", "pipeline", "app", "meta"]
    ci_enabled: bool = True
    deploy_enabled: bool = True
    description: str = ""
    ports: Dict[str, int] = Field(default_factory=dict)


class DataStoreEntry(BaseModel):
    engine: str
    port: Optional[int] = None
    ram_budget: str = ""
    tables: List[str] = Field(default_factory=list)


class ExternalSourceEntry(BaseModel):
    kind: str
    port: Optional[int] = None
    auth: str = ""
    models: List[str] = Field(default_factory=list)


class FeatureEntry(BaseModel):
    name: str
    status: Literal["prod", "staging", "planned", "deprecated"] = "prod"
    repos: List[str] = Field(default_factory=list)
    ui_entry: str = ""
    entry_files: List[str] = Field(default_factory=list)
    api_routes: List[str] = Field(default_factory=list)
    mcp_tools: List[str] = Field(default_factory=list)
    tables: List[str] = Field(default_factory=list)
    external_sources: List[str] = Field(default_factory=list)
    invariants: List[str] = Field(default_factory=list)
    adr: Optional[str] = None


class SystemMap(BaseModel):
    version: int = 1
    repos: Dict[str, RepoEntry]
    data_stores: Dict[str, DataStoreEntry] = Field(default_factory=dict)
    external_sources: Dict[str, ExternalSourceEntry] = Field(default_factory=dict)
    infra_routes: List[str] = Field(default_factory=list)
    features: Dict[str, FeatureEntry] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Loader & Executable SSOT Helper
# ---------------------------------------------------------------------------
def load_system_map(root_dir: Path = ROOT_DIR) -> SystemMap:
    map_path = root_dir / "quant-architecture" / "system-map.yaml"
    if not map_path.exists():
        raise FileNotFoundError(f"System map not found: {map_path}")
    raw = yaml.safe_load(map_path.read_text(encoding="utf-8")) or {}
    return SystemMap.model_validate(raw)


def load_fleet_config(root_dir: Path = ROOT_DIR) -> Dict[str, object]:
    """Returns fleet CI repo list and topological push tiers from system-map.yaml."""
    smap = load_system_map(root_dir)
    ci_repos = [name for name, r in smap.repos.items() if r.ci_enabled and r.tier > 0]
    tier_1 = [name for name, r in smap.repos.items() if r.tier == 1 and r.deploy_enabled]
    tier_2 = [name for name, r in smap.repos.items() if r.tier == 2 and r.deploy_enabled]
    tier_3 = [name for name, r in smap.repos.items() if r.tier == 3 and r.deploy_enabled]
    return {
        "fleet_repos": ci_repos,
        "tier_1": tier_1,
        "tier_2": tier_2,
        "tier_3": tier_3,
        "all_tiers": [
            ("Tier 1: Core Library", tier_1),
            ("Tier 2: Data Pipelines", tier_2),
            ("Tier 3: User Applications", tier_3),
        ],
    }


# ---------------------------------------------------------------------------
# AST & Workspace Discovery Scanners
# ---------------------------------------------------------------------------
def _normalize_path(*parts: str) -> str:
    joined = "".join(p for p in parts if p)
    joined = re.sub(r"/{2,}", "/", joined)
    if not joined.startswith("/"):
        joined = "/" + joined
    if len(joined) > 1 and joined.endswith("/"):
        joined = joined[:-1]
    return joined


def _str_const(node: Optional[ast.AST]) -> Optional[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _get_kwarg(call: ast.Call, name: str) -> Optional[ast.AST]:
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return None


def discover_git_repos(root_dir: Path = ROOT_DIR) -> Set[str]:
    repos: Set[str] = set()
    for child in root_dir.iterdir():
        if child.is_dir() and not child.name.startswith(".") and (child / ".git").exists():
            repos.add(child.name)
    return repos


def _parse_router_file(
    py_path: Path,
    mount_prefix: str = "",
    app_dir: Optional[Path] = None,
    visited: Optional[Set[Path]] = None,
) -> Set[str]:
    routes: Set[str] = set()
    if not py_path.exists():
        return routes
    if visited is None:
        visited = set()
    resolved = py_path.resolve()
    if resolved in visited:
        return routes
    visited.add(resolved)
    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))

    router_prefixes: Dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            func = node.value.func
            func_name = func.id if isinstance(func, ast.Name) else (
                func.attr if isinstance(func, ast.Attribute) else ""
            )
            if func_name == "APIRouter":
                prefix_val = _str_const(_get_kwarg(node.value, "prefix")) or ""
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        router_prefixes[target.id] = prefix_val

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                    method = dec.func.attr.lower()
                    if method not in HTTP_METHODS:
                        continue
                    obj_name = dec.func.value.id if isinstance(dec.func.value, ast.Name) else ""
                    path_arg = _str_const(dec.args[0]) if dec.args else _str_const(_get_kwarg(dec, "path"))
                    if path_arg is None:
                        continue
                    local_prefix = router_prefixes.get(obj_name, "")
                    full_path = _normalize_path(mount_prefix, local_prefix, path_arg)
                    routes.add(f"{method.upper()} {full_path}")

    # Follow backward-compatible re-export shims (e.g. `from app.quant_levels.router import router`)
    if not routes and app_dir is not None:
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("app."):
                if any((alias.asname or alias.name) == "router" for alias in node.names):
                    rel_parts = node.module.split(".")[1:]
                    target_path = app_dir.joinpath(*rel_parts).with_suffix(".py")
                    routes.update(_parse_router_file(target_path, mount_prefix=mount_prefix, app_dir=app_dir, visited=visited))
    return routes


def discover_fastapi_routes(root_dir: Path = ROOT_DIR) -> Set[str]:
    app_dir = root_dir / "quant-pwa" / "gateway" / "app"
    main_py = app_dir / "main.py"
    if not main_py.exists():
        return set()

    routes = _parse_router_file(main_py, mount_prefix="")
    tree = ast.parse(main_py.read_text(encoding="utf-8"), filename=str(main_py))

    # Map imported router aliases -> module file path
    symbol_to_file: Dict[str, Path] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("app."):
            rel_parts = node.module.split(".")[1:]
            mod_path = app_dir.joinpath(*rel_parts).with_suffix(".py")
            for alias in node.names:
                local_name = alias.asname or alias.name
                symbol_to_file[local_name] = mod_path

    # Inspect app.include_router(...) and app.add_api_route(...)
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        if node.func.attr == "include_router" and node.args:
            sym = node.args[0].id if isinstance(node.args[0], ast.Name) else ""
            mount_prefix = _str_const(_get_kwarg(node, "prefix")) or ""
            if sym in symbol_to_file:
                routes.update(_parse_router_file(symbol_to_file[sym], mount_prefix=mount_prefix, app_dir=app_dir))
        elif node.func.attr == "add_api_route" and node.args:
            path_arg = _str_const(node.args[0])
            methods_node = _get_kwarg(node, "methods")
            if path_arg and isinstance(methods_node, (ast.List, ast.Tuple, ast.Set)):
                for elt in methods_node.elts:
                    m = _str_const(elt)
                    if m:
                        routes.add(f"{m.upper()} {_normalize_path(path_arg)}")

    return routes


def discover_mcp_tools(root_dir: Path = ROOT_DIR) -> Set[str]:
    mcp_py = root_dir / "quant-pwa" / "gateway" / "app" / "mcp" / "server.py"
    if not mcp_py.exists():
        return set()
    tree = ast.parse(mcp_py.read_text(encoding="utf-8"), filename=str(mcp_py))
    tools: Set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "MCP_TOOLS":
                    try:
                        val = ast.literal_eval(node.value)
                        if isinstance(val, list):
                            for item in val:
                                if isinstance(item, dict) and isinstance(item.get("name"), str):
                                    tools.add(item["name"])
                    except Exception:
                        pass
    return tools


def discover_catalog_tables(root_dir: Path = ROOT_DIR) -> Set[str]:
    catalog_path = root_dir / "common_config" / "db_catalog.yaml"
    if not catalog_path.exists():
        return set()
    raw = yaml.safe_load(catalog_path.read_text(encoding="utf-8")) or {}
    tables = raw.get("tables", {})
    if not isinstance(tables, dict):
        return set()
    result: Set[str] = set()
    for key, cfg in tables.items():
        name = cfg.get("table_name", key) if isinstance(cfg, dict) else key
        if isinstance(name, str) and not name.lower().startswith("temp_"):
            result.add(name.lower())
    return result


# ---------------------------------------------------------------------------
# Generators (FEATURE_MAP.md & Topology Mermaid Blocks)
# ---------------------------------------------------------------------------
def _safe_id(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", raw)


def render_topology_mermaid(smap: SystemMap) -> str:
    lines: List[str] = ["```mermaid", "graph LR"]

    lines.append('    subgraph External["External Sources"]')
    for key, src in smap.external_sources.items():
        label = f"{key} ({src.kind})"
        lines.append(f'        EXT_{_safe_id(key)}["{label}"]')
    lines.append("    end")

    lines.append('    subgraph Pipelines["Tier 2: Data Pipelines"]')
    for name, repo in smap.repos.items():
        if repo.kind == "pipeline":
            lines.append(f'        REPO_{_safe_id(name)}["{name}"]')
    lines.append("    end")

    lines.append('    subgraph Core["Tier 1 & Tier 3: Core & App"]')
    for name, repo in smap.repos.items():
        if repo.kind in ("library", "app"):
            ports = ", ".join(f":{p}" for p in repo.ports.values()) if repo.ports else ""
            label = f"{name} {ports}".strip()
            lines.append(f'        REPO_{_safe_id(name)}["{label}"]')
    lines.append("    end")

    lines.append('    subgraph DataTier["Data Stores"]')
    for key, ds in smap.data_stores.items():
        port_txt = f" :{ds.port}" if ds.port else ""
        lines.append(f'        DS_{_safe_id(key)}[("{ds.engine}{port_txt}")]')
    lines.append("    end")

    # Derive edges from feature links (deduplicated & sorted)
    edges: Set[str] = set()
    ds_table_owner: Dict[str, str] = {}
    for ds_key, ds in smap.data_stores.items():
        for tbl in ds.tables:
            ds_table_owner[tbl.lower()] = ds_key

    for feat in smap.features.values():
        pipe_repos = [r for r in feat.repos if r in smap.repos and smap.repos[r].kind == "pipeline"]
        app_repos = [r for r in feat.repos if r in smap.repos and smap.repos[r].kind == "app"]
        ds_keys = {ds_table_owner[t.lower()] for t in feat.tables if t.lower() in ds_table_owner}

        for ext in feat.external_sources:
            if ext not in smap.external_sources:
                continue
            targets = pipe_repos or app_repos
            for tgt in targets:
                edges.add(f"    EXT_{_safe_id(ext)} --> REPO_{_safe_id(tgt)}")

        for pipe in pipe_repos:
            for dsk in ds_keys:
                edges.add(f"    REPO_{_safe_id(pipe)} --> DS_{_safe_id(dsk)}")

        for app in app_repos:
            for dsk in ds_keys:
                edges.add(f"    REPO_{_safe_id(app)} <--> DS_{_safe_id(dsk)}")

    for edge in sorted(edges):
        lines.append(edge)

    lines.append("```")
    return "\n".join(lines)


def render_feature_map_md(smap: SystemMap) -> str:
    lines: List[str] = [
        "<!-- AUTO-GENERATED FILE — DO NOT EDIT MANUALLY -->",
        "<!-- Source of Truth: quant-architecture/system-map.yaml -->",
        "<!-- Regenerate with: python scripts/system_map.py generate -->",
        "",
        "# Quant System Feature Map",
        "",
        "## 1. System Topology (Auto-Generated)",
        "",
        render_topology_mermaid(smap),
        "",
        "## 2. Vertical Feature Capability Matrix",
        "",
        "| Feature | Status | Repos | APIs / MCP | Tables | External Sources | ADR |",
        "| :--- | :---: | :--- | :--- | :--- | :--- | :--- |",
    ]

    for key, feat in smap.features.items():
        repos = ", ".join(f"`{r}`" for r in feat.repos) or "-"
        endpoints = len(feat.api_routes)
        mcp = len(feat.mcp_tools)
        api_summary = f"{endpoints} REST" + (f" / {mcp} MCP" if mcp else "")
        tables = ", ".join(f"`{t}`" for t in feat.tables) or "-"
        sources = ", ".join(feat.external_sources) or "-"
        adr = f"[ADR]({feat.adr.replace('docs/', '')})" if feat.adr else "-"
        lines.append(
            f"| **{feat.name}** (`{key}`) | `{feat.status}` | {repos} | {api_summary} | {tables} | {sources} | {adr} |"
        )

    lines.extend(["", "## 3. Feature Vertical Slices", ""])
    for key, feat in smap.features.items():
        lines.append(f"### {feat.name} (`{key}`)")
        lines.append(f"- **Status:** `{feat.status}`")
        if feat.ui_entry:
            lines.append(f"- **UI Entry:** {feat.ui_entry}")
        if feat.repos:
            lines.append("- **Repos:** " + ", ".join(f"`{r}`" for r in feat.repos))
        if feat.entry_files:
            lines.append("- **Entry Files:** " + ", ".join(f"`{f}`" for f in feat.entry_files))
        if feat.api_routes:
            lines.append("- **REST Routes:** " + ", ".join(f"`{r}`" for r in feat.api_routes))
        if feat.mcp_tools:
            lines.append("- **MCP Tools:** " + ", ".join(f"`{t}`" for t in feat.mcp_tools))
        if feat.tables:
            lines.append("- **Tables:** " + ", ".join(f"`{t}`" for t in feat.tables))
        if feat.external_sources:
            lines.append("- **External Sources:** " + ", ".join(f"`{s}`" for s in feat.external_sources))
        if feat.invariants:
            lines.append("- **Invariants:**")
            for inv in feat.invariants:
                lines.append(f"  - {inv}")
        if feat.adr:
            lines.append(f"- **Decision Record:** [{feat.adr}]({feat.adr.replace('docs/', '')})")
        lines.append("")

    lines.extend([
        "## 4. Repository Registry (Executable SSOT)",
        "",
        "| Repository | Tier | Kind | CI | Deploy | Description |",
        "| :--- | :---: | :---: | :---: | :---: | :--- |",
    ])
    for name, repo in smap.repos.items():
        ci = "Yes" if repo.ci_enabled else "No"
        dep = "Yes" if repo.deploy_enabled else "No"
        lines.append(f"| `{name}` | {repo.tier} | `{repo.kind}` | {ci} | {dep} | {repo.description} |")

    lines.append("")
    return "\n".join(lines)


def _inject_topology_block(md_text: str, topology_block: str) -> Optional[str]:
    if AUTO_TOPOLOGY_BEGIN not in md_text or AUTO_TOPOLOGY_END not in md_text:
        return None
    pattern = re.compile(
        re.escape(AUTO_TOPOLOGY_BEGIN) + r".*?" + re.escape(AUTO_TOPOLOGY_END),
        flags=re.DOTALL,
    )
    replacement = f"{AUTO_TOPOLOGY_BEGIN}\n{topology_block}\n{AUTO_TOPOLOGY_END}"
    return pattern.sub(replacement, md_text, count=1)


def generate_docs(root_dir: Path = ROOT_DIR) -> List[Path]:
    smap = load_system_map(root_dir)
    docs_dir = root_dir / "quant-architecture" / "docs"
    updated: List[Path] = []

    feature_map_path = docs_dir / "FEATURE_MAP.md"
    feature_map_content = render_feature_map_md(smap)
    feature_map_path.write_text(feature_map_content, encoding="utf-8", newline="\n")
    updated.append(feature_map_path)

    topology_mermaid = render_topology_mermaid(smap)
    for target_name in ("README.md", "ARCHITECTURE_OVERVIEW.md"):
        target_path = docs_dir / target_name
        if not target_path.exists():
            continue
        original = target_path.read_text(encoding="utf-8")
        injected = _inject_topology_block(original, topology_mermaid)
        if injected is not None:
            target_path.write_text(injected, encoding="utf-8", newline="\n")
            updated.append(target_path)

    return updated


# ---------------------------------------------------------------------------
# Drift Checker
# ---------------------------------------------------------------------------
def check_drift(root_dir: Path = ROOT_DIR, schema_only: bool = False) -> Tuple[List[str], List[str]]:
    """Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    try:
        smap = load_system_map(root_dir)
    except (FileNotFoundError, ValidationError, yaml.YAMLError) as exc:
        return [f"Schema validation failed: {exc}"], warnings

    # Cross-reference integrity inside system-map.yaml
    all_store_tables = {
        t.lower() for ds in smap.data_stores.values() for t in ds.tables
    }
    for fkey, feat in smap.features.items():
        for repo in feat.repos:
            if repo not in smap.repos:
                errors.append(f"Feature '{fkey}' references unknown repo '{repo}'")
        for ext in feat.external_sources:
            if ext not in smap.external_sources:
                errors.append(f"Feature '{fkey}' references unknown external source '{ext}'")
        for tbl in feat.tables:
            if tbl.lower() not in all_store_tables:
                errors.append(f"Feature '{fkey}' references table '{tbl}' not listed in data_stores")
        if len(feat.invariants) > 7:
            warnings.append(f"Feature '{fkey}' has {len(feat.invariants)} invariants (recommended max: 7)")
        if len(feat.entry_files) > 6:
            warnings.append(f"Feature '{fkey}' has {len(feat.entry_files)} entry_files (recommended max: 6)")
        if not schema_only:
            for rel_path in feat.entry_files:
                if not (root_dir / rel_path).exists():
                    errors.append(f"Feature '{fkey}' entry_file not found on disk: '{rel_path}'")

    # Generated artifact freshness check
    docs_dir = root_dir / "quant-architecture" / "docs"
    expected_feature_map = render_feature_map_md(smap)
    feature_map_path = docs_dir / "FEATURE_MAP.md"
    if not feature_map_path.exists():
        errors.append("Missing generated file: quant-architecture/docs/FEATURE_MAP.md (run generate)")
    else:
        actual = feature_map_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        if actual != expected_feature_map:
            errors.append("Stale quant-architecture/docs/FEATURE_MAP.md (run: python scripts/system_map.py generate)")

    topology_mermaid = render_topology_mermaid(smap)
    for target_name in ("README.md", "ARCHITECTURE_OVERVIEW.md"):
        target_path = docs_dir / target_name
        if target_path.exists():
            actual = target_path.read_text(encoding="utf-8").replace("\r\n", "\n")
            expected = _inject_topology_block(actual, topology_mermaid)
            if expected is not None and expected != actual:
                errors.append(
                    f"Stale AUTO_TOPOLOGY block in quant-architecture/docs/{target_name} "
                    "(run: python scripts/system_map.py generate)"
                )

    if schema_only:
        return errors, warnings

    # Codebase vs. System Map drift checks
    actual_repos = discover_git_repos(root_dir)
    mapped_repos = set(smap.repos.keys())
    for r in sorted(actual_repos - mapped_repos):
        errors.append(f"Unregistered git repo in workspace: '{r}'")
    for r in sorted(mapped_repos - actual_repos):
        warnings.append(f"Repo '{r}' in system-map.yaml not present locally")

    actual_routes = discover_fastapi_routes(root_dir)
    mapped_routes = set(smap.infra_routes)
    for feat in smap.features.values():
        mapped_routes.update(feat.api_routes)
    for route in sorted(actual_routes - mapped_routes):
        errors.append(f"Unmapped FastAPI route: '{route}'")
    for route in sorted(mapped_routes - actual_routes):
        errors.append(f"Orphaned FastAPI route in system-map.yaml (removed from code?): '{route}'")

    actual_mcp = discover_mcp_tools(root_dir)
    mapped_mcp = {t for feat in smap.features.values() for t in feat.mcp_tools}
    for tool in sorted(actual_mcp - mapped_mcp):
        errors.append(f"Unmapped MCP tool: '{tool}'")
    for tool in sorted(mapped_mcp - actual_mcp):
        errors.append(f"Orphaned MCP tool in system-map.yaml: '{tool}'")

    catalog_tables = discover_catalog_tables(root_dir)
    for tbl in sorted(catalog_tables - all_store_tables):
        errors.append(f"Table '{tbl}' in common_config/db_catalog.yaml is missing from system-map.yaml data_stores")

    return errors, warnings


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------
def cmd_bootstrap(root_dir: Path) -> int:
    repos = sorted(discover_git_repos(root_dir))
    routes = sorted(discover_fastapi_routes(root_dir))
    mcp_tools = sorted(discover_mcp_tools(root_dir))
    tables = sorted(discover_catalog_tables(root_dir))
    print(f"Discovered {len(repos)} git repos:")
    for r in repos:
        print(f"  - {r}")
    print(f"\nDiscovered {len(routes)} FastAPI routes:")
    for rt in routes:
        print(f"  - {rt}")
    print(f"\nDiscovered {len(mcp_tools)} MCP tools:")
    for t in mcp_tools:
        print(f"  - {t}")
    print(f"\nDiscovered {len(tables)} catalog tables:")
    for tbl in tables:
        print(f"  - {tbl}")
    return 0


def cmd_generate(root_dir: Path) -> int:
    updated = generate_docs(root_dir)
    for p in updated:
        print(f"[OK] Generated: {p.relative_to(root_dir)}")
    return 0


def cmd_check(root_dir: Path, schema_only: bool, warn_only: bool) -> int:
    errors, warnings = check_drift(root_dir, schema_only=schema_only)
    for w in warnings:
        print(f"[WARN] {w}")
    for e in errors:
        prefix = "[WARN]" if warn_only else "[DRIFT]"
        print(f"{prefix} {e}")
    if errors and not warn_only:
        print(f"\n[FAIL] System map drift detected ({len(errors)} issue(s)).")
        return 1
    if errors and warn_only:
        print(f"\n[WARN] {len(errors)} drift issue(s) noted (non-blocking on develop2; enforced on promote-prod).")
        return 0
    print("[OK] System map is valid and 100% synchronized with codebase.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Quant System Living Architecture Map Tool")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("bootstrap", help="Discover repos, FastAPI routes, MCP tools, and tables")
    sub.add_parser("generate", help="Generate FEATURE_MAP.md and update topology blocks")
    p_chk = sub.add_parser("check", help="Validate schema and check for code/doc drift")
    p_chk.add_argument("--schema-only", action="store_true", help="Skip codebase scan; validate YAML & generated files")
    p_chk.add_argument("--warn-only", action="store_true", help="Exit 0 with warnings instead of blocking")

    args = parser.parse_args()
    if args.command == "bootstrap":
        return cmd_bootstrap(ROOT_DIR)
    if args.command == "generate":
        return cmd_generate(ROOT_DIR)
    if args.command == "check":
        return cmd_check(ROOT_DIR, schema_only=args.schema_only, warn_only=args.warn_only)
    return 1


if __name__ == "__main__":
    sys.exit(main())
