"""Estimate NAV smoothing (kappa) for the Apollo Diversified Credit Fund (CRDIX).

Inputs (download yourself; not redistributed):
  crdix.txt : Yahoo Finance monthly history for CRDIX (tab-separated, with Close and Adj Close)
  bkln.csv  : Stooq monthly history for BKLN.US (Date, Open, High, Low, Close, Volume)

Method: monthly NAV (price-only) returns; AR(1) slope rho gives kappa = 1 - rho
(Getmansky-Lo-Makarov 2004 with geometric smoothing); Dimson (1979) betas on BKLN
at lags 0-2. Newey-West standard errors with 3 lags. A row is used only if its lags
come from the months directly before it. To exclude months from the middle of the
sample, call add_lags first, so that lags never jump over the removed months.
"""
import sys
import numpy as np
import pandas as pd


def load_crdix(path):
    rows = []
    for line in open(path).read().splitlines()[1:]:
        p = line.split("\t")
        if len(p) >= 7 and "Distribution" not in line:
            rows.append((pd.to_datetime(p[0]), float(p[4])))
    df = pd.DataFrame(rows, columns=["date", "nav"]).sort_values("date")
    df["m"] = df.date.dt.strftime("%Y-%m")
    return df


def newey_west(y, xs, lags=3):
    X = np.column_stack([np.ones(len(y))] + xs)
    n, k = X.shape
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    e = y - X @ b
    xtx_inv = np.linalg.inv(X.T @ X)
    S = (X * e[:, None]).T @ (X * e[:, None])
    for l in range(1, lags + 1):
        w = 1 - l / (lags + 1)
        G = (X[l:] * e[l:, None]).T @ (X[:-l] * e[:-l, None])
        S += w * (G + G.T)
    se = np.sqrt(np.diag(xtx_inv @ S @ xtx_inv * n / (n - k)))
    return b, se


def add_lags(d):
    """Add lagged returns, left blank where the earlier month is missing."""
    d = d.copy()
    month = pd.Series([p.ordinal for p in pd.PeriodIndex(d.m, freq="M")], index=d.index)
    prev1, prev2 = month - month.shift(1) == 1, month - month.shift(2) == 2
    d["r1"] = d.r.shift(1).where(prev1)
    d["rb1"] = d.rb.shift(1).where(prev1)
    d["rb2"] = d.rb.shift(2).where(prev2)
    return d


def report(d, label):
    """Print estimates for a sample that already has lags (see add_lags)."""
    a = d.dropna(subset=["r", "r1"])
    b, se = newey_west(a.r.values, [a.r1.values])
    a = d.dropna(subset=["r", "rb", "rb1", "rb2"])
    bd, sd = newey_west(a.r.values, [a.rb.values, a.rb1.values, a.rb2.values])
    print(f"{label}: n={len(d)}  kappa={1 - b[1]:.2f} "
          f"[{1 - b[1] - 1.96 * se[1]:.2f}, {1 - b[1] + 1.96 * se[1]:.2f}]  "
          f"b0={bd[1]:.2f}({sd[1]:.2f}) b1={bd[2]:.2f}({sd[2]:.2f}) b2={bd[3]:.2f}({sd[3]:.2f})")


if __name__ == "__main__":
    crdix_path, bkln_path = sys.argv[1], sys.argv[2]
    c = load_crdix(crdix_path)
    b = pd.read_csv(bkln_path, parse_dates=["Date"])
    b["m"] = b.Date.dt.strftime("%Y-%m")
    d = c.merge(b[["m", "Close"]].rename(columns={"Close": "bk"}), on="m")
    d["r"] = d.nav.pct_change() * 100
    d["rb"] = d.bk.pct_change() * 100
    d = d[d.m <= "2026-10"].dropna().reset_index(drop=True)
    full = add_lags(d)
    report(full, "Full sample")
    report(full[(full.m < "2020-02") | (full.m > "2020-06")], "Excluding Feb-Jun 2020")
    report(add_lags(d[d.m >= "2022-07"]), "Post mid-2022")
