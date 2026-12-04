#!/usr/bin/env python3
"""
scripts/protocol_graph.py - Canonical Root Wrapper for Quant System Protocol Graph
Delegates directly to quant-pwa/scripts/protocol_graph.py with identical CLI arguments.
"""
import sys
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
TARGET_SCRIPT = ROOT_DIR / "quant-pwa" / "scripts" / "protocol_graph.py"

if not TARGET_SCRIPT.exists():
    print(f"[ERROR] Target protocol graph script not found at {TARGET_SCRIPT}", file=sys.stderr)
    sys.exit(1)

cmd = [sys.executable, str(TARGET_SCRIPT)] + sys.argv[1:]
res = subprocess.run(cmd, cwd=str(ROOT_DIR))
sys.exit(res.returncode)
