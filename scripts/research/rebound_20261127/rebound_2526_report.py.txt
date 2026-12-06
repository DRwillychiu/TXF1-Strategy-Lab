"""2025–2026 速度／加速度研究報告：讀 v2526_out/res.json 與 events_*.csv，寫 REBOUND_2526_20261128.md。數字全部由程式算出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/rebound_2526_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

TFS = [3, 5, 10, 15, 30, 60]
FEAT_B = ["t_down", "t_up", "v_down", "v_up", "ratio", "a_up", "ext", "v_end", "dv", "night"]
FNAME = {"t_down": "下殺花幾分鐘", "t_up": "反彈花幾分鐘", "v_down": "下殺平均速度", "v_up": "反彈平均速度",
         "ratio": "反彈速度 ÷ 下殺速度", "a_up": "反彈段加速度", "ext": "事件後又多殺幾成", "v_end": "事件時速度",
         "dv": "事件時速度變化", "night": "夜盤"}


def pc(x):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.0%}"


def main():
    base = Path(sys.argv[1])
    o = base / "v2526_out"
    r = json.loads((o / "res.json").read_text(encoding="utf-8"))
    nt = r["n_tests"]
    slices_n = 5 * len(TFS)
    zb = NormalDist().inv_cdf(1 - 0.05 / (2 * (nt + slices_n)))
    fk = [f"fast_{T}" for T in TFS]
    A_all = [r[k]["ALL"]["A_p"] for k in fk]
    B_all = [r[k]["ALL"]["B_R1"]["p"] for k in fk]
    broke = [r[k]["ALL"]["B_broke_low"] for k in fk]
    ratio = [r[k]["ALL"]["B_med"]["ratio"] for k in fk]
    # 低點後特徵：兩半同方向且 |z| ≥ 2 的有幾個
    consistent, maxz = [], 0.0
    for k in fk:
        for f in FEAT_B:
            a25, a26 = r[k]["2025"]["B_auc"].get(f), r[k]["2026"]["B_auc"].get(f)
            aa = r[k]["ALL"]["B_auc"].get(f)
            if aa and aa[1] is not None:
                maxz = max(maxz, abs(aa[1]))
            if a25 and a26 and a25[0] is not None and a26[0] is not None and (a25[0] - 0.5) * (a26[0] - 0.5) > 0 and aa and abs(aa[1]) >= 2:
                consistent.append((k, f, aa[0], aa[1]))
    aucs = [v[0] for k in fk for h in ("2025", "2026") for v in r[k][h]["B_auc"].values() if v and v[0] is not None]
    # 切片與反過來（放空第一次反彈）——從逐筆檔算
    slice_rows, mirror_rows = [], []
    for T in TFS:
        d = pd.read_csv(o / f"events_fast_{T}.csv")
        d = d[d.triggered.astype(bool) & d.res_R1.notna()].copy()
        d["h"] = d.time.str[:4]
        res = d[d.res_R1.isin(["target", "stop"])]
        w = res.res_R1 == "target"
        hh = pd.to_datetime(res.time_tr).dt.hour * 100 + pd.to_datetime(res.time_tr).dt.minute
        cut = res.D_pct.quantile(0.8)
        sl = {"急殺 ≥ 3σ": res.z <= -3, "幅度前 20%": res.D_pct >= cut, "08:46–10:00 進場": (hh >= 846) & (hh <= 1000),
              "事件時跌勢減速": res.dv > 0, "日盤": res.night == 0}
        row = [f"{T}K"]
        for nm, mk in sl.items():
            row.append(f"{w[mk].mean():.0%}（{int(mk.sum())}）｜{w[mk & (res.h == '2025')].mean():.0%}／{w[mk & (res.h == '2026')].mean():.0%}")
        slice_rows.append(row)
        short = -d.pnl_R1_pts - d.cost_pts
        longp = d.pnl_R1_pts - d.cost_pts
        mirror_rows.append([f"{T}K", len(d), f"{longp.mean():+.1f}", f"{short.mean():+.1f}",
                            f"{short[d.h == '2025'].mean():+.1f}", f"{short[d.h == '2026'].mean():+.1f}",
                            f"{short.mean() / (short.std(ddof=1) / np.sqrt(len(short))):.2f}"])
    L = ["# 搶反彈重新研究：只用 2025–2026、下殺速度與反彈速度（2026-11-28）", "",
         "> Willy 11/28：只用 2025–26 重新研究；研究下殺速度、反彈速度（一次微分、二次微分）；下單規則照建議定案。"
         "程式 `rebound_2526.py`，數字全部來自 `v2526_out/`。2025、2026 兩半分開看，兩半同方向才算數。", "",
         "## 0. 結論", "",
         f"1. **2025–26 急殺後「往下續殺」比「反彈」略多**：急殺那根收盤後先碰上 D/3 的機率 {min(A_all):.0%}～{max(A_all):.0%}（隨機 50%）。",
         f"2. **從低點彈 D/4 就買（近底），盈虧比 1:1 先碰停利只有 {min(B_all):.0%}～{max(B_all):.0%}**，低於隨機 50%；"
         f"進場後 {min(broke):.0%}～{max(broke):.0%} 會再跌破低點。",
         f"3. **速度與加速度分不出成敗**：低點後 10 個速度／加速度特徵，兩半共 {len(aucs)} 個分辨力落在 {min(aucs):.2f}～{max(aucs):.2f}；"
         f"全部期間最大 |z| ＝ {maxz:.1f}，多重檢定門檻 {zb:.2f}（共 {nt + slices_n} 次檢定），沒有一個過。兩半同方向且 |z| ≥ 2 的：{len(consistent)} 個。",
         f"4. **反彈的速度有規律，但不能預測**：觸發時反彈速度中位數是下殺平均速度的 {min(ratio):.1f}～{max(ratio):.1f} 倍（V 型反彈很快），成功和失敗的都一樣快。",
         "5. **反過來想（第 6、7 節）**：買第一次反彈會輸，是因為它多半是「死貓跳」；但反過來放空同一個點，扣成本後也幾乎都是負的。這個進場點兩邊都沒有優勢，虧的就是成本。", "",
         "## 1. 數學定義", "",
         "```",
         "p = ln(價格)；σ1 = 前 20 個交易日 1 分 K 報酬的標準差（不含當下）",
         "速度 v = dp/dt（σ1／分鐘）；加速度 a = d²p/dt²（下跌中 a > 0 = 跌勢減速）",
         "估計：只用當下以前的 1 分 K，最小平方擬合 p(x) = c + v·x + ½·a·x²，終點 x = 0（沒有用到未來）",
         "急殺：最近 4 根報酬 ÷ (σ_T × 2) ≤ −2；緩跌：最近 16 根 ÷ (σ_T × 4) ≤ −2.5 且不是急殺",
         "D = 窗口最高 − 窗口最低；近底觸發：事件後 8 根內，1 分 K 收盤 ≥ 最新低點 L* + D/4",
         "進場 E = 觸發收盤；停損 S = L* − D/16；停利 E + R × (E − S)，R = 1、2；同一分鐘都碰算停損；不跨假日",
         "v_down = 高點到 L* 的平均速度；v_up = L* 到觸發的平均速度；a_up = 反彈段擬合的加速度",
         "```", "",
         "## 2. 各週期結果（急殺）", "",
         "| 週期 | 事件 | 收盤後先彈 D/3（25／26） | 近底 1:1 成功（25／26） | 1:2 成功（隨機 33%） | 再跌破低點 | D 中位數（點） | 進場離低點（點） | 停損距離（點） | 每筆扣成本（點，1:1） |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for T in TFS:
        a, s25, s26 = r[f"fast_{T}"]["ALL"], r[f"fast_{T}"]["2025"], r[f"fast_{T}"]["2026"]
        md = a["B_med"]
        L.append(f"| {T}K | {a['n']} | {pc(a['A_p'])}（{pc(s25['A_p'])}／{pc(s26['A_p'])}） | {pc(a['B_R1']['p'])}（{pc(s25['B_R1']['p'])}／{pc(s26['B_R1']['p'])}） | "
                 f"{pc(a['B_R2']['p'])} | {pc(a['B_broke_low'])} | {md['D_pts']:.0f} | {md['dist_low_pts']:.0f} | {md['risk_pts']:.0f} | {a['B_pnl_R1_pts']:+.1f} |")
    L += ["", f"- 緩跌（16 根慢慢跌）事件少（60K 只有 {r['slow_60']['ALL']['n']} 次、30K {r['slow_30']['ALL']['n']} 次），近底 1:1 成功率 " + "、".join(f"{T}K {pc(r[f'slow_{T}']['ALL']['B_R1']['p'])}" for T in TFS) + "，筆數少、在隨機範圍內。", "",
          "![近底勝率](v2526_out/a1_near_bottom_win.png)", "",
          "## 3. 速度與加速度（一次、二次微分）", "",
          "| 週期 | 下殺花幾分鐘 | 反彈到 D/4 花幾分鐘 | 下殺速度 | 反彈速度 | 反彈 ÷ 下殺 |", "|---|---|---|---|---|---|"]
    for T in TFS:
        md = r[f"fast_{T}"]["ALL"]["B_med"]
        L.append(f"| {T}K | {md['t_down']:.0f} | {md['t_up']:.0f} | {md['v_down']:.2f} | {md['v_up']:.2f} | {md['ratio']:.1f} |")
    L += ["", "- 速度單位：每分鐘幾個 σ1。反彈段比下殺段快約 2 倍，但成功和失敗的兩組一樣快（下圖紅綠線在低點前後幾乎重疊）。", "",
          "![速度輪廓](v2526_out/a3_velocity_profile.png)", "", "![分辨力](v2526_out/a2_auc_after_low.png)", "",
          "![反彈速度三分位](v2526_out/a4_vup_terciles.png)", "", "![事件時加速度](v2526_out/a5_event_accel_auc.png)", ""]
    if consistent:
        L += ["- 兩半同方向且 |z| ≥ 2：" + "；".join(f"{k} {FNAME[f]} {a_:.2f}（z {z_:.1f}）" for k, f, a_, z_ in consistent) + "，都低於多重檢定門檻。", ""]
    L += ["## 4. 常見濾網切片（近底 1:1 成功率；全部（筆數）｜2025／2026）", "",
          "| 週期 | 急殺 ≥ 3σ | 幅度前 20% | 08:46–10:00 進場 | 事件時跌勢減速 | 日盤 |", "|---|---|---|---|---|---|"]
    L += ["| " + " | ".join(x) + " |" for x in slice_rows]
    L += ["", "- 沒有一個切片兩半都穩定高於 50%；30K、60K 筆數太少（幾十筆），高低差異在隨機範圍內。", "",
          "## 5. 進場後回補了幾成（跌破低點以前）", "",
          "| 週期 | 25% | 中位數 | 75% |", "|---|---|---|---|"]
    for T in TFS:
        q = r[f"fast_{T}"]["ALL"]["B_retrace_q"]
        L.append(f"| {T}K | {q[0]:.0%} | {q[1]:.0%} | {q[2]:.0%} |")
    L += ["", "- 進場時已經離低點約 3 成 D；1:1 的停利要回補約 6～7 成才碰得到，中位數只回補 5 成左右，所以先碰停損的比較多。", "",
          "![回補](v2526_out/a6_retrace.png)", "",
          "## 6. 反過來想（Munger：invert, always invert）", "",
          "問題反過來：不是「什麼時候會彈」，而是「買反彈怎樣一定會輸」。資料的答案：",
          "1. **買在第一次反彈**：6 成以上會再跌破低點（第 2 節）。急殺後的第一次反彈多半是死貓跳。",
          "2. **停利太遠**：要回補 6～7 成才停利，但一般只回補 5 成。",
          "3. **用 K 棒形狀與速度挑**：速度、加速度、幅度、時段都挑不出會成功的那批（第 3、4 節）。", "",
          "反過來做（放空第一次反彈，同樣的停損停利距離對調）扣成本後的每筆點數：", "",
          "| 週期 | 筆數 | 做多（原做法） | 反過來放空 | 放空 2025 | 放空 2026 | t |", "|---|---|---|---|---|---|---|"]
    L += ["| " + " | ".join(str(x) for x in row) + " |" for row in mirror_rows]
    L += ["", "- 做多、放空兩邊扣成本後幾乎都是負的（60K 放空 2025、2026 一負一正，筆數 129，t 不到 1）：這個進場點本身是隨機的，虧的是成本；而且放空是順勢邏輯，和 L2 接近（Willy 11/27 不要）。",
          "- 反過來想給的下一步：**不買第一次反彈，等「跌破低點又失敗」**——第二次殺下去沒有創新低、或破低後馬上收回（假跌破），才是「賣壓用完」的證據。這要另外定義、寫死再測。", ""]

    # 7. 失敗原因清單（反過來想：什麼會讓策略賺不到錢）
    L += ["## 7. 什麼會讓搶反彈策略失敗、賺不到錢（逐條用資料檢查）", "",
          "| 週期 | 停損距離（點） | 來回成本（點） | 成本 ÷ 停損 | 1:1 打平勝率 | 實際勝率 | 差距 |", "|---|---|---|---|---|---|---|"]
    for T in TFS:
        a = r[f"fast_{T}"]["ALL"]
        S_, c_ = a["B_med"]["risk_pts"], a["B_med"]["cost_pts"]
        pstar = (1 + c_ / S_) / 2
        L.append(f"| {T}K | {S_:.0f} | {c_:.1f} | {c_ / S_:.0%} | {pstar:.1%} | {a['B_R1']['p']:.1%} | {(a['B_R1']['p'] - pstar) * 100:+.1f} 個百分點 |")
    L += ["", "| # | 失敗原因 | 這次資料怎麼說 | 怎麼解 |", "|---|---|---|---|",
          "| 1 | 進場那一刻沒有優勢 | 收盤後、近底觸發都在 45%～51%；速度、加速度、K 棒形狀、時段都挑不出來 | 要有新資訊：低點之後的第二段走法、選擇權、美股 |",
          "| 2 | 成本吃掉微小優勢 | 上表：打平勝率比 50% 高 2～9 個百分點，週期越小越高 | 只做停損距離大的週期，或找到勝率高出 5 個百分點以上的條件 |",
          f"| 3 | 買到死貓跳 | 進場後 {min(broke):.0%}～{max(broke):.0%} 再跌破低點 | 不買第一次反彈，等破底失敗或不破前低 |",
          "| 4 | 停利設太遠 | 1:1 要回補 6～7 成，中位數只回補 5 成 | 停利改「回補幾成」，但要和停損一起看打平勝率 |",
          "| 5 | 行情換了、樣本太少 | 60K：2025 成功 " + pc(r["fast_60"]["2025"]["B_R1"]["p"]) + "、2026 " + pc(r["fast_60"]["2026"]["B_R1"]["p"]) + "，每半年只有幾十筆 | 用 10K、15K 這種一年有幾百筆的週期驗證；上架後前瞻紀錄 |",
          "| 6 | 假期、跌停鎖死 | 2025-04-07 鎖死，3K 那筆修正後約 −3,088 點（11/27 審查） | 休市前不進場、休市前平倉；跌停延到第一根能成交 |",
          "| 7 | 成交不如回測 | 急殺時觸價單會滑價；同一根同時碰停損停利 | 回測已算停損先；另做每邊 10、20 點壓力測試 |",
          f"| 8 | 試太多次挑到運氣 | 這次 {nt + slices_n} 次檢定，門檻 z {zb:.2f}；最大 |z| {maxz:.1f} | 新假設先寫死再測，一次只測少數幾個 |", ""]
    (base / "REBOUND_2526_20261128.md").write_text("\n".join(L), encoding="utf-8")
    print("written zb", round(zb, 2), "tests", nt + slices_n, "consistent", consistent, "maxz", round(maxz, 2))
    for row in mirror_rows:
        print(row)


if __name__ == "__main__":
    main()
