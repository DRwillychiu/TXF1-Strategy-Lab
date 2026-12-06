"""Build concise report from verified outputs, preserving explicit limitations."""
from pathlib import Path
import json
import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[3]
DOC=ROOT/"docs/research/rebound_20261127"
OUT=DOC/"oracle_full"
metrics=pd.read_csv(OUT/"plan_metrics.csv")
geometry=pd.read_csv(OUT/"geometry_metrics.csv")
annual=pd.read_csv(OUT/"annual_primary.csv")
slices=pd.read_csv(OUT/"audit_slices.csv")
plans=pd.read_csv(OUT/"summary.csv")
concurrency=pd.read_csv(OUT/"concurrency.csv")
support=pd.read_csv(OUT/"support_events.csv")
events=pd.read_csv(OUT/"events.csv")
segments=pd.read_csv(OUT/"segments.csv")
manifest=json.loads((OUT/"manifest.json").read_text())
def table(frame):
    headers=list(frame.columns)
    lines=["| "+" | ".join(headers)+" |","|"+"|".join(["---"]*len(headers))+"|"]
    for row in frame.itertuples(index=False,name=None):
        values=[("" if pd.isna(x) else f"{x:.2f}" if isinstance(x,float) else str(x)) for x in row]
        lines.append("| "+" | ".join(values)+" |")
    return "\n".join(lines)
