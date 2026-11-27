"""印出一支策略的下單表（進場模組＋出場模組），並對上架 .pla 逐列核對。
用法：python tools/order_table.py <組裝檔模組名，例 l3_consollong_v110> [輸出.md]
"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from txfcore.config.loader import pla_orders  # noqa: E402

KIND = {"Stop": "停損單（觸價）", "Limit": "限價單", "Market": "市價單", "EngineStop": "引擎停損"}
ACT = {"Buy": "買進（多單進場）", "SellShort": "賣出（空單進場）", "Sell": "賣出（多單出場）",
       "BuyToCover": "買回（空單出場）", "SetStopLoss": "跟著進場單"}


def render(mod) -> list[str]:
    L = [f"# {mod.STRATEGY_NAME} {mod.VERSION} 下單表", "",
         f"> 來源：進場模組與出場模組的 ORDERS；對 `{mod.CONFIG['pla']}` 逐列核對。", ""]
    for title, rows in (("進場", mod.ENTRY_ORDERS), ("出場", mod.EXIT_ORDERS)):
        L += [f"## {title}（{len(rows)} 張）", "", "| 訊號名稱 | 動作 | 單別 | 價位 | 口數 | 什麼時候掛 |", "|---|---|---|---|---|---|"]
        L += [f"| {r.label} | {ACT[r.action]} | {KIND[r.kind]} | {r.price} | {r.qty} | {r.when} |" for r in rows]
        L.append("")
    table = {(r.label, r.action, r.kind) for r in mod.ORDER_TABLE}
    pla = pla_orders(mod.CONFIG["pla"])
    L += ["## 對 .pla 核對", "", f"- 下單表 {len(table)} 列、.pla {len(pla)} 列：" + ("**完全相同**" if table == pla else "**不同**")]
    L += [f"- 只在下單表：{x}" for x in sorted(table - pla)] + [f"- 只在 .pla：{x}" for x in sorted(pla - table)]
    return L + [""]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    mod = importlib.import_module(f"txfcore.strategies.{sys.argv[1]}")
    L = render(mod)
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
