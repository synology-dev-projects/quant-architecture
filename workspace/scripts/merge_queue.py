#!/usr/bin/env python3
"""
scripts/merge_queue.py - Serialized Rebase-and-Retest Merge Queue for Parallel Worktrees.

Implements the Google/Meta/Shopify release-train pattern on top of git worktrees and
per-task protocol_graph.py state files:
  1. Acquire exclusive queue lock (.worktrees/.merge_queue.lock)
  2. Verify per-task protocol guards (.protocol_states/<task-id>.json)
  3. Rebase task branch onto latest target branch (abort cleanly on textual conflict)
  4. Run combined Pre-Flight suite on the rebased tree (catches semantic clashes)
  5. Squash-merge as ONE atomic commit onto target branch (enables 5s git revert)
  6. Clean up worktree, branch, and task protocol state

Zero external dependencies - standard library only.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
TICKET_ID_RE = re.compile(r"^(FEAT|ENH|BUG)-[A-Z0-9-]+$", re.IGNORECASE)


def _sync_task_status(workspace_root: Path, args: List[str]) -> None:
    """Best-effort lifecycle transition hook into scripts/task_manager.py."""
    tm_script = workspace_root / "scripts" / "task_manager.py"
    if not tm_script.exists():
        return
    run_cmd([sys.executable, str(tm_script), *args, "--workspace-root", str(workspace_root)], workspace_root)


def run_cmd(cmd: List[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )


def resolve_repo_path(workspace_root: Path, repo_name_or_path: str) -> Path:
    candidate = Path(repo_name_or_path)
    if candidate.is_dir() and ((candidate / ".git").exists() or (candidate / ".git").is_file()):
        return candidate.resolve()
    ws_candidate = workspace_root / repo_name_or_path
    if ws_candidate.is_dir() and ((ws_candidate / ".git").exists() or (ws_candidate / ".git").is_file()):
        return ws_candidate.resolve()
    raise FileNotFoundError(f"Repository '{repo_name_or_path}' not found under {workspace_root}")


def get_default_branch(repo_path: Path) -> str:
    for branch in ("develop2", "develop", "master", "main"):
        proc = run_cmd(["git", "branch", "--list", branch], repo_path)
        if branch in (proc.stdout or ""):
            return branch
    return "master"


def resolve_branch_name(repo_path: Path, task_id: str, prefix: Optional[str] = None) -> str:
    if prefix:
        return f"{prefix}/{task_id}"
    for candidate_prefix in ("fix", "feat"):
        candidate = f"{candidate_prefix}/{task_id}"
        proc = run_cmd(["git", "branch", "--list", candidate], repo_path)
        if candidate in (proc.stdout or ""):
            return candidate
    raise FileNotFoundError(f"No branch found for task '{task_id}' (checked fix/{task_id}, feat/{task_id}).")


@contextmanager
def queue_lock(workspace_root: Path, timeout_seconds: int = 30):
    lock_dir = workspace_root / ".worktrees"
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock_file = lock_dir / ".merge_queue.lock"
    deadline = time.monotonic() + timeout_seconds
    fd = None
    while fd is None:
        try:
            fd = os.open(str(lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"pid={os.getpid()} ts={time.time()}\n".encode("utf-8"))
        except FileExistsError:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Timed out waiting for merge queue lock: {lock_file}")
            time.sleep(0.1)
    try:
        yield lock_file
    finally:
        try:
            os.close(fd)
        except Exception:
            pass
        try:
            lock_file.unlink(missing_ok=True)
        except Exception:
            pass


def _sanitize_task_id(task_id: str) -> str:
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "-" for ch in str(task_id).strip())


def verify_protocol_guards(repo_path: Path, task_id: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    safe_id = _sanitize_task_id(task_id)
    state_file = repo_path / ".protocol_states" / f"{safe_id}.json"
    if not state_file.exists():
        return False, f"Protocol state file not found: {state_file}", None
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, f"Failed to parse protocol state {state_file}: {exc}", None

    wtype = state.get("workflow_type", "bug")
    guards = state.get("guards", {})
    if wtype == "bug":
        required = ("plan_approved", "red_state_verified", "green_state_verified", "adversarial_audit_passed")
    elif wtype == "feature":
        required = ("plan_approved", "adversarial_audit_passed")
    else:
        required = ("adversarial_audit_passed",)

    missing = [g for g in required if not guards.get(g)]
    if missing:
        return False, f"Protocol guards not satisfied for '{task_id}' ({wtype}): {', '.join(missing)}", state
    return True, "ok", state


def _select_python(worktree_path: Path, repo_path: Path) -> str:
    candidates = [
        worktree_path / "gateway" / ".venv" / "Scripts" / "python.exe",
        worktree_path / "gateway" / ".venv" / "bin" / "python",
        repo_path / "gateway" / ".venv" / "Scripts" / "python.exe",
        repo_path / "gateway" / ".venv" / "bin" / "python",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return sys.executable


def run_preflight_checks(
    worktree_path: Path,
    repo_path: Path,
    target_branch: str,
) -> Tuple[bool, List[Dict[str, Any]]]:
    """Run fast combined regression checks on the rebased worktree."""
    results: List[Dict[str, Any]] = []
    py_bin = _select_python(worktree_path, repo_path)

    # 1. Pytest unit suite (excluding integration tests)
    test_dirs = [d for d in ("gateway/tests", "tests") if (worktree_path / d).is_dir()]
    if test_dirs:
        has_py_tests = any(list((worktree_path / d).rglob("test_*.py")) for d in test_dirs)
        if has_py_tests:
            cmd = [py_bin, "-m", "pytest", *test_dirs, "-q", "--tb=short", "--maxfail=3", "-m", "not integration"]
            proc = run_cmd(cmd, worktree_path)
            ok = proc.returncode == 0
            results.append({
                "check": "pytest",
                "passed": ok,
                "returncode": proc.returncode,
                "output_tail": ((proc.stdout or "") + (proc.stderr or ""))[-1200:],
            })
            if not ok:
                return False, results

    # 2. Frontend DOM & layout suite if frontend files changed in this branch
    diff_proc = run_cmd(["git", "diff", "--name-only", f"{target_branch}...HEAD"], worktree_path)
    changed_files = [line.strip() for line in (diff_proc.stdout or "").splitlines() if line.strip()]
    frontend_touched = any(f.startswith("frontend/") for f in changed_files)
    run_all_js = worktree_path / "frontend" / "tests" / "run_all.js"
    audit_js = worktree_path / "tests" / "audit_layout.js"
    if frontend_touched and (run_all_js.exists() or audit_js.exists()):
        node_bin = shutil.which("node")
        if not node_bin:
            results.append({
                "check": "frontend/tests/run_all.js",
                "passed": True,
                "skipped": True,
                "returncode": 0,
                "output_tail": "node not installed locally; frontend DOM suite enforced in GitHub Actions Stage 1.",
            })
        elif run_all_js.exists():
            proc = run_cmd([node_bin, str(run_all_js)], worktree_path / "frontend")
            ok = proc.returncode == 0
            results.append({
                "check": "frontend/tests/run_all.js",
                "passed": ok,
                "returncode": proc.returncode,
                "output_tail": ((proc.stdout or "") + (proc.stderr or ""))[-1200:],
            })
            if not ok:
                return False, results
        else:
            proc = run_cmd([node_bin, str(audit_js)], worktree_path)
            ok = proc.returncode == 0
            results.append({
                "check": "audit_layout.js",
                "passed": ok,
                "returncode": proc.returncode,
                "output_tail": ((proc.stdout or "") + (proc.stderr or ""))[-800:],
            })
            if not ok:
                return False, results

    # 3. Version parity check if present
    bump_script = worktree_path / "scripts" / "bump_version.py"
    if bump_script.exists():
        proc = run_cmd([py_bin, str(bump_script), "--check"], worktree_path)
        ok = proc.returncode == 0
        results.append({
            "check": "bump_version --check",
            "passed": ok,
            "returncode": proc.returncode,
            "output_tail": ((proc.stdout or "") + (proc.stderr or ""))[-500:],
        })
        if not ok:
            return False, results

    # 4. Test hygiene audit (ENH-010: fail-closed on broken imports/stray duplicates, warn-only on repro/shim debt)
    hygiene_script = DEFAULT_WORKSPACE_ROOT / "scripts" / "test_hygiene_audit.py"
    if hygiene_script.exists():
        proc = run_cmd([py_bin, str(hygiene_script), "--repo", str(worktree_path)], worktree_path)
        ok = proc.returncode == 0
        results.append({
            "check": "test_hygiene_audit",
            "passed": ok,
            "returncode": proc.returncode,
            "output_tail": ((proc.stdout or "") + (proc.stderr or ""))[-800:],
        })
        if not ok:
            return False, results

    # 4. Architecture lint & anti-bloat ratchet (ENH-006)
    arch_script = worktree_path / "scripts" / "arch_lint.py"
    if arch_script.exists():
        proc = run_cmd([py_bin, str(arch_script), "--repo", str(worktree_path), "--no-external", "--json"], worktree_path)
        ok = proc.returncode == 0
        results.append({
            "check": "arch_lint",
            "passed": ok,
            "returncode": proc.returncode,
            "output_tail": ((proc.stdout or "") + (proc.stderr or ""))[-1000:],
        })
        if not ok:
            return False, results

    return True, results


def _cleanup_task(
    workspace_root: Path,
    repo_path: Path,
    task_id: str,
    branch_name: str,
    worktree_path: Path,
) -> Dict[str, Any]:
    warnings: List[str] = []
    if worktree_path.exists():
        rm_proc = run_cmd(["git", "worktree", "remove", str(worktree_path), "--force"], repo_path)
        if rm_proc.returncode != 0:
            warnings.append(rm_proc.stderr.strip())
    run_cmd(["git", "worktree", "prune"], repo_path)
    del_proc = run_cmd(["git", "branch", "-D", branch_name], repo_path)
    if del_proc.returncode != 0 and "not found" not in (del_proc.stderr or "").lower():
        warnings.append(del_proc.stderr.strip())
    if worktree_path.exists():
        shutil.rmtree(worktree_path, ignore_errors=True)
    state_file = repo_path / ".protocol_states" / f"{_sanitize_task_id(task_id)}.json"
    if state_file.exists():
        state_file.unlink(missing_ok=True)
    return {"branch_deleted": branch_name, "warnings": warnings}


def _land_single_locked(
    workspace_root: Path,
    repo_path: Path,
    task_id: str,
    prefix: Optional[str],
    target_branch: str,
    skip_checks: bool,
    skip_protocol: bool,
    no_cleanup: bool,
) -> Dict[str, Any]:
    branch_name = resolve_branch_name(repo_path, task_id, prefix)
    worktree_path = workspace_root / ".worktrees" / repo_path.name / task_id

    if not worktree_path.exists():
        return {
            "status": "error",
            "stage": "locate_worktree",
            "task_id": task_id,
            "branch": branch_name,
            "message": f"Worktree not found at {worktree_path}",
        }

    # 1. Ensure worktree has no uncommitted changes
    st_proc = run_cmd(["git", "status", "--porcelain"], worktree_path)
    if (st_proc.stdout or "").strip():
        return {
            "status": "error",
            "stage": "dirty_worktree",
            "task_id": task_id,
            "branch": branch_name,
            "message": "Worktree has uncommitted changes. Commit before landing.",
            "uncommitted": st_proc.stdout.strip(),
        }

    # 2. Verify protocol guards
    task_title = task_id
    if not skip_protocol:
        ok, msg, state = verify_protocol_guards(repo_path, task_id)
        if not ok:
            return {
                "status": "error",
                "stage": "protocol_guards",
                "task_id": task_id,
                "branch": branch_name,
                "message": msg,
            }
        if state and state.get("task_name"):
            task_title = state["task_name"]

    # 3. Rebase onto latest target branch inside the worktree
    rebase_proc = run_cmd(["git", "rebase", target_branch], worktree_path)
    if rebase_proc.returncode != 0:
        run_cmd(["git", "rebase", "--abort"], worktree_path)
        return {
            "status": "error",
            "stage": "rebase_conflict",
            "task_id": task_id,
            "branch": branch_name,
            "target_branch": target_branch,
            "message": f"Textual conflict rebasing '{branch_name}' onto '{target_branch}'. Rebase aborted cleanly.",
            "stderr": (rebase_proc.stderr or "").strip(),
        }

    # 4. Run full combined Pre-Flight suite on the rebased worktree (catches semantic clashes)
    checks: List[Dict[str, Any]] = []
    if not skip_checks:
        checks_ok, checks = run_preflight_checks(worktree_path, repo_path, target_branch)
        if not checks_ok:
            return {
                "status": "error",
                "stage": "preflight_checks",
                "task_id": task_id,
                "branch": branch_name,
                "target_branch": target_branch,
                "message": f"Semantic clash or test failure after rebasing '{branch_name}' onto '{target_branch}'. Target branch untouched.",
                "checks": checks,
            }

    # 5. Atomic squash-merge into target branch in main repo
    co_proc = run_cmd(["git", "checkout", target_branch], repo_path)
    if co_proc.returncode != 0:
        return {
            "status": "error",
            "stage": "checkout_target",
            "task_id": task_id,
            "message": f"Failed to checkout '{target_branch}': {co_proc.stderr.strip()}",
        }

    merge_proc = run_cmd(["git", "merge", "--squash", branch_name], repo_path)
    if merge_proc.returncode != 0:
        run_cmd(["git", "reset", "--merge"], repo_path)
        return {
            "status": "error",
            "stage": "squash_merge",
            "task_id": task_id,
            "branch": branch_name,
            "message": f"Squash merge failed: {(merge_proc.stderr or merge_proc.stdout).strip()}",
        }

    staged_proc = run_cmd(["git", "diff", "--cached", "--name-only"], repo_path)
    if not (staged_proc.stdout or "").strip():
        return {
            "status": "error",
            "stage": "empty_diff",
            "task_id": task_id,
            "branch": branch_name,
            "message": f"Branch '{branch_name}' has no diff relative to '{target_branch}'.",
        }

    commit_prefix = "fix" if branch_name.startswith("fix/") else "feat"
    commit_msg = f"{commit_prefix}({task_id}): {task_title}"
    # Pass --no-verify only for the queue's atomic squash commit since protocol guards & checks already passed above
    commit_proc = run_cmd(["git", "commit", "--no-verify", "-m", commit_msg], repo_path)
    if commit_proc.returncode != 0:
        run_cmd(["git", "reset", "--merge"], repo_path)
        return {
            "status": "error",
            "stage": "atomic_commit",
            "task_id": task_id,
            "message": f"Atomic commit failed: {commit_proc.stderr.strip()}",
        }

    sha_proc = run_cmd(["git", "rev-parse", "--short", "HEAD"], repo_path)
    commit_sha = (sha_proc.stdout or "").strip()

    cleanup_info = None
    if not no_cleanup:
        cleanup_info = _cleanup_task(workspace_root, repo_path, task_id, branch_name, worktree_path)

    if TICKET_ID_RE.match(task_id):
        _sync_task_status(workspace_root, ["stage", "--id", task_id, "--sha", commit_sha])

    return {
        "status": "success",
        "action": "landed",
        "task_id": task_id,
        "branch": branch_name,
        "target_branch": target_branch,
        "commit_sha": commit_sha,
        "commit_message": commit_msg,
        "checks": checks,
        "cleanup": cleanup_info,
    }


def cmd_land(args: argparse.Namespace) -> Dict[str, Any]:
    ws_root = Path(args.workspace_root).resolve()
    repo_path = resolve_repo_path(ws_root, args.repo)
    target_branch = args.target_branch or get_default_branch(repo_path)
    with queue_lock(ws_root):
        return _land_single_locked(
            ws_root,
            repo_path,
            args.task_id.strip(),
            args.prefix,
            target_branch,
            args.skip_checks,
            args.skip_protocol,
            args.no_cleanup,
        )


def cmd_land_batch(args: argparse.Namespace) -> Dict[str, Any]:
    ws_root = Path(args.workspace_root).resolve()
    repo_path = resolve_repo_path(ws_root, args.repo)
    target_branch = args.target_branch or get_default_branch(repo_path)
    task_ids = [t.strip() for t in args.task_ids.split(",") if t.strip()]
    if not task_ids:
        return {"status": "error", "message": "No task IDs provided."}

    landed: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    with queue_lock(ws_root):
        for tid in task_ids:
            try:
                res = _land_single_locked(
                    ws_root,
                    repo_path,
                    tid,
                    None,
                    target_branch,
                    args.skip_checks,
                    args.skip_protocol,
                    args.no_cleanup,
                )
            except Exception as exc:
                res = {"status": "error", "task_id": tid, "message": str(exc)}
            if res.get("status") == "success":
                landed.append(res)
            else:
                rejected.append(res)

    return {
        "status": "success" if not rejected else "partial" if landed else "error",
        "action": "land-batch",
        "repo": repo_path.name,
        "target_branch": target_branch,
        "landed_count": len(landed),
        "rejected_count": len(rejected),
        "landed": landed,
        "rejected": rejected,
    }


def cmd_revert(args: argparse.Namespace) -> Dict[str, Any]:
    ws_root = Path(args.workspace_root).resolve()
    repo_path = resolve_repo_path(ws_root, args.repo)
    target_branch = args.target_branch or get_default_branch(repo_path)
    sha = args.sha.strip()

    with queue_lock(ws_root):
        co_proc = run_cmd(["git", "checkout", target_branch], repo_path)
        if co_proc.returncode != 0:
            return {"status": "error", "message": f"Failed to checkout '{target_branch}': {co_proc.stderr.strip()}"}

        rev_proc = run_cmd(["git", "revert", "--no-edit", sha], repo_path)
        if rev_proc.returncode != 0:
            run_cmd(["git", "revert", "--abort"], repo_path)
            return {
                "status": "error",
                "message": f"Revert failed for '{sha}': {(rev_proc.stderr or rev_proc.stdout).strip()}",
            }

        msg_proc = run_cmd(["git", "log", "-1", "--format=%s", sha], repo_path)
        reverted_msg = (msg_proc.stdout or "").strip()
        m_tid = re.match(r"^(?:fix|feat)\(((?:FEAT|ENH|BUG)-[A-Z0-9-]+)\):", reverted_msg, re.IGNORECASE)
        if m_tid:
            _sync_task_status(ws_root, ["claim", "--id", m_tid.group(1), "--force"])

        new_sha_proc = run_cmd(["git", "rev-parse", "--short", "HEAD"], repo_path)
        return {
            "status": "success",
            "action": "reverted",
            "repo": repo_path.name,
            "target_branch": target_branch,
            "reverted_sha": sha,
            "revert_commit_sha": (new_sha_proc.stdout or "").strip(),
        }


def cmd_status(args: argparse.Namespace) -> Dict[str, Any]:
    ws_root = Path(args.workspace_root).resolve()
    repo_path = resolve_repo_path(ws_root, args.repo)
    target_branch = args.target_branch or get_default_branch(repo_path)
    lock_file = ws_root / ".worktrees" / ".merge_queue.lock"

    wt_dir = ws_root / ".worktrees" / repo_path.name
    queued: List[Dict[str, Any]] = []
    if wt_dir.is_dir():
        for entry in sorted(wt_dir.iterdir()):
            if not entry.is_dir():
                continue
            tid = entry.name
            br_proc = run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], entry)
            br = (br_proc.stdout or "").strip()
            ok, msg, _ = verify_protocol_guards(repo_path, tid)
            queued.append({
                "task_id": tid,
                "branch": br,
                "worktree_path": str(entry),
                "protocol_ready": ok,
                "protocol_note": msg,
            })

    return {
        "status": "success",
        "repo": repo_path.name,
        "target_branch": target_branch,
        "locked": lock_file.exists(),
        "queued_count": len(queued),
        "queued": queued,
    }


def main():
    parser = argparse.ArgumentParser(description="Serialized Rebase-and-Retest Merge Queue")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_land = subparsers.add_parser("land", help="Rebase, retest, and atomically squash-merge a single task worktree")
    p_land.add_argument("--repo", required=True)
    p_land.add_argument("--task-id", required=True)
    p_land.add_argument("--prefix", choices=["fix", "feat"], default=None)
    p_land.add_argument("--target-branch", default=None)
    p_land.add_argument("--skip-checks", action="store_true")
    p_land.add_argument("--skip-protocol", action="store_true")
    p_land.add_argument("--no-cleanup", action="store_true")
    p_land.add_argument("--workspace-root", default=str(DEFAULT_WORKSPACE_ROOT))

    p_batch = subparsers.add_parser("land-batch", help="Land multiple worktrees serially in one locked release train")
    p_batch.add_argument("--repo", required=True)
    p_batch.add_argument("--task-ids", required=True, help="Comma-separated list of task IDs")
    p_batch.add_argument("--target-branch", default=None)
    p_batch.add_argument("--skip-checks", action="store_true")
    p_batch.add_argument("--skip-protocol", action="store_true")
    p_batch.add_argument("--no-cleanup", action="store_true")
    p_batch.add_argument("--workspace-root", default=str(DEFAULT_WORKSPACE_ROOT))

    p_rev = subparsers.add_parser("revert", help="Atomically revert a single landed commit on the target branch")
    p_rev.add_argument("--repo", required=True)
    p_rev.add_argument("--sha", required=True)
    p_rev.add_argument("--target-branch", default=None)
    p_rev.add_argument("--workspace-root", default=str(DEFAULT_WORKSPACE_ROOT))

    p_st = subparsers.add_parser("status", help="Show merge queue lock status and queued task worktrees")
    p_st.add_argument("--repo", required=True)
    p_st.add_argument("--target-branch", default=None)
    p_st.add_argument("--workspace-root", default=str(DEFAULT_WORKSPACE_ROOT))

    args = parser.parse_args()
    try:
        if args.command == "land":
            res = cmd_land(args)
        elif args.command == "land-batch":
            res = cmd_land_batch(args)
        elif args.command == "revert":
            res = cmd_revert(args)
        elif args.command == "status":
            res = cmd_status(args)
        else:
            parser.print_help()
            sys.exit(1)

        print(json.dumps(res, indent=2))
        if res.get("status") in ("error", "partial"):
            sys.exit(1)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
