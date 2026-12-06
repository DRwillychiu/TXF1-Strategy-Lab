"""公開策略第一階段報告：讀 public_out/res.json 與 trades_*.csv，寫 PUBLIC_SCREEN_STEP4_backtest_report_20261128.md 與圖。數字全部由程式算出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/public_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False
NAMES = {"P1": "RSI(2)", "P2": "Double 7s", "P3": "IBS", "P4": "開盤大跌反轉"}


def f(x, d=0):
    return "—" if x is None else f"{x:+,.{d}f}"


def main():
    base = Path(sys.argv[1])
    o = base / "public_out"
    r = json.loads((o / "res.json").read_text(encoding="utf-8"))
    S = r["strategies"]
    passed = [k for k in S if S[k]["verdict"]["pass"]]
    fig, ax = plt.subplots(figsize=(10, 4.5))
    pct = {}
    for k in S:
        d = pd.read_csv(o / f"trades_{k}.csv")
        ax.plot(pd.to_datetime(d.exit_time), (d.pnl * 10).cumsum(), label=f"{k} {NAMES[k]}（{len(d)} 筆）")
        d["pct"] = d.gross / d.entry_raw * 100
        pct[k] = d.groupby("year").pct.mean().to_dict()
    ax.axhline(0, color="k", lw=0.8)
    ax.set_ylabel("累計損益（微台 1 口，元）")
    ax.set_title("公開策略第一階段：累計損益（扣滑價、手續費、換倉成本）")
    ax.legend()
    fig.tight_layout(); fig.savefig(o / "g1_equity.png", dpi=130); plt.close(fig)
    p1 = S["P1"]
    L = ["# 網路公開策略篩選　第一階段回測報告（2026-11-28）", "",
         f"> 照 `PUBLIC_SCREEN_STEP4_criteria_LOCKED_20261128_1259.md` 執行，啟動時核對 SHA（`{r['lock_sha256'][:12]}…`）相符。程式 `public_screen.py`，數字來自 `public_out/`。"
         "損益是微台 1 口的「原始點數」（1 點＝10 元），已扣滑價、手續費、期交稅、換倉成本。", "",
         "## 0. 判定", "",
         f"**{'、'.join(f'{k} {NAMES[k]}' for k in passed) if passed else '沒有'}通過第一階段；其他不通過。**（獨立審查結果見第 5 節）", "",
         "| 策略 | 筆數 | 每筆（點） | t | 2025–26 筆數／每筆 | 勝率（95% 下限） | 打平勝率 | 隨機中位數／95% | 滑價 10 點 | 最大單筆虧損 | 最大回撤（點） | 判定 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, s in S.items():
        L.append(f"| {k} {NAMES[k]} | {s['n']} | {f(s['mean'])} | {s['t']:.2f} | {s['recent']['n']}／{f(s['recent']['mean'])} | "
                 f"{s['win']:.0%}（{s['win_lo95']:.0%}） | {s['breakeven_win']:.0%} | {f(s['rand']['median'])}／{f(s['rand']['p95'])} | "
                 f"{f(s['stress10']['mean'])} | {f(s['worst'])} | {s['mdd']:,.0f} | {'通過' if s['verdict']['pass'] else '不通過'} |")
    L += ["", "| 策略 | 寫死標準逐條 |", "|---|---|"]
    L += [f"| {k} | {'；'.join(s['verdict']['why'])} |" for k, s in S.items()]
    L += ["", "- **打平勝率**＝平均虧損 ÷（平均獲利 ＋ 平均虧損）；勝率的 95% 下限要高於它，才算有進場優勢。", "",
          "![累計損益](public_out/g1_equity.png)", "",
          "## 1. 逐年（每筆點數；括號＝筆數；下一列＝每筆報酬 %）", "",
          "| 策略 | " + " | ".join(str(y) for y in range(2018, 2027)) + " |", "|---|" + "---|" * 9]
    for k, s in S.items():
        by = s["by_year"]
        L.append(f"| {k} | " + " | ".join(f"{f(by[str(y)]['mean'])}（{by[str(y)]['n']}）" if str(y) in by else "—" for y in range(2018, 2027)) + " |")
        L.append(f"| {k} % | " + " | ".join(f"{pct[k][y]:+.2f}%" if y in pct[k] else "—" for y in range(2018, 2027)) + " |")
    L += ["", "- 點數會隨指數水準放大（2018 年約 1 萬點、2026 年 4 萬點以上），所以逐年要看 % 那一列。", "",
          "## 2. P1 RSI(2) 的風險（事前驗屍必查）", "",
          f"- **沒有停損**：最大單筆虧損 {f(p1['worst'])} 點（微台約 {abs(p1['worst']) * 10:,.0f} 元），最大回撤 {p1['mdd']:,.0f} 點（約 {p1['mdd'] * 10:,.0f} 元）。",
          f"- 抱過 3 天以上休市的交易 {p1['holiday_cross']} 筆；2020-03 合計 {f(p1['c2020_03'])}、2025-04 合計 {f(p1['c2025_04'])}（200 日線濾網讓崩跌期間不進場）。",
          f"- 含換倉成本每筆 {f(p1['mean'])}，不含 {f(p1['mean_noroll'])}；t {p1['t']:.2f}／{p1['t_noroll']:.2f}。",
          "- 和 L1、L3、L5 同時持倉的比例：待確認（需要 L1、L3、L5 的逐筆紀錄）。", "",
          "## 3. 寫死檔沒寫、程式採用的細節（揭露）", "",
          "1. 損益換回原始點數：調整後價差 ÷（進場那一分鐘 調整後 ÷ 原始）。",
          "2. 日 K 策略持倉跨結算日：每跨一次加一次換倉成本（手續費＋稅＋兩邊滑價）；判定用含換倉成本。",
          "3. P3 連續訊號續抱，不重複進出。",
          "4. 隨機對照：同年、同持有根數（日 K 在隨機交易日開盤進場）；P4 在同年隨機交易日 09:16 進、13:44 出。",
          "5. 原版是「收盤買」，這裡照已定下單規則改成「下一根開盤（15:00）市價」。", "",
          "## 4. 下一步（照寫死檔第 4 節）", "",
          "- 只有通過的策略進第二階段：2018–2024 參數高原、加停損與休市規則、2025–26 樣本外。第二階段標準要另外寫死，請 Willy 確認。", "",
          "## 5. 獨立審查（沒看過實作的子 agent，自己從原始 1 分 K 重寫；程式在 scratchpad `p1review/`）", "",
          "- **判定：「P1 通過第一階段」正確。** 80 筆進出日 80／80 相同；每筆 +236.2 點、t 4.01、勝率 76.2%；2025–26 20 筆每筆 +649.5、t 3.45；隨機 95% +176，P1 勝過 99.2%；滑價 10 點 +225.5（以上為審查者程式的數字）。",
          "- 差異只在 4 筆結算日出場（審查者用 13:30 結算價，本程式用下一口開盤再扣換倉），每筆約 20 點，不影響結論；換月用加法、倍數或不還原，結果都一樣成立。",
          "- 沒有前視：訊號用 13:45 收盤，15:01 才進場；均線、RSI 只用到當天。",
          "- 不只是多頭：扣掉同年、同持有天數的平均多單（每筆 +38 點）後，超額每筆 +198、t 3.25；2025–26 超額 +587、t 2.95。",
          "- **三個限制**：",
          "  1. 用點數會灌高近年（2026 年占總損益 53%）。改用報酬率：2018–24 每筆 +0.55%、t 2.49；扣掉多頭後 2018–24 超額 t 1.94，單看這段不到 2.24。",
          "  2. 主要靠 2024–26 撐起來；2018–2023 偏弱或接近 0。",
          "  3. 沒有停損：最差一筆 −1,520 點（2026-10-13 進場），最近兩筆都是大賠。",
          "- 審查建議：第二階段改用報酬率或固定風險當單位；一定要加停損重測。", ""]
    (base / "PUBLIC_SCREEN_STEP4_backtest_report_20261128.md").write_text("\n".join(L), encoding="utf-8")
    print("written", passed)


if __name__ == "__main__":
    main()
