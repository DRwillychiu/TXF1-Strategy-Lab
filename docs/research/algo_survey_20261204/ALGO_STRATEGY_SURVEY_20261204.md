# 演算法交易策略：有哪些、證據多強、我們能用什麼（2026-12-04）

> 來源：12/4 上網查的期刊索引、論文摘要、作者 PDF 與實務報告，連結附在各段與文末。
> 標示：只讀到摘要或二手摘要的細節標「待確認」；我自己的判讀標「推論」。
> 範圍：研究整理，不改任何上架策略（實戰期到 2027-01-05）。第 12 節的研究題只記成點子，不開工。

## 結論
1. 演算法策略按「錢從哪裡來」可分成 8 類（表一）。我們上架的策略全集中在其中 2 類：第 1 類趨勢（L1、L2、L6），以及第 3 類的盤整區間版（L3、L4，歸類屬推論）。
2. 有學術證據、而且散戶規模在台指期做得到的新方向有 3 個，賺錢來源都和現有策略不同：
   - **日內動能**：開盤 30 分鐘的報酬預測尾盤 30 分鐘，台指期有 2001–2018 年的研究支持。
   - **法人期貨籌碼**：外資、自營商的部位有資訊，台灣有多篇研究。
   - **日曆事件**：FOMC 公布前、結算日尾盤。
   因為來源不同，較可能補上「行情不對時沒單做」的空檔（推論）。
3. 不適合我們的：
   - 高頻造市、跨市場套利、執行演算法：需要速度或大資金。
   - 裸賣選擇權：2018 年 0206 事件就是反例。
   - 直接用機器學習預測：別人複製常常重現不出來。
4. 所有類別共通、最重要的事實：
   - 公開策略發表後，報酬平均少 58%。
   - 技術分析的正面研究，多數有「事後挑規則、資料窺探、低估成本」的問題。
   - 真實下單複製時，常見「毛利重現、扣成本後為零」。
   所以「事先寫死標準、看樣本外、扣成本、放陽性對照」比找新策略更值錢，這正是我們現在的流程。

## 表一：8 大類演算法策略
| # | 類別 | 錢從哪裡來 | 代表證據 | 現況／風險 | 台指期散戶能做嗎 | 我們 |
|---|---|---|---|---|---|---|
| 1 | 趨勢追蹤（時間序列動能） | 資訊慢慢反映、從眾；避險者付錢給投機者 | Moskowitz 等 2012 | 2024/5–2025/5 回撤 −20.4% | 可以 | L1、L2、L6；L5（模擬） |
| 2 | 日內動能、開盤區間突破 | 晚到的資訊、尾盤避險（選擇權造市、槓桿 ETF）在收盤前推同方向 | Gao 等 2018；台指期 2001–2018 | 別人複製扣成本後常歸零 | 可以，1 分 K 齊全 | 沒有 |
| 3 | 短線反轉（均值回歸） | 大波動時提供流動性的報酬、過度反應 | Lehmann 1990 | 盤中版本成本吃光 | 日線可、盤中難 | L3、L4（盤整區間，推論）；Hammer、RSI(2)（研究） |
| 4 | 相對價值／統計套利 | 同源標的價差偏離後回歸 | Gatev 等 2006 | 報酬逐年下降 | 單一指數，空間小 | 沒有 |
| 5 | 風險溢酬（carry、賣波動率） | 承擔別人不想要的風險（衰退、崩盤） | Koijen 等 2018；Carr & Wu 2009 | 尾部風險大 | 只能有保護地做 | TXO 另案 |
| 6 | 日曆與事件 | 資訊公布時點、制度（結算、FOMC） | Lucca & Moench 2015；台灣結算日研究 | 筆數少、易過擬合 | 可以 | 沒有 |
| 7 | 資訊／籌碼／訂單流 | 有資訊的人的交易留下痕跡 | Lai & Wang 2015（台灣外資） | 逐筆資料要付費 | 三大法人資料免費 | 沒有（TXO 籌碼表另案） |
| 8 | 執行、造市、高頻 | 降低成本、賺買賣價差、比速度 | Almgren & Chriss；Avellaneda & Stoikov；Budish 等 2015 | 速度軍備競賽 | 不適合 | 不做 |

跨類工具另列：機器學習（第 9 節）、部位大小與組合（第 10 節）、驗證紀律（第 11 節）。

---

