"""L5 每口回撤點數 → 三種契約、兩種門檻下可放幾口（推論，2026-11-22）。

來源：Willy 11/22 L5 V1.1.0 MC 報表（2 口大台，2024-12-16 ~ 2026-11-21）。
  最大策略虧損（含持倉）-1,308,400；平倉回落 -1,058,800（l5_v110_check.py 算出）。
  -1,308,400 和 11/20 組合報表 L5（2020-12-14 起）相同，所以最深回撤落在這段期間。
注意：MC 滑價每口每邊 1,000 元是大台口徑；這裡把含滑價的金額換成每口點數，
      再乘各契約每點價值，等於假設滑價點數相同（推論）。
分母：先用整個帳戶（Willy 尚未確認分母，待確認）。
"""
DD = {"含持倉": 1_308_400, "平倉": 1_058_800}
LOTS, PV_BIG = 2, 200
PATHS = [("微台", 10, 1_000_000), ("小台", 50, 5_000_000), ("大台", 200, 20_000_000)]
LIMITS = {"趨勢 20%": 0.20, "盤整 15%": 0.15}

for kind, money in DD.items():
    pts = money / LOTS / PV_BIG
    print(f"[{kind}] 每口回撤 {pts:,.0f} 點")
    for name, pv, cap in PATHS:
        per_lot = pts * pv
        cells = []
        for lab, lim in LIMITS.items():
            n = int(cap * lim // per_lot)
            cells.append(f"{lab}: {n} 口（回撤 {n * per_lot:,.0f}＝{n * per_lot / cap:.1%}）")
        print(f"  {name} 資金 {cap:,}｜每口回撤 {per_lot:,.0f}｜" + "；".join(cells))
    cur = pts * 10 * 2
    print(f"  現況 微台 2 口 / 15 萬：回撤 {cur:,.0f}＝{cur / 150_000:.1%}")

# 11/22 個別層（分母＝L5 分到的資金，含持倉）：每口需要分到多少資金
print("[個別層] 每口需分到的資金（含持倉最大策略虧損 ÷ 上限）")
pts = DD["含持倉"] / LOTS / PV_BIG
for name, pv, _ in PATHS:
    print(f"  {name}: " + "；".join(f"{lab} {pts * pv / lim:,.0f}" for lab, lim in LIMITS.items()))
print(f"  現況 微台 2 口需：" + "；".join(f"{lab} {2 * pts * 10 / lim:,.0f}" for lab, lim in LIMITS.items()))
