"""Run the offline suites. No network, sign-in, or services required."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
env = {k: v for k, v in os.environ.items()
       if k not in {"PYTHONPATH", "PYTHONSAFEPATH", "PYTHONSTARTUP"}}
for suite in ("test_bridge.py", "probe_test.py", "test_coordination.py", "test_reconcile.py",
              "test_scheduling.py", "test_scheduling_integration.py"):
    subprocess.run([sys.executable, "-B", suite], cwd=ROOT, env=env, check=True)
