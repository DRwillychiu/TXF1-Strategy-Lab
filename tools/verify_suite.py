"""One gate list for this repo.

verify.bat, .githooks/pre-commit, .claude/hooks/stop_verify.py, and the
GitHub Actions job on windows-latest all call this file. Do not copy the
list anywhere else.

  python tools/verify_suite.py
  python tools/verify_suite.py <report.xlsx> <baseline.json>

Exit 0 only when every gate exits 0. The second form adds the G3 baseline
compare after the default gates. Standard library only.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (name, args after the interpreter). Order matches the old verify.bat,
# then the two checks the pre-commit hook was already supposed to run.
GATES = [
    ("G0 docs", ["tools/verify_docs.py", "."]),
    ("G0b versions", ["tools/verify_versions.py", "."]),
    ("G1 static", ["tools/verify_static.py", "strategies/live"]),
    ("order names", ["tools/check_order_names.py", "strategies/live"]),
    ("PLA ASCII", ["scripts/verify_pla_ascii.py", "--strict"]),
    ("settlement flat", ["scripts/verify_settlement_flat.py", "--strict"]),
    ("unit tests", ["-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]),
]


def gates_for(argv):
    """Default gates, plus G3 when two report paths are given. None = bad usage."""
    if not argv:
        return list(GATES)
    if len(argv) != 2:
        return None
    return list(GATES) + [("G3 baseline", ["tools/verify_baseline.py", argv[0], argv[1]])]


def command(args):
    return [sys.executable, *args]


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    gates = gates_for(argv)
    if gates is None:
        print("usage: python tools/verify_suite.py [report.xlsx baseline.json]")
        return 2
    try:
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    except Exception:
        pass
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    for name, args in gates:
        print(f"\n==== {name} ====", flush=True)
        result = subprocess.run(command(args), cwd=ROOT, env=env)
        if result.returncode != 0:
            print(f"\nFAILED - {name}")
            print("FAILED - STOP. Do not commit.")
            return 1
    print("\nALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
