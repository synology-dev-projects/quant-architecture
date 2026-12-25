#!/usr/bin/env python3
"""
scripts/worktree_manager.py - Git Worktree Manager for Autonomous Parallel Subagents (DEPLOY-02)

Provides deterministic creation, listing, merging, and cleanup of git worktrees across
Quant System sub-repositories. Ensures zero branch collisions and complete workspace isolation
when multiple autonomous subagents work concurrently.

Zero external dependencies - standard library only.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Any


WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
_STATIC_KNOWN_REPOS = [
    "quant-pwa",
    "common-lib",
    "ibkr-historical-data-pipeline",
    "quant-level-pipeline",
    "unusual-option-flow-pipeline",
    "gexdex-snapshot-pipeline",
    "market-confluence-pipeline",
    "economic-events-pipeline",
    "common_config",
    "discord-quant-bot",
    "data-modeler-engine",
    "sec-filings-pipeline",
]


def _load_known_repos() -> List[str]:
    """Loads repository list dynamically from system-map.yaml with static fallback."""
    try:
        smap_dir = str(WORKSPACE_ROOT / "scripts")
        if smap_dir not in sys.path:
            sys.path.insert(0, smap_dir)
        from system_map import load_fleet_config
        cfg = load_fleet_config(WORKSPACE_ROOT)
        repos = []
        for key in ("tier_1", "tier_2", "tier_3"):
            for r in cfg.get(key, []):
                if r not in repos:
                    repos.append(r)
        if repos:
            return repos
    except Exception:
        pass
    return list(_STATIC_KNOWN_REPOS)


KNOWN_REPOS = _load_known_repos()


def run_git(cmd: List[str], cwd: Path) -> subprocess.CompletedProcess:
    """Runs a git command in the specified directory and returns the completed process."""
    full_cmd = ["git"] + cmd
    return subprocess.run(
        full_cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False
    )


def resolve_repo_path(repo_name_or_path: Optional[str]) -> Path:
    """Resolves repository path from name or relative/absolute path."""
    if not repo_name_or_path:
        # Check current working directory
        cwd = Path.cwd()
        if (cwd / ".git").exists() or (cwd / ".git").is_file():
            return cwd
        raise ValueError(
            "Repository not specified and current directory is not a git repository. "
            f"Please specify --repo from available repos: {KNOWN_REPOS}"
        )

    candidate = Path(repo_name_or_path)
    if candidate.is_dir() and ((candidate / ".git").exists() or (candidate / ".git").is_file()):
        return candidate.resolve()

    # Try relative to WORKSPACE_ROOT
    ws_candidate = WORKSPACE_ROOT / repo_name_or_path
    if ws_candidate.is_dir() and ((ws_candidate / ".git").exists() or (ws_candidate / ".git").is_file()):
        return ws_candidate.resolve()

    raise FileNotFoundError(f"Repository path '{repo_name_or_path}' is not a valid git repository.")


def ensure_gitignore_worktrees(repo_path: Path) -> None:
    """Ensures .worktrees/ and .protocol_states/ are present in .gitignore of the repository."""
    gitignore = repo_path / ".gitignore"
    entries = [
        (".worktrees", "\n# Subagent Ephemeral Worktrees (DEPLOY-02)\n.worktrees/\n"),
        (".protocol_states", "\n# Parallel Protocol Task States\n.protocol_states/\n"),
    ]
    if gitignore.exists():
        text = gitignore.read_text(encoding="utf-8")
        additions = [block for token, block in entries if token not in text]
        if additions:
            with open(gitignore, "a", encoding="utf-8") as f:
                for block in additions:
                    f.write(block)
    else:
        gitignore.write_text("".join(block for _, block in entries).lstrip(), encoding="utf-8")


def resolve_branch_name(repo_path: Path, task_id: str, prefix: Optional[str] = None) -> str:
    """Returns branch name using explicit prefix ('fix' or 'feat'), auto-detecting existing branch when omitted."""
    if prefix:
        return f"{prefix}/{task_id}"
    for candidate_prefix in ("fix", "feat"):
        candidate = f"{candidate_prefix}/{task_id}"
        proc = run_git(["branch", "--list", candidate], repo_path)
        if candidate in proc.stdout:
            return candidate
    return f"feat/{task_id}"


def get_default_branch(repo_path: Path) -> str:
    """Detects if develop2 exists; otherwise falls back to develop or master."""
    proc = run_git(["branch", "--list", "develop2"], repo_path)
    if "develop2" in proc.stdout:
        return "develop2"
    proc = run_git(["branch", "--list", "develop"], repo_path)
    if "develop" in proc.stdout:
        return "develop"
    return "master"


def cmd_create(args: argparse.Namespace) -> Dict[str, Any]:
    """Creates a new isolated git worktree for a task."""
    repo_path = resolve_repo_path(args.repo)
    repo_name = repo_path.name
    task_id = args.task_id.strip()
    prefix = getattr(args, "prefix", None) or "feat"
    branch_name = f"{prefix}/{task_id}"
    base_branch = args.base_branch or get_default_branch(repo_path)

    ensure_gitignore_worktrees(repo_path)

    # Place worktrees in .worktrees/<repo_name>/<task_id> under WORKSPACE_ROOT or repo_path
    worktree_root = WORKSPACE_ROOT / ".worktrees" / repo_name
    worktree_path = worktree_root / task_id

    if worktree_path.exists():
        return {
            "status": "error",
            "message": f"Worktree path '{worktree_path}' already exists. Clean it up first or use different task-id."
        }

    worktree_root.mkdir(parents=True, exist_ok=True)

    # Check if branch already exists
    branch_check = run_git(["branch", "--list", branch_name], repo_path)
    if branch_name in branch_check.stdout:
        # Branch exists, add worktree checkout without -b
        add_proc = run_git(["worktree", "add", str(worktree_path), branch_name], repo_path)
    else:
        # Create new branch off base_branch
        add_proc = run_git(["worktree", "add", "-b", branch_name, str(worktree_path), base_branch], repo_path)

    if add_proc.returncode != 0:
        return {
            "status": "error",
            "message": f"Failed to create worktree: {add_proc.stderr.strip()}",
            "stdout": add_proc.stdout.strip()
        }

    return {
        "status": "success",
        "action": "created",
        "task_id": task_id,
        "repo": repo_name,
        "repo_path": str(repo_path),
        "branch": branch_name,
        "base_branch": base_branch,
        "worktree_path": str(worktree_path)
    }


def cmd_list(args: argparse.Namespace) -> List[Dict[str, Any]]:
    """Lists active worktrees across one or all known repos."""
    results = []
    repos_to_scan = []

    if args.repo:
        repos_to_scan.append(resolve_repo_path(args.repo))
    else:
        for rname in KNOWN_REPOS:
            rpath = WORKSPACE_ROOT / rname
            if rpath.is_dir() and ((rpath / ".git").exists() or (rpath / ".git").is_file()):
                repos_to_scan.append(rpath)

    for rpath in repos_to_scan:
        proc = run_git(["worktree", "list", "--porcelain"], rpath)
        if proc.returncode != 0:
            continue

        current_entry: Dict[str, str] = {}
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                if current_entry:
                    current_entry["repo"] = rpath.name
                    results.append(current_entry)
                    current_entry = {}
                continue
            parts = line.split(" ", 1)
            key = parts[0]
            val = parts[1] if len(parts) > 1 else ""
            if key == "worktree":
                current_entry["worktree"] = val
            elif key == "HEAD":
                current_entry["head"] = val
            elif key == "branch":
                current_entry["branch"] = val.replace("refs/heads/", "")
            elif key == "bare":
                current_entry["bare"] = "true"

        if current_entry:
            current_entry["repo"] = rpath.name
            results.append(current_entry)

    return results


def cmd_merge(args: argparse.Namespace) -> Dict[str, Any]:
    """Merges a task worktree back into target branch (e.g. develop2)."""
    repo_path = resolve_repo_path(args.repo)
    task_id = args.task_id.strip()
    branch_name = resolve_branch_name(repo_path, task_id, getattr(args, "prefix", None))
    target_branch = args.target_branch or get_default_branch(repo_path)
    worktree_path = WORKSPACE_ROOT / ".worktrees" / repo_path.name / task_id

    # Check worktree git status if worktree exists
    if worktree_path.exists():
        status_proc = run_git(["status", "--porcelain"], worktree_path)
        if status_proc.stdout.strip():
            return {
                "status": "error",
                "message": f"Worktree '{worktree_path}' has uncommitted changes. Commit or stash them first.",
                "uncommitted": status_proc.stdout.strip()
            }

    # Verify branch exists
    b_proc = run_git(["branch", "--list", branch_name], repo_path)
    if branch_name not in b_proc.stdout:
        return {
            "status": "error",
            "message": f"Branch '{branch_name}' does not exist in repository '{repo_path.name}'."
        }

    # Checkout target branch in main repo
    co_proc = run_git(["checkout", target_branch], repo_path)
    if co_proc.returncode != 0:
        return {
            "status": "error",
            "message": f"Failed to checkout target branch '{target_branch}': {co_proc.stderr.strip()}"
        }

    # Merge feature branch with no-ff
    merge_msg = f"feat({task_id}): merge subagent worktree changes into {target_branch}"
    m_proc = run_git(["merge", "--no-ff", branch_name, "-m", merge_msg], repo_path)
    if m_proc.returncode != 0:
        return {
            "status": "error",
            "message": f"Merge conflict or failure merging '{branch_name}' into '{target_branch}': {m_proc.stderr.strip()}",
            "stdout": m_proc.stdout.strip()
        }

    # Auto-cleanup if not explicitly skipped
    cleanup_res = None
    if not args.no_cleanup:
        cleanup_res = cmd_cleanup(args)

    return {
        "status": "success",
        "action": "merged",
        "task_id": task_id,
        "repo": repo_path.name,
        "merged_branch": branch_name,
        "target_branch": target_branch,
        "cleanup": cleanup_res
    }


def cmd_cleanup(args: argparse.Namespace) -> Dict[str, Any]:
    """Removes a worktree and deletes its feature branch."""
    repo_path = resolve_repo_path(args.repo)
    task_id = args.task_id.strip()
    branch_name = resolve_branch_name(repo_path, task_id, getattr(args, "prefix", None))
    worktree_path = WORKSPACE_ROOT / ".worktrees" / repo_path.name / task_id

    errors = []

    # 1. Remove git worktree
    if worktree_path.exists():
        rm_proc = run_git(["worktree", "remove", str(worktree_path), "--force"], repo_path)
        if rm_proc.returncode != 0:
            errors.append(f"Worktree remove warning: {rm_proc.stderr.strip()}")

    # 2. Prune worktrees
    run_git(["worktree", "prune"], repo_path)

    # 3. Delete branch
    del_proc = run_git(["branch", "-D", branch_name], repo_path)
    if del_proc.returncode != 0 and "not found" not in del_proc.stderr.lower():
        errors.append(f"Branch delete warning: {del_proc.stderr.strip()}")

    # 4. Clean empty directory if still exists
    if worktree_path.exists():
        try:
            import shutil
            shutil.rmtree(worktree_path, ignore_errors=True)
        except Exception as e:
            errors.append(f"Directory remove warning: {e}")

    return {
        "status": "success" if not errors else "partial",
        "action": "cleaned",
        "task_id": task_id,
        "repo": repo_path.name,
        "branch_deleted": branch_name,
        "warnings": errors
    }


def main():
    parser = argparse.ArgumentParser(
        description="Git Worktree Manager for Subagent Fleet Isolation (DEPLOY-02)",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # create
    p_create = subparsers.add_parser("create", help="Create a new isolated git worktree")
    p_create.add_argument("--task-id", required=True, help="Unique task/subagent identifier (e.g. TASK-101)")
    p_create.add_argument("--repo", required=True, help="Target repository name or directory path")
    p_create.add_argument("--prefix", choices=["feat", "fix"], default="feat", help="Branch prefix (default: feat)")
    p_create.add_argument("--base-branch", default=None, help="Base branch to fork from (default: develop2)")

    # list
    p_list = subparsers.add_parser("list", help="List active worktrees")
    p_list.add_argument("--repo", default=None, help="Optional repository filter")

    # merge
    p_merge = subparsers.add_parser("merge", help="Merge task worktree back into target branch")
    p_merge.add_argument("--task-id", required=True, help="Unique task/subagent identifier")
    p_merge.add_argument("--repo", required=True, help="Target repository name or directory path")
    p_merge.add_argument("--prefix", choices=["feat", "fix"], default=None, help="Branch prefix (auto-detects fix/feat if omitted)")
    p_merge.add_argument("--target-branch", default=None, help="Target branch (default: develop2)")
    p_merge.add_argument("--no-cleanup", action="store_true", help="Skip automatic cleanup after merge")

    # cleanup
    p_clean = subparsers.add_parser("cleanup", help="Remove worktree and delete feature branch")
    p_clean.add_argument("--task-id", required=True, help="Unique task/subagent identifier")
    p_clean.add_argument("--repo", required=True, help="Target repository name or directory path")
    p_clean.add_argument("--prefix", choices=["feat", "fix"], default=None, help="Branch prefix (auto-detects fix/feat if omitted)")

    args = parser.parse_args()

    try:
        if args.command == "create":
            res = cmd_create(args)
        elif args.command == "list":
            res = cmd_list(args)
        elif args.command == "merge":
            res = cmd_merge(args)
        elif args.command == "cleanup":
            res = cmd_cleanup(args)
        else:
            parser.print_help()
            sys.exit(1)

        print(json.dumps(res, indent=2))
        if isinstance(res, dict) and res.get("status") == "error":
            sys.exit(1)
    except Exception as ex:
        print(json.dumps({"status": "error", "error": str(ex)}), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
