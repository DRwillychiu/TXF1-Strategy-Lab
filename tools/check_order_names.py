#!/usr/bin/env python3
"""Order-name uniqueness check for MultiCharts PowerLanguage (.pla/.txt).

MultiCharts raises a run-time error
    "<name>" name of the order has already been used for the other order
when two DIFFERENT order statements (Buy/Sell/SellShort/BuyToCover) carry the
same name and both get executed during one backtest. The check below lists
every order statement and fails when a name is used by more than one statement.

usage: python tools/check_order_names.py <file.pla | folder> [...]
       a folder is searched recursively for .pla files (cmd.exe does not expand *)
exit code 1 if any name is shared by 2+ statements.
"""
import re, sys, collections

# Longer verbs first. "sell short (" / "buy to cover (" are what L6 uses;
# the no-space forms are what L1-L4 use. A pattern that misses the spaced
# form reports 0 statements and used to print PASS without reading the file.
PAT = re.compile(
    r'\b(buy\s+to\s+cover|sell\s+short|buytocover|sellshort|buy|sell)\s*\(\s*"([^"]+)"\s*\)',
    re.I)

def strip_comments(s):
    # PowerLanguage comments: { ... } (multi-line) and // to end of line
    s = re.sub(r'\{.*?\}', lambda m: '\n' * m.group(0).count('\n'), s, flags=re.S)
    return re.sub(r'//[^\n]*', '', s)

def scan(path):
    src = strip_comments(open(path, encoding='ascii', errors='replace').read())
    uses = collections.defaultdict(list)
    for m in PAT.finditer(src):
        line = src.count('\n', 0, m.start()) + 1
        uses[m.group(2)].append((m.group(1), line))
    return uses

def expand(args):
    import pathlib
    out = []
    for a in args:
        p = pathlib.Path(a)
        out += sorted(str(x) for x in p.rglob("*.pla")) if p.is_dir() else [a]
    return out

def main(paths):
    bad = 0
    paths = expand(paths)
    if not paths:
        print("no .pla files given"); return 1
    for p in paths:
        uses = scan(p)
        dup = {k: v for k, v in uses.items() if len(v) > 1}
        n_stmt = sum(len(v) for v in uses.values())
        print(f"{p}: {len(uses)} order names, {n_stmt} statements")
        for k, v in sorted(dup.items()):
            print(f"  [DUP] {k}: " + ", ".join(f"{t} line {n}" for t, n in v))
        if dup:
            bad = 1
        elif n_stmt == 0:
            print("  [FAIL] 0 order statements. Parser saw nothing, so this is not a pass.")
            bad = 1
        else:
            print("  [PASS] every order name is used by exactly one statement")
    return bad

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
