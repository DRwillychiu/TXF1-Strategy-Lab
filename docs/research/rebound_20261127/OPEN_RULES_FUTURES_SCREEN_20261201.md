# 公開期貨假跌破策略規則查核

**最接近的是 ICT Sessions & Liquidity Sweeps Strategy，但原始碼受保護。可讀原始碼的候選則缺分批。**

- ICT Sessions & Liquidity Sweeps 明列期貨兩口版 TP1 出一口，TP2 或停損清剩口。策略頁標為受保護。公開版本說明有多種掃價來源、確認路徑、時段和風控，未能逐條核定唯一的執行與預設值。[作者策略頁](https://www.tradingview.com/script/X2Y61umI-ICT-Sessions-Liquidity-Sweeps-Strategy/)
- 同作者 Liquidity Sweep & FVG 明列第一批半倉、其後移到依成本調整的保本價，再由第二目標清剩倉。刊登頁現為邀請制。原始確認、停損窗口和目標選擇無法依公開說明獨立核對。[作者策略頁](https://www.tradingview.com/script/ZwDGpu55-Liquidity-Sweep-FVG-Strategy/)
- 公開 Liquidity Sweep Reversal 程式可核低價刺破前低後收回、ATR 停損與單一風報目標。逐方向各一個全倉退出，無分批。另需確認原倉位公式如何保留期貨口數與幣別意義。[原始碼](https://github.com/mitchell-917/tradingview-pinescript-lab/blob/master/strategies/liquidity-sweep-reversal-strategy.pine)
- 開源 ICT Sweep MSS FVG 針對 MNQ、MES、NQ、ES，明定掃過價位、結構轉向、缺口限價、取消、停損、目標與時段清倉，公開方案只有一個目標。加入分批會改變原版。[原始專案](https://github.com/guillemustafa-ux/ict-sweep-mss-fvg/blob/main/README.md)
- White Feather 的期貨假跌破範例有尾線及兩個目標位置，但停損距離只寫若干 ticks，未定各批比例與未達第二目標時的平倉條件。文中一般進場與特定測試範例採不同確認方式。[作者原文](https://wfeatherfinance.com/blog/failed-breakout-trap-setup/)
- 原文版與兩分鐘版均未開跑。最短持倉的計時與保護停損優先關係須在取得可重播原版後明記。沒有代選參數或套用本地 B。成果留本機。
