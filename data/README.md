# Data

The data belongs to its providers, so it is not included. Download it yourself and save it here. Git ignores everything in this folder except this file.

| File | Source | How to save it |
|---|---|---|
| `crdix.txt` | [Yahoo Finance, CRDIX](https://finance.yahoo.com/quote/CRDIX/history) | Max range, monthly. Copy the table with its header row into a text file (tab-separated). |
| `cclfx.txt` | [Yahoo Finance, CCLFX](https://finance.yahoo.com/quote/CCLFX/history) | Same |
| `vnq.txt` | [Yahoo Finance, VNQ](https://finance.yahoo.com/quote/VNQ/history) | Same |
| `tipwx.txt` | [StockAnalysis, TIPWX](https://stockanalysis.com/quote/mutf/TIPWX/history/) | 10 years, monthly. Copy the table into a text file. |
| `bkln.csv` | [Stooq, BKLN.US](https://stooq.com/q/d/?s=bkln.us&i=m) | Monthly CSV download |

Keep the distribution and dividend rows. The paper's samples end in October 2026 (November 2025 for TIPWX), and the scripts cut off there. Providers sometimes revise their history, so small differences are possible.
