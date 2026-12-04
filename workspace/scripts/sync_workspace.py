#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scripts/sync_workspace.py - Multi-Machine Workspace Sync Orchestrator (ENH-004)

Keeps root governance/context assets (AGENTS.md, GEMINI.md, HANDOFF.md, .agents/,
scripts/, QUANT_SYSTEM.code-workspace, fleet-requirements.*, common_config/db_catalog.yaml),
the taskboard (quant-architecture/tasks/BOARD.md), the feature tree (system-map.yaml /
FEATURE_MAP.md), and all fleet repositories synced across machines via Git.

Usage:
  python scripts/sync_workspace.py pull [--branch develop2] [--force] [--ttl 300]
  python scripts/sync_workspace.py push [--branch develop2] [--message "..."] [--dry-run]
  python scripts/sync_workspace.py status
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

try:
    import yaml
except ImportError:
    yaml = None  # Zero-dependency fallback for fresh-machine bootstrap

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass

DEFAULT_REMOTE_BASE = "git@github.com:synology-dev-projects"
STAMP_FILENAME = ".sync_stamp.json"
WORKSPACE_MIRROR_SUBDIR = "workspace"


def _resolve_default_root() -> Path:
    script_dir = Path(__file__).resolve().parent
    if (
        script_dir.parent.name == WORKSPACE_MIRROR_SUBDIR
        and script_dir.parent.parent.name == "quant-architecture"
    ):
        return script_dir.parent.parent.parent
    return script_dir.parent


DEFAULT_ROOT_DIR = _resolve_default_root()

# Explicit allowlist of root assets mirrored into quant-architecture/workspace/
MIRROR_FILES: Tuple[str, ...] = (
    "AGENTS.md",
    "GEMINI.md",
    "HANDOFF.md",
    "QUANT_SYSTEM.code-workspace",
    "fleet-requirements.in",
    "fleet-requirements.txt",
    "common_config/db_catalog.yaml",
)

MIRROR_DIRS: Tuple[str, ...] = (
    ".agents",
    "scripts",
    "tests",
)

EXCLUDED_DIR_NAMES: Set[str] = {
    "__pycache__",
    ".pytest_cache",
    ".git",
    "node_modules",
    ".venv",
    "venv",
}

EXCLUDED_FILENAMES: Set[str] = {
    ".env",
    ".sync_stamp.json",
    "Thumbs.db",
    ".DS_Store",
}

EXCLUDED_SUFFIXES: Set[str] = {
    ".pyc",
    ".pyo",
    ".env",
}


def _is_excluded(rel_path: Path) -> bool:
    """Returns True if any path segment or filename must never be synced."""
    for part in rel_path.parts:
        if part in EXCLUDED_DIR_NAMES:
            return True
        lower = part.lower()
        if lower == ".env" or lower.startswith(".env."):
            return True
    name = rel_path.name
    if name in EXCLUDED_FILENAMES:
        return True
    if rel_path.suffix.lower() in EXCLUDED_SUFFIXES:
        return True
    return False


def _git(args: List[str], cwd: Path, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git"] + args,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _is_dirty(repo_dir: Path) -> bool:
    res = _git(["status", "--porcelain"], cwd=repo_dir)
    return bool((res.stdout or "").strip())


def _current_branch(repo_dir: Path, default: str = "develop2") -> str:
    res = _git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_dir)
    branch = (res.stdout or "").strip()
    return branch if res.returncode == 0 and branch and branch != "HEAD" else default


def _ahead_behind(repo_dir: Path, branch: str) -> Tuple[int, int]:
    """Returns (behind, ahead) relative to origin/<branch>."""
    res = _git(["rev-list", "--left-right", "--count", f"origin/{branch}...HEAD"], cwd=repo_dir)
    if res.returncode != 0:
        return (0, 0)
    parts = (res.stdout or "").strip().split()
    if len(parts) != 2:
        return (0, 0)
    try:
        return (int(parts[0]), int(parts[1]))
    except ValueError:
        return (0, 0)


