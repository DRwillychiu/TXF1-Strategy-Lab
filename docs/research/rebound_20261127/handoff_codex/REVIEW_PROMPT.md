# 獨立審查 prompt（另開一個 Codex 對話，工作資料夾同一個，貼下面整段；<主題> 換成要審的那一項）

你是獨立審查者，沒有參與實作。請審查台指期搶反彈研究的「<主題>」，三段式：

1. 先讀 `AGENTS.md` 和 `HANDOFF_20261130.md` 第 1 節（資料與口徑），不要讀實作者的對話。
2. 讀報告和程式：
   - 段數研究：`docs/research/rebound_20261127/REBOUND_SEQUENCE_20261128.md`、`scripts/research/rebound_20261127/sequence.py`、`sequence_report.py`
   - 反彈前後：`REBOUND_TURN_20261128.md`、`turn_profile.py`、`turn_report.py`
   - 數據模型：`REBOUND_DATAMODEL_20261128.md`、`fullmodel_a.py`、`fullmodel_b.py`、`fullmodel_report.py`
3. 逐條核對報告的「總結論」每一條，每條給：
   - 對／錯／無法確認；
   - 證據：你自己寫的程式（放 `scripts/research/rebound_20261127/review_<主題>.py`，附 .py.txt）和輸出摘要。
4. 一定要查的漏洞：
   - **前視**：每個特徵在訊號那一刻是否已知；夜盤屬於下一個交易日。
   - **基準**：隨機基準的算法對不對（成功＝先漲 D1/2，基準＝距離 ÷ (距離 + D1/2)）。
   - **口徑**：換月比例、原始點數換算。
   - **多重檢定**：次數是否算全；切點是否只用樣本內。
   - **跨盤別**：休市有沒有被當成連續。
   - **抽樣對帳**：抽 5 筆事件，用原始 1 分 K 手動對。
5. 只報錯處，不重寫報告。把結果寫到 `docs/research/rebound_20261127/REVIEW_<主題>_20261130.md`，第一行是總結論（通過／有錯，幾條）。

不要 commit、不要 push、不要改別人的程式和報告。
