#!/usr/bin/env python3
"""Run only K8; requires the complete repository worktree."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_k5_k8 import main
if __name__ == "__main__":
    if any(arg.startswith("--scenario") or arg.startswith("--only") for arg in sys.argv[1:]):
        raise SystemExit("This entry point is fixed to K8; do not pass --scenario or --only")
    sys.argv.extend(["--scenario", "K8"])
    raise SystemExit(main())
