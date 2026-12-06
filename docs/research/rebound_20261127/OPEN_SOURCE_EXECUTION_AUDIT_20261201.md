# 開源假跌破成交規則與研究效率查核

**資料不足。這輪未取得符合固定兩口、首批一口及尾倉可逐筆重播的期貨原版。本地已知可成交結論仍是，廣泛急跌樣本的 B 策略扣成本為負。**

| 候選 | 優點 | 缺點與裁決 |
|---|---|---|
| 13 EMA Sweep／BOS | 作者說明以已確認轉折辨識掃價與結構突破，TP1 設為 1R、預設出 50% 並移保本。 | 本次可取得頁面有開源標記及規格，但未取得 Pine 原始碼。停損有三種，尾倉有五種，說明未定完整預設。無法確認整口、實際第二批與本金。 [作者頁](https://de.tradingview.com/script/iueqDnDD-13-EMA-Breakout-Liquidity-Sweep-BOS-Confirmation-A-A/) |
| PineGen ICT Daily Liquidity Sweep | 公開說明有回收價位、1.5R／3R 及 TP1 出 50%，另有定時清倉。 | GitHub 檔案清單只列 README。停損緩衝未固定，動態風險口數，無法驗證整口。 [檔案清單與說明](https://github.com/PineGen-AI/ICT-Daily-Liquidity-Sweep-PineGen-AI-) |
| Hyperliquid Sweep Bot | 原碼可核回收門檻、限價與兩個目標，真實價差先過濾。 | 原碼在訊號入口直接用平均買賣價差，台指期現有分鐘 OHLCV 沒有該欄。原設計也不是固定兩口。 [訊號原碼](https://raw.githubusercontent.com/vulnix0x4/hliq-sweep-bot/main/src/hliq_bot/signal/sweep_detector.py) · [專案說明](https://github.com/vulnix0x4/hliq-sweep-bot) |
| Gold inversion gap | 逐分鐘停損優先，TP1 移保本、TP2 再移停損、TP3 完成。 | 根據原碼，TP1／TP2 是移動停損階段，並非分批成交。另用報價價差與黃金手數口徑。 [回放原碼](https://raw.githubusercontent.com/akhshayrm/gold-strategy-backtester/main/backtest.py) |
| Gold Taylor | 原始碼具三批停利及日終退出，已用 27 年資料驗算資本門檻。 | 最低一口資金門檻 672,800 元，高於作者預設 10,000 元，而且是三批。見 OPEN_SOURCE_SPLIT_EXIT_20261201.md。 |

- 效率復盤：反覆尋找名稱相近的外部策略已形成迴圈。應先判資料欄位、可讀程式、固定整口及逐批退出。任一缺少即單列原因。候選名稱、TP 標示和零成交都不能拿來支持獲利。
- 可直接推進的研究結論：同一批四時點皆能成交的本地急跌事件，第 1 分鐘無摩擦 +4.46 點，同時套既有成本後 −14.48 點。這支持先攻可成交價格與交易成本，而非延後等待或再換類似出場模板。上述是本地對照，任何掛單改善均須另有可驗規則及可成交證據。見 EARLY_MINUTES_RESULTS.md。
- 本輪未代填預設，原版及最短持倉兩分鐘版均未產生新績效或圖表。紀錄留筆電。
