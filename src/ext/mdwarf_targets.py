"""Dedicated M-dwarf target simulation: Proxima Centauri b and Ross 128 b.

Tests synchronous (1:1) and 3:2 spin-orbit resonant states over 8-9 full
orbits in 90 days, replacing the 1-year Earth-orbit proxy with realistic
M-dwarf orbital phase sweeps.

Run from src/:
    python3 -m ext.mdwarf_targets [--fast]
"""

import json
import sys
import time
import numpy as np

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))

import expcommon as E
import sglsim as S
from ext import extcommon as X


TARGETS = {
    "proxima_b": {"p_orb_days": 11.186, "dist_pc": 1.30},
    "ross_128_b": {"p_orb_days": 9.866, "dist_pc": 3.37},
}


def simulate_mdwarf_case(name, p_orb_days, resonance, camp, sgl, truthF, truth_c,
                         sigma_cl, seed):
    """Simulate an M-dwarf planet with P_rot = P_orb (1:1) or 2/3 P_orb (3:2)."""
    p_rot_s = (p_orb_days * 86400.0) if resonance == "1:1" else (2.0 / 3.0 * p_orb_days * 86400.0)
    F = S.build_F(camp, sgl, E.NLAT, E.NLON, prot_assumed=p_rot_s, nsub=3)
    cloud = S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=100 + seed)
    dat = S.simulate_dataset(camp, truthF, cloud, sgl, seed=seed, nsub=3)
    LtL = S.build_laplacian(E.NLAT, E.NLON)
    s_hat = S.solve_gls_profiled(
        F, dat["y"], camp, dat["sigma"], sigma_cl, 4.0, 3e-3, LtL,
        white=True, deflate=True, anchor=True)
    return S.eval_map(s_hat, truth_c)


def main():
    t0 = time.time()
    fast = "--fast" in sys.argv[1:]
    seeds = X.EXT_SEEDS[:2] if fast else X.FULL_SEEDS
    camp = E.campaign(ts=1800, mp=16, mode="photons")
    sgl = E.sgl(core="point")
    truthF, truth_c = E.truth(morphology="earthlike", seed=7)
    sigma_cl = float(np.load(X.DATA / "parts" / "clouds_f3_s0.npz")["sigma_cl"])

    out = {"seeds": list(seeds), "targets": {}}
    for tname, props in TARGETS.items():
        out["targets"][tname] = {}
        for res in ("1:1", "3:2"):
            r_vals, ssim_vals = [], []
            for sd in seeds:
                ev = simulate_mdwarf_case(
                    tname, props["p_orb_days"], res, camp, sgl,
                    truthF, truth_c, sigma_cl, sd)
                r_vals.append(ev["pearson"])
                ssim_vals.append(ev["ssim"])
            r_arr = np.asarray(r_vals)
            s_arr = np.asarray(ssim_vals)
            out["targets"][tname][res] = {
                "p_orb_days": props["p_orb_days"],
                "n_orbits_90d": round(90.0 / props["p_orb_days"], 2),
                "r_mean": float(r_arr.mean()),
                "r_se": float(r_arr.std(ddof=1) / np.sqrt(len(r_arr))),
                "ssim_mean": float(s_arr.mean()),
                "ssim_se": float(s_arr.std(ddof=1) / np.sqrt(len(s_arr))),
            }

    out["elapsed_s"] = round(time.time() - t0, 2)
    X.save_json("mdwarf_targets", out)


if __name__ == "__main__":
    main()
