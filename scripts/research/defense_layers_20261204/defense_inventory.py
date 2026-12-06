"""L1-L6 停損防線盤點：用 MC 11/22 報表（唯讀）量化三件事。
  1. 單筆：價格虧損超過「設計停損上限」的次數與金額（跳空、收盤確認出場造成）
  2. 單筆：盤中最大可能虧損（MAE）超過上限、但最後沒賠那麼多的次數（硬上限會砍掉的回神單）
  3. 帳戶：最差 6 週（42 天）平倉損益、持倉時間比例、停損失效時的急跌試算
Usage: python -X utf8 scripts/research/defense_layers_20261204/defense_inventory.py
輸出：docs/ops/defense_layers_20261204/defense_inventory_out.txt（同時印在螢幕）
口徑：
- 報表＝MC 大台 2 口、滑價每口每邊 1,000（限價不計）、手續費 0。
- 微台 2 口淨額＝÷20 再扣期交稅與手續費（同 tools/l6_stopline_check.py）。
- 價格虧損與 MAE 用點數（不含滑價）；換微台＝點 × 10 × 口數。
- 設計停損上限＝min(SL_Pct% × 進場價, SL_Max_Pts)（config/strategies/*_v1.x.toml）。
  實際停損常比上限緊，所以「超過上限」是下限估計。
- L4 一筆進場分兩口出場（TP1），用進場時間＋價格合併成一個部位。
"""
import datetime as dt
import glob
import io
import statistics as st
import sys
import warnings
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/ops/defense_layers_20261204/defense_inventory_out.txt"

REPORTS = {
    "L1": "docs/ops/*_20261122/MC_L1_v1.1.0_report_20261122.xls",
    "L2": "docs/ops/*_20261122/MC_L2_TrendShort_v1.1.0_20261122.xlsx",
    "L3": "docs/ops/*_20261122/MC_L3_v110_20261122.xls",
    "L4": "docs/ops/*_20261122/MC_L4_v1.1.0_20261122.xls",
    "L6": "docs/ops/*_20261122/MC_L6_v1.0.0_20261122.xls",
}
CAPS = {"L1": (0.5, 450), "L2": (1.25, 450), "L3": (0.7, 450), "L4": (0.8, 450), "L6": (1.0, None)}
ACCOUNTS = {"多方帳戶 L1+L3": ["L1", "L3"], "空方帳戶 L2+L4+L6": ["L2", "L4", "L6"]}
ACCT_STOP, WINDOW = 22_500, dt.timedelta(days=42)

FORCED = ("Holiday", "Settlement", "Registry", "Kill", "TailFlat")
CLOSE_MKT = ("_Gap", "BreakExit", "QuickStop", "GoldenCross", "TimeExit", "WeeklyExit", "StructureTP", "TTP", "CR_Time", "ArmRev")
BAR = {"L1": 45, "L2": 60, "L3": 15, "L4": 15, "L6": 5}   # 主圖 K 棒分鐘（報表時間＝K 棒收盤時間）
OVER, OVER_BIG = 1.05, 1.2    # 超過上限 5% 以上才算（排除跳動點進位）；120% 同事前驗屍的早期警報


def session_start(t):
    """t 所在交易時段的開盤時間：日盤 08:45、夜盤 15:00（00:00–05:00 屬前一天夜盤）。"""
    if dt.time(8, 45) < t.time() <= dt.time(13, 45):
        return dt.datetime.combine(t.date(), dt.time(8, 45))
    if t.time() > dt.time(15, 0):
        return dt.datetime.combine(t.date(), dt.time(15, 0))
    return dt.datetime.combine(t.date() - dt.timedelta(days=1), dt.time(15, 0))


def kind(label):
    if any(k in label for k in FORCED):
        return "強制平倉"
    if label == "SX_MA_TimeStop" or label.endswith("_N") or any(k in label for k in CLOSE_MKT):
        return "收盤確認市價"
    if label.startswith(("TL_", "TS_", "CR_", "CL_", "CS_", "SX_")):
        return "盤中停損或限價"
    return "引擎保險(SetStopLoss)"


