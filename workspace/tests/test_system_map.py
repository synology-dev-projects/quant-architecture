"""Unit tests for scripts/system_map.py (schema, AST discovery, drift detection, and generation)."""
from pathlib import Path
import sys
import yaml

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

import system_map as sm  # noqa: E402


def _make_mini_workspace(tmp_path: Path) -> Path:
    # 2 git repos
    (tmp_path / "common-lib" / ".git").mkdir(parents=True)
    (tmp_path / "quant-pwa" / ".git").mkdir(parents=True)
    (tmp_path / "quant-architecture" / ".git").mkdir(parents=True)

    # Mini FastAPI gateway
    app_dir = tmp_path / "quant-pwa" / "gateway" / "app"
    routers_dir = app_dir / "routers"
    mcp_dir = app_dir / "mcp"
    routers_dir.mkdir(parents=True)
    mcp_dir.mkdir(parents=True)

    (routers_dir / "demo.py").write_text(
        'from fastapi import APIRouter\n'
        'router = APIRouter(prefix="/api/demo")\n'
        '@router.get("/items")\n'
        'def get_items(): return []\n',
        encoding="utf-8",
    )
    (mcp_dir / "server.py").write_text(
        'MCP_TOOLS = [{"name": "get_demo", "description": "demo"}]\n',
        encoding="utf-8",
    )
    (app_dir / "main.py").write_text(
        'from fastapi import FastAPI\n'
        'from app.routers.demo import router as demo_router\n'
        'app = FastAPI()\n'
        'app.include_router(demo_router)\n'
        '@app.get("/health")\n'
        'def health(): return {"ok": True}\n',
        encoding="utf-8",
    )

    # Mini db_catalog.yaml
    cfg_dir = tmp_path / "common_config"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "db_catalog.yaml").write_text(
        yaml.safe_dump({"tables": {"demo_tbl": {"table_name": "demo_tbl"}}}),
        encoding="utf-8",
    )

    # Mini docs with AUTO_TOPOLOGY markers
    docs_dir = tmp_path / "quant-architecture" / "docs"
    docs_dir.mkdir(parents=True)
    (docs_dir / "README.md").write_text(
        "# Docs\n\n<!-- BEGIN:AUTO_TOPOLOGY -->\nold\n<!-- END:AUTO_TOPOLOGY -->\n",
        encoding="utf-8",
    )

    # Mini system-map.yaml
    smap = {
        "version": 1,
        "repos": {
            "quant-architecture": {"tier": 0, "kind": "meta", "ci_enabled": False, "deploy_enabled": False},
            "common-lib": {"tier": 1, "kind": "library", "ci_enabled": True, "deploy_enabled": True},
            "quant-pwa": {"tier": 3, "kind": "app", "ci_enabled": True, "deploy_enabled": True},
        },
        "data_stores": {
            "timescaledb": {"engine": "PostgreSQL 16", "port": 5435, "tables": ["demo_tbl"]},
        },
        "external_sources": {
            "demo_feed": {"kind": "http_api"},
        },
        "infra_routes": ["GET /health"],
        "features": {
            "demo_feature": {
                "name": "Demo Feature",
                "status": "prod",
                "repos": ["quant-pwa", "common-lib"],
                "api_routes": ["GET /api/demo/items"],
                "mcp_tools": ["get_demo"],
                "tables": ["demo_tbl"],
                "external_sources": ["demo_feed"],
            }
        },
    }
    (tmp_path / "quant-architecture" / "system-map.yaml").write_text(
        yaml.safe_dump(smap, sort_keys=False),
        encoding="utf-8",
    )
    return tmp_path


def test_generate_and_clean_check(tmp_path: Path):
    ws = _make_mini_workspace(tmp_path)
    updated = sm.generate_docs(ws)
    assert len(updated) == 2

    errors, warnings = sm.check_drift(ws)
    assert errors == []
    assert warnings == []

    readme = (ws / "quant-architecture" / "docs" / "README.md").read_text(encoding="utf-8")
    assert "graph LR" in readme
    assert "old" not in readme


def test_drift_detects_unmapped_route_repo_and_table(tmp_path: Path):
    ws = _make_mini_workspace(tmp_path)
    sm.generate_docs(ws)

    # Add an unregistered git repo
    (ws / "rogue-pipeline" / ".git").mkdir(parents=True)
    # Add an unmapped route
    demo_py = ws / "quant-pwa" / "gateway" / "app" / "routers" / "demo.py"
    demo_py.write_text(
        demo_py.read_text(encoding="utf-8") + '\n@router.post("/secret")\ndef secret(): return {}\n',
        encoding="utf-8",
    )
    # Add an unmapped catalog table
    cat_path = ws / "common_config" / "db_catalog.yaml"
    cat_path.write_text(
        yaml.safe_dump({
            "tables": {
                "demo_tbl": {"table_name": "demo_tbl"},
                "new_unmapped_tbl": {"table_name": "new_unmapped_tbl"},
            }
        }),
        encoding="utf-8",
    )

    errors, _ = sm.check_drift(ws)
    joined = "\n".join(errors)
    assert "rogue-pipeline" in joined
    assert "POST /api/demo/secret" in joined
    assert "new_unmapped_tbl" in joined


def test_drift_detects_stale_generated_feature_map(tmp_path: Path):
    ws = _make_mini_workspace(tmp_path)
    sm.generate_docs(ws)

    fmap = ws / "quant-architecture" / "docs" / "FEATURE_MAP.md"
    fmap.write_text(fmap.read_text(encoding="utf-8") + "\n# manual edit\n", encoding="utf-8")

    errors, _ = sm.check_drift(ws, schema_only=True)
    assert any("Stale quant-architecture/docs/FEATURE_MAP.md" in e for e in errors)


def test_load_fleet_config_live_workspace():
    cfg = sm.load_fleet_config(ROOT_DIR)
    assert "common-lib" in cfg["tier_1"]
    assert "quant-pwa" in cfg["tier_3"]
    assert "economic-events-pipeline" in cfg["tier_2"]
    assert "quant-architecture" not in cfg["fleet_repos"]


def test_entry_files_and_invariants_rendering_and_drift(tmp_path: Path):
    ws = _make_mini_workspace(tmp_path)
    smap_path = ws / "quant-architecture" / "system-map.yaml"
    raw = yaml.safe_load(smap_path.read_text(encoding="utf-8"))
    raw["features"]["demo_feature"]["entry_files"] = [
        "quant-pwa/gateway/app/routers/demo.py",
        "quant-pwa/gateway/app/missing_file.py",
    ]
    raw["features"]["demo_feature"]["invariants"] = [f"Invariant {i}" for i in range(8)]
    smap_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    sm.generate_docs(ws)
    fmap_text = (ws / "quant-architecture" / "docs" / "FEATURE_MAP.md").read_text(encoding="utf-8")
    assert "**Entry Files:**" in fmap_text
    assert "`quant-pwa/gateway/app/routers/demo.py`" in fmap_text
    assert "**Invariants:**" in fmap_text
    assert "  - Invariant 0" in fmap_text

    errors, warnings = sm.check_drift(ws)
    assert any("missing_file.py" in e for e in errors)
    assert any("8 invariants" in w for w in warnings)