## 1. 趨勢追蹤
- **Moskowitz, Ooi, Pedersen（2012，JFE 104(2):228–250）**：58 種流動期貨（股指、外匯、商品、債券），過去 12 個月漲就做多、跌就做空。
  - 趨勢延續約 1 年後部分反轉。
  - 分散組合在極端行情表現最好。
  - 投機者賺的是避險者的錢。
  - 連結：[EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:104:y:2012:i:2:p:228-250)、[AQR 原始資料](https://www.aqr.com/insights/datasets/time-series-momentum-original-paper-data)
- **Hurst, Ooi, Pedersen（JPM 2017）**：67 個市場，1、3、12 個月三種回看期等權組合，回測超過百年。[PDF](https://fairmodel.econ.yale.edu/ec439/hurst.pdf)
- **實務**：
  - SG Trend Index 2022 年 +27.4%，同年全球股市 −18.4%。
  - 2024/5–2025/5 回撤 −20.4%，2000 年以來第二大，原因是行情反覆、沒有持續趨勢。
  - 連結：[Cambridge Associates](https://www.cambridgeassociates.com/insight/does-trend-followings-recent-struggle-signal-that-the-strategy-is-structurally-broken/)
- **對我們（推論）**：
  - 趨勢策略的本質是「大部分時間小賠、少數大行情賺回」，一整年不賺是正常的。
  - L6 在 12/1–12/2 沒進場、S3_S 在 91 個月中只有 21 個月有交易，都是這類策略的正常樣子，不代表壞掉。

## 2. 日內動能、開盤區間突破
- **Gao, Han, Li, Zhou（2018，JFE 129(2):394–414）**：SPY 1993–2013，「前一天收盤到今天開盤後 30 分鐘」的報酬，可以預測最後 30 分鐘的報酬；另外 10 檔大型 ETF 也有。[EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414)
- **Baltussen 等（2021，JFE 142(1):377–403）**：原因之一是選擇權造市者、槓桿 ETF 的避險需求，在尾盤順著同方向交易。[IDEAS](https://ideas.repec.org/a/eee/jfinec/v142y2021i1p377-403.html)
- **台灣證據**：
  - 台指期 2001–2018 年 30 分 K：前 30 分鐘與最後 30 分鐘顯著正相關；開盤量大的日子、景氣衰退期更強；做多比做空好。中文碩論，只讀摘要，待確認。[華藝](https://www.airitilibrary.com/Article/Detail/U0001-2007201917303700)
  - 台指期 2001–2006：開盤前兩根 5 分 K 的報酬會延續到收盤。只讀摘要。[ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S105905601200072X)
  - 台灣 ETF：前三個 30 分鐘預測最後 30 分鐘，作者歸因於法人與外資的尾盤交易。[ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S2214635021001015)
- **開盤區間突破（ORB）**：
  - Zarattini & Aziz（2023）：QQQ 的 5 分 K 開盤區間突破。[SSRN](https://papers.ssrn.com/abstract=4416622)
  - Zarattini, Aziz, Barbon（2024）：SPY「雜訊區間」突破，2007–2024 扣成本後年化 19.6%、Sharpe 1.33（論文自報）。[SFI](https://www.sfi.ch/fr/publications/n-24-97-beat-the-market-an-effective-intraday-momentum-strategy-for-s-p500-etf-spy)
- **反面證據**：
  - 在 5 個指數上獨立複製：毛利重現，扣成本後為零。[MQL5](https://www.mql5.com/en/blogs/post/776235)
  - Nasdaq 100 期貨 ORB：事先登錄規則、用真實下單複製，樣本外失敗。[QuantConnect](https://www.quantconnect.com/forum/discussion/21814/opening-range-breakout-on-nasdaq-100-futures-pre-registered-replicated-with-real-orders-failed-out-of-sample/)
  - SPY 版在 TradingView 的複製，報酬比論文小。[TradingView](https://tw.tradingview.com/script/OR2EflPg)
- **對我們（推論）**：1 分 K 資料齊全，交易時段也和現有趨勢策略不同。設計時要先定義清楚三件事：
  - 現貨 13:30 收盤、期貨 13:45 收盤；
  - 結算日到期合約 13:30 就收；
  - 夜盤 15:00 開盤算不算「開盤」。

## 3. 短線反轉（均值回歸）
- **Lehmann（1990，QJE 105(1):1–28）**：一週的贏家、輸家下一週會反轉；扣掉買賣價差與合理成本後仍有利潤。作者認為這是大波動時「提供流動性」的報酬。[NBER](https://www.nber.org/papers/w2533)
- **Lo & MacKinlay（1990，RFS 3:175–206）**：反向操作的獲利不一定來自過度反應，很大部分來自股票之間的領先落後關係。[MIT](https://web.mit.edu/Alo/www/Papers/lo-mackinlay-90b.html)
- **我們自己的證據**：
  - 搶反彈（11/27–28）：盤中緊停損的 14 種做法都沒有優勢。
  - 日線 RSI(2) 不設停損有優勢，但 15 萬帳戶扛不住它的回撤。
  - Hammer 機構審查判「不配置」：優勢只出現在 2026 年；扣掉從 1,058 組參數裡挑選的效應後，不顯著。
- **判讀（推論）**：
  - 在台指期，盤中「急跌後搶反彈」的利潤，在成本和停損之後很難留下。
  - 但 L3、L4 這種「盤整區間」版本有優勢（L3：524 筆、t 2.10）。差別可能在於有明確的區間邊界，停損、停利都有依據。

## 4. 相對價值／統計套利
- **Gatev, Goetzmann, Rouwenhorst（2006，RFS 19(3):797–827）**：美股 1962–2002，把歷史走勢最接近的兩檔配成一對，價差拉開就做回歸，年化超額報酬最高 11%。[EconPapers](https://econpapers.repec.org/RePEc:oup:rfinst:v:19:y:2006:i:3:p:797-827)
- **Do & Faff（2010，FAJ 66(4):83–95）**：
  - 前 20 對的月報酬從 0.86%（1962–1988）降到 0.37%（1989–2002），之後更低。
  - 下降的主因是套利風險變高，不是避險基金競爭。
  - 在長期動盪時期（含 2008）表現好。
  - 連結：[IDEAS](https://ideas.repec.org/a/taf/ufajxx/v66y2010i4p83-95.html)
- **對我們（推論）**：台指期是單一指數。能做的價差（期現基差、近遠月、大小台）大多被自營商的演算法用速度吃掉，不適合我們。

## 5. 風險溢酬（carry、賣波動率）
- **Carry：Koijen, Moskowitz, Pedersen, Vrugt（2018，JFE 127(2):197–225）**：期貨的「持有收益」（價格不變時能賺到的部分）可以預測股、債、商品、外匯、選擇權的報酬；carry 策略在全球衰退時會一起虧。[EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:127:y:2018:i:2:p:197-225)
  - 台指期的 carry 主要來自除息旺季的逆價差（推論）。
- **賣波動率**：
  - Carr & Wu（2009，RFS 22(3):1311–1341）：變異數交換的報酬長期為負，代表賣方有溢酬；市場 beta 和 Fama-French 因子都解釋不了。[EconPapers](https://econpapers.repec.org/RePEc:oup:rfinst:v:22:y:2009:i:3:p:1311-1341)
  - Coval & Shumway（2001，JF）：賣權的預期報酬低於無風險利率，所以長期賣賣權有利。只讀摘要。[摘要](https://typeset.io/papers/expected-option-returns-3jlmb0lesi)
- **台灣反例：2018/2/6「0206 選擇權事件」**：
  - 美股大跌，台股開盤重挫。
  - 保證金風險指標失真，期貨商用市價強制平倉，把數十檔價外選擇權推到漲停。
  - 賣方方向判斷正確，卻被砍在最差的價位。
  - 媒體估計賣方損失超過 40 億、違約約 13 億（數字待確認）。
  - 連結：[維基百科](https://zh.wikipedia.org/zh-tw/0206%E9%81%B8%E6%93%87%E6%AC%8A%E5%83%B9%E6%A0%BC%E6%B3%A2%E5%8B%95%E4%BA%8B%E4%BB%B6)、[ETtoday](https://finance.ettoday.net/news/1253948)
- **對我們**：溢酬是真的，但單腳賣方可能一天輸掉多年的獲利。TXO 鐵律「不做無保護單腳」是有根據的。

## 6. 日曆與事件
- **Lucca & Moench（2015，JF 70(1)）**：FOMC 公布前 24 小時，S&P 500 平均漲 49 bp；1994 年起美股年超額報酬約 80% 來自這段。後續研究指出，這個效應近年變弱。
  - 連結：[NY Fed](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr512.html)、[Kurov 等](https://www.skidmore.edu/economics/documents/KurovWolfeGilbert-TheDisappearingPre-FOMC-Announce-Drift-200914.pdf)
- **Lou, Polk, Skouras（2019，JFE 134(1):192–213）**：
  - 14 種策略的獲利，幾乎全部在「隔夜」或全部在「日內」，兩段的方向常常相反。
  - 動能的錢在隔夜賺；機構偏好在日內交易，而且反著動能做。
  - 這和我們觀察到的「夜盤 alpha」方向一致（推論）。
  - 連結：[LSE](https://researchonline.lse.ac.uk/id/eprint/87481)
- **台灣結算日**：
  - 結算日成交量和波動放大，收盤前有價格反轉，部分歸因於拉抬或壓低收盤。[IDEAS](https://ideas.repec.org/a/kap/rqfnac/v41y2013i3p441-462.html)
  - MSCI 台指期的到期效應比台指期明顯。[ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S1042443106000552)
  - 1998–2002 年，台指期到期日本身沒有顯著效應，但有移到結算日開盤的跡象。[SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=868599)
- **對我們（推論）**：一年只有 8 次 FOMC、12 次結算，筆數少，一定要做多重測試修正。

## 7. 資訊、籌碼、訂單流
- **台灣外資**（以下都只讀摘要）：
  - Lai & Wang（2015，Journal of Behavioral Finance 16(4):311–326）：外資在台指期是負回饋交易者（跌了買、漲了賣），但淨交易量對台指期報酬有正向影響；自營商的極端淨未平倉可以預測台指期。[IDEAS](https://ideas.repec.org/a/taf/hbhfxx/v16y2015i4p311-326.html)
  - 外資在台指選擇權的資金流，可以預測隔日加權指數；其他投資人的不行。[PDF](https://www.bayes.citystgeorges.ac.uk/__data/assets/pdf_file/0003/76962/Chang-25.pdf)
  - 外資的新倉比本國法人更有資訊。[Wiley](https://onlinelibrary.wiley.com/doi/10.1111/j.2041-6156.2011.01045.x)
  - 反例：2008 年金融海嘯期間，法人無法事先預測行情。[ResearchGate](https://www.researchgate.net/publication/260963924_Have_Domestic_Institutional_Investors_Become_as_Market_Savvy_as_Foreign_Investors_Evidence_from_the_Taiwan_Options_Market)
- **訂單流**：
  - VPIN（Easley, López de Prado, O'Hara）：用成交量的不平衡衡量「有毒」的委託，能預測短期大波動。[NYU](https://www.stern.nyu.edu/sites/default/files/assets/documents/con_035928.pdf)
  - 但判斷每筆是買方還是賣方的誤差很大，有學者認為 VPIN 不可靠。[CREATES](https://repec.econ.au.dk/repec/creates/rp/13/rp13_43.pdf)
  - 看委託簿多檔的不平衡，比只看最佳一檔的解釋力更高。[arXiv](https://www.arxiv.org/abs/2112.13213v2)
- **對我們（推論）**：
  - 期交所每天免費公布三大法人的期貨未平倉，是最便宜的資訊來源。
  - 但大部分研究在 2015 年以前，要用近年的資料重驗。

## 8. 執行、造市、高頻
- **Almgren & Chriss（Journal of Risk 2001）**：大單要拆開下，在「市場衝擊成本」和「等待期間的價格風險」之間取最佳；TWAP 是其中的特例，機構的 IS、VWAP 演算法多以此為基礎。[Wikipedia](https://en.wikipedia.org/wiki/Almgren%E2%80%93Chriss_model)
- **Avellaneda & Stoikov（2008，Quantitative Finance 8(3):217–224）**：造市者依手上庫存調整買價和賣價。[EconPapers](https://econpapers.repec.org/RePEc:taf:quantf:v:8:y:2008:i:3:p:217-224)
- **Budish, Cramton, Shim（2015，QJE 130(4):1547–1621）**：毫秒級的套利機會都給最快的人拿走；競爭只會提高速度門檻，不會減少機會。[EconPapers](https://econpapers.repec.org/RePEc:oup:qjecon:v:130:y:2015:i:4:p:1547-1621)
- **台灣**：期交所 113 年度研究報告提到演算法輔助交易的使用比例：期貨自營商近九成、外資與證券自營近七成、一般法人兩成。成交和委託占比的數字表述不清，待讀原文。[金管會 PDF](https://www.fsc.gov.tw/userfiles/file/%E6%9C%9F%E4%BA%A4%E6%89%80%E3%80%8C%E6%BC%94%E7%AE%97%E6%B3%95%E8%BC%94%E5%8A%A9%E4%BA%A4%E6%98%93%E6%96%BC%E6%88%91%E5%9C%8B%E6%9C%9F%E8%B2%A8%E5%B8%82%E5%A0%B4%E9%81%8B%E7%94%A8%E4%B9%8B%E7%8F%BE%E6%B3%81%E5%88%86%E6%9E%90%E3%80%8D%E6%8F%90%E8%A6%81%E8%A1%A8(1).pdf)
- **對我們（推論）**：微台每支 2 口，市場衝擊接近零。真正該量的是實盤滑價，和回測假設的「每口每邊 1,000 元」差多少。

## 9. 機器學習
- **Gu, Kelly, Xiu（2020，RFS 33(5):2223–2273）**：樹模型和神經網路的樣本外預測力最好；用神經網路擇時 S&P 500，樣本外 Sharpe 0.77，買進持有是 0.51。[NBER](https://www.nber.org/papers/w25398)
- **反面**：一篇伊拉斯姆斯大學的碩士論文複製不出來，神經網路的樣本外 R² 變成負值。[論文](https://thesis.eur.nl/pub/59944/513098rh-thesis.pdf)
- **對我們（推論）**：機器學習最大的風險是過擬合。第 11 節的驗證流程做硬之前，不碰。

## 10. 部位大小與組合
- **Cederburg 等（2020，JFE 138(1):95–117）**：
  - 在 103 種股票策略上，「波動高就減碼」的版本沒有系統性勝過原版。
  - 能即時執行的版本，Sharpe 通常更低。
  - 這篇是在反駁 Moreira & Muir（2017，JF）。
  - 連結：[EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:138:y:2020:i:1:p:95-117)
- **DeMiguel, Martín-Utrera, Uppal（2024，JF 79(6):3859–3891）**：多因子版本在樣本外、扣成本後仍然勝出。[EconPapers](https://econpapers.repec.org/RePEc:bla:jfinan:v:79:y:2024:i:6:p:3859-3891)
- **對我們（推論）**：「依波動調整口數」不是免費午餐，要和其他規則一樣做樣本外驗證。

## 11. 驗證紀律（所有類別共用）
| 事實 | 證據 | 我們的對應 |
|---|---|---|
| 發表後報酬少 58%，樣本外少 26% | McLean & Pontiff（2016，JF 71(1):5–32），97 個預測變數 [EconPapers](https://econpapers.repec.org/RePEc:bla:jfinan:v:71:y:2016:i:1:p:5-32) | 只信自己的樣本外與實盤 |
| 技術分析：95 篇研究中 56 篇正面、20 篇負面、19 篇混合。多數有資料窺探、事後挑規則、成本估計的問題；早期證據在期貨、外匯有效，股市無效 | Park & Irwin（2007，J. Economic Surveys 21(4):786–826）[IDEAS](https://ideas.repec.org/a/bla/jecsur/v21y2007i4p786-826.html) | 標準先寫死，附 SHA |
| 修正資料窺探後重驗技術規則 | Sullivan, Timmermann, White（1999，JF 54(5):1647–1691）用 White 的 Reality Check 重驗 Brock 等（1992）的規則，並看之後 10 年；原文結論待讀全文確認 [EconPapers](https://econpapers.repec.org/RePEc:bla:jfinan:v:54:y:1999:i:5:p:1647-1691) | Bonferroni、陽性對照 |
| 試越多組，門檻要越高 | Harvey, Liu, Zhu（2016）建議 t > 3.0（次級來源，待確認）；Deflated Sharpe Ratio 依試驗次數、偏態、峰態調整 [SSRN](https://papers.ssrn.com/abstract=2460551)；PBO 估計回測過擬合的機率 [SSRN](https://papers.ssrn.com/abstract=2326253) | Hammer 把 1,058 組都算進去 |
| 回測好不等於真實下單好 | 開盤區間突破的複製：毛利重現、淨利為零；真實下單樣本外失敗（第 2 節） | 實盤成交對帳 |
| 散戶當沖多數虧錢 | Barber, Lee, Liu, Odean（2014，J. Financial Markets 18:1–24），台灣 1992–2006 年的當沖者；精確比例待確認 [IDEAS](https://ideas.repec.org/a/eee/finmar/v18y2014icp1-24.html) | — |

## 12. 建議研究題（只記成點子，實戰期 2027-01-05 後再排）
1. **台指期日內動能**：開盤 30 分鐘（或「前一天收盤到開盤後 30 分鐘」）的報酬，能不能預測最後 30 分鐘。先驗原始訊號、不加濾網，看 2017 年以後是否成立。
2. **三大法人期貨淨未平倉當方向濾網**：外資、自營商的極端值，對隔日方向有沒有預測力。用近年的資料重驗舊研究。
3. **夜盤 FOMC 前漂移、結算日尾盤反轉**：筆數少，只做原始訊號檢驗。

不建議：高頻造市、期現或跨月套利、裸賣選擇權、直接用機器學習預測。

## 來源
- 期交所臺股期貨規格（最後交易日、交易時間）：https://www.taifex.com.tw/cht/2/tX 、https://www.taifex.com.tw/mCht/4_0/tX
- 下單大師自動轉倉換月：https://www.order-master.com/switch-month/ 、https://www.order-master.com/docs/f05/
- 其餘論文與報告：見各段連結。
