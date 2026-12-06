"""搶反彈研究資料夾上傳 GitHub 前的準備：單檔 5 MB 以上的檔案只留在筆電、不進 git。

為什麼：push.bat 會 `git add -A` 全部檔案；docs/research/rebound_20261127 有 1 GB 以上、其中 1 個 122.8 MB
（GitHub 單檔上限 100 MB，整次推送會被拒絕）、6 個超過 50 MB（GitHub 警告）。這些大檔都是中間研究輸出或交接壓縮包，
可由 scripts/research/rebound_20261127 的程式＋筆電的 1 分 K 原始資料重算；原始資料本來就不在 git。

做的事（只寫兩個新檔，不動、不刪任何既有檔）：
  1. docs/research/rebound_20261127/.gitignore：逐一列出 5 MB 以上的檔（用路徑，不用萬用字元，之後新增的大檔要重跑本程式）
  2. docs/research/rebound_20261127/LOCAL_ONLY_FILES_20261206.csv：這些檔的路徑、大小、SHA-256（之後可對帳檔案沒被改）
  3. 用 git check-ignore 驗證：清單裡的檔全部被忽略、清單外的檔全部不會被忽略；算出實際會上傳的檔數與大小
執行（約 30 秒，要讀 1 GB 算雜湊）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/rebound_git_prep_20261206.py"
預期最後一行：REBOUND_GIT_PREP 完成：自我檢查 N 項全部通過
"""
import csv
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
SCR = ROOT / "scripts/research/rebound_20261127"
IGN = DOC / ".gitignore"
MAN = DOC / "LOCAL_ONLY_FILES_20261206.csv"
LIMIT = 5 * 1024 * 1024          # 5 MB
GH_HARD = 100 * 1024 * 1024      # GitHub 單檔上限
GH_WARN = 50 * 1024 * 1024       # GitHub 警告線

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("  OK  " if ok else "  NG  ") + name + (f"｜{detail}" if detail else ""))


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def git(*args, stdin=None):
    r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ROOT, input=stdin,
                       capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def mb(x):
    return f"{x / 1024 / 1024:,.1f} MB"


print("REBOUND_GIT_PREP：開始")
rc, out, _ = git("rev-parse", "--show-toplevel")
check("在 TXF1-Strategy-Lab 的 git 裡", rc == 0 and Path(out.strip()).resolve() == ROOT.resolve(), out.strip())

# ---------- 1. 掃描兩個資料夾的所有檔（不含 .gitignore 與清單本身） ----------
files = []
for base in (DOC, SCR):
    for p in base.rglob("*"):
        if p.is_file() and p not in (IGN, MAN):
            files.append(p)
big = sorted([p for p in files if p.stat().st_size >= LIMIT], key=lambda p: p.as_posix())
small = [p for p in files if p.stat().st_size < LIMIT]
big_in_scr = [p for p in big if SCR in p.parents]
check("程式資料夾沒有 5 MB 以上的檔（程式一律上傳）", not big_in_scr, f"{len(big_in_scr)} 個")
over_hard = [p for p in files if p.stat().st_size >= GH_HARD]
check("超過 GitHub 100 MB 上限的檔都在只留本機清單裡", all(p in big for p in over_hard),
      ", ".join(f"{p.name} {mb(p.stat().st_size)}" for p in over_hard))

# ---------- 2. 寫 .gitignore 與清單 ----------
rel = [p.relative_to(DOC).as_posix() for p in big]
for r_ in rel:
    if any(c in r_ for c in "*?[]!#\\") or r_ != r_.strip():
        sys.exit(f"路徑含 .gitignore 特殊字元，需要手動處理：{r_}")
lines = ["# 搶反彈研究：單檔 5 MB 以上只留筆電、不進 git（GitHub 單檔上限 100 MB）。",
         "# 由 scripts/research/rebound_20261127/rebound_git_prep_20261206.py 產生；檔案清單與 SHA-256 見 LOCAL_ONLY_FILES_20261206.csv。",
         "# 這些是中間研究輸出或交接壓縮包，可用同資料夾的程式＋筆電 1 分 K 原始資料重算。新增大檔後重跑該程式。",
         ""] + ["/" + r_ for r_ in rel]