primary=metrics[metrics.scale==.005].copy()
primary.win_rate*=100
display=primary[["plan","n","mean","median","win_rate","worst","positive_years"]].rename(columns={"plan":"方案","n":"事件","mean":"平均兩口淨點","median":"中位兩口淨點","win_rate":"勝率%","worst":"最差兩口淨點","positive_years":"正均值年份"})
geo=geometry.iloc[0]
strict=events[events.gap_limit==1]
eligible=strict[strict.status=="eligible"]
same=int(eligible.same_bar_confirmation.sum())
full=int((eligible.window_truncated==False).sum())
tax_source="https://www.taifex.com.tw/cht/4/feeSchedules"
summary_support=support[support.status=="entered"].groupby("method").net_pts.agg(["count","mean","median","min"]).reset_index()
delay=plans[(plans.gap_limit==1)&(plans.scale==.005)&(plans.slip==5)&(plans.plan=="B")][["delay","n","mean_pts","worst_pts"]]
slips=plans[(plans.gap_limit==1)&(plans.scale==.005)&(plans.delay==1)&(plans.plan=="B")][["slip","n","mean_pts","worst_pts"]]
cost=slices[(slices.slice=="all")&(slices.scale==.005)][["plan","fee_pts","tax_pts","slippage_pts"]]
year_table=annual.rename(columns={"year":"年","A":"A兩口淨點平均","B":"B兩口淨點平均","C":"C兩口淨點平均","n":"事件"})
text=f"""# 理想低點進場與分批停利
**已完成全部原始分鐘、逐年度模擬。已知相對低點時，分批停利提高勝率但降低平均反彈收入；前低試買及收復再買的即時候選在本次成本下均為負。**

- 產製時間 {datetime.now(ZoneInfo("Asia/Taipei")).isoformat(timespec="seconds")}。
- 原始 {manifest['raw_rows']:,} 列、2000–2026 共 {len(manifest['years'])} 個曆年全部讀取並依時間掃描。2026 僅到11/25。原始 SHA256 {manifest['raw_sha256']}。
- 五種反轉尺度、兩種缺分鐘分段、三個出場候選、四個進場延遲、三種滑價，實跑 {manifest['simulations']:,} 筆事件情境。這些情境與跨尺度低點相依，不能把模擬筆數當獨立樣本數。
- 嚴格連續樣本有 {len(eligible):,} 筆各尺度可入場低點，其中同棒確認 {same:,} 筆；其中 {full:,} 筆具有完整60根觀察窗。其餘在段尾截斷，另列缺口持有敏感度。每年度零交易也列入年度表。
- 低點以未來價格反轉確認，因此入場具有理想資訊。反轉門檻本身選出已回彈的價格段，正績效含此選樣效果。原始分鐘與未觸發段均在覆蓋帳，未聲稱具備實時找底能力。
- 基準直接用原始價在連續分鐘內找低點，不沿用舊事件表。舊表跨盤、同棒極值與缺後峰的問題另外保留在 INVERSION_AUDIT.md。更長跨日波段與歷年合約轉接仍需合約來源核實。
- 每口每邊手續費35元；兩口來回140元，折合兩口合計0.70點。稅依各筆成交名目金額乘0.00002。市場／停損每邊滑價5點，限價穿價零滑價。全期套統一成本，非重建歷年歷次稅制。[期交所]( {tax_source} )
- 35元若指每口來回，兩口每筆淨點改善0.35點。成交元位稅額四捨五入、真實滑價及委託排隊未取得實單核對。

## 能吃到的反彈與先回踩
- 下列採樣本最多的0.5%反轉尺度，共 {int(geo['n']):,} 個理想低點。五尺度完整結果在 geometry_metrics.csv。
- 下一分鐘開盤相對低點的跳高中位 {geo.median_jump:.2f} 點。
- 後續最多60根可取得最高價減入場開盤的中位 {geo.median_mfe:.2f} 點；理想最高價扣市價雙邊滑價與費稅後中位 {geo.median_upper:.2f} 點，單口口徑。
- 從加滑價的買進價格到最高價前的最大回踩，中位 {geo.median_pullback:.2f} 點、95分位 {geo.p95_pullback:.2f} 點。包含最高價同棒低價，先後未知時採保守幅度。
- {geo.lost_to_cost*100:.2f}% 的事件連理想60根最高價也不足以支付這個成本情境。
- 完整波段最高價、60根最高價與固定出場各自列欄。未確認下一峰及高點在入場前的事件保留於固定窗結果，不能捏造波段可得獲利。

## 三種出場的直接比較
- D是事後低點與先前波段高點的落差。兩口市價進場，硬停損低點減1點，最多60根持有。
- A兩口於進價加D/2全出；B一口加D/4、一口加D/2；C一口加D/4，另一口以先前已完成棒浮盈峰值保留50%追蹤。停利向上取整，停損先於同棒停利。
- 本地候選於本輪協定預列，尚未經Willy核准為正式策略參數，亦沒有全新未接觸樣本。

{table(display)}

- 建議把B保留為分批候選，與A同時比較。B平均收益較低，部分獲利先落袋。C的緊追蹤犧牲較多反彈，不建議直接採用。
- 理想低點仍可在反彈結束後再破底。最差單與原始時間列在 worst_examples.csv。大台兩口結果不可直接套微台原資金與口數。
- 同一尺度若每個訊號都進，最多同時持有的部位與僅允許一筆部位的平倉回撤如下。平倉回撤沒有包含未平倉損益，尚非保證金帳戶風險。

{table(concurrency[concurrency.scale==.005].drop(columns="scale"))}

## 成本與進場延遲
- 下表皆兩口合計點數。費用固定，稅按價格，滑價隨限價或市價出場而不同；滑價是最大的已建模成本來源。

{table(cost)}

- B方案延遲；中途已破原低點的訊號列失效，母數變動可查 delay_coverage.csv。

{table(delay)}

- B方案每邊滑價壓力；滑價會改變成交進價與目標，因此是整體情境重跑。

{table(slips)}

## 真實交易者的方法與本地複製
- Raschke本人訪談描述事先標前日高低點，選擇逆勢承接的位置，若前低急破並延續則放棄。SMB刊登的本人來信描述小倉試單、反轉後再加，亦承認後期績效不佳。[Raschke](https://lindaraschke.net/wp-content/uploads/2013/11/Discerning-trader.pdf) [SMB](https://www.smbtraining.com/blog/is-it-time-to-quit-trading-part-ii)
- 已把方法譯成可跑候選。上一個完整交易日低點，每日第一次跌破後下一分鐘買；對照等收復才下一分鐘買。共用事先ATR停損、1R與2R兩批、60根持有。14根ATR、1R/2R及期限是本地提案，非真人完整原規則。
- 原始全部分鐘經過前低計算，未交易原因與每年結果見 support_coverage.csv、support_annual.csv。此處比較成交樣本，兩組的未成交／失效比例另列。

{table(summary_support)}

- 兩組平均扣成本皆負，不建議照這套具體翻譯進入實盤。這只否定本次候選，未否定Raschke的其他判斷與執行能力。
- Morehead的公開比特幣案例依長期採用與估值，基金層級回報為自報。Berkshire危機出資高盛有交易對手及申報的回報證據，但包括特別股股息、贖回溢價與權利。這些收益機制無法由台指期分鐘K直接複製。完整研究、原始網址與證據等級見 reports/左側交易者方法研究.md。

## 每個已識別坑的驗證狀態
- 讀取不全 → raw_coverage.csv每年列數加總等於原檔，成立。
- 缺分鐘跨接 → 嚴格每分鐘分段與60分鐘容忍對照均實跑，gap_carry.csv另將預定到期後第一筆開盤當平倉，反映缺口持有風險。
- 未知資料缺口前平倉 → 主基準段尾平倉含事後知道截斷的假設，完整60根子集及延後到期敏感度另外列，不能視為可預知資料中斷。
- 同棒高低順序 → 同棒確認標記，另排除此組重算。OHLC無法補出真實成交先後。
- 漏列零交易年與未確認尾段 → 已補零年度、下降未確認低點／上升未確認高點／初始未定三種。
- 低點後馬上跳高 → entry_jump逐筆計算；延後1/2/3/5分鐘均跑，不能假設低點價成交。
- 同棒停損停利 → 先停損；限價同價不成交；跳空停損較差開盤價；追蹤線下一棒生效，7個合成考題與獨立路徑核對。
- 成本與單位 → 大台每點200，兩口合計與單口幾何分開。0/5/10點滑價重跑，35元單邊口徑已明列。
- 分批提高勝率卻少賺 → A/B/C同事件成對比較，paired_plans.csv保留差額。
- 重複事件與資金占用 → 每尺度獨立，最大並行數與禁止重疊對照已算。未平倉淨值、歷年保證金與追繳尚未模擬。
- 真低點選樣的預知優勢 → 隨機同連續段同觀察長度與事後高點放空對照已算，annual_controls.csv。隨機組尚未依半小時精確配對，鏡像母體取低點事件的前高，屬描述對照。
- 區分單次集中與多次累積 → events.csv提供最大單棒振幅占下殺D比值作連續描述。操作週期分類尚未成立為策略條件。
- 對手身分、IV、實際排隊 → 現有檔沒有足夠欄位，資料不足。研究報告將自述方法、基金自報與交易對手可核實回報分清。
- 新策略是否有正期望 → 理想低點實驗無法回答實時找底；前低兩個可知訊號候選本次均負，沒有上線結論。

## 每一年結果
- 以下為0.5%尺度、下一分鐘、每邊5點滑價，各方案兩口合計每事件平均淨點。其他尺度／延遲／滑價逐年均在 annual_plans.csv，零交易年保留。

{table(year_table)}

![逐年出場與事件數](oracle_full/annual_plans.png)

## 復盤與重跑
- 預期為全分鐘逐年量化理想入場、成本、回踩及分批。
- 實際完成全量重建、情境模擬、逐年輸出、真實方法查證及兩個本地可知訊號候選。
- 早期程序沿用舊事件表及漏零年度已由新全量程序取代。上限與即時訊號必須分別驗證，不能拿前者的勝率當後者。
- package目錄依序執行 python -I -X utf8 scripts/research/rebound_20261127/oracle_full.py、oracle_summary.py、oracle_sensitivity.py、support_replication.py。每個檔案有同內容.py.txt。
- 所有成果均為研究候選。下一個可決策問題是以已知價位與可知狀態辨識低點的條件；本輪證據支持繼續尋找進場依據，無法支持直接採用上述負期望候選。
"""
(DOC/"ORACLE_RESULTS_20261130.md").write_text(text,encoding="utf-8")
print("report written",len(text))

