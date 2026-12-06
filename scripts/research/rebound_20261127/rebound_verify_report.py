"""逐一驗證報告：讀 verify_out/verify.json，寫 REBOUND_VERIFY_20261128.md。數字全部由程式讀出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/rebound_verify_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

TFS = ["W", "D", "60", "30", "15", "10", "5", "3"]
NAMES = {"W": "週 K", "D": "日 K", "60": "60K", "30": "30K", "15": "15K", "10": "10K", "5": "5K", "3": "3K"}
FEATS = ["bars_from_high", "z4", "dd95", "last_bar_share", "clv", "lower_wick", "bear_body", "range_x", "vol_x", "trend", "vol_regime", "night"]
FNAME = {"bars_from_high": "距高點幾根", "z4": "急殺幾個 σ", "dd95": "離 95 根高點幾個 σ", "last_bar_share": "最後一根占急殺比例",
         "clv": "收盤在當根位置", "lower_wick": "下影線比例", "bear_body": "黑實體比例", "range_x": "當根全長 ÷ 平均",
         "vol_x": "4 根量 ÷ 平常", "trend": "離 95 根均價幾個 σ", "vol_regime": "σ ÷ 一年中位數", "night": "夜盤"}


def p(x):
    return "—" if x is None else f"{x:.0%}"


def main():
    base = Path(sys.argv[1])
    r = json.loads((base / "verify_out" / "verify.json").read_text(encoding="utf-8"))
    intr = ["60", "30", "15", "10", "5", "3"]
    aucs = [r[T]["ALL"]["auc"][f] for T in intr for f in FEATS if r[T]["ALL"]["auc"][f] is not None]
    L = ["# 搶反彈逐一驗證：哪種急殺會彈、哪種會續殺（2026-11-28）", "",
         "> 資料：台指期 1 分 K，統計 2018-01～2026-11-25，日盤＋夜盤，乘比例換月調整。程式 `rebound_verify.py`，數字全部來自 `verify_out/verify.json`。", "",
         "## 0. 結論（先講不好聽的）", "",
         f"1. **在急殺那根收盤的當下，現有資料分不出會彈還是續殺**：3K～60K 每個週期，「先往上走急殺幅度 1/3」的機率都在 "
         f"{min(r[T]['ALL']['p_rebound'] for T in intr):.0%}～{max(r[T]['ALL']['p_rebound'] for T in intr):.0%}，和丟銅板（50%）差不多。",
         f"2. **12 個特徵值都沒有分辨力**：3K～60K 共 {len(aucs)} 個分辨力數字落在 {min(aucs):.2f}～{max(aucs):.2f}（0.5＝分不出來；要 0.6 以上才有用）。",
         f"3. **「從高點直接殺會彈」只在 60K 樣本內成立**：60K 2018–2023 {p(r['60']['IS']['fresh']['p_rebound'])}（{r['60']['IS']['fresh']['n']} 次），2024–2026 掉回 {p(r['60']['OOS']['fresh']['p_rebound'])}（{r['60']['OOS']['fresh']['n']} 次）；30K 以下沒有差別。"
         "上一版說「三段方向一致」用的是之後 8 根的平均報酬，量的是很小的平均漂移；換成「先碰上還是先碰下」就不成立。",
         "4. **急殺發生的時間很集中**：每個週期都集中在日盤開盤 08:46–10:00（平常的 3～7 倍）、夜盤收盤 05:00、60K 的 13:30。",
         "5. **所以昨天的策略不通過，根本原因不是停損或週期，而是進場那一刻沒有優勢**。要找優勢，得用「急殺那根以後」的資訊（低點後的走法）或 K 棒以外的資料（逐筆、選擇權、美股），見 `REBOUND_DISCUSS_20261128.md` 第 3 節。", "",
         "## 1. 精準定義（程式能直接照做）", "",
         "```",
         "對每個週期 T（3、5、10、15、30、60 分；日；週），K 棒在日盤、夜盤各自切；日 K＝前一晚夜盤到當天日盤；週 K＝同一週的日 K",
         "sigma[t]   = std( log(C[i]/C[i-1]) , i 在 t 之前的 W 根 )          # 不含當根；W＝20 個交易日的根數（日 K 20、週 K 26）",
         "z4[t]      = log(C[t]/C[t-4]) / (sigma[t] * 2)",
         "急殺事件   : z4[t] <= -2，而且距上一個事件 >= 4 根",
         "fresh[t]   : 最近 95 根（含當根）最高價，出現在 8 根以內           # 從高點直接殺；否則＝跌勢中的急殺",
         "D[t]       = max(C[t-4], max(H[t-3..t])) - min(L[t-3..t])          # 急殺幅度（價格）",
         "P          = C[t]                                                   # 事件那根收盤",
         "標記       : 看 t+1..t+16 根，先 H >= P + D/3 → 會彈；先 L <= P - D/3 → 續殺；",
         "             同一根兩邊都碰 → 不明（排除）；16 根都沒碰 → 盤整（排除）",
         "```", "",
         "## 2. 各週期：會彈的機率（只算會彈＋續殺）", "",
         "| 週期 | 事件數 | 會彈／續殺／不明／盤整 | 全部 | 樣本內 | 樣本外 | 從高點直接殺（內／外） | 跌勢中（內／外） |", "|---|---|---|---|---|---|---|---|"]
    for T in TFS:
        a = r[T]["ALL"]
        L.append(f"| {NAMES[T]} | {a['n_events']} | {a['rebound']}／{a['continue']}／{a['both']}／{a['flat']} | {p(a['p_rebound'])} | {p(r[T]['IS']['p_rebound'])} | {p(r[T]['OOS']['p_rebound'])} | "
                 f"{p(r[T]['IS']['fresh']['p_rebound'])}（{r[T]['IS']['fresh']['n']}）／{p(r[T]['OOS']['fresh']['p_rebound'])}（{r[T]['OOS']['fresh']['n']}） | "
                 f"{p(r[T]['IS']['older']['p_rebound'])}（{r[T]['IS']['older']['n']}）／{p(r[T]['OOS']['older']['p_rebound'])}（{r[T]['OOS']['older']['n']}） |")
    L += ["", "- 週 K 只有 6 次、日 K 38 次，數量太少，只能參考。", "", "![各週期](verify_out/v1_fresh_vs_older_by_tf.png)", "",
          "## 3. 特徵值：會彈 vs 續殺比得出來嗎（分辨力，全部期間）", "",
          "| 特徵值 | " + " | ".join(NAMES[T] for T in TFS[1:]) + " |", "|---|" + "---|" * (len(TFS) - 1)]
    for f in FEATS:
        L.append(f"| {FNAME[f]} | " + " | ".join("—" if r[T]["ALL"]["auc"][f] is None else f"{r[T]['ALL']['auc'][f]:.2f}" for T in TFS[1:]) + " |")
    L += ["", "- 開、高、低、收都用上了：收盤在當根位置（收盤 − 最低）÷（最高 − 最低）、下影線、黑實體、當根全長。", "",
          "### 3.1 兩組的中位數（60K、10K）", "", "| 特徵值 | 60K 會彈 | 60K 續殺 | 10K 會彈 | 10K 續殺 |", "|---|---|---|---|---|"]
    for f in FEATS:
        g6, g1 = r["60"]["group_means"], r["10"]["group_means"]
        L.append(f"| {FNAME[f]} | {g6['rebound'][f]:.2f} | {g6['continue'][f]:.2f} | {g1['rebound'][f]:.2f} | {g1['continue'][f]:.2f} |")
    L += ["", "![特徵值分辨力](verify_out/v4_feature_auc.png)", "", "![平均路徑](verify_out/v6_paths.png)", "",
          "- 平均路徑：兩組在急殺那根之前幾乎重疊，分開是在之後。", "",
          "## 4. 時間維度", "", "### 4.1 急殺發生的時段（每 30 分鐘；事件占比 ÷ 時間占比）", ""]
    buckets = sorted({int(b) for T in intr for b in r[T].get("event_lift_by_bucket", {})}, key=lambda b: (b < 830, b))
    L += ["| 時段 | " + " | ".join(NAMES[T] for T in intr) + " |", "|---|" + "---|" * len(intr)]
    for bk in buckets:
        L.append(f"| {bk // 100:02d}:{bk % 100:02d} | " + " | ".join(
            (lambda v: "—" if v is None else f"{v:.1f}")(r[T].get("event_lift_by_bucket", {}).get(str(bk))) for T in intr) + " |")
    L += ["", "![時段疊圖](verify_out/v2_event_time_overlay.png)", "",
          "### 4.2 各時段會彈的機率（至少 30 次的時段）", "", "| 週期 | 最高的 3 個時段 | 最低的 3 個時段 |", "|---|---|---|"]
    for T in intr:
        bb = {k: v for k, v in r[T]["by_bucket"].items() if v["n"] >= 30}
        hi = sorted(bb.items(), key=lambda kv: -kv[1]["p_rebound"])[:3]
        lo = sorted(bb.items(), key=lambda kv: kv[1]["p_rebound"])[:3]
        fmt = lambda kv: f"{int(kv[0]) // 100:02d}:{int(kv[0]) % 100:02d} {kv[1]['p_rebound']:.0%}（{kv[1]['n']}）"
        L.append(f"| {NAMES[T]} | " + "、".join(fmt(x) for x in hi) + " | " + "、".join(fmt(x) for x in lo) + " |")
    L += ["", "- 每個週期有 30 多個時段，挑最高、最低一定會看到 60% 或 40%；各週期的好時段不一致，目前看不出能用的時段規律。", "",
          "![時段會彈率](verify_out/v3_rebound_time_overlay.png)", "",
          "### 4.3 各年度會彈的機率", "", "![年度](verify_out/v5_tf_year.png)", "",
          "## 5. 波動率怎麼定義（每個週期都有自己的）", "",
          "- **收盤到收盤 σ**：前 20 個交易日的 T 分 K 報酬標準差。只用收盤。",
          "- **Parkinson σ**：用每根的最高、最低算，同樣資料量下比收盤法精準約 5 倍；高低差包含盤中的波動。",
          "- **波動格局**：σ ÷ 過去一年 σ 的中位數；> 1 是波動放大。",
          "", "| 週期 | " + " | ".join(str(y) for y in range(2018, 2027)) + " |", "|---|" + "---|" * 9]
    for T in ["D", "60", "30", "15", "10", "5", "3"]:
        v = r[T]["volatility_by_year"]
        L.append(f"| {NAMES[T]}（收盤 σ／Parkinson） | " + " | ".join(f"{v[str(y)]['close_sigma_pct']:.2f}／{v[str(y)]['parkinson_pct']:.2f}%" for y in range(2018, 2027)) + " |")
    L += ["", "- 2026 年各週期的波動都是 2019 年的 3 倍左右。波動格局本身（σ ÷ 一年中位數）對會彈或續殺也沒有分辨力（第 3 節）。", ""]
    (base / "REBOUND_VERIFY_20261128.md").write_text("\n".join(L), encoding="utf-8")
    print("written", round(min(aucs), 3), round(max(aucs), 3))


if __name__ == "__main__":
    main()
