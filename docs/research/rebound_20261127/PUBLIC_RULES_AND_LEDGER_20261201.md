# 公開規則與成交帳核對

**完整公開規則可以獨立回測。Mancini 與 Turtle Soup 的公開資料仍缺少會改變損益的規則，Schulz 的原始 XLS 需要登入。**

- Mancini 原站確認假跌破為主要進場，並按不同價位管理停利、部位和停損。其本人方法說明及先前 4580／4584 範例可作事件對帳，但本次未取得公開券商逐口帳，也未取得足以對任意台指期分鐘重播的關鍵價位生成、收復確認、止損變更、每批出場與尾倉退出規則。不得把個案絕對點位搬成台指期常數。[官方入口](https://www.mancini-trading.com/) · [本人方法](https://tradecompanion.substack.com/p/my-trade-methodology-fundamentals)
- Schulz 公開網頁可驗欄位是 Futures、L/S、Closed、P/L、Profit, $。Download XLS 點擊回到同頁，頁面明示登入後才可下載。這五項是網頁欄位，XLS 欄名與工作表均未驗證。網頁未展示逐口進出場時間、價格、口數、費用、停損或批次識別碼。頁面存在 Contra Pattern 策略分頁，不能據名稱斷定是分鐘級假跌破。[公開績效與登入提示](https://insider-week.com/en/pro-account/)
- 最接近可程式化的公開教學是 Raschke／Connors 的 Turtle Soup。原書日線版寫前 20 日低點須至少四個交易日前、破前低後在舊低上方 5–10 ticks 掛當日有效買進停損單，成交後初始保護性停損置於當日低下一 tick；另有首兩日再進場說明。區間可按原文枚舉，但缺何時啟動追蹤、距離及更新、分批與最後清倉。只有進場和初始停損不能裁決完整策略的成本後績效。[原書章節](https://nnty.fun/downloads/books/cdn.preterhuman.net/texts/unsorted2/Stock%20books%20045/Street%20Smarts%20%28Laurence%20Connors%29.pdf#page=17)
- 兩條驗收分開。真人績效要求同戰法的成交與費用。公開規則回測要求任何一根 K 當下都能唯一還原下單、取消、初始停損、追蹤更新、批次部位及最後退出。若原文明示不分批，也可如實記錄，但與指定分批戰法分開。
- 最短持倉兩分鐘屬 Willy 的移植條件。若原保護停損要求立即有效，原版與兩分鐘改版應能明確區別，不能默默忽略原停損。2000–2026 逐年淨績效與圖表尚未產出。未代填參數，成果僅存筆電。
