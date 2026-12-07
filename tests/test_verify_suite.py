"""The verify gate is one list, and Windows CI runs that list.

2026-12-07: verify.bat, the stop hook, and .githooks/pre-commit each had
their own copy. The hook then called exit 0 before G0 and G1, so those
lines never ran.
"""
import importlib.util
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_suite():
    spec = importlib.util.spec_from_file_location("verify_suite", ROOT / "tools" / "verify_suite.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_default_gates_are_the_known_list():
    suite = load_suite()
    assert suite.gates_for([]) == [
        ("G0 docs", ["tools/verify_docs.py", "."]),
        ("G0b versions", ["tools/verify_versions.py", "."]),
        ("G1 static", ["tools/verify_static.py", "strategies/live"]),
        ("order names", ["tools/check_order_names.py", "strategies/live"]),
        ("PLA ASCII", ["scripts/verify_pla_ascii.py", "--strict"]),
        ("settlement flat", ["scripts/verify_settlement_flat.py", "--strict"]),
        ("unit tests", ["-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]),
    ]
    assert suite.gates_for(["only-one"]) is None
    g3 = suite.gates_for(["report.xlsx", "baseline.json"])
    assert g3[-1] == ("G3 baseline", ["tools/verify_baseline.py", "report.xlsx", "baseline.json"])
    assert len(g3) == len(suite.GATES) + 1


def test_entry_points_call_one_suite():
    """Every entry point names the suite and does not keep a second check list."""
    files = {
        ROOT / "verify.bat": "tools\\verify_suite.py",
        ROOT / ".githooks/pre-commit": "tools/verify_suite.py",
        ROOT / ".claude/hooks/stop_verify.py": "tools/verify_suite.py",
        ROOT / ".github/workflows/verify.yml": "tools/verify_suite.py",
    }
    for path, needle in files.items():
        text = path.read_text(encoding="utf-8")
        assert needle in text, path.name
        assert "verify_docs.py" not in text, path.name
        assert "verify_static.py" not in text, path.name


def test_precommit_cannot_skip_gates_after_exit():
    text = (ROOT / ".githooks/pre-commit").read_text(encoding="utf-8")
    code = "\n".join(line for line in text.splitlines() if line.strip() and not line.strip().startswith("#"))
    assert "exit 0" not in code
    assert not text.startswith("\ufeff")
    assert b"\r\n" not in (ROOT / ".githooks/pre-commit").read_bytes()


def test_windows_ci_runs_the_suite_on_windows():
    text = (ROOT / ".github/workflows/verify.yml").read_text(encoding="utf-8")
    assert "runs-on: windows-latest" in text
    assert "python tools/verify_suite.py" in text
    assert 'python-version: "3.11"' in text
    assert "ubuntu-latest" not in text


def test_requirements_declare_what_the_suite_imports():
    text = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    for name in ("pytest", "numpy", "openpyxl"):
        assert name in text


def test_ps1_line_endings_are_forced():
    text = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "tools/**/*.ps1 text eol=crlf" in text


def test_no_secret_paths_tracked():
    out = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True)
    bad = []
    for line in out.splitlines():
        name = line.replace("\\", "/").lower()
        base = name.rsplit("/", 1)[-1]
        if base == ".env" or (base.startswith(".env.") and base != ".env.example"):
            bad.append(line)
        if base.endswith((".pfx", ".p12")) or "credential" in base or name.startswith("config/broker_"):
            bad.append(line)
    assert bad == []
