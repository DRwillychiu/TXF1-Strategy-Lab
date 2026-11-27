"""S3_S 進場參數 MC 最佳化表 → 依掃描單篩選規則判定（標準：docs/ops/S3S_rerun_20261120/MC_scan_sheet_S3S_entry_20261121.md）。
Usage: python -I scripts/research/s3s_rerun_20261120/s3s_scan_judge.py <最佳化匯出檔 .csv/.xls/.xlsx> <參數X> <參數Y> <X現行> <Y現行>
規則：淨利 ≥ 現行列×1.10、最大拉回 ≤ 現行列、筆數 ≥ 現行列、相鄰組合淨利都 ≥ 現行列。原始檔不動（先複製）。
"""
import csv, os, shutil, sys, tempfile


def rows_of(path):
    tmp = os.path.join(tempfile.mkdtemp(), "f" + os.path.splitext(path)[1].lower())
    shutil.copyfile(path, tmp)
    if tmp.endswith(".csv"):
        for enc in ("utf-8-sig", "cp950", "big5", "latin-1"):
            try:
                with open(tmp, encoding=enc) as f:
                    return [r for r in csv.reader(f)]
            except UnicodeDecodeError:
                continue
    import openpyxl
    x = tmp.replace(".xls", ".xlsx") if tmp.endswith(".xls") else tmp
    if x != tmp:
        os.replace(tmp, x)
    wb = openpyxl.load_workbook(x, read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        out += [[("" if c is None else c) for c in r] for r in ws.iter_rows(values_only=True)]
    return out


def fix(s):
    if isinstance(s, str):
        try:
            return s.encode("latin-1").decode("big5")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return s
    return s


def num(v):
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(",", "").replace("$", "").replace("¤", "").strip()
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        return -float(s) if neg else float(s)
    except ValueError:
        return None


def pick(hdr, keys, avoid=("%", "調整", "平均", "Avg", "avg")):
    for k in keys:
        for i, h in enumerate(hdr):
            if k in h and not any(a in h for a in avoid):
                return i
    raise SystemExit(f"找不到欄位 {keys}；表頭：{hdr}")


def main():
    path, px, py, x0, y0 = sys.argv[1:6]
    x0, y0 = float(x0), float(y0)
    R = [[fix(c) for c in r] for r in rows_of(path)]
    # MC 英文匯出的參數欄是「BWLookback (S3_S_VolSqueezeShort)」，去掉括號後綴再比
    norm = lambda c: str(c).split(" (")[0].strip()
    hi = next(i for i, r in enumerate(R) if px in [norm(c) for c in r] and py in [norm(c) for c in r])
    hdr = [norm(c) for c in R[hi]]
    ix, iy = hdr.index(px), hdr.index(py)
    inet = pick(hdr, ("淨利", "Net Profit"))
    idd = pick(hdr, ("最大策略拉回", "最大拉回", "拉回", "Max Strategy Drawdown", "Max Intraday Drawdown", "Drawdown"))
    itr = pick(hdr, ("交易總次數", "總交易次數", "交易次數", "Total Trades"))
    g = {}
    for r in R[hi + 1:]:
        if len(r) <= max(ix, iy, inet, idd, itr):
            continue
        x, y, n, d, t = (num(r[k]) for k in (ix, iy, inet, idd, itr))
        if None in (x, y, n, d, t):
            continue
        g[(round(x, 6), round(y, 6))] = dict(net=n, dd=abs(d), tr=t)
    xs = sorted({k[0] for k in g}); ys = sorted({k[1] for k in g})
    base = g.get((round(x0, 6), round(y0, 6)))
    if not base:
        raise SystemExit(f"表內沒有現行列 {px}={x0}, {py}={y0}")
    print(f"欄位：淨利＝{hdr[inet]}，拉回＝{hdr[idd]}，筆數＝{hdr[itr]}；共 {len(g)} 組")
    print(f"現行列 {px}={x0:g}, {py}={y0:g}：淨利 {base['net']:,.0f}、拉回 {base['dd']:,.0f}、筆數 {base['tr']:.0f}\n")
    print(f"| {px} \ {py} | " + " | ".join(f"{y:g}" for y in ys) + " |")
    print("|---|" + "---|" * len(ys))
    cand = []
    for i, x in enumerate(xs):
        cells = []
        for j, y in enumerate(ys):
            v = g.get((x, y))
            if not v:
                cells.append("—"); continue
            nb = [g.get((xs[a], ys[b])) for a, b in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)) if 0 <= a < len(xs) and 0 <= b < len(ys)]
            c = [v["net"] >= 1.10 * base["net"], v["dd"] <= base["dd"], v["tr"] >= base["tr"], all(n and n["net"] >= base["net"] for n in nb)]
            if all(c):
                cand.append((x, y))
            cells.append(f"{v['net'] / 1e4:,.0f} 萬／{v['tr']:.0f} 筆{' ★' if all(c) else ''}")
        print(f"| {x:g} | " + " | ".join(cells) + " |")
    print(f"\n★＝四條全過。候選：{cand or '無 → 進場放寬停止，維持現行'}")
    if cand:
        # 高原中間：相鄰候選最多者；不取掃描邊界；同分取離現行最近
        xi = {x: i for i, x in enumerate(xs)}; yi = {y: j for j, y in enumerate(ys)}
        def score(c):
            i, j = xi[c[0]], yi[c[1]]
            nbc = sum((xs[a], ys[b]) in cand for a, b in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)) if 0 <= a < len(xs) and 0 <= b < len(ys))
            edge = i in (0, len(xs) - 1) or j in (0, len(ys) - 1)
            return (-nbc, edge, abs(i - xi[x0]) + abs(j - yi[y0]))
        for c in sorted(cand, key=score):
            print(f"  {px}={c[0]:g}, {py}={c[1]:g}：相鄰候選 {-score(c)[0]}、在掃描邊界 {'是' if score(c)[1] else '否'}")
        cx = min(cand, key=score)
        print(f"建議跑含交易明細報表：{px}={cx[0]:g}, {py}={cx[1]:g}（高原中間）")


if __name__ == "__main__":
    main()
