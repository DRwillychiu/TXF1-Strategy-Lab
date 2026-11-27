"""K 棒型態代碼（S16／L6 SECTION 8.6）：pro-short 1–15、anti-short 16–28、neutral 29–30、缺口型 31–33（new＝260825 起的 33 型）。

原本是 `strategies/s16_s_v1_26.py` 的 `_kb_code`，2026-11-27 搬進 modules 給 L6 組裝檔與 S16 研究引擎共用（內容不變）。
`kb` 保存只在較長窗口才重算的變數（MC 變數跨根保留）。
"""
from __future__ import annotations


def kb_code(p, new, O, H, L, C, i, n, kb) -> int:
    """SECTION 8.6。`kb` 保存只在較長窗口才重算的變數（MC 變數跨根保留）。"""
    if n < 2:
        return 0
    if not new and not (p["KB_Block_Support"] or p["KB_Block_Oppose"] or p["KB_Block_Neutral"]):
        return 0
    o0, o1, h0, h1, l0, l1, c0, c1 = O[i], O[i - 1], H[i], H[i - 1], L[i], L[i - 1], C[i], C[i - 1]
    LB, MR = p["KB_Pat_LongBody"], p["KB_Pat_MinRange"]
    R0, R1 = h0 - l0, h1 - l1
    B0, B1 = abs(c0 - o0), abs(c1 - o1)
    T0, T1 = max(o0, c0), max(o1, c1)
    M0, M1 = min(o0, c0), min(o1, c1)
    S0, S1 = h0 - T0, h1 - T1
    Lg0 = R0 > 0 and R0 >= MR and B0 / max(R0, 1) >= LB
    Lg1 = R1 > 0 and R1 >= MR and B1 / max(R1, 1) >= LB
    D0 = (R0 >= p["KB_Pat_DojiMinRange"] and B0 / max(R0, 1) < p["KB_Pat_DojiRatio"]
          and S0 >= p["KB_Pat_DojiMinShadow"] and M0 - l0 >= p["KB_Pat_DojiMinShadow"])
    if n >= 3:
        kb["R2"] = H[i - 2] - L[i - 2]
        kb["B2"] = abs(C[i - 2] - O[i - 2])
        kb["T2"] = max(O[i - 2], C[i - 2])
        kb["M2"] = min(O[i - 2], C[i - 2])
        kb["S2"] = H[i - 2] - kb["T2"]
        kb["N2"] = kb["M2"] - L[i - 2]
        kb["L2"] = kb["R2"] > 0 and kb["R2"] >= MR and kb["B2"] / max(kb["R2"], 1) >= LB
    if n >= 5:
        kb["R3"], kb["R4"] = H[i - 3] - L[i - 3], H[i - 4] - L[i - 4]
        kb["B3"], kb["B4"] = abs(C[i - 3] - O[i - 3]), abs(C[i - 4] - O[i - 4])
        kb["L3"] = kb["R3"] > 0 and kb["R3"] >= MR and kb["B3"] / max(kb["R3"], 1) >= LB
        kb["L4"] = kb["R4"] > 0 and kb["R4"] >= MR and kb["B4"] / max(kb["R4"], 1) >= LB
    B2, B3, B4, S2, N2 = kb["B2"], kb["B3"], kb["B4"], kb["S2"], kb["N2"]
    Lg2, Lg3, Lg4 = kb["L2"], kb["L3"], kb["L4"]
    O2 = O[i - 2] if n >= 3 else 0; C2 = C[i - 2] if n >= 3 else 0
    H2 = H[i - 2] if n >= 3 else 0; L2_ = L[i - 2] if n >= 3 else 0
    T1v = T1; M1v = M1

    def g(k):  # 安全取值（只在守衛成立時用到）
        return O[i - k], H[i - k], L[i - k], C[i - k]

    code = 0
    sup = new or p["KB_Block_Support"] != 0
    opp = new or p["KB_Block_Oppose"] != 0
    neu = new or p["KB_Block_Neutral"] != 0

    # ---- 1–13 pro-short ----
    if sup:
        if code == 0 and c1 > o1 and c0 < o0 and o0 >= c1 and c0 <= o1 and B0 > B1: code = 1
        if code == 0 and c1 > o1 and Lg1 and c0 < o0 and T0 <= c1 and M0 >= o1: code = 2
        if code == 0 and c1 > o1 and Lg1 and D0 and T0 <= c1 and M0 >= o1: code = 3
        if code == 0 and h0 == h1 and c1 > o1 and c0 < o0: code = 4
        if code == 0 and c1 > o1 and Lg1 and c0 > o0 and o0 > o1 and c0 == c1: code = 5
        if n >= 3:
            if code == 0 and C2 < O2 and c1 < o1 and c0 < o0 and Lg2 and Lg1 and Lg0 \
                    and c1 < C2 and c0 < c1 and o1 < O2 and o1 > C2 and o0 < o1 and o0 > c1: code = 6
            if code == 0 and C2 > O2 and Lg2 and c1 < o1 and T1v <= C2 and M1v >= O2 \
                    and c0 < o0 and c0 < c1: code = 7
            if code == 0 and C2 > O2 and c1 < o1 and o1 >= C2 and c1 <= O2 and B1 > B2 \
                    and c0 < o0 and c0 < c1: code = 8
            if code == 0 and C2 < O2 and c1 < o1 and c0 < o0 and Lg2 and Lg1 and Lg0 \
                    and o1 == C2 and o0 == c1 and c1 < C2 and c0 < c1: code = 9
            if code == 0 and C2 > O2 and c1 > o1 and c0 > o0 and c1 > C2 and c0 > c1 \
                    and B1 < B2 and B0 < B1 and S1 > 0 and S0 > 0 and S0 > S2: code = 10
            if code == 0 and C2 > O2 and c1 > o1 and c0 > o0 and Lg2 and Lg1 \
                    and c1 > C2 and c0 > c1 and B0 < B1 / 2 and o0 >= c1: code = 11
        if code == 0 and n >= 5:
            o4, h4, l4, c4 = g(4); o3, h3, l3, c3 = g(3)
            if c4 < o4 and Lg4 and c3 > o3 and C2 > O2 and c1 > o1 and B3 < B4 and B2 < B4 and B1 < B4 \
                    and h3 <= h4 and l3 >= l4 and H2 <= h4 and L2_ >= l4 and h1 <= h4 and l1 >= l4 \
                    and c0 < o0 and Lg0 and o0 > c1 and c0 < c4: code = 12
        if code == 0 and n >= 4:
            o3, h3, l3, c3 = g(3)
            if c3 > o3 and C2 > O2 and c1 > o1 and O2 > o3 and o1 > O2 and C2 > c3 and c1 > C2 \
                    and c0 < o0 and o0 > c1 and c0 < o3: code = 13
        if new:
            if code == 0 and n >= 5:
                o4, h4, l4, c4 = g(4); o3, h3, l3, c3 = g(3)
                if h3 <= h4 and l3 >= l4 and H2 > h3 and L2_ > l3 and l0 < l3: code = 14
            if code == 0 and c1 > o1 and c0 > o0 and T0 <= c1 and M0 >= o1 and B0 < B1: code = 15

    # ---- anti-short（舊 14–26／新 16–28）----
    base = 15 if new else 13
    if opp:
        if code == 0 and c1 < o1 and c0 > o0 and o0 <= c1 and c0 >= o1 and B0 > B1: code = base + 1
        if code == 0 and c1 < o1 and Lg1 and c0 > o0 and T0 <= o1 and M0 >= c1: code = base + 2
        if code == 0 and c1 < o1 and Lg1 and D0 and T0 <= o1 and M0 >= c1: code = base + 3
        if code == 0 and l0 == l1 and c1 < o1 and c0 > o0: code = base + 4
        if code == 0 and c1 < o1 and Lg1 and c0 < o0 and o0 < o1 and c0 == c1: code = base + 5
        if n >= 3:
            if code == 0 and C2 > O2 and c1 > o1 and c0 > o0 and Lg2 and Lg1 and Lg0 \
                    and c1 > C2 and c0 > c1 and o1 > O2 and o1 < C2 and o0 > o1 and o0 < c1: code = base + 6
            if code == 0 and C2 < O2 and Lg2 and c1 > o1 and T1v <= O2 and M1v >= C2 \
                    and c0 > o0 and c0 > c1: code = base + 7
            if code == 0 and C2 < O2 and c1 > o1 and o1 <= C2 and c1 >= O2 and B1 > B2 \
                    and c0 > o0 and c0 > c1: code = base + 8
            if code == 0 and C2 < O2 and c1 < o1 and c0 < o0 and Lg2 and N2 > 0 \
                    and o1 < O2 and o1 > C2 and l1 > L2_ and B1 < B2 \
                    and h0 <= h1 and l0 >= l1 and B0 < B1: code = base + 9
            if code == 0 and C2 < O2 and Lg2 and c1 < o1 and o1 <= O2 and o1 >= C2 and l1 < L2_ \
                    and c1 > C2 and c0 > o0 and B0 < B1 and c0 < c1: code = base + 10
        if code == 0 and n >= 5:
            o4, h4, l4, c4 = g(4); o3, h3, l3, c3 = g(3)
            if c4 > o4 and Lg4 and c3 < o3 and C2 < O2 and c1 < o1 and B3 < B4 and B2 < B4 and B1 < B4 \
                    and h3 <= h4 and l3 >= l4 and H2 <= h4 and L2_ >= l4 and h1 <= h4 and l1 >= l4 \
                    and c0 > o0 and Lg0 and o0 < c1 and c0 > c4: code = base + 11
        if code == 0 and n >= 5:
            o4, h4, l4, c4 = g(4); o3, h3, l3, c3 = g(3)
            if c4 < o4 and c3 < o3 and C2 < O2 and Lg4 and Lg3 and Lg2 and o3 < o4 and O2 < o3 \
                    and c3 < c4 and C2 < c3 and c1 < o1 and S1 >= B1 and c0 > o0 and o0 > o1: code = base + 12
        if code == 0 and n >= 4:
            o3, h3, l3, c3 = g(3)
            if c3 < o3 and C2 < O2 and c1 < o1 and O2 < o3 and o1 < O2 and C2 < c3 and c1 < C2 \
                    and c0 > o0 and o0 < c1 and c0 > o3: code = base + 13

    # ---- neutral（舊 27–28／新 29–30）----
    nb = 28 if new else 26
    if neu:
        if code == 0 and h0 <= h1 and l0 >= l1: code = nb + 1
        if code == 0 and h0 >= h1 and l0 <= l1: code = nb + 2

    if new:
        if code == 0 and n >= 5:
            o4, h4, l4, c4 = g(4); o3, h3, l3, c3 = g(3)
            if h3 <= h4 and l3 >= l4 and H2 < h3 and L2_ < l3 and c0 > h3: code = 31
        if code == 0 and c1 < o1 and c0 < o0 and T0 <= o1 and M0 >= c1 and B0 < B1: code = 32
        if code == 0 and n >= 3 and C2 < O2 and c1 > o1 and c0 < o0 and c0 == C2 and c1 > C2: code = 33
    return code
