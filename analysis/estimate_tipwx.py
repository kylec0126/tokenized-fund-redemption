"""NAV smoothing for the Bluerock Total Income+ Real Estate Fund (paper, Appendix G).

Usage: python estimate_tipwx.py tipwx.txt vnq.txt

  tipwx.txt : StockAnalysis monthly history (tab-separated: "Nov 2025", Open, High,
              Low, Close, Adj. Close, Change)
  vnq.txt   : Yahoo Finance monthly history for VNQ (tab-separated, with Adj Close)

The TIPWX history has gaps, so a month is used only if the three preceding months
are also observed. December 2025 is dropped (the fund listed on December 16).
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from estimate_kappa import newey_west  # noqa: E402


def load_tipwx(path):
    rows = []
    for line in open(path).read().splitlines():
        p = line.split("\t")
        if len(p) < 7:
            continue
        date = pd.to_datetime(p[0], format="%b %Y", errors="coerce")
        if pd.notna(date):
            rows.append((date.to_period("M"), float(p[5])))
    return pd.DataFrame(rows, columns=["m", "fund"]).sort_values("m")


def load_vnq(path):
    rows = []
    for line in open(path).read().splitlines():
        p = line.split("\t")
        if len(p) >= 7 and p[0] != "Date" and "Dividend" not in line:
            rows.append((pd.to_datetime(p[0]).to_period("M"), float(p[5])))
    return pd.DataFrame(rows, columns=["m", "bench"]).drop_duplicates("m")


def estimate(d, label):
    b, se = newey_west(d.r.values, [d.r1.values])
    bd, sd = newey_west(d.r.values, [d.rb.values, d.rb1.values, d.rb2.values])
    k, h = 1 - b[1], 1.96 * se[1]
    betas = "  ".join(f"b{j}={bd[j + 1]:.2f}({sd[j + 1]:.2f})" for j in range(3))
    print(f"{label}: n={len(d)}  kappa={k:.2f} [{k - h:.2f}, {k + h:.2f}]  {betas}  "
          f"vol fund={d.r.std():.1f}% bench={d.rb.std():.1f}%")


if __name__ == "__main__":
    d = load_tipwx(sys.argv[1]).merge(load_vnq(sys.argv[2]), on="m").reset_index(drop=True)
    d["idx"] = d.m.apply(lambda p: p.ordinal)
    d["r"], d["rb"] = d.fund.pct_change() * 100, d.bench.pct_change() * 100
    d["r1"], d["rb1"], d["rb2"] = d.r.shift(), d.rb.shift(), d.rb.shift(2)
    d["ok"] = d.idx - d.idx.shift(3) == 3
    d = d[d.m <= pd.Period("2025-11")]
    estimate(d[d.ok].dropna(), "TIPWX full sample")
    estimate(d[d.ok & (d.m >= pd.Period("2022-05"))].dropna(), "TIPWX from May 2022")
    s = d.set_index("m")
    for a, z in (("2022-03", "2023-10"), ("2023-10", "2025-11")):
        a, z = pd.Period(a), pd.Period(z)
        print(f"{a} to {z}: fund {(s.fund[z] / s.fund[a] - 1) * 100:.0f}%  "
              f"VNQ {(s.bench[z] / s.bench[a] - 1) * 100:.0f}%")