IGN.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
rows = []
for p in big:
    rows.append({"path": p.relative_to(ROOT).as_posix(), "bytes": p.stat().st_size, "sha256": sha(p),
                 "why": "超過 GitHub 100 MB 上限" if p.stat().st_size >= GH_HARD else
                 ("超過 GitHub 50 MB 警告線" if p.stat().st_size >= GH_WARN else "5 MB 以上中間資料")})
with open(MAN, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["path", "bytes", "sha256", "why"])
    w.writeheader()
    w.writerows(rows)

# ---------- 3. 用 git 驗證 ----------
def ignored(paths):
    """回傳 {路徑: 擋掉它的規則來源檔}（git check-ignore -v -z：來源、行號、規則、路徑四欄一組）。"""
    data = "\0".join(p.relative_to(ROOT).as_posix() for p in paths).encode("utf-8") + b"\0"
    rc, out, err = git("check-ignore", "-v", "-z", "--stdin", "--no-index", stdin=data)
    f = out.split("\0")
    return {f[i + 3]: f[i] for i in range(0, len(f) - 3, 4)}, err


ig_big, e1 = ignored(big)
check("清單裡的大檔全部會被 git 忽略，而且是被這份 .gitignore 擋掉",
      len(ig_big) == len(big) and all(v.endswith("rebound_20261127/.gitignore") for v in ig_big.values()),
      f"{len(ig_big)}／{len(big)} {e1.strip()[:80]}")
ig_small, e2 = ignored(small)
mine = [k for k, v in ig_small.items() if v.endswith("rebound_20261127/.gitignore")]
check("清單外的檔（5 MB 以下）沒有被這份 .gitignore 擋掉", not mine, f"被擋 {len(mine)} 個 {e2.strip()[:80]}")
other = sorted(ig_small)
print(f"  （資訊）原本就被專案根目錄規則忽略的小檔 {len(other)} 個，例如：{other[:3]}")
rc, out, _ = git("status", "--porcelain", "-uall", "--", "docs/research/rebound_20261127", "scripts/research/rebound_20261127")
pend = [ln[3:].strip('"') for ln in out.splitlines() if ln]
pend_paths = [ROOT / x for x in pend]
pend_size = sum(p.stat().st_size for p in pend_paths if p.exists())
pend_max = max((p.stat().st_size for p in pend_paths if p.exists()), default=0)
check("git 列出要上傳的檔裡沒有 5 MB 以上", pend_max < LIMIT, f"最大 {mb(pend_max)}")
check("要上傳的檔數＝資料夾檔數 − 只留本機檔數 − 原本就忽略的小檔＋.gitignore＋清單",
      len(pend) == len(files) - len(big) - len(other) + 2,
      f"{len(pend)} ＝ {len(files)} − {len(big)} − {len(other)} ＋ 2")
check("只留本機清單的 SHA-256 每列 64 碼、大小和檔案相同",
      all(len(r["sha256"]) == 64 and (ROOT / r["path"]).stat().st_size == r["bytes"] for r in rows), f"{len(rows)} 列")

tot_all = sum(p.stat().st_size for p in files)
tot_big = sum(p.stat().st_size for p in big)
print(f"兩個資料夾：{len(files)} 個檔、{mb(tot_all)}")
print(f"只留筆電：{len(big)} 個檔、{mb(tot_big)}（其中超過 100 MB {sum(p.stat().st_size >= GH_HARD for p in big)} 個、"
      f"超過 50 MB {sum(p.stat().st_size >= GH_WARN for p in big)} 個）")
print(f"會上傳：{len(pend)} 個檔、{mb(pend_size)}、最大單檔 {mb(pend_max)}")
print(f"輸出：{IGN.relative_to(ROOT).as_posix()}、{MAN.relative_to(ROOT).as_posix()}")
if not all(c[1] for c in CHECKS):
    print(f"REBOUND_GIT_PREP 失敗：{sum(not c[1] for c in CHECKS)} 項沒過")
    sys.exit(1)
print(f"REBOUND_GIT_PREP 完成：自我檢查 {len(CHECKS)} 項全部通過")
