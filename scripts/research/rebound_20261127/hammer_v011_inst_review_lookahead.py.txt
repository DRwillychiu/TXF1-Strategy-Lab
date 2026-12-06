"""Hammer_Long v0.0.11 機構級盡職審查｜前視實測（擾動未來資料）。
做法：用凍結的 hammer_v011_ref.py（雜湊先核對）＋凍結 10 個參數，跑
  (1) 原始 1 分 K（tag=review/inst_repro）：逐筆要和 hammer_v011/fix/final 完全相同；
  (2) 把切點之後的所有 K 棒「整段倒序」（價格與量都換掉，時間戳不變）的資料（tag=review/inst_perturb_YYYYMMDD）：
      若程式沒有偷看未來，切點之前已出場的逐筆必須完全相同。
只在 scratchpad 寫暫存資料檔；ref 的輸出只寫到 hammer_v011/review/<tag>/（審查允許的唯一例外）。不改任何既有檔案。
執行（在專案根目錄，約 1–2 分鐘）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_inst_review_lookahead.py "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt" "<scratchpad 資料夾>"
預期最後一行：INST_LOOKAHEAD 完成：自我檢查通過；切點前逐筆全部相同＝True
"""
import bisect
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

T0 = time.time()
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DOC = ROOT / "docs/research/rebound_20261127"
OUT = DOC / "inst_review"
RAW = Path(sys.argv[1])
SCR = Path(sys.argv[2])
REF = HERE / "hammer_v011_ref.py"
REF_SHA = "8a13da44c1924af19393dca3663e42f34fb053143b7756e774d909c954e1a15e"
FROZEN = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0,
              WaveLen=5, TrendLen=40, TrendShift=7, TrendMode=4, MinWickPct=0.3, MoveBar=9999)
WARM = pd.Timestamp("2020-01-30 16:01")
CUTS = ["2022-01-01", "2026-07-01"]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run_ref(data, tag):
    assert tag.startswith("review/"), "只准用 review/ 底下的 tag"
    assert sha(REF) == REF_SHA, "ref 雜湊不符，停止"
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), str(data), *[f"{k}={v}" for k, v in FROZEN.items()], f"tag={tag}"],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-800:]
    return pd.read_csv(DOC / "hammer_v011" / tag / "trades.csv", parse_dates=["entry_time", "exit_time"])


base = pd.read_csv(DOC / "hammer_v011/fix/final/trades.csv", parse_dates=["entry_time", "exit_time"])

# (1) 原始資料重跑＋自我檢查（72 組、9,850 點、1,970,000 元）
rep = run_ref(RAW, "review/inst_repro")
mc_like = rep[(rep.entry_time >= "2020-01-01") & (rep.entry_time != WARM)]
xl = pd.read_excel(DOC / "mc_reports/20261203_2153_v0.0.11_frozen_72trades.xls", sheet_name="交易明細", header=None).iloc[3:]
mc_money = sum(float(r[8]) for r in xl.itertuples(index=False) if isinstance(r[2], str) and r[2].startswith("進入"))
SELF = {"重跑逐筆＝凍結逐筆（78 組，每一欄）": rep.equals(base),
        "2020 起（拿掉暖機）72 組、9,850 點": len(mc_like) == 72 and abs(mc_like.net_pts.sum() - 9850) < 1e-9,
        "MC 報表 1,970,000 元": abs(mc_money - 1_970_000) < 1e-6}
for k, v in SELF.items():
    print(("通過｜" if v else "不通過｜") + "自我檢查：" + k)
assert all(SELF.values()), "自我檢查失敗，不寫任何輸出檔"

# (2) 擾動未來：切點後整段倒序
lines = RAW.read_text(encoding="utf-8", errors="strict").splitlines()
head, body = lines[0], lines[1:]
ymd = [tuple(map(int, ln.split(",", 1)[0].split("/"))) for ln in body]
rows = []
for cut in CUTS:
    cut_ts = pd.Timestamp(cut)
    k = bisect.bisect_left(ymd, (cut_ts.year, cut_ts.month, cut_ts.day))
    post = [ln.split(",") for ln in body[k:]]
    vals = [p[2:] for p in post][::-1]                       # 價格與量倒序，日期時間不動
    new_post = [",".join(p[:2] + v) for p, v in zip(post, vals)]
    SCR.mkdir(parents=True, exist_ok=True)
    fpath = SCR / f"TXF1_perturb_{cut.replace('-', '')}.txt"
    fpath.write_text("\n".join([head] + body[:k] + new_post) + "\n", encoding="utf-8")
    pt = run_ref(fpath, f"review/inst_perturb_{cut.replace('-', '')}")
    a = base[base.exit_time < cut_ts].reset_index(drop=True)
    b = pt[pt.exit_time < cut_ts].reset_index(drop=True)
    same = a.equals(b)
    rows.append(dict(切點=cut, 切點後K棒數=len(post), 切點前已出場_凍結=len(a), 切點前已出場_擾動後=len(b), 完全相同=same,
                     切點後逐筆_凍結=int((base.exit_time >= cut_ts).sum()), 切點後逐筆_擾動後=int((pt.exit_time >= cut_ts).sum())))
    fpath.unlink()
    print(rows[-1])
res = pd.DataFrame(rows)
res.to_csv(OUT / "A2_lookahead_perturb.csv", index=False, encoding="utf-8-sig")
(OUT / "RESULTS_lookahead.json").write_text(json.dumps(dict(self_check=SELF, rows=rows, runtime_sec=time.time() - T0, ref_sha=sha(REF)),
                                                       ensure_ascii=False, indent=1, default=str), encoding="utf-8")
shutil.copyfile(__file__, str(__file__) + ".txt")
ok = bool(res.完全相同.all())
print(f"執行時間 {time.time() - T0:.1f} 秒")
print(f"INST_LOOKAHEAD 完成：自我檢查通過；切點前逐筆全部相同＝{ok}")
