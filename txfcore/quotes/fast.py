"""報價模組（高速版）：1 分 K 讀一次、存快取、各週期 K 棒用陣列一次合成，六支共用。

  load_minutes(path)        → Minutes（陣列）。第一次讀文字檔並存快取，之後直接讀快取。
  Minutes.bars(period)      → Bars（陣列）；規則同 `quotes/bars.aggregate`：各時段從開盤起算、戳記＝收盤時刻、
                               結算日日盤 13:30 收、缺的分鐘直接略過。
  Minutes.daily()／weekly() → MC 的日 K、週 K（戳記照 MC：一律 13:45；規則同 `quotes/mc_htf`）。
  Bars.to_list()            → 舊引擎用的 list[Bar]。

時間一律用「自 1970-01-01 起的分鐘數」（int64）。原始檔不動；快取在 `.cache/quotes/`，
檔名帶原始檔大小與修改時間，原始檔一換就自動重建。
考題：`tests/test_quotes_fast.py`（和舊合成結果逐根相同）。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from txfcore.types.bar import Bar

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".cache" / "quotes"
DAY_OPEN, NIGHT_OPEN, NIGHT_LEN = 525, 900, 840      # 08:45、15:00、夜盤 840 分鐘
EPOCH = np.datetime64("1970-01-01", "D")


def _mc_date(days: np.ndarray) -> np.ndarray:
    d = (EPOCH + days.astype("timedelta64[D]"))
    y = d.astype("datetime64[Y]").astype(np.int64) + 1970
    m = d.astype("datetime64[M]").astype(np.int64) % 12 + 1
    dd = (d - d.astype("datetime64[M]")).astype(np.int64) + 1
    return (y - 1900) * 10000 + m * 100 + dd


def _mc_time(mins: np.ndarray) -> np.ndarray:
    return mins // 60 * 100 + mins % 60


@dataclass(frozen=True, slots=True)
class Bars:
    ts: np.ndarray        # 收盤時刻（分鐘）
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    v: np.ndarray
    n: np.ndarray         # 由幾根 1 分 K 合成

    def __len__(self) -> int:
        return len(self.ts)

    @property
    def mc_date(self) -> np.ndarray:
        return _mc_date(self.ts // 1440)

    @property
    def mc_time(self) -> np.ndarray:
        return _mc_time(self.ts % 1440)

    def to_list(self) -> list[Bar]:
        return [Bar(int(d), int(t), float(o), float(h), float(l), float(c), float(v), int(n))
                for d, t, o, h, l, c, v, n in zip(self.mc_date.tolist(), self.mc_time.tolist(), self.o.tolist(),
                                                  self.h.tolist(), self.l.tolist(), self.c.tolist(),
                                                  self.v.tolist(), self.n.tolist())]


def _group(key: np.ndarray, m: "Minutes", stamp: np.ndarray | None = None) -> Bars:
    """key 相同且相鄰的 1 分 K 合成一根。"""
    start = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    end = np.r_[start[1:], len(key)] - 1
    return Bars((key if stamp is None else stamp)[start], m.o[start], np.maximum.reduceat(m.h, start),
                np.minimum.reduceat(m.l, start), m.c[end], np.add.reduceat(m.v, start), end - start + 1)


@dataclass(frozen=True, slots=True)
class Minutes:
    ts: np.ndarray
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    v: np.ndarray

    def __len__(self) -> int:
        return len(self.ts)

    def between(self, start_mc_date: int, end_mc: tuple[int, int] | None = None) -> "Minutes":
        """取 mc_date ≥ start，且（mc_date, mc_time）≤ end 的區段。"""
        d = _mc_date(self.ts // 1440)
        keep = d >= start_mc_date
        if end_mc is not None:
            t = _mc_time(self.ts % 1440)
            keep &= (d < end_mc[0]) | ((d == end_mc[0]) & (t <= end_mc[1]))
        return Minutes(*(a[keep] for a in (self.ts, self.o, self.h, self.l, self.c, self.v)))

    def _session(self, early_close: bool = True):
        """每根 1 分 K 所屬時段的開盤時刻、時段長度（分鐘）、開盤後第幾分鐘、是否在時段內。
        early_close=True：結算日日盤長度用 285 分（13:30 收）；False：一律 300 分。"""
        from txfcore.tradecal.settlement import day_minutes
        day, mod = self.ts // 1440, self.ts % 1440
        is_day = (mod > DAY_OPEN) & (mod <= NIGHT_OPEN - 1)
        late, early = mod > NIGHT_OPEN, mod <= 300
        open_ = np.where(is_day, day * 1440 + DAY_OPEN,
                         np.where(late, day * 1440 + NIGHT_OPEN, (day - 1) * 1440 + NIGHT_OPEN))
        length = np.full(len(self.ts), NIGHT_LEN, dtype=np.int64)
        ud = np.unique(day[is_day])
        dm = np.array([day_minutes(int(x)) if early_close else 300 for x in _mc_date(ud)], dtype=np.int64)
        length[is_day] = dm[np.searchsorted(ud, day[is_day])]
        off = self.ts - open_
        ok = (is_day | late | early) & (off >= 1) & (off <= length)
        return open_, length, off, ok

    def bars(self, period: int, settle_stamp: str = "mc") -> Bars:
        """settle_stamp="mc"（預設）：結算日最後一根的戳記照週期網格（60 分 → 13:45），
        和 MC 匯出的 60 分 K 逐根相同（2017-06 起 113 個結算日，11/23 實證）。
        "session"：戳記截在 13:30（舊合成器 `quotes/bars.aggregate` 的做法）。"""
        open_, length, off, ok = self._session(early_close=(settle_stamp == "session"))
        close = open_ + np.minimum((off + period - 1) // period * period, length)
        if ok.all():
            return _group(close, self)
        m = Minutes(*(a[ok] for a in (self.ts, self.o, self.h, self.l, self.c, self.v)))
        return _group(close[ok], m)

    def daily(self, stamp: str = "mc") -> Bars:
        """前一晚夜盤＋當天日盤；週五夜盤自成一根（日期＝週六）。
        stamp="mc"：戳記一律 13:45（MC 日 K 檔，L1、L5 用）；"last"：最後一根 1 分 K 的時刻（L3、L4 現行對 MC 的口徑）。"""
        day, mod = self.ts // 1440, self.ts % 1440
        key = np.where(mod >= NIGHT_OPEN, day + 1, day)
        if stamp == "mc":
            return _group(key, self, key * 1440 + 825)
        b = _group(key, self)
        end = np.r_[np.flatnonzero(key[1:] != key[:-1]), len(key) - 1]
        return Bars(self.ts[end], b.o, b.h, b.l, b.c, b.v, b.n)

    def weekly(self) -> Bars:
        """日 K 依歸屬日的 ISO 週（週一到週日）合併；戳記一律是該週週六 13:45
        （MC 週 K 匯出檔，11/23 核對 2019 起 405 根；連假週也是週六）。"""
        day, mod = self.ts // 1440, self.ts % 1440
        key = np.where(mod >= NIGHT_OPEN, day + 1, day)
        week = (key + 3) // 7                      # 1970-01-01 是週四 → +3 後每 7 天一週（週一起）
        start = np.flatnonzero(np.r_[True, week[1:] != week[:-1]])
        end = np.r_[start[1:], len(week)] - 1
        sat = week[end] * 7 - 3 + 5                # 該週的週六
        return Bars(sat * 1440 + 825, self.o[start], np.maximum.reduceat(self.h, start),
                    np.minimum.reduceat(self.l, start), self.c[end], np.add.reduceat(self.v, start), end - start + 1)


def _read_text(path: Path) -> Minutes:
    import pandas as pd
    df = pd.read_csv(path, header=0, skipinitialspace=True, engine="c")
    cols = [c.strip("<> ") for c in df.columns]
    df.columns = cols
    dt = pd.to_datetime(df["Date"] + " " + df["Time"].str.slice(0, 5), format="%Y/%m/%d %H:%M")
    ts = (dt.values.astype("datetime64[m]").astype(np.int64))
    vol = df["TotalVolume"] if "TotalVolume" in df else df[cols[6]]
    f = lambda k: df[k].to_numpy(dtype=np.float64)
    if (np.diff(ts) < 0).any():
        raise ValueError(f"{path.name}：時間倒退")
    return Minutes(ts, f("Open"), f("High"), f("Low"), f("Close"), vol.to_numpy(dtype=np.float64))


def load_minutes(path: str | Path, use_cache: bool = True) -> Minutes:
    path = Path(path)
    st = path.stat()
    cache = CACHE / f"{path.stem}_{st.st_size}_{int(st.st_mtime)}.npz"
    if use_cache and cache.exists():
        z = np.load(cache)
        return Minutes(z["ts"], z["o"], z["h"], z["l"], z["c"], z["v"])
    m = _read_text(path)
    if use_cache:
        CACHE.mkdir(parents=True, exist_ok=True)
        np.savez(cache, ts=m.ts, o=m.o, h=m.h, l=m.l, c=m.c, v=m.v)
    return m