def _parse_repo_names_fallback(text: str) -> List[str]:
    """Minimal stdlib parser for top-level keys under `repos:` in system-map.yaml."""
    repos: List[str] = []
    in_repos = False
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" "):
            in_repos = line.strip() == "repos:"
            continue
        if in_repos and line.startswith("  ") and not line.startswith("   "):
            key = line.strip().split(":", 1)[0].strip()
            if key:
                repos.append(key)
    return repos


def load_repo_names(root_dir: Path) -> List[str]:
    """Reads canonical repository list from quant-architecture/system-map.yaml."""
    map_path = root_dir / "quant-architecture" / "system-map.yaml"
    if not map_path.exists():
        return ["quant-architecture"]
    try:
        text = map_path.read_text(encoding="utf-8")
        if yaml is not None:
            raw = yaml.safe_load(text) or {}
            repos = list((raw.get("repos") or {}).keys())
        else:
            repos = _parse_repo_names_fallback(text)
        if "quant-architecture" not in repos:
            repos.insert(0, "quant-architecture")
        return repos
    except Exception:
        return ["quant-architecture"]


def _files_differ(src: Path, dst: Path) -> bool:
    if not dst.exists():
        return True
    try:
        return src.read_bytes() != dst.read_bytes()
    except OSError:
        return True


def _copy_if_changed(src: Path, dst: Path) -> bool:
    if not _files_differ(src, dst):
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return True


def _prune_empty_dirs(base_dir: Path) -> None:
    if not base_dir.exists():
        return
    for dirpath, _, _ in os.walk(base_dir, topdown=False):
        p = Path(dirpath)
        if p == base_dir:
            continue
        try:
            if not any(p.iterdir()):
                p.rmdir()
        except OSError:
            pass


def _sync_tree(src_root: Path, dst_root: Path, prune: bool = True) -> Tuple[int, int]:
    """Mirrors allowlisted root files and directories from src_root to dst_root."""
    copied = 0
    pruned = 0

    for rel_str in MIRROR_FILES:
        rel = Path(rel_str)
        if _is_excluded(rel):
            continue
        src = src_root / rel
        dst = dst_root / rel
        if src.is_file():
            if _copy_if_changed(src, dst):
                copied += 1
        elif prune and dst.is_file():
            dst.unlink()
            pruned += 1

    for dir_name in MIRROR_DIRS:
        src_dir = src_root / dir_name
        dst_dir = dst_root / dir_name
        expected_rel_paths: Set[Path] = set()

        if src_dir.is_dir():
            for file_path in src_dir.rglob("*"):
                if not file_path.is_file():
                    continue
                rel = file_path.relative_to(src_root)
                if _is_excluded(rel):
                    continue
                expected_rel_paths.add(rel)
                if _copy_if_changed(file_path, dst_root / rel):
                    copied += 1

        if prune and dst_dir.is_dir() and src_dir.is_dir():
            for existing in list(dst_dir.rglob("*")):
                if not existing.is_file():
                    continue
                rel = existing.relative_to(dst_root)
                if _is_excluded(rel):
                    continue
                if rel not in expected_rel_paths:
                    existing.unlink()
                    pruned += 1
            _prune_empty_dirs(dst_dir)

    return copied, pruned


def mirror_root_to_arch(root_dir: Path) -> Tuple[int, int]:
    mirror_dir = root_dir / "quant-architecture" / WORKSPACE_MIRROR_SUBDIR
    mirror_dir.mkdir(parents=True, exist_ok=True)
    return _sync_tree(root_dir, mirror_dir, prune=True)


def restore_arch_to_root(root_dir: Path) -> Tuple[int, int]:
    mirror_dir = root_dir / "quant-architecture" / WORKSPACE_MIRROR_SUBDIR
    if not mirror_dir.is_dir():
        return (0, 0)
    return _sync_tree(mirror_dir, root_dir, prune=True)