def load(code):
    path = sorted(glob.glob(str(ROOT / REPORTS[code])))[0]
    with open(path, "rb") as f:
        rows = list(openpyxl.load_workbook(f, read_only=True, data_only=True)["交易明細"].iter_rows(values_only=True))
    pos = {}
    for e, x in zip(rows[3:], rows[4:]):
        if e[0] is None or not str(e[2]).startswith("進入") or x[0] is not None or not str(x[2] or "").startswith("離開") or x[4] is None:
            continue
        d = 1 if "Long" in e[2] else -1
        edt = dt.datetime.combine(e[4].date(), e[5])
        xdt = dt.datetime.combine(x[4].date(), x[5])
        p = pos.setdefault((edt, e[6]), dict(code=code, dir=d, entry_dt=edt, entry_px=e[6], qty=0, pnl=0.0,
                                             pts_qty=0.0, mae_pts=0.0, exit_dt=None, exit_px=None, label=None))
        q = e[7]
        p["qty"] += q
        p["pnl"] += e[8]
        p["pts_qty"] += (x[6] - e[6]) * d * q
        p["mae_pts"] = min(p["mae_pts"], (e[14] or 0) / (q * 200))
        if p["exit_dt"] is None or xdt >= p["exit_dt"]:
            p["exit_dt"], p["exit_px"], p["label"] = xdt, x[6], x[3]
    out = sorted(pos.values(), key=lambda p: p["exit_dt"])
    for p in out:
        lots = p["qty"]
        p["net"] = p["pnl"] / 20 - (p["entry_px"] + p["exit_px"]) * 10 * 0.00002 * lots - 12 * lots * 2
        p["loss_pts"] = p["pts_qty"] / lots
        pct, mx = CAPS[code]
        p["cap"] = min(p["entry_px"] * pct / 100, mx or 1e9)
        p["kind"] = kind(p["label"])
        s0 = session_start(p["exit_dt"])
        p["cross"] = p["entry_dt"] < s0                     # 持倉跨過休市（日夜盤之間、週末、假日）
        p["gap_exit"] = p["cross"] and p["exit_dt"] - s0 <= dt.timedelta(minutes=BAR[code])  # 開盤第一根就出場
    return path, out


def fmt(v):
    return f"{v:,.0f}".replace("-", "−")


