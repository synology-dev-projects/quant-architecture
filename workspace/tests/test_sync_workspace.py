import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))
import sync_workspace  # noqa: E402


def _git(args, cwd: Path):
    res = subprocess.run(
        ["git"] + args,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def _init_bare_remote(remotes_dir: Path, name: str) -> Path:
    bare = remotes_dir / f"{name}.git"
    bare.mkdir(parents=True, exist_ok=True)
    _git(["init", "--bare", "-b", "develop2"], bare)
    return bare


def _init_working_repo(parent: Path, name: str, remote_path: Path, files: dict) -> Path:
    repo = parent / name
    repo.mkdir(parents=True, exist_ok=True)
    _git(["init", "-b", "develop2"], repo)
    _git(["config", "user.email", "test@quant.local"], repo)
    _git(["config", "user.name", "Quant Test"], repo)
    _git(["remote", "add", "origin", str(remote_path)], repo)
    for rel, content in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    _git(["add", "-A"], repo)
    _git(["commit", "-m", "init"], repo)
    _git(["push", "-u", "origin", "develop2"], repo)
    return repo


def test_mirror_and_prune_allowlist(tmp_path: Path):
    (tmp_path / "quant-architecture").mkdir()
    (tmp_path / "AGENTS.md").write_text("# Agents v1\n", encoding="utf-8")
    (tmp_path / "HANDOFF.md").write_text("# Handoff v1\n", encoding="utf-8")
    (tmp_path / "common_config").mkdir()
    (tmp_path / "common_config" / "db_catalog.yaml").write_text("tables: []\n", encoding="utf-8")
    skill = tmp_path / ".agents" / "skills" / "demo" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("demo skill\n", encoding="utf-8")
    old_skill = tmp_path / ".agents" / "skills" / "old" / "SKILL.md"
    old_skill.parent.mkdir(parents=True)
    old_skill.write_text("old skill\n", encoding="utf-8")

    copied, pruned = sync_workspace.mirror_root_to_arch(tmp_path)
    assert copied == 5
    assert pruned == 0
    assert (tmp_path / "quant-architecture" / "workspace" / "HANDOFF.md").read_text() == "# Handoff v1\n"
    assert (tmp_path / "quant-architecture" / "workspace" / ".agents" / "skills" / "demo" / "SKILL.md").exists()

    # Delete old skill at root and verify pruning inside mirror
    old_skill.unlink()
    copied2, pruned2 = sync_workspace.mirror_root_to_arch(tmp_path)
    assert copied2 == 0
    assert pruned2 == 1
    assert not (tmp_path / "quant-architecture" / "workspace" / ".agents" / "skills" / "old" / "SKILL.md").exists()
    assert sync_workspace.count_root_mirror_drift(tmp_path) == 0


def test_excludes_secrets_and_env_files(tmp_path: Path):
    (tmp_path / "quant-architecture").mkdir()
    (tmp_path / "common_config").mkdir()
    (tmp_path / "common_config" / ".env").write_text("API_KEY=super_secret_123\n", encoding="utf-8")
    (tmp_path / "common_config" / "db_catalog.yaml").write_text("tables: [a]\n", encoding="utf-8")
    (tmp_path / "scripts" / "__pycache__").mkdir(parents=True)
    (tmp_path / "scripts" / "__pycache__" / "x.cpython-312.pyc").write_bytes(b"\x00\x01")
    (tmp_path / "scripts" / ".env.local").write_text("SECRET=nope\n", encoding="utf-8")
    (tmp_path / "scripts" / "ok.py").write_text("print('ok')\n", encoding="utf-8")

    sync_workspace.mirror_root_to_arch(tmp_path)
    mirror = tmp_path / "quant-architecture" / "workspace"
    assert (mirror / "common_config" / "db_catalog.yaml").exists()
    assert (mirror / "scripts" / "ok.py").exists()
    assert not (mirror / "common_config" / ".env").exists()
    assert not (mirror / "scripts" / ".env.local").exists()
    assert not (mirror / "scripts" / "__pycache__").exists()


def test_end_to_end_pc_push_to_laptop_pull(tmp_path: Path):
    remotes = tmp_path / "remotes"
    pc = tmp_path / "pc"
    laptop = tmp_path / "laptop"
    pc.mkdir()
    laptop.mkdir()

    arch_remote = _init_bare_remote(remotes, "quant-architecture")
    app_remote = _init_bare_remote(remotes, "demo-app")

    smap_yaml = "version: 1\nrepos:\n  quant-architecture:\n    tier: 0\n  demo-app:\n    tier: 3\n"
    _init_working_repo(pc, "quant-architecture", arch_remote, {
        "system-map.yaml": smap_yaml,
        "tasks/BOARD.md": "# Board v1\n",
    })
    _init_working_repo(pc, "demo-app", app_remote, {"app.py": "v = 1\n"})

    # Add root governance assets on PC
    (pc / "AGENTS.md").write_text("# Agents PC\n", encoding="utf-8")
    (pc / "HANDOFF.md").write_text("# Handoff PC -> Laptop\n", encoding="utf-8")
    (pc / ".agents" / "skills" / "s1").mkdir(parents=True)
    (pc / ".agents" / "skills" / "s1" / "SKILL.md").write_text("skill 1\n", encoding="utf-8")

    # Push from PC
    rc_push = sync_workspace.main([
        "--root", str(pc),
        "push", "--skip-system-map", "--message", "chore(sync): pc push",
    ])
    assert rc_push == 0

    # Pull on empty Laptop (bootstraps both quant-architecture & demo-app + restores root assets!)
    rc_pull = sync_workspace.main([
        "--root", str(laptop),
        "pull", "--force", "--remote-base", str(remotes),
    ])
    assert rc_pull == 0
    assert (laptop / "HANDOFF.md").read_text(encoding="utf-8") == "# Handoff PC -> Laptop\n"
    assert (laptop / "AGENTS.md").read_text(encoding="utf-8") == "# Agents PC\n"
    assert (laptop / ".agents" / "skills" / "s1" / "SKILL.md").read_text(encoding="utf-8") == "skill 1\n"
    assert (laptop / "quant-architecture" / "tasks" / "BOARD.md").read_text(encoding="utf-8") == "# Board v1\n"
    assert (laptop / "demo-app" / "app.py").read_text(encoding="utf-8") == "v = 1\n"


def test_pull_skips_dirty_repos_without_overwriting(tmp_path: Path, capsys):
    remotes = tmp_path / "remotes"
    ws = tmp_path / "ws"
    ws.mkdir()

    arch_remote = _init_bare_remote(remotes, "quant-architecture")
    app_remote = _init_bare_remote(remotes, "demo-app")

    smap_yaml = "version: 1\nrepos:\n  quant-architecture:\n    tier: 0\n  demo-app:\n    tier: 3\n"
    _init_working_repo(ws, "quant-architecture", arch_remote, {
        "system-map.yaml": smap_yaml,
        "workspace/HANDOFF.md": "# Remote Handoff\n",
    })
    _init_working_repo(ws, "demo-app", app_remote, {"app.py": "v = 1\n"})

    # Make local uncommitted changes in both repos and root HANDOFF.md
    (ws / "quant-architecture" / "dirty.txt").write_text("uncommitted", encoding="utf-8")
    (ws / "demo-app" / "app.py").write_text("v = 999 # local wip\n", encoding="utf-8")
    (ws / "HANDOFF.md").write_text("# Local Unsaved Handoff\n", encoding="utf-8")

    rc = sync_workspace.main(["--root", str(ws), "pull", "--force", "--remote-base", str(remotes)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "skipped_dirty=2" in out
    assert (ws / "demo-app" / "app.py").read_text(encoding="utf-8") == "v = 999 # local wip\n"
    assert (ws / "HANDOFF.md").read_text(encoding="utf-8") == "# Local Unsaved Handoff\n"


def test_pull_ttl_fast_skip_and_force_override(tmp_path: Path, capsys):
    remotes = tmp_path / "remotes"
    ws = tmp_path / "ws"
    ws.mkdir()
    arch_remote = _init_bare_remote(remotes, "quant-architecture")
    _init_working_repo(ws, "quant-architecture", arch_remote, {
        "system-map.yaml": "version: 1\nrepos:\n  quant-architecture:\n    tier: 0\n",
    })

    # First pull writes stamp
    assert sync_workspace.main(["--root", str(ws), "pull", "--ttl", "300"]) == 0
    _ = capsys.readouterr()

    # Second pull within TTL fast-skips
    assert sync_workspace.main(["--root", str(ws), "pull", "--ttl", "300"]) == 0
    out = capsys.readouterr().out
    assert "Workspace up-to-date" in out

    # --force overrides TTL
    assert sync_workspace.main(["--root", str(ws), "pull", "--ttl", "300", "--force"]) == 0
    out_force = capsys.readouterr().out
    assert "[SYNC PULL]" in out_force


def test_protocol_graph_reset_hooks_sync_push(monkeypatch, tmp_path: Path):
    sys.path.insert(0, str(ROOT_DIR / "quant-pwa" / "scripts"))
    import protocol_graph  # noqa: E402

    fake_state = tmp_path / "state.json"
    fake_state.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(protocol_graph, "STATE_FILE", fake_state)
    monkeypatch.delenv("PROTOCOL_SKIP_WORKSPACE_SYNC", raising=False)

    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return mock.Mock(returncode=0)

    monkeypatch.setattr(protocol_graph.subprocess, "run", fake_run)

    # Default reset invokes sync_workspace.py push
    protocol_graph.cmd_reset(mock.Mock(no_sync=False))
    assert not fake_state.exists()
    assert len(calls) == 1
    assert "sync_workspace.py" in calls[0][1]
    assert "push" in calls[0]

    # --no-sync skips sync_workspace.py
    calls.clear()
    protocol_graph.cmd_reset(mock.Mock(no_sync=True))
    assert calls == []

    # PROTOCOL_SKIP_WORKSPACE_SYNC=1 skips sync_workspace.py
    monkeypatch.setenv("PROTOCOL_SKIP_WORKSPACE_SYNC", "1")
    protocol_graph.cmd_reset(mock.Mock(no_sync=False))
    assert calls == []

    # PROTOCOL_TEST_MODE=1 skips sync_workspace.py (prevents git push during pytest)
    monkeypatch.delenv("PROTOCOL_SKIP_WORKSPACE_SYNC", raising=False)
    monkeypatch.setenv("PROTOCOL_TEST_MODE", "1")
    protocol_graph.cmd_reset(mock.Mock(no_sync=False))
    assert calls == []


def test_bootstrap_from_mirrored_script_path(tmp_path: Path):
    """Running quant-architecture/workspace/scripts/sync_workspace.py without --root bootstraps parent root."""
    remotes = tmp_path / "remotes"
    pc = tmp_path / "pc"
    laptop = tmp_path / "laptop"
    pc.mkdir()
    laptop.mkdir()

    arch_remote = _init_bare_remote(remotes, "quant-architecture")
    app_remote = _init_bare_remote(remotes, "demo-app")
    smap_yaml = "version: 1\nrepos:\n  quant-architecture:\n    tier: 0\n  demo-app:\n    tier: 3\n"
    _init_working_repo(pc, "quant-architecture", arch_remote, {"system-map.yaml": smap_yaml})
    _init_working_repo(pc, "demo-app", app_remote, {"main.py": "ok = True\n"})
    (pc / "HANDOFF.md").write_text("# Bootstrapped Handoff\n", encoding="utf-8")
    (pc / "scripts").mkdir()
    (pc / "scripts" / "sync_workspace.py").write_text(
        (ROOT_DIR / "scripts" / "sync_workspace.py").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    assert sync_workspace.main(["--root", str(pc), "push", "--skip-system-map"]) == 0

    # Simulate fresh laptop: clone only quant-architecture, then invoke mirrored script with NO --root
    _git(["clone", "-b", "develop2", str(arch_remote), str(laptop / "quant-architecture")], cwd=laptop)
    mirrored_script = laptop / "quant-architecture" / "workspace" / "scripts" / "sync_workspace.py"
    res = subprocess.run(
        [sys.executable, str(mirrored_script), "pull", "--force", "--remote-base", str(remotes)],
        cwd=str(laptop),
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr
    assert (laptop / "HANDOFF.md").read_text(encoding="utf-8") == "# Bootstrapped Handoff\n"
    assert (laptop / "scripts" / "sync_workspace.py").exists()
    assert (laptop / "demo-app" / "main.py").read_text(encoding="utf-8") == "ok = True\n"
    assert sync_workspace._parse_repo_names_fallback(smap_yaml) == ["quant-architecture", "demo-app"]
