# 期貨搶反彈原版證據核對

**資料不足。Al Brooks 最接近急跌承接，Trader5000 的期貨成交驗證最接近要求。現階段兩者證據無法在同一位交易者、同一套戰法合攏。**

- Al Brooks 的澳門案例公開三個上午的委託摘要，其中日經期貨有急殺反轉買入，來源列出目標及結果 +140 ticks。+140 是公布的案例點數，無法逐口重算淨損益。摘要也含不同商品與設置，沒有同戰法的完整連續逐筆帳、逐口費用、可一致重播的選點、停損與分批退出。直接讀頁遇 HTTP 403，停止抓取，證據限已索引摘要。[本人團隊的案例](https://www.brookstradingcourse.com/al-brooks-in-macau-three-trades-step-by-step/)
- Trader5000 的 Kinfo 公開頁有券商驗證標記，列出 NQ、ES 交易損益與成交次數。交易詳頁在本次讀取只回傳頁名；未核到逐口價量、手續費、戰法標記、事前入場與停損、分批停利規則。帳戶獲利不能歸屬於急跌反彈。[公開損益](https://kinfo.com/portfolio/27008/profit) · [交易頁](https://kinfo.com/portfolio/27008/trades)
- JJ Simon 指出 NQ 有回歸公平價的做法。公開教材可見歷史示例，付款展示是出金紀錄。未核到同戰法逐口實際成交、逐筆費用、連續淨損益與可對帳的分批退出。[公開教學](https://www.youtube.com/watch?v=529HqjzxZrA) · [本人出金展示](https://jj.jjsimontrades.com/schedule-call)
- Collective2 的 Mean Reversal ES 是策略線索，管理人說核心模型自有。平台亦說明部分績效是即時訊號所建立的假設成交，即使有些策略會參照券商回報。這輪未取得該戰法可重播規則與真實逐口費用。[管理人頁](https://collective2.com/profile/76677593) · [平台計算說明](https://riskengine.collective2.com/how-we-calculate-hypothetical-results)
- 台指期 2000–2026 最短持倉兩分鐘的原版模擬未執行。未取得原規則前，兩分鐘與原停損優先關係同樣不能代填。原有本地 B 資料與圖表仍見 EARLY_MINUTES_RESULTS.md。
