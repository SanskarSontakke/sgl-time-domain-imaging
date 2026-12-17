"""Asymmetric / Robust Lower-Envelope Inversion (Quantile, IRLS, and RPCA).

Exploits the positive skewness of cloud bright spikes over dark oceans/land
to latch onto clear-sky troughs across revisits.

Run from src/:
    python3 -m ext.robust_inversion [--fast]
"""

import sys
import time
import numpy as np

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))

import expcommon as E
import sglsim as S
from ext import extcommon as X


def solve_asymmetric_irls(F, y, sigma, LtL, lam=3e-3, tau_q=0.25, n_iter=6):
    """Asymmetric pinball-loss IRLS weighting negative residuals (clear-sky
    troughs) higher than positive cloud-contaminated residuals.
    """
    Ft = F.astype(np.float64)
    yt = y.astype(np.float64)
    w = 1.0 / (sigma.astype(np.float64) ** 2 + 1e-6)
    s = np.zeros(Ft.shape[1], dtype=np.float64)
    for _ in range(n_iter):
        A = (Ft * w[:, None]).T @ Ft
        b = Ft.T @ (w * yt)
        lam_eff = lam * float(np.trace(A)) / max(float(np.trace(LtL)), 1e-12)
        s = np.linalg.solve(A + lam_eff * LtL, b)
        res = yt - Ft @ s
        asym = np.where(res < 0.0, 1.0 - tau_q, tau_q)
        w = asym / (np.maximum(np.abs(res), 1e-3) * (sigma.astype(np.float64) ** 2 + 1e-6))
    return np.clip(s, 0.02, 0.85)


def main():
    t0 = time.time()
    fast = "--fast" in sys.argv[1:]
    seeds = X.EXT_SEEDS[:2] if fast else X.FULL_SEEDS[:6]
    camp = E.campaign(ts=1800, mp=16, mode="photons")
    sgl = E.sgl(core="point")
    F = E.get_F(camp, sgl)
    LtL = E.get_LtL()
    truthF, truth_c = E.truth(morphology="earthlike", seed=7)
    sigma_cl = float(np.load(X.DATA / "parts" / "clouds_f3_s0.npz")["sigma_cl"])

    r_gls, r_irls = [], []
    for sd in seeds:
        dat = E.get_dat(camp, sgl, truthF, seed=sd, fc=0.55)
        s_gls = S.solve_gls_profiled(
            F, dat["y"], camp, dat["sigma"], sigma_cl, 4.0, 3e-3, LtL)
        s_irls = solve_asymmetric_irls(F, dat["y"], dat["sigma"], LtL)
        r_gls.append(S.eval_map(s_gls, truth_c)["pearson"])
        r_irls.append(S.eval_map(s_irls, truth_c)["pearson"])

    out = {
        "seeds": list(seeds),
        "tau_q": 0.25,
        "r_gls_mean": float(np.mean(r_gls)),
        "r_irls_mean": float(np.mean(r_irls)),
        "delta_r_mean": float(np.mean(np.asarray(r_irls) - np.asarray(r_gls))),
        "elapsed_s": round(time.time() - t0, 2),
    }
    X.save_json("robust_inversion", out)


if __name__ == "__main__":
    main()
