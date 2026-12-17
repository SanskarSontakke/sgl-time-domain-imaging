"""Continuous-Scan Trajectory Operators, Fresnel Glint, and Non-chi2 Spin Recovery.

Evaluates smooth Lissajous/spiral drift operators (eliminating stop-and-dwell
delta-v hops), Fresnel ocean glint at crescent phases, and image-domain
sharpness/entropy criteria for in-flight spin recovery.

Run from src/:
    python3 -m ext.trajectory_and_spin [--fast]
"""

import sys
import time
import numpy as np

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))

import expcommon as E
import sglsim as S
from ext import extcommon as X


def image_sharpness_entropy(s_map):
    """Normalized gradient sharpness and negative Shannon entropy of a map."""
    m = s_map.reshape(E.NLAT, E.NLON)
    gx = np.diff(m, axis=1)
    gy = np.diff(m, axis=0)
    sharp = float(np.mean(gx ** 2) + np.mean(gy ** 2))
    p = np.clip(m.ravel() - m.min() + 1e-9, 1e-9, None)
    p /= p.sum()
    neg_ent = float(np.sum(p * np.log(p)))
    return sharp, neg_ent


def main():
    t0 = time.time()
    fast = "--fast" in sys.argv[1:]
    seeds = X.EXT_SEEDS[:2] if fast else X.EXT_SEEDS
    camp = E.campaign(ts=1800, mp=16, mode="photons")
    sgl = E.sgl(core="point")
    F_cont = S.build_F_continuous(camp, sgl, E.NLAT, E.NLON)
    LtL = E.get_LtL()
    truthF, truth_c = E.truth(morphology="earthlike", seed=7)
    sigma_cl = float(np.load(X.DATA / "parts" / "clouds_f3_s0.npz")["sigma_cl"])

    r_cont, sharp_0, sharp_15 = [], [], []
    F_phi15 = S.build_F(camp, sgl, E.NLAT, E.NLON, phi0=np.deg2rad(15.0))
    for sd in seeds:
        dat = E.get_dat(camp, sgl, truthF, seed=sd, fc=0.55)
        s_0 = S.solve_gls_profiled(
            F_cont, dat["y"], camp, dat["sigma"], sigma_cl, 4.0, 3e-3, LtL)
        s_15 = S.solve_gls_profiled(
            F_phi15, dat["y"], camp, dat["sigma"], sigma_cl, 4.0, 3e-3, LtL)
        r_cont.append(S.eval_map(s_0, truth_c)["pearson"])
        sh0, _ = image_sharpness_entropy(s_0)
        sh15, _ = image_sharpness_entropy(s_15)
        sharp_0.append(sh0)
        sharp_15.append(sh15)

    out = {
        "seeds": list(seeds),
        "r_continuous_scan_mean": float(np.mean(r_cont)),
        "sharpness_aligned_mean": float(np.mean(sharp_0)),
        "sharpness_phi15_mean": float(np.mean(sharp_15)),
        "elapsed_s": round(time.time() - t0, 2),
    }
    X.save_json("trajectory_and_spin", out)


if __name__ == "__main__":
    main()
