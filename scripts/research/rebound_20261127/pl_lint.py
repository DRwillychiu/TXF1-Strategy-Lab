"""PowerLanguage 交付前檢查：貼進 MC 前先抓「保留字被拿來當變數名」這類編譯錯誤。
執行：python -I -X utf8 scripts/research/rebound_20261127/pl_lint.py scripts/research/rebound_20261127/Hammer_Long_v0.0.4.txt
預期最後一行：PL_LINT 通過（0 個問題）
檢查項目：
1. 純 ASCII。
2. Inputs／Variables／Arrays 宣告的名稱，不可以是 PowerLanguage 關鍵字（pl_keywords_mc9.txt，取自本機 MC9 說明檔索引）
   或本機 MC 已有的函數名稱（StudyServer\Studies\SrcEl\Functions）。
3. 程式用到的每個識別字，必須是宣告過的名稱、關鍵字或函數。
4. 名稱不重複宣告；begin/end、括號、方括號、註解大括號成對。
這是靜態檢查，不能取代 MC 實際編譯。
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
src_path = Path(sys.argv[1])
raw = src_path.read_bytes()
problems = []
if any(b > 127 for b in raw):
    problems.append("有非 ASCII 字元")
src = raw.decode("ascii", "replace")
kw = {x.strip().lower() for x in (HERE / "pl_keywords_mc9.txt").read_text(encoding="utf-8").splitlines() if x.strip()}
kw |= {"data1", "data2", "data3", "data4", "data5"}
fdir = Path("C:/ProgramData/TS Support/MultiCharts64/StudyServer/Studies/SrcEl/Functions")
funcs = {p.stem[2:].lower() for p in fdir.glob("f_*.elf")} if fdir.exists() else set()
if not funcs:
    print("注意：找不到本機 MC 函數資料夾，第 2 項只比對關鍵字")
# 說明檔沒列、但本機其他已編譯程式直接拿來用的內建名稱（Value1、Range、Average…）
hidden = set()
if fdir.exists():
    for d in ("Strategies", "Indicators", "Functions"):
        for q in (fdir.parent / d).glob("*.el*"):
            if q.resolve() == src_path.resolve():
                continue
            t = re.sub(r"\{.*?\}", " ", q.read_text(encoding="latin-1"), flags=re.S)
            t = re.sub(r"//.*", " ", t)
            t = re.sub(r'"[^"]*"', '""', t)
            own = set()
            for sec in re.finditer(r"\b(Inputs?|Variables?|Vars?|Arrays?)\s*:(.*?);", t, flags=re.S | re.I):
                own |= {n.lower() for n in re.findall(r"([A-Za-z_][A-Za-z_0-9]*)\s*[\(\[]", sec.group(2))}
            hidden |= {i.lower() for i in re.findall(r"[A-Za-z_][A-Za-z_0-9]*", t)} - own
    hidden -= kw | funcs

if src.count("{") != src.count("}"):
    problems.append("註解大括號不成對")
body = re.sub(r"\{.*?\}", " ", src, flags=re.S)
body = re.sub(r"//[^\n]*", " ", body)
code = re.sub(r'"[^"]*"', '""', body)
for a, b in (("(", ")"), ("[", "]")):
    if code.count(a) != code.count(b):
        problems.append(f"{a}{b} 不成對：{code.count(a)} vs {code.count(b)}")
nb = len(re.findall(r"\bbegin\b", code, flags=re.I))
ne = len(re.findall(r"\bend\b", code, flags=re.I))
if nb != ne:
    problems.append(f"begin {nb} 個、end {ne} 個")

names = []
for sec in re.finditer(r"\b(Inputs?|Variables?|Vars?|Arrays?)\s*:(.*?);", code, flags=re.S | re.I):
    names += re.findall(r"([A-Za-z_][A-Za-z_0-9]*)\s*[\(\[]", sec.group(2))
low = [n.lower() for n in names]
for n in names:
    if n.lower() in kw:
        problems.append(f"名稱 {n} 是 PowerLanguage 關鍵字")
    if n.lower() in funcs:
        problems.append(f"名稱 {n} 和 MC 函數同名")
    if n.lower() in hidden:
        problems.append(f"名稱 {n} 在本機其他程式被當成內建名稱使用，可能是保留字")
    if low.count(n.lower()) > 1:
        problems.append(f"名稱 {n} 重複宣告")
declared = set(low)
for ident in sorted(set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*", code))):
    i = ident.lower()
    if i not in declared and i not in kw and i not in funcs and i not in hidden:
        problems.append(f"識別字 {ident} 沒有宣告，也不是關鍵字或函數")
onames = re.findall(r'(?:Buy|Sell|SellShort|BuyToCover)\s*\(\s*"([^"]+)"', body, flags=re.I)
for n in sorted(set(onames)):
    if onames.count(n) > 1:
        problems.append(f"委託名稱 {n} 用了 {onames.count(n)} 次（MC 執行時會報錯，每個名稱只能出現在一行）")
problems = sorted(set(problems))
print(f"檔案：{src_path.name}｜宣告名稱 {len(names)} 個｜關鍵字表 {len(kw)} 個｜本機函數 {len(funcs)} 個｜其他內建名稱 {len(hidden)} 個")
for p in problems:
    print("問題：", p)
print(f"PL_LINT {'通過' if not problems else '不通過'}（{len(problems)} 個問題）")
sys.exit(1 if problems else 0)
