"""L7_ReboundLong｜Hammer_Long v0.0.12：把 MC 驗證過的保本（BE60）合進主程式，預設開啟（Willy 12/5「保本的優化要塞回去現階段原始程式碼中」）。
來源：Hammer_Long_v0.0.11_BE60.txt（MC 12/5 13:43 已用 BEOn＝true 跑出 72 組、淨利 2,034,400，逐筆同 Python be1_60）。
做法：只改 3 處文字——檔頭說明、BEOn 預設 false → true、一行註解拿掉 research；邏輯一行都不動，所以 v0.0.12 預設＝MC 驗證過的 BEOn＝true。
凍結檔（Hammer_Long_v0.0.11_frozen.txt、hammer_v011_ref.py）與研究版 BE60 不動，開始和結束都驗雜湊。
執行（任何資料夾都可以，幾秒）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_v0012_build.py"
預期最後一行：L7_V0012 完成：…
輸出：Hammer_Long_v0.0.12.txt（純 ASCII、LF）
"""
import difflib
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "Hammer_Long_v0.0.11_BE60.txt"
FROZEN = HERE / "Hammer_Long_v0.0.11_frozen.txt"
REF = HERE / "hammer_v011_ref.py"
OUT = HERE / "Hammer_Long_v0.0.12.txt"
SHA_PREFIX = {SRC: "38137a36", FROZEN: "7352f152", REF: "8a13da44"}
OK = []


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check(name, ok, detail=""):
    OK.append(bool(ok))
    print(("OK  " if ok else "NG  ") + name + (f"：{detail}" if detail != "" else ""), flush=True)
    assert ok, f"檢查不符，停止：{name} {detail}"


for p, pre in SHA_PREFIX.items():
    check(f"開始：{p.name} 雜湊不變", sha(p).startswith(pre), pre)
check("輸出檔原本不存在（不覆蓋）", not OUT.exists(), OUT.name)
raw = SRC.read_bytes()
check("來源是純 ASCII、LF", all(c < 128 for c in raw) and b"\r\n" not in raw)
old = raw.decode("ascii")

EDITS = [
    # 1. 檔頭說明
    ("    Hammer_Long v0.0.11 frozen + research input BEOn (2026-12-04). Research only, not live.\n"
     "    BEOn = false (default): same as v0.0.11 frozen. Other input defaults = the 10 frozen values.\n"
     "    BEOn = true: after the MA half exit (HM_MAHalf) fills above the entry price, the rest\n"
     "    exits next bar at market (HM_BE60) when a 60 min close is at or below the entry price.\n",
     "    Hammer_Long v0.0.12 (2026-12-05) = v0.0.11 frozen + breakeven of the rest (BE60). Not live.\n"
     "    BEOn = true (default): after the MA half exit (HM_MAHalf) fills above the entry price, the rest\n"
     "    exits next bar at market (HM_BE60) when a 60 min close is at or below the entry price.\n"
     "    BEOn = false: same as v0.0.11 frozen. Other input defaults = the 10 frozen values.\n"
     "    MC check 2026-12-05: BEOn true 72 trades net 2034400; BEOn false net 1970000 (= v0.0.11).\n"),
    # 2. 保本預設開
    ("    BEOn(false),".ljust(48) + "{ true = breakeven of the rest, 60 min close check }\n",
     "    BEOn(true),".ljust(48) + "{ true = breakeven of the rest, 60 min close check }\n"),
    # 3. 註解拿掉 research
    ("{ ---------- breakeven research: the MA half exit filled at the open of this bar ---------- }\n",
     "{ ---------- breakeven (BEOn): the MA half exit filled at the open of this bar ---------- }\n"),
]
txt = old
for n, (a, b) in enumerate(EDITS, 1):
    check(f"改動 {n}：原文剛好出現一次", txt.count(a) == 1, txt.count(a))
    txt = txt.replace(a, b)
new_raw = txt.encode("ascii")
OUT.write_bytes(new_raw)
check("輸出純 ASCII、LF 換行", all(c < 128 for c in new_raw) and b"\r\n" not in new_raw, f"{len(new_raw):,} 位元組")

# 和研究版 BE60 逐行比：被改掉的只能是這 5 行（檔頭 3 行〔第 4 行文字相同〕、BEOn 1 行、註解 1 行）
ol, nl = old.splitlines(), txt.splitlines()
ud = list(difflib.unified_diff(ol, nl, SRC.name, OUT.name, n=0, lineterm=""))
removed = [x[1:] for x in ud if x.startswith("-") and not x.startswith("---")]
added = [x[1:] for x in ud if x.startswith("+") and not x.startswith("+++")]
EXP_REMOVED = [
    "    Hammer_Long v0.0.11 frozen + research input BEOn (2026-12-04). Research only, not live.",
    "    BEOn = false (default): same as v0.0.11 frozen. Other input defaults = the 10 frozen values.",
    "    BEOn = true: after the MA half exit (HM_MAHalf) fills above the entry price, the rest",
    "    BEOn(false),".ljust(48) + "{ true = breakeven of the rest, 60 min close check }",
    "{ ---------- breakeven research: the MA half exit filled at the open of this bar ---------- }",
]
check("和 BE60 研究版比：只改這 5 行（檔頭 3、BEOn 1、註解 1）", sorted(removed) == sorted(EXP_REMOVED),
      f"改 {len(removed)} 行、成為 {len(added)} 行")


def logic(lines):
    """去掉 { } 註解與空白後的程式本體（判斷邏輯有沒有動）。"""
    body, depth = [], 0
    for ln in lines:
        out = ""
        for ch in ln:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            elif depth == 0:
                out += ch
        if out.strip():
            body.append(out.rstrip())
    return body


lo, ln_ = logic(ol), logic(nl)
code_diff = [(a, b) for a, b in zip(lo, ln_) if a != b]
check("程式本體只差 BEOn 預設值一行", len(lo) == len(ln_) and code_diff == [("    BEOn(false),", "    BEOn(true),")],
      code_diff)
print("\n### 和 BE60 研究版的差異（- 研究版、+ v0.0.12）")
for x in ud:
    print(x)

# pl_lint
r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(HERE / "pl_lint.py"), str(OUT)], capture_output=True, text=True,
                   encoding="utf-8")
last = (r.stdout.strip().splitlines() or [""])[-1]
check("pl_lint 0 個問題", "PL_LINT 通過" in last, last)

for p, pre in SHA_PREFIX.items():
    check(f"結束：{p.name} 雜湊不變", sha(p).startswith(pre), pre)
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"v0.0.12 SHA {sha(OUT)[:8]}｜{len(new_raw):,} 位元組｜檢查 {len(OK)} 項全過")
print("L7_V0012 完成：輸出", OUT)
