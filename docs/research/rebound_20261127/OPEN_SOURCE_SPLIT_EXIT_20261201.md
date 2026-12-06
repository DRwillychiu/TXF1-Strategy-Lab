# 開源假跌破策略與台指期預設成交檢查

**Gold Taylor 原始碼具備完整出場，但作者預設資本無法開一口大台。27 年兩版均無成交，此結果是資金門檻驗算，未執行逐筆訊號回放。**

| 候選 | 優點 | 缺點或缺項 |
|---|---|---|
| 1-Min Gold Taylor Technique | 低價掃過時段低點後收回，另有反轉、SuperTrend 與均線／VWAP 條件。停損在訊號極值外 6 ticks，停利 33%／33%／34%，停損或 GMT 日終指令可清尾倉。預設風報倍數 3 可從程式讀取。 | 第三批才是最後目標。程式把上一日高低取為日切換前最後一根 K 的高低。作者本金 10,000，沒有指定帳戶幣別或槓桿。比例分批與台指期整口約束亦須逐口確認。 [原始碼](https://github.com/eddiebelaval/openclaw-tradingview/blob/main/pinescript/moving_averages/1-min-gold-taylor-technique.pine) |
| Wavelet-2B | 有原始碼、固定延遲確認轉折及回測測試，適合查是否用到未來。 | 公開對照重點是分批進場及選點。這輪未核定有原版 TP1 與後續尾倉規則。 [原始專案](https://github.com/zty05070242/wavelet-2b) |
| 13 EMA Sweep／BOS | 說明有 1R 出一部分、移保本與尾倉選項，確認順序有明確描述。 | 本次核到公開說明及開源標記，未讀到可確認全部預設的原始碼。另混有非掃價入場路徑。 [作者頁](https://de.tradingview.com/script/iueqDnDD-13-EMA-Breakout-Liquidity-Sweep-BOS-Confirmation-A-A/) |
| 前輪開源 ICT Sweep／MSS／FVG | 指數期貨、進場及撤單時序完整。 | 單目標，缺分批。 [原始專案](https://github.com/guillemustafa-ux/ict-sweep-mss-fvg/blob/main/README.md) |
| 前輪 ICT Sessions & Liquidity Sweeps | 期貨兩口以 TP1 出一口，TP2 或停損清尾。 | 受保護程式，不能讀原始執行規則。 [策略頁](https://www.tradingview.com/script/X2Y61umI-ICT-Sessions-Liquidity-Sweeps-Strategy/) |

- Pine v6 未指定幣別時採商品幣別，多空保證金預設 100%。套大台則本金是新台幣 10,000。用各年最低價再減作者兩 ticks 滑價作保守下界，按每點 200 元，最低的一口名目需求是 672,800 元。無首筆成交就沒有後續交易損益可增加資本。讀取 3,844,381 根與全部 27 年逐年通過驗算。[平台預設](https://www.tradingview.com/pine-script-docs/language/declaration-statements/)
- 原版與最短持倉兩分鐘版本在此預設下都是零成交、零費用、零淨損益。不能作為訊號好壞的績效證明。可交易版本需決定資本或槓桿，或者另選有可用期貨預設的公開策略。本輪未自行覆寫。
- 逐年表 taylor_default_gate/annual_gate.csv，圖 taylor_default_gate/annual_gate.png。從專案根用 python -I -X utf8 scripts/research/rebound_20261127/taylor_default_gate.py 可重跑。程式有閱讀版，成果留在筆電。