def count_root_mirror_drift(root_dir: Path) -> int:
    """Returns count of files that differ between workspace root and quant-architecture/workspace/."""
    mirror_dir = root_dir / "quant-architecture" / WORKSPACE_MIRROR_SUBDIR
    if not mirror_dir.is_dir():
        return len([f for f in MIRROR_FILES if (root_dir / f).is_file()])

    drift = 0
    for rel_str in MIRROR_FILES:
        rel = Path(rel_str)
        src, dst = root_dir / rel, mirror_dir / rel
        if src.is_file() != dst.is_file():
            drift += 1
        elif src.is_file() and _files_differ(src, dst):
            drift += 1

    for dir_name in MIRROR_DIRS:
        src_dir, dst_dir = root_dir / dir_name, mirror_dir / dir_name
        src_files: Set[Path] = set()
        dst_files: Set[Path] = set()
        if src_dir.is_dir():
            src_files = {
                p.relative_to(root_dir)
                for p in src_dir.rglob("*")
                if p.is_file() and not _is_excluded(p.relative_to(root_dir))
            }
        if dst_dir.is_dir():
            dst_files = {
                p.relative_to(mirror_dir)
                for p in dst_dir.rglob("*")
                if p.is_file() and not _is_excluded(p.relative_to(mirror_dir))
            }
        drift += len(src_files ^ dst_files)
        for rel in src_files & dst_files:
            if _files_differ(root_dir / rel, mirror_dir / rel):
                drift += 1
    return drift


def _read_stamp(root_dir: Path) -> Optional[float]:
    stamp_path = root_dir / STAMP_FILENAME
    if not stamp_path.is_file():
        return None
    try:
        data = json.loads(stamp_path.read_text(encoding="utf-8"))
        return float(data.get("last_pull_ts", 0))
    except Exception:
        return None


def _write_stamp(root_dir: Path) -> None:
    stamp_path = root_dir / STAMP_FILENAME
    try:
        stamp_path.write_text(
            json.dumps({"last_pull_ts": time.time()}, indent=2),
            encoding="utf-8",
        )
    except OSError:
        pass


def cmd_pull(args: argparse.Namespace) -> int:
    root_dir = Path(args.root).resolve()
    ttl = max(0, int(args.ttl))

    if not args.force and ttl > 0:
        last_ts = _read_stamp(root_dir)
        if last_ts is not None:
            age = time.time() - last_ts
            if age < ttl:
                print(f"[SYNC] Workspace up-to-date (synced {int(age)}s ago; use --force to refresh).")
                return 0

    branch = args.branch
    remote_base = args.remote_base.rstrip("/")
    arch_dir = root_dir / "quant-architecture"

    pulled: List[str] = []
    cloned: List[str] = []
    skipped_dirty: List[str] = []
    errors: List[str] = []

    # 1. Pull (or clone) quant-architecture first so system-map.yaml & workspace mirror are fresh
    arch_dirty = False
    if not (arch_dir / ".git").exists():
        res = _git(["clone", "-b", branch, f"{remote_base}/quant-architecture.git", str(arch_dir)], cwd=root_dir)
        if res.returncode == 0:
            cloned.append("quant-architecture")
        else:
            errors.append(f"quant-architecture clone failed: {(res.stderr or res.stdout).strip()}")
    elif _is_dirty(arch_dir):
        arch_dirty = True
        skipped_dirty.append("quant-architecture")
        print("[WARN] [quant-architecture] Uncommitted local changes detected -> skipping pull and root restore.")
    else:
        cur = _current_branch(arch_dir, default=branch)
        res = _git(["pull", "--rebase", "origin", cur], cwd=arch_dir)
        if res.returncode == 0:
            pulled.append("quant-architecture")
        else:
            errors.append(f"quant-architecture pull failed: {(res.stderr or res.stdout).strip()}")

    # 2. Restore mirrored root assets (only if quant-architecture is clean & available)
    restored_files = 0
    pruned_files = 0
    if not arch_dirty and not args.no_restore and (arch_dir / WORKSPACE_MIRROR_SUBDIR).is_dir():
        restored_files, pruned_files = restore_arch_to_root(root_dir)

    # 3. Pull (or clone) all remaining fleet repos listed in system-map.yaml
    for repo in load_repo_names(root_dir):
        if repo == "quant-architecture":
            continue
        repo_dir = root_dir / repo
        if not (repo_dir / ".git").exists():
            res = _git(["clone", "-b", branch, f"{remote_base}/{repo}.git", str(repo_dir)], cwd=root_dir)
            if res.returncode == 0:
                cloned.append(repo)
            else:
                errors.append(f"{repo} clone failed: {(res.stderr or res.stdout).strip()}")
            continue

        if _is_dirty(repo_dir):
            skipped_dirty.append(repo)
            print(f"[WARN] [{repo}] Uncommitted local changes detected -> skipping pull.")
            continue

        cur = _current_branch(repo_dir, default=branch)
        res = _git(["pull", "--rebase", "origin", cur], cwd=repo_dir)
        if res.returncode == 0:
            pulled.append(repo)
        else:
            errors.append(f"{repo} pull failed: {(res.stderr or res.stdout).strip()}")

    if not errors:
        _write_stamp(root_dir)

    print(
        f"[SYNC PULL] pulled={len(pulled)} cloned={len(cloned)} "
        f"skipped_dirty={len(skipped_dirty)} restored={restored_files} pruned={pruned_files} errors={len(errors)}"
    )
    if skipped_dirty:
        print(f"  Skipped (dirty): {', '.join(skipped_dirty)}")
    for err in errors:
        print(f"  [ERROR] {err}", file=sys.stderr)

    return 1 if errors else 0


