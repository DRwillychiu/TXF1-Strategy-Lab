"""筆電開工前的環境檢查（在工作區根目錄執行）：
  python -I -X utf8 verify_pkg.py
預期最後一行：全部通過（共 7 項）
"""
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / ".cache" / "quotes_merged" / "TXF1_1min_merged_20261125.txt"
SHA = "050a904e7de918f6c016f22f544019cc08b1e4253b97cd9844bb536349165d9d"
SC = ROOT / "scripts" / "research" / "rebound_20261127"
DOC = ROOT / "docs" / "research" / "rebound_20261127"
ok = []


def check(name, cond, info=""):
    ok.append(bool(cond))
    print(("OK   " if cond else "失敗 ") + name + (f"｜{info}" if info else ""), flush=True)


check("Python ≥ 3.10", sys.version_info >= (3, 10), sys.version.split()[0])
try:
    import matplotlib
    import numpy
    import pandas
    check("套件 numpy／pandas／matplotlib", True, f"{numpy.__version__}／{pandas.__version__}／{matplotlib.__version__}")
except Exception as e:  # noqa: BLE001
    check("套件 numpy／pandas／matplotlib", False, str(e))
check("資料夾 scripts、docs、txfcore、ref", all(p.exists() for p in (SC, DOC, ROOT / "txfcore", ROOT / "ref")))
if DATA.exists():
    h = hashlib.sha256()
    with DATA.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    check("1 分 K 資料 sha256", h.hexdigest() == SHA, h.hexdigest()[:16])
else:
    check("1 分 K 資料存在", False, str(DATA))
bad = [p.name for p in SC.glob("*.py") if not (SC / (p.name + ".txt")).exists()
       or (SC / (p.name + ".txt")).read_bytes() != p.read_bytes()]
check("每個 .py 都有一致的 .py.txt", not bad, "不一致：" + "、".join(bad[:8]) if bad else f"{len(list(SC.glob('*.py')))} 支")
sys.path.insert(0, str(SC))
try:
    from step4_backtest import cost_pts
    fee = cost_pts("TMF", 20000, 20000) - 10
    check("成本函式 cost_pts（TMF 手續費＋稅）", abs(fee - 3.2) < 0.3, f"{fee:.2f} 點")
except Exception as e:  # noqa: BLE001
    check("成本函式 cost_pts", False, str(e))
r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(SC / "exam45_prep.py"), str(DOC)], capture_output=True, text=True, encoding="utf-8")
check("重現 45K 粗估（2018–24 筆數 310、多出 8.0）", "筆數 310" in r.stdout and "多出 8.0" in r.stdout, (r.stdout.splitlines() or [r.stderr[-200:]])[0])
print(f"全部通過（共 {len(ok)} 項）" if all(ok) else f"有 {ok.count(False)} 項失敗，先修好再開工")
