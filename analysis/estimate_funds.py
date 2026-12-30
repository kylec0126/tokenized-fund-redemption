"""NAV smoothing for several funds on total NAV returns (paper, Appendix F).

Usage: python estimate_funds.py bkln.csv NAME=path [NAME=path ...]

Each path is a Yahoo Finance monthly history saved as tab-separated text (Date,
Open, High, Low, Close, Adj Close, Volume, plus rows such as "0.25 Distribution").
A header line is optional. Each distribution is added back in its ex-date month,
because Yahoo's Adj Close lumps distributions. Price-only returns are also shown.
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from estimate_kappa import add_lags, report  # noqa: E402


def load(path):
    prices, dist = [], {}
    for line in open(path).read().splitlines():
        p = line.split("\t")
        if "Distribution" in line:
            m = pd.to_datetime(p[0]).strftime("%Y-%m")
            dist[m] = dist.get(m, 0.0) + float(p[1].split()[0])
        elif len(p) >= 6 and p[0] != "Date":
            prices.append((pd.to_datetime(p[0]), float(p[4])))
    df = pd.DataFrame(prices, columns=["date", "nav"]).sort_values("date")
    df["m"] = df.date.dt.strftime("%Y-%m")
    df["d"] = df.m.map(dist).fillna(0.0)
    return df


if __name__ == "__main__":
    b = pd.read_csv(sys.argv[1], parse_dates=["Date"])
    b["m"] = b.Date.dt.strftime("%Y-%m")
    for arg in sys.argv[2:]:
        name, path = arg.split("=", 1)
        d = load(path).merge(b[["m", "Close"]].rename(columns={"Close": "bk"}), on="m")
        d["r"] = (d.nav + d.d) / d.nav.shift() * 100 - 100
        d["rp"] = d.nav.pct_change() * 100
        d["rb"] = d.bk.pct_change() * 100
        d = d[d.m <= "2026-10"].dropna().reset_index(drop=True)
        full = add_lags(d)
        report(full, f"{name} total return")
        report(full[(full.m < "2020-02") | (full.m > "2020-06")], f"{name} excl. Feb-Jun 2020")
        report(add_lags(d[d.m >= "2022-07"]), f"{name} from Jul 2022")
        report(add_lags(d.assign(r=d.rp)), f"{name} price only")
