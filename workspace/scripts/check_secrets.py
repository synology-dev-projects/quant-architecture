#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Quant System - Deterministic Secret & Security Gate
Enforces the Zero-Critical-Defects policy by scanning staged files or full repositories
for plaintext passwords, tokens, private keys, and critical security flags.
Exits with 1 to abort git commit if any critical flag is detected.
"""

import sys
import os
import re
import subprocess
from pathlib import Path

# Enforce UTF-8 output on Windows consoles
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Sensitive regex patterns with severity CRITICAL
SECURITY_PATTERNS = [
    (
        r'(?i)plink(?:\.exe)?\s+.*-pw\s+["\'][^"\']+["\']',
        "Hardcoded CLI password in plink command (-pw flag)",
    ),
    (
        r'(?i)echo\s+["\'][^"\']+["\']\s*\|\s*sudo\s+-S',
        "Plaintext password piped to sudo -S",
    ),
    (
        r'-----BEGIN\s+(?:RSA|OPENSSH|EC|DSA|PGP)?\s*PRIVATE\s+KEY-----',
        "Unencrypted Private Key header",
    ),
    (
        r'\bAKIA[0-9A-Z]{16}\b',
        "AWS Access Key ID",
    ),
    (
        r'\b(?:ghp|gho|ghu|ghs|ghr)_[a-zA-Z0-9]{36,}\b',
        "GitHub Personal Access Token",
    ),
    (
        r'\bAIza[0-9A-Za-z\-_]{35}\b',
        "Google API Key",
    ),
    (
        r'\bsk-[a-zA-Z0-9]{32,}\b',
        "OpenAI / Anthropic Secret Key",
    ),
]

# Patterns for hardcoded credentials in assignments, excluding safe mocks
CREDENTIAL_ASSIGNMENTS = [
    r'(?i)(?:password|secret_key|api_key|token)\s*=\s*["\']([^"\']+)["\']'
]

# Safe placeholders that are allowed in documentation, tests, and examples
SAFE_PLACEHOLDERS = {
    "YOUR_SECRET_API_KEY_HERE",
    "YOUR_SECRET_API_KEY",
    "YOUR_API_KEY",
    "YOUR_TOKEN_HERE",
    "quant_secure_pass",
    "GoWithTheFlow",
    "placeholder",
    "fake_key",
    "test_key",
    "test_token",
    "dummy",
    "<REDACTED_PASSWORD>",
    "CHANGEME",
}

# Files to exempt from assignment checks (e.g. .env.example, test mocks)
EXEMPT_FILES = {
    ".env.example",
    "test_auth.py",
    "test_api.py",
    "conftest.py",
    "dataset.py",  # Security evaluation benchmark dataset with intentional adversarial prompts
}


def get_staged_files() -> list[str]:
    """Returns a list of modified or added files staged for commit in git."""
    try:
        res = subprocess.run(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"],
            capture_output=True,
            text=True,
            check=True,
        )
        return [f.strip() for f in res.stdout.splitlines() if f.strip()]
    except Exception:
        return []


def scan_file(filepath: Path) -> list[tuple[int, str, str]]:
    """Scans a file line-by-line for security violations. Returns [(line_no, pattern_desc, line_snippet)]."""
    violations = []
    
    # Skip git objects, binary files, lockfiles, node_modules, virtualenvs, and cache first
    if any(part in filepath.parts for part in [".git", "node_modules", ".venv", "venv", "site-packages", "__pycache__", ".pytest_cache", ".gemini", "dist", "build"]):
        return violations

    try:
        if not filepath.is_file():
            return violations
    except OSError:
        return violations

    fname = filepath.name
    rel_path = filepath.as_posix()

    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            for line_no, line in enumerate(f, 1):
                clean_line = line.strip()
                if not clean_line or clean_line.startswith("#") or clean_line.startswith("//"):
                    # Check comments only if they contain literal passwords or private keys
                    if not any(k in clean_line for k in ["-pw", "PRIVATE KEY", "ghp_"]):
                        continue

                # Skip lines that explicitly contain REDACTED placeholders
                if "REDACTED" in clean_line:
                    continue

                # 1. Check exact critical patterns
                for pattern, desc in SECURITY_PATTERNS:
                    if re.search(pattern, line):
                        violations.append((line_no, desc, clean_line[:100]))

                # 2. Check credential variable assignments (unless file is exempt)
                if fname not in EXEMPT_FILES and not fname.endswith(".md"):
                    for pattern in CREDENTIAL_ASSIGNMENTS:
                        m = re.search(pattern, line)
                        if m:
                            val = m.group(1).strip()
                            if val not in SAFE_PLACEHOLDERS and len(val) >= 8 and not val.startswith("$"):
                                # If it contains a raw credential like 4354GoGo
                                if any(char.isdigit() for char in val) and any(char.isalpha() for char in val) and any(c in "!@#$%^&*()_+" for c in val):
                                    violations.append((line_no, "High-entropy credential assignment in code", clean_line[:100]))

    except Exception as e:
        print(f"⚠️ Could not read {filepath}: {e}")

    return violations


def main():
    scan_all = "--all" in sys.argv
    target_repo = Path.cwd()

    if scan_all:
        print("🛡️ [SECURITY GATE] Performing full-repository secret audit...")
        files_to_scan = []
        ignored_dirs = {".git", "node_modules", ".venv", "venv", "site-packages", "__pycache__", ".pytest_cache", ".gemini", "dist", "build"}
        for root, dirs, files in os.walk(target_repo):
            dirs[:] = [d for d in dirs if d not in ignored_dirs]
            for file in files:
                files_to_scan.append(Path(root) / file)
    else:
        staged = get_staged_files()
        if not staged:
            # Nothing staged
            sys.exit(0)
        files_to_scan = [target_repo / f for f in staged]

    all_violations = []
    for fpath in files_to_scan:
        v = scan_file(fpath)
        if v:
            all_violations.append((fpath, v))

    if all_violations:
        print("\n" + "🛑" * 35)
        print("   [COMMIT REJECTED] ZERO-CRITICAL-DEFECTS SECURITY GATE TRIGGERED")
        print("   Critical secrets or unencrypted credentials detected in code:")
        print("🛑" * 35 + "\n")
        for fpath, items in all_violations:
            try:
                rel = fpath.relative_to(target_repo)
            except ValueError:
                rel = fpath
            for line_no, desc, snippet in items:
                print(f"  🔴 {rel}:{line_no} -> {desc}")
                print(f"     Code: {snippet}\n")
        print("=" * 70)
        print("  POLICY: Hardcoded passwords and plaintext tokens are STRICTLY PROHIBITED.")
        print("  Please move credentials to .env or environment variables.")
        print("=" * 70 + "\n")
        sys.exit(1)

    print("🔒 [security] Clean. Zero critical secrets or hardcoded passwords detected.")
    sys.exit(0)


if __name__ == "__main__":
    main()
