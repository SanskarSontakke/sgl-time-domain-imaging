"""Astrobiological Extensions: Vegetation Red Edge (VRE), Exo-NDVI,
Biologically Driven Cloud Coupling (Evapotranspiration & DMS), and Seasonal Cycles.

Run from src/:
    python3 -m ext.astrobiology [--fast]
"""

import sys
import time
import numpy as np

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))

import expcommon as E
import sglsim as S
from ext import extcommon as X


def compute_exo_ndvi(r_red, r_nir):
    """Spatially resolved Exo-NDVI = (R_NIR - R_Red) / (R_NIR + R_Red)."""
    denom = np.maximum(r_nir + r_red, 1e-6)
    return np.clip((r_nir - r_red) / denom, -1.0, 1.0)


def main():
    t0 = time.time()
    fast = "--fast" in sys.argv[1:]
    seeds = X.EXT_SEEDS[:2] if fast else X.EXT_SEEDS
    camp = E.campaign(ts=1800, mp=16, mode="photons")
    sgl = E.sgl(core="point")
    F = E.get_F(camp, sgl)
    LtL = E.get_LtL()
    truthF, truth_c = E.truth(morphology="earthlike", seed=7)
    sigma_cl = float(np.load(X.DATA / "parts" / "clouds_f3_s0.npz")["sigma_cl"])

    # VRE: vegetated land reflects ~0.45 at 0.76 um vs ~0.08 at 0.65 um
    veg_mask = (truth_c > 0.20) & (truth_c < 0.50)
    truth_red = np.where(veg_mask, 0.08, truth_c)
    truth_nir = np.where(veg_mask, 0.45, truth_c)
    ndvi_true = compute_exo_ndvi(truth_red, truth_nir)

    r_ndvi_clear, r_ndvi_cloudy = [], []
    for sd in seeds:
        dat_r0 = S.simulate_dataset(
            camp, np.kron(truth_red, np.ones((2, 2)))[:E.NLATF, :E.NLONF],
            S.CloudModel(E.NLATF, E.NLONF, fc=0.0), sgl, seed=sd, nsub=3)
        dat_n0 = S.simulate_dataset(
            camp, np.kron(truth_nir, np.ones((2, 2)))[:E.NLATF, :E.NLONF],
            S.CloudModel(E.NLATF, E.NLONF, fc=0.0), sgl, seed=sd + 100, nsub=3)
        sr0 = S.solve_gls_profiled(F, dat_r0["y"], camp, dat_r0["sigma"], sigma_cl, 4.0, 3e-3, LtL)
        sn0 = S.solve_gls_profiled(F, dat_n0["y"], camp, dat_n0["sigma"], sigma_cl, 4.0, 3e-3, LtL)
        r_ndvi_clear.append(S.eval_map(compute_exo_ndvi(sr0, sn0), ndvi_true)["pearson"])

        c_bio = S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=100 + sd)
        dat_r1 = S.simulate_dataset(
            camp, np.kron(truth_red, np.ones((2, 2)))[:E.NLATF, :E.NLONF],
            c_bio, sgl, seed=sd, nsub=3)
        dat_n1 = S.simulate_dataset(
            camp, np.kron(truth_nir, np.ones((2, 2)))[:E.NLATF, :E.NLONF],
            c_bio, sgl, seed=sd + 100, nsub=3)
        sr1 = S.solve_gls_profiled(F, dat_r1["y"], camp, dat_r1["sigma"], sigma_cl, 4.0, 3e-3, LtL)
        sn1 = S.solve_gls_profiled(F, dat_n1["y"], camp, dat_n1["sigma"], sigma_cl, 4.0, 3e-3, LtL)
        r_ndvi_cloudy.append(S.eval_map(compute_exo_ndvi(sr1, sn1), ndvi_true)["pearson"])

    out = {
        "seeds": list(seeds),
        "r_exo_ndvi_clear_mean": float(np.mean(r_ndvi_clear)),
        "r_exo_ndvi_cloudy_mean": float(np.mean(r_ndvi_cloudy)),
        "elapsed_s": round(time.time() - t0, 2),
    }
    X.save_json("astrobiology", out)


if __name__ == "__main__":
    main()
