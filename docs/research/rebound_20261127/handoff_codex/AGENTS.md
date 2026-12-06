# AGENTS.md：台指期搶反彈研究（Codex 工作區，2026-11-30 從 Claude Code 交接）

## 開工第一件事（依序讀完再動手）
1. `HANDOFF_20261130.md`：完整背景、已有結論、檔案地圖、今天要做什麼。
2. `docs/research/rebound_20261127/PLAN_WEEK_20261130.md`：這週的計畫。
3. `ref/global_CLAUDE.md`、`ref/08_思考與復盤框架.md`：Willy 的全域守則和思考框架。
4. `ref/project_CLAUDE.md`：TXF1-Strategy-Lab 專案守則。
5. `ref/memory/`：回報格式、第一性原理、思考框架、搶反彈研究的判決。

本檔和 ref/ 衝突時，以 ref/ 的全域守則為準；安全規則永遠優先。

## Willy 是誰
- 量化期貨交易員，不寫程式。他做判斷和決策，你負責可以直接執行的程式和可以直接使用的結論。
- 回覆一律用繁體中文。

## 回覆格式（他教過很多次，違反會被罵）
- **第一行一定是「總結論」**：一句粗體，下面條列；數字和圖表放後面。報告、網頁、圖表都一樣。
- 條列、簡潔，第一句就是答案；細節放檔案。
- 要他決定的事放在最後，標 [真錢] [策略] [範圍] [改規則] [不可逆]，最多 3 項；一次只問一題，附建議和選項。
- 不要等他說才補：該有的面向一次補齊，例如對照組、鏡像、逐年、多空盤整、樣本外、扣成本。
- 不拖時間：能自己決定的可逆小事直接做，回報時列出。

## 硬規則
- 所有計算都寫成程式執行，不在回覆裡心算。數字來源不明就標「待確認」，不補值。
- 每個 .py 都附同名 `.py.txt` 閱讀版，內容一致；改了 .py 就重新複製。
- 只在 `scripts/research/rebound_20261127/` 和 `docs/research/rebound_20261127/` 裡寫檔。原始資料 `.cache/` 只讀，不修改。
- 不 commit、不 push、不切 branch。成果由 Willy 帶回桌機，用 push.bat 推。
- 不碰任何上架策略（`strategies/live/`）；2027-01-05 前不改上線策略邏輯，研究成果只能寫成「1/05 後換版提案」。
- 考題流程：草稿 `*_criteria_DRAFT_*.md` → Willy 說「照草稿寫死」→ 另存 `*_criteria_LOCKED_YYYYMMDD_HHMM.md`，檔內寫 sha256 → 程式開跑前檢查 sha → 才跑。看到結果後不能改標準；要改，寫裁決紀錄後重新寫死。
- 寫死前一定要跑三件事：事前驗屍、反向設問、第二層思考（格式在 `ref/08_思考與復盤框架.md`）。每做完一段就做復盤。
- 研究結論、交易訊號、有前視疑慮的回測，都要獨立審查：開另一個 Codex 對話貼 `REVIEW_PROMPT.md`，或用 Codex subagent；審查者不能看過實作過程。
- Willy 的原話（指示或決定）都要記錄：
  - 筆電有 `$env:OPS_STATE_ROOT` 時，用 `python "$env:OPS_STATE_ROOT\tools\ops.py" decision --actor session:rebound-codex --project txf1-strategy-lab --ref "docs/research/rebound_20261127/" --summary "Willy MM/DD：「原話」→ 做什麼"`，工作紀錄用 `ops.py log work --actor session:rebound-codex --project txf1-strategy-lab --off-plan "搶反彈研究（Willy 指示）" --kind deliverable --summary "..."`。
  - 沒有就附加到 `docs/research/rebound_20261127/DECISIONS_LOG_codex.md`（時間、原話、做什麼）。
- Windows 上 Python 一律用 `python -I -X utf8`；讀 CSV 用 `encoding="utf-8-sig"`，寫出也用 utf-8-sig。

## 研究上已經付過學費的教訓（每次都要檢查）
1. **夜盤屬於下一個交易日**：當天日盤的資訊（開盤價、跳空）在夜盤當下還沒發生。11/28 因為這樣做出一個假的 z=7.8。每個日級特徵都要問：訊號那一刻真的已經知道了嗎？
2. **先跑鏡像**：急漲用同一套算法跑一次。兩邊一樣，就是走勢的幾何性質，不是急殺特有的優勢（例如低點存活率 29%／50%／78% 和鏡像幾乎相同）。
3. **成功率多幾個百分點不等於賺錢**：一定要換算成點數，扣滑價（市價、停損單每邊 5 點；限價 0 點）和手續費加稅（TMF，cost_pts("TMF") − 10，約 3.2 點）。45K 那一格成功率多 +8 個百分點，扣完每筆只剩 −1.2 點。
4. **同一分鐘同時碰到停損和停利，算停損**；停利限價要價格穿過才算成交。
5. **觀察期要一致**：16 根和 48 根的結論不同（第一段占整段 70–77% vs 60–70%），報告要寫清楚用哪一個。
6. **多重檢定**：每份報告都寫明試了幾種設定、幾次檢定，用 Bonferroni 門檻；切點只用樣本內定，樣本外套同一切點。
7. **換月比例**：點數一律換回原始點數（adj ÷ ratio）；比例取事件那一根或訊號那一根，差異在 D1 的 2% 以內。
8. **Edge 無頭截圖**：最小寬度約 500px，要檢查 520px；印 PDF 要用絕對路徑。
