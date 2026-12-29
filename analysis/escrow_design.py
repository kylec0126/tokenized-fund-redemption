"""Escrow horizon, holdback and safe loan-to-value (paper, Sections 3.4-3.7, Appendix D).

Usage: python escrow_design.py --kappa 0.85 [--e-low 0.8] [--tol 0.01] [--delta 0.02]

kappa : share of each value change that one NAV strike picks up (1 = no smoothing)
e_low : true value per share in the low state (last NAV = 1)
tol   : tolerated residual transfer per redeemed share
delta : cost of withholding one dollar for one strike
"""
import argparse
import math


def nav(k, kappa, e):
    """Reported NAV k strikes after a shock to true value e."""
    return e + (1 - kappa) ** k * (1 - e)


def min_horizon(kappa, e, tol):
    """n*: fewest strikes after pricing that bring the residual under tol."""
    if kappa >= 1:
        return 0
    return max(0, math.ceil(math.log(tol / (1 - e)) / math.log(1 - kappa)) - 1)


def holdback(n, kappa, e):
    """h_n: smallest holdback that covers the overpayment at settlement."""
    return 1 - nav(1 + n, kappa, e) / nav(1, kappa, e)


def joint_horizon(kappa, delta, cap=400):
    """Horizon minimising x^n + delta*n*(1-x^n), with x = 1 - kappa."""
    x = 1 - kappa
    return min(range(cap), key=lambda n: x ** n + delta * n * (1 - x ** n))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kappa", type=float, required=True)
    ap.add_argument("--e-low", type=float, default=0.8)
    ap.add_argument("--tol", type=float, default=0.01)
    ap.add_argument("--delta", type=float, default=0.02)
    a = ap.parse_args()
    n, m = min_horizon(a.kappa, a.e_low, a.tol), joint_horizon(a.kappa, a.delta)
    for label, k in (("Tolerance rule n*", n), ("Joint design n0", m)):
        h = holdback(k, a.kappa, a.e_low)
        print(f"{label}: {k} strikes  holdback {h:.1%}  safe LTV {1 - h:.1%}  "
              f"residual per share {(1 - a.kappa) ** (1 + k) * (1 - a.e_low):.2%}")
