"""Estimate NAV smoothing (kappa) for the Apollo Diversified Credit Fund (CRDIX).

Inputs (download yourself; not redistributed):
  crdix.txt : Yahoo Finance monthly history for CRDIX (tab-separated, with Close and Adj Close)
  bkln.csv  : Stooq monthly history for BKLN.US (Date, Open, High, Low, Close, Volume)

Method: monthly NAV (price-only) returns; AR(1) slope rho gives kappa = 1 - rho
(Getmansky-Lo-Makarov 2004 with geometric smoothing); Dimson (1979) betas on BKLN
at lags 0-2. Newey-West standard errors with 3 lags.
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


def report(d, label):
    r, rb = d.r.values, d.rb.values
    b, se = newey_west(r[1:], [r[:-1]])
    bd, sd = newey_west(r[2:], [rb[2:], rb[1:-1], rb[:-2]])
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
    report(d, "Full sample")
    report(d[(d.m < "2020-02") | (d.m > "2020-06")], "Excluding Feb-Jun 2020")
    report(d[d.m >= "2022-07"], "Post mid-2022")
