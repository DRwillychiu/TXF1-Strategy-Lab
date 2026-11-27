"""下單的共用型別（進場模組、出場模組都用）。

  OrderRow   下單表的一列：這個模組「可能」掛出的單（訊號名稱、買賣、單別、價位、口數、什麼時候掛）。
             每支策略的下單表 ＝ 進場模組的 ORDERS ＋ 出場模組的 ORDERS，考題會逐列對 .pla。
  OrderSpec  這一根 K 棒「實際」要掛的單；組裝檔用 emit() 轉成引擎的 OrderIntent。

規則（Willy 11/23）：進場單只能出現在 `modules/entries/`，出場單只能出現在 `modules/exits/`。
"""
from __future__ import annotations

from dataclasses import dataclass

from txfcore.types.orders import OrderIntent, OrderType, Side

ENTRY_ACTIONS = ("Buy", "SellShort", "SetStopLoss")     # SetStopLoss ＝ 跟著進場單的引擎停損
EXIT_ACTIONS = ("Sell", "BuyToCover")
KINDS = ("Stop", "Limit", "Market", "EngineStop")


@dataclass(frozen=True, slots=True)
class OrderRow:
    label: str          # MC 訊號名稱
    action: str         # Buy／SellShort／Sell／BuyToCover／SetStopLoss
    kind: str           # Stop（停損單）／Limit（限價單）／Market（市價單）／EngineStop（引擎停損）
    price: str          # 價位怎麼算（白話）
    qty: str            # 口數
    when: str           # 什麼時候掛

    def __post_init__(self) -> None:
        if self.action not in ENTRY_ACTIONS + EXIT_ACTIONS or self.kind not in KINDS:
            raise ValueError(f"下單表格式錯誤：{self}")


@dataclass(frozen=True, slots=True)
class OrderSpec:
    label: str
    side: Side
    order_type: OrderType
    price: float | None = None
    qty: int | None = None          # None ＝ 全部
    from_entry: str | None = None   # 綁哪一條進場腿（只有 L5 用）


def emit(decision, specs, strategy: str, view, state) -> None:
    """把這一根要掛的單依序交給引擎（順序 ＝ .pla 的下單順序）。"""
    for s in specs:
        decision.add(OrderIntent(strategy=strategy, label=s.label, side=s.side, order_type=s.order_type,
                                 price=s.price, from_entry=s.from_entry, exit_quantity=s.qty,
                                 signal_date=view.mc_date, signal_time=view.mc_time, seq=state.next_seq()))


def check_split(entry_rows, exit_rows) -> None:
    """進場模組只准有進場單、出場模組只准有出場單；違反直接報錯。"""
    bad = [r.label for r in entry_rows if r.action not in ENTRY_ACTIONS]
    bad += [r.label for r in exit_rows if r.action not in EXIT_ACTIONS]
    if bad:
        raise ValueError(f"進出場模組混放：{bad}")
