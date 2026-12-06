"""把搶反彈研究打包給筆電 Codex（2026-11-30）。
輸出：docs/research/rebound_20261127/handoff_codex/out/
  TXF1_rebound_codex_20261130.zip：AGENTS.md、交接文件、ref/、scripts/research/rebound_20261127、docs/research/rebound_20261127（不含 handoff_codex）、txfcore/
  TXF1_rebound_data_20261130.zip：.cache/quotes_merged/TXF1_1min_merged_20261125.txt
執行（repo 根目錄）：python -I -X utf8 scripts/research/rebound_20261127/make_codex_pkg.py
"""
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
HOME = Path.home()
HO = REPO / "docs/research/rebound_20261127/handoff_codex"
OUT = HO / "out"
OUT.mkdir(exist_ok=True)
MEM = HOME / ".claude/projects/C--Users-WILLY-CHIU/memory"
REF = {
    "ref/global_CLAUDE.md": HOME / ".claude/CLAUDE.md",
    "ref/08_思考與復盤框架.md": HOME / ".claude/08_思考與復盤框架.md",
    "ref/project_CLAUDE.md": REPO / "CLAUDE.md",
}
for n in ("feedback_report_format.md", "feedback_first_principles.md", "feedback_thinking_framework_20261128.md",
          "project_txf_rebound_research_20261128.md", "feedback_trend_let_profits_run.md", "feedback_backtest_before_build.md"):
    REF[f"ref/memory/{n}"] = MEM / n
skip = lambda p: "__pycache__" in p.parts or p.suffix == ".pyc" or "handoff_codex" in p.parts
n = 0
with zipfile.ZipFile(OUT / "TXF1_rebound_codex_20261130.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for f in ("AGENTS.md", "HANDOFF_20261130.md", "CODEX_PROMPT.md", "RUN_COMMANDS.md", "REVIEW_PROMPT.md", "verify_pkg.py"):
        z.write(HO / f, f); n += 1
    for arc, src in REF.items():
        z.write(src, arc); n += 1
    for base in ("scripts/research/rebound_20261127", "docs/research/rebound_20261127", "txfcore"):
        for p in sorted((REPO / base).rglob("*")):
            if p.is_file() and not skip(p.relative_to(REPO)):
                z.write(p, p.relative_to(REPO).as_posix()); n += 1
with zipfile.ZipFile(OUT / "TXF1_rebound_data_20261130.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    z.write(REPO / ".cache/quotes_merged/TXF1_1min_merged_20261125.txt", ".cache/quotes_merged/TXF1_1min_merged_20261125.txt")
for f in OUT.glob("*.zip"):
    print(f.name, round(f.stat().st_size / 1e6, 1), "MB")
print("檔案數", n)
