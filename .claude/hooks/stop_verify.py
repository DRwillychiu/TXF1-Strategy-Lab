"""TXF1 Stop hook: before Claude ends a turn, run tools/verify_suite.py.

The gate list lives in that one file. verify.bat, the pre-commit hook, and
Windows CI call it too. This hook only decides whether to run.

  - nothing changed in the working tree        -> allow
  - this stop already follows a hook block     -> allow (stop_hook_active; avoids loops)
  - the suite fails                            -> exit 2, the tail of its output goes back to Claude
"""
import json
import os
import subprocess
import sys


def run(cmd, env):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


def main():
    data = json.load(sys.stdin)
    if data.get("stop_hook_active"):
        return 0
    os.chdir(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    if not run(["git", "status", "--porcelain"], env).stdout.strip():
        return 0
    result = run([sys.executable, "tools/verify_suite.py"], env)
    if result.returncode:
        tail = "\n".join((result.stdout + result.stderr).strip().splitlines()[-25:])
        print(f"收尾檢查沒過：python tools/verify_suite.py\n{tail}\n"
              "修好再收尾；修不好就照實回報「部分完成」與原因。", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
