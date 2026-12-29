# Escrowed redemption for tokenized private funds

Code for the paper *Extractable Value in Tokenized Private Funds: Stale NAV, Redemption Design, and the Limits of On-Chain Compliance*, accepted as a poster at the DeFi Workshop at Financial Cryptography 2027.

**Author:** Kyle Chan, Stony Brook University

## The problem

Private funds report their value (NAV) only periodically, and the number adjusts slowly to news. When the true value falls, an informed investor can redeem at the old, higher price, and the investors who stay pay for it. Tokenizing the fund adds more ways to do this: liquidity pools, loans against the token, and market makers quoting the last NAV.

## The idea

The transfer has two parts:

- **Timing:** trading between NAV updates. Paying at the *next* NAV removes it.
- **Smoothing:** each update captures only a share $\kappa$ of the true change. After $k$ updates the reported NAV is still off by

$$\hat e_k - e = (1-\kappa)^k (1-e)$$

An **escrowed redemption** targets the second part. It pays most of the money now, holds some back, and settles the rest against a later NAV. The paper derives how long to wait, how much to hold back, and the matching safe loan-to-value.

## What the data shows

| Fund | Type | $\hat\kappa$ (95% CI) | Months | Escrow at 1% tolerance |
|---|---|---|---|---|
| CRDIX | Multi-asset credit | 0.94 (0.77 to 1.11) | 114 | 1 update |
| CCLFX | Direct lending | 0.85 (0.61 to 1.09) | 88 | 1 update |
| TIPWX | Real estate | 0.31 (0.17 to 0.46) | 86 | 8 updates |

Lower $\kappa$ means more smoothing. Monthly data cannot rule out $\kappa = 1$ (no smoothing) for the two credit funds. The escrow column assumes a 20% drop in true value. CRDIX uses price-only returns; the other two add distributions back.

## What's here

| Path | Contents |
|---|---|
| `contracts/RedemptionEscrow.sol` | Redemption module: next-NAV pricing, pro rata gate, advance, holdback, later settlement |
| `test/escrow.test.js` | 17 functional and adversarial checks |
| `remix/tests.js` | The original version of the checks, run in Remix for the paper |
| `analysis/estimate_kappa.py` | $\kappa$ and lagged betas for CRDIX |
| `analysis/estimate_funds.py` | The same for several funds, with distributions added back |
| `analysis/estimate_tipwx.py` | The same for TIPWX, handling gaps in its history |
| `analysis/escrow_design.py` | Horizon, holdback and safe loan-to-value for a given $\kappa$ |
| `data/README.md` | Where to download the data |

## Run it

Contract tests (Node 20 or later):

```bash
npm install
npm test
```

Escrow design, no data needed:

```bash
python analysis/escrow_design.py --kappa 0.31
```

Fund estimates, after downloading the files listed in [`data/README.md`](data/README.md):

```bash
pip install -r requirements.txt
python analysis/estimate_kappa.py data/crdix.txt data/bkln.csv
python analysis/estimate_funds.py data/bkln.csv CRDIX=data/crdix.txt CCLFX=data/cclfx.txt
python analysis/estimate_tipwx.py data/tipwx.txt data/vnq.txt
```

## Limits

- **Unaudited research prototype. Do not use it with real money.** One admin posts the NAV and issues shares, and identity checks are out of scope.
- The contract cannot tell a wrong NAV from a right one. Test T5 shows the resulting loss.
- If the holdback is too small, the contract records the shortfall but cannot recover it (test T3).
- A smoothed NAV creates the opportunity for extraction. These estimates do not show that anyone used it.
- Protecting the fund can push the loss onto market makers who quote the last NAV.

## AI use

I used Claude (Anthropic) to help draft and edit the paper, write and test this code, and run the analysis. I am responsible for the content.

## License

Code is under the [MIT License](LICENSE). The paper and the third-party data are not included.