def cmd_push(args: argparse.Namespace) -> int:
    root_dir = Path(args.root).resolve()
    arch_dir = root_dir / "quant-architecture"
    branch = args.branch

    if not (arch_dir / ".git").exists():
        print(f"[ERROR] quant-architecture repository not found at {arch_dir}", file=sys.stderr)
        return 1

    # 1. Regenerate FEATURE_MAP.md & topology blocks from system-map.yaml
    smap_script = root_dir / "scripts" / "system_map.py"
    if not args.skip_system_map and smap_script.exists():
        res = subprocess.run(
            [sys.executable, str(smap_script), "generate"],
            cwd=str(root_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode != 0:
            print(f"[ERROR] system_map.py generate failed:\n{res.stderr or res.stdout}", file=sys.stderr)
            return 1

    # 2. Mirror allowlisted root assets -> quant-architecture/workspace/
    copied, pruned = mirror_root_to_arch(root_dir)

    # 3. Safety guard: ensure no .env file was ever staged/copied into workspace mirror
    mirror_dir = arch_dir / WORKSPACE_MIRROR_SUBDIR
    for p in mirror_dir.rglob("*"):
        if p.is_file() and _is_excluded(p.relative_to(mirror_dir)):
            print(f"[STOP] Excluded/secret file detected in mirror: {p}", file=sys.stderr)
            return 1

    cur_branch = _current_branch(arch_dir, default=branch)
    dirty = _is_dirty(arch_dir)
    _, ahead = _ahead_behind(arch_dir, cur_branch)

    if args.dry_run:
        print(
            f"[DRY-RUN] quant-architecture ({cur_branch}): mirrored={copied}, pruned={pruned}, "
            f"dirty={dirty}, ahead={ahead}"
        )
        return 0

    if dirty:
        add_res = _git(["add", "-A"], cwd=arch_dir)
        if add_res.returncode != 0:
            print(f"[ERROR] git add failed in quant-architecture: {add_res.stderr}", file=sys.stderr)
            return 1
        commit_res = _git(["commit", "-m", args.message], cwd=arch_dir)
        if commit_res.returncode != 0:
            print(f"[ERROR] git commit failed in quant-architecture: {commit_res.stderr or commit_res.stdout}", file=sys.stderr)
            return 1
        ahead += 1

    if ahead > 0 or dirty:
        push_res = _git(["push", "origin", cur_branch], cwd=arch_dir)
        if push_res.returncode != 0:
            print(f"[ERROR] git push origin {cur_branch} failed: {push_res.stderr or push_res.stdout}", file=sys.stderr)
            return 1
        print(f"[SYNC PUSH] quant-architecture ({cur_branch}) pushed (mirrored={copied}, pruned={pruned}).")
    else:
        print(f"[SYNC PUSH] quant-architecture ({cur_branch}) already up-to-date.")

    # 4. Warn if any sibling code repo has uncommitted or unpushed work
    dirty_siblings: List[str] = []
    unpushed_siblings: List[str] = []
    for repo in load_repo_names(root_dir):
        if repo == "quant-architecture":
            continue
        repo_dir = root_dir / repo
        if not (repo_dir / ".git").exists():
            continue
        if _is_dirty(repo_dir):
            dirty_siblings.append(repo)
        r_branch = _current_branch(repo_dir, default=branch)
        _, r_ahead = _ahead_behind(repo_dir, r_branch)
        if r_ahead > 0:
            unpushed_siblings.append(f"{repo} (+{r_ahead})")

    if dirty_siblings:
        print(f"  [WARN] Uncommitted changes in: {', '.join(dirty_siblings)}")
    if unpushed_siblings:
        print(f"  [WARN] Unpushed commits in: {', '.join(unpushed_siblings)} (run push_fleet.py or git push)")

    return 0


def cmd_status(args: argparse.Namespace) -> int:
    root_dir = Path(args.root).resolve()
    drift = count_root_mirror_drift(root_dir)
    print(f"Workspace Root: {root_dir}")
    print(f"Root <-> quant-architecture/workspace/ drift: {drift} file(s)")
    print("-" * 72)
    print(f"{'Repository':<32} {'Branch':<12} {'State':<10} {'Ahead/Behind'}")
    print("-" * 72)

    for repo in load_repo_names(root_dir):
        repo_dir = root_dir / repo
        if not (repo_dir / ".git").exists():
            print(f"{repo:<32} {'MISSING':<12} {'-':<10} -")
            continue
        br = _current_branch(repo_dir)
        state = "DIRTY" if _is_dirty(repo_dir) else "clean"
        behind, ahead = _ahead_behind(repo_dir, br)
        print(f"{repo:<32} {br:<12} {state:<10} +{ahead}/-{behind}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Quant System Multi-Machine Workspace Sync")
    parser.add_argument("--root", default=str(DEFAULT_ROOT_DIR), help="Workspace root directory")
    sub = parser.add_subparsers(dest="command", required=True)

    p_pull = sub.add_parser("pull", help="Pull quant-architecture + fleet repos and restore root assets")
    p_pull.add_argument("--branch", default="develop2", help="Default branch to clone/pull (default: develop2)")
    p_pull.add_argument("--force", action="store_true", help="Ignore fast-skip TTL stamp")
    p_pull.add_argument("--ttl", type=int, default=300, help="Fast-skip TTL in seconds (default: 300)")
    p_pull.add_argument("--no-restore", action="store_true", help="Skip restoring root assets from workspace mirror")
    p_pull.add_argument("--remote-base", default=DEFAULT_REMOTE_BASE, help="Git remote base URL for cloning missing repos")
    p_pull.set_defaults(func=cmd_pull)

    p_push = sub.add_parser("push", help="Regenerate feature map, mirror root assets, and push quant-architecture")
    p_push.add_argument("--branch", default="develop2", help="Default branch (default: develop2)")
    p_push.add_argument(
        "--message",
        default="chore(sync): sync workspace governance, taskboard, and feature map",
        help="Commit message for quant-architecture",
    )
    p_push.add_argument("--dry-run", action="store_true", help="Mirror and report without committing or pushing")
    p_push.add_argument("--skip-system-map", action="store_true", help="Skip running system_map.py generate")
    p_push.set_defaults(func=cmd_push)

    p_status = sub.add_parser("status", help="Show multi-repo sync status and root mirror drift")
    p_status.set_defaults(func=cmd_status)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
