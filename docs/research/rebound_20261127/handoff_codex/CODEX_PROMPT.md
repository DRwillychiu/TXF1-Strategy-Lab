# 貼進 Codex 的 prompt

## 貼這段（第一次開工）

```
你接手「台指期搶反彈研究」，之前在 Claude Code 做了 11/27–29 三天，今天 11/30（週一）起由你推進。工作資料夾就是現在這個資料夾。

開工前依序做：
1. 完整讀 AGENTS.md、HANDOFF_20261130.md、docs/research/rebound_20261127/PLAN_WEEK_20261130.md，再讀 ref/ 底下全部檔案。照裡面的規則工作（繁體中文、總結論放最上面、條列、計算一律寫程式、每個 .py 附 .py.txt、不 commit 不 push、只寫 scripts/research/rebound_20261127 和 docs/research/rebound_20261127）。
2. 執行 python -I -X utf8 verify_pkg.py，7 項全部 OK 才開工；有失敗就先回報給我。
3. 用一句話回我：「今天在做 11/30 數據研究透徹化，做完你會看到 REBOUND_THOROUGH_20261130.md 和手機版新的一節」。然後列出 HANDOFF 第 6 節「等 Willy 決定的事」的第 1 題（獨立審查用哪種方式），只問這一題，附建議和選項，等我回答。

我回答後，照 HANDOFF 第 4 節的 9 項、依順序做到透徹：不管多細的細節、任何能用的資訊，都要研究到。每一項都要有對照組（隨機基準、鏡像），分 2018–24 和 2025–26，換算成扣成本的點數，寫明試驗次數，檢查有沒有前視。做不完的寫明原因，延到明天上午。

每做完一段：
- 把我的原話和你做的事記到 ops-state（有 $env:OPS_STATE_ROOT 時）或 docs/research/rebound_20261127/DECISIONS_LOG_codex.md；
- 做一次復盤（格式在 ref/08_思考與復盤框架.md）。

最後回報：第一行總結論，再列：做了什麼、結果數字、證據檔路徑、還沒做的、要我決定的事（最多 3 項，標 [策略][範圍][改規則]）。
```

## 之後每天開工貼這段（把日期和項目換掉）

```
今天是 12/1（週二）。先讀 AGENTS.md 和 docs/research/rebound_20261127/PLAN_WEEK_20261130.md 中今天那一段，以及昨天的 REBOUND_THOROUGH_20261130.md 和 DECISIONS_LOG_codex.md。跑一次 python -I -X utf8 verify_pkg.py。
用一句話說今天在做什麼、收工我會看到什麼；然後只問今天開工前要我回答的那一題（附建議和選項），等我回答再做。
```