def main():
    buf = io.StringIO()

    def say(s=""):
        print(s)
        buf.write(s + "\n")

    say("L1–L6 停損防線盤點（MC 11/22 報表，唯讀；金額＝微台 2 口，已扣稅費）")
    data = {}
    for code in REPORTS:
        path, ps = load(code)
        data[code] = ps
        pct, mx = CAPS[code]
        losers = [p for p in ps if p["net"] < 0]
        worst = min(ps, key=lambda p: p["net"])
        worst_mae = min(ps, key=lambda p: p["mae_pts"])
        over = [p for p in ps if -p["loss_pts"] > OVER * p["cap"]]
        over12 = [p for p in over if -p["loss_pts"] > OVER_BIG * p["cap"]]
        over_gap = [p for p in over if p["gap_exit"]]
        over_amt = sum((-p["loss_pts"] - p["cap"]) * 10 * p["qty"] for p in over)
        mae_over = [p for p in ps if -p["mae_pts"] > OVER * p["cap"]]
        recovered = [p for p in mae_over if -p["loss_pts"] < 0.9 * p["cap"]]
        cross = [p for p in ps if p["cross"]]
        gap_losers = [p for p in ps if p["gap_exit"] and p["net"] < 0]
        loss_by = defaultdict(float)
        for p in losers:
            loss_by[p["kind"]] += p["net"]
        tot_loss = sum(loss_by.values())
        say(f"\n== {code}｜{Path(path).name}｜{ps[0]['entry_dt']:%Y-%m-%d} 到 {ps[-1]['exit_dt']:%Y-%m-%d}｜部位 {len(ps)}、虧損 {len(losers)}")
        say(f"  設計停損上限：min({pct}% × 進場價{', ' + str(mx) + ' 點' if mx else ''})")
        say(f"  最大單筆虧損 {fmt(worst['net'])}（{worst['exit_dt']:%Y-%m-%d}，{worst['label']}，價格 {fmt(worst['loss_pts'])} 點／上限 {fmt(worst['cap'])} 點）"
            f"＝帳戶停單線 22,500 的 {-worst['net'] / ACCT_STOP:.0%}")
        say(f"  虧損中位數 {fmt(st.median(p['net'] for p in losers))}｜最大 MAE {fmt(worst_mae['mae_pts'] * 10 * worst_mae['qty'])}"
            f"（{worst_mae['entry_dt']:%Y-%m-%d}，{fmt(worst_mae['mae_pts'])} 點，最後 {fmt(worst_mae['net'])}）")
        say(f"  價格虧損超過上限 5% 以上：{len(over)} 筆（120% 以上 {len(over12)} 筆；其中開盤跳空出場 {len(over_gap)} 筆），"
            f"超出部分合計 {fmt(-over_amt)}")
        for p in sorted(over, key=lambda p: p["loss_pts"] / p["cap"])[:5]:
            say(f"    {p['entry_dt']:%Y-%m-%d %H:%M} → {p['exit_dt']:%m-%d %H:%M} {p['label']}（{p['kind']}{'，開盤跳空' if p['gap_exit'] else ''}）"
                f" 價格 {fmt(p['loss_pts'])} 點＝上限 {-p['loss_pts'] / p['cap']:.0%}，淨 {fmt(p['net'])}")
        say(f"  盤中 MAE 超過上限 5% 以上：{len(mae_over)} 筆；其中最後虧損不到上限 90%（盤中硬上限會砍掉）{len(recovered)} 筆，"
            f"這些筆最後合計 {fmt(sum(p['net'] for p in recovered))}")
        say(f"  跨休市持倉 {len(cross)} 筆（{len(cross) / len(ps):.0%}）；開盤第一根就出場的虧損單 {len(gap_losers)} 筆，"
            f"合計 {fmt(sum(p['net'] for p in gap_losers))}" + (f"，最大 {fmt(min(p['net'] for p in gap_losers))}" if gap_losers else ""))
        say("  虧損來源（虧損單合計 " + fmt(tot_loss) + "）：" + "、".join(
            f"{k} {v / tot_loss:.0%}" for k, v in sorted(loss_by.items(), key=lambda kv: kv[1])))
        say("  出場標籤：" + "、".join(f"{k} {v}" for k, v in Counter(p["label"] for p in ps).most_common()))

    say("\n== 帳戶層（平倉損益，按出場時間；共同期間＝成員報表都有資料的期間）")
    last_px = max((p for ps in data.values() for p in ps), key=lambda p: p["exit_dt"])
    for name, codes in list(ACCOUNTS.items()) + [("L3 單獨（全期）", ["L3"])]:
        start = max(data[c][0]["entry_dt"] for c in codes)
        ps = sorted((p for c in codes for p in data[c] if p["entry_dt"] >= start), key=lambda p: p["exit_dt"])
        eq = pk = mdd = 0.0
        for p in ps:
            eq += p["net"]; pk = max(pk, eq); mdd = max(mdd, pk - eq)
        worst, wspan, episodes, skip_until = 0.0, None, 0, None
        for i, p in enumerate(ps):
            s = sum(q["net"] for q in ps[i:] if q["exit_dt"] < p["exit_dt"] + WINDOW)
            if s < worst:
                worst, wspan = s, (p["exit_dt"], p["exit_dt"] + WINDOW)
            if s <= -ACCT_STOP and (skip_until is None or p["exit_dt"] >= skip_until):
                episodes += 1
                skip_until = p["exit_dt"] + WINDOW
        iv = sorted((p["entry_dt"], p["exit_dt"]) for p in ps)
        held, cur_s, cur_e = dt.timedelta(0), None, None
        for s_, e_ in iv:
            if cur_e is None or s_ > cur_e:
                if cur_e is not None:
                    held += cur_e - cur_s
                cur_s, cur_e = s_, e_
            else:
                cur_e = max(cur_e, e_)
        held += cur_e - cur_s
        span = ps[-1]["exit_dt"] - start
        cur = mx_n = 0
        both, last = dt.timedelta(0), None
        for t, d in sorted([(p["entry_dt"], 1) for p in ps] + [(p["exit_dt"], -1) for p in ps]):  # 同一時間先出後進
            if last is not None and cur >= 2:
                both += t - last
            cur += d
            mx_n = max(mx_n, cur)
            last = t
        say(f"  {name}｜{start:%Y-%m-%d} 起 {len(ps)} 筆｜淨利 {fmt(eq)}｜平倉最大回撤 {fmt(-mdd)}"
            f"｜最差 42 天 {fmt(worst)}（{wspan[0]:%Y-%m-%d} 起）｜碰 −22,500 的次數 {episodes}"
            f"｜有持倉的時間 {held / span:.0%}、兩支以上同時持倉 {both / span:.1%}（日曆時間）｜最多同時 {mx_n} 支")

    ref = last_px["exit_px"]
    say(f"\n== 設計上限下的同時持倉風險（參考價 {fmt(ref)}，{last_px['exit_dt']:%Y-%m-%d} 報表最後出場價；不含跳空）")
    for name, codes in ACCOUNTS.items():
        parts = [(c, min(ref * CAPS[c][0] / 100, CAPS[c][1] or 1e9) * 10 * 2) for c in codes]
        tot = sum(v for _, v in parts)
        say(f"  {name}：" + "＋".join(f"{c} {fmt(v)}" for c, v in parts) + f"＝{fmt(tot)}"
            f"｜要守住 −22,500，停新進場線最低 ≈ {fmt(-(ACCT_STOP - tot))}（推論）")
    say(f"\n== 停損失效（電腦、網路停住）或開盤跳空時的試算：參考價 {fmt(ref)}")
    for m in (0.03, 0.05, 0.10):
        for lots in (2, 4):
            loss = ref * m * 10 * lots
            say(f"  反向 {m:.0%}（{fmt(ref * m)} 點）× 微台 {lots} 口 ＝ {fmt(-loss)}＝停單線的 {loss / ACCT_STOP:.1f} 倍")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(buf.getvalue(), encoding="utf-8")
    say(f"\n已寫入 {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
