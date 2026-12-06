"""實盤機健康檢查（tools/live_health/live_health_check.ps1）只能讀，不能改設定。

掃描原始碼：出現改設定、重開機、停程式、排程、上傳、刪檔的指令就失敗；
powercfg 只准 /query，w32tm 只准 /stripchart。Windows 上另外用 PowerShell 解析器確認沒有語法錯誤。
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PS1 = ROOT / "tools/live_health/live_health_check.ps1"

FORBIDDEN = [
    r"Set-ItemProperty", r"New-ItemProperty", r"Remove-ItemProperty", r"Remove-Item\b", r"New-Item\b",
    r"Set-Service", r"Stop-Service", r"Start-Service", r"Restart-Service",
    r"Restart-Computer", r"Stop-Computer", r"\bshutdown\b", r"Stop-Process", r"Start-Process",
    r"Register-ScheduledTask", r"\bschtasks\b", r"\breg(\.exe)?\s+(add|delete|import)",
    r"Set-ExecutionPolicy", r"Invoke-WebRequest", r"Invoke-RestMethod", r"\bcurl\b", r"\bwget\b",
    r"Set-Date", r"\bnetsh\b", r"Disable-\w+", r"Enable-\w+", r"Suspend-\w+",
    r"\.Send\(", r"\.Write\(", r"LoginDirect",
]


def code():
    return "\n".join(line.split("#", 1)[0] for line in PS1.read_text(encoding="utf-8-sig").splitlines())


def test_no_writes_or_changes():
    src = code()
    hits = [p for p in FORBIDDEN if re.search(p, src, re.IGNORECASE)]
    assert hits == [], f"出現會改東西的指令：{hits}"


def test_native_commands_query_only():
    src = code()
    assert all(m == "/query" for m in re.findall(r"powercfg\s+(\S+)", src, re.IGNORECASE))
    assert all(m == "/stripchart" for m in re.findall(r"w32tm\s+(\S+)", src, re.IGNORECASE))


def test_only_writes_its_own_report():
    src = code()
    assert re.findall(r"Out-File", src) == ["Out-File"] and "live_health_" in src


def test_encoding_bom_crlf():
    """Windows PowerShell 5.1 讀中文要 UTF-8 BOM；換行用 CRLF（同 tools/order_monitor）。"""
    b = PS1.read_bytes()
    assert b[:3] == b"\xef\xbb\xbf" and b.count(b"\n") == b.count(b"\r\n")


@pytest.mark.skipif(shutil.which("powershell") is None, reason="需要 Windows PowerShell")
def test_powershell_parses():
    cmd = ("$e=$null; [System.Management.Automation.Language.Parser]::ParseFile('%s',[ref]$null,[ref]$e) | Out-Null; "
           "$e.Count" % str(PS1).replace("'", "''"))
    out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "0", out.stdout + out.stderr
