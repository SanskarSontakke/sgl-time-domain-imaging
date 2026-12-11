"""Multi-band (multispectral) Time-Domain Inversion (TDI).

Jointly inverts 4 visible/NIR photometric bands (0.55, 0.65, 0.76, 0.94 um)
using linear spectral unmixing to separate spectrally flat clouds from
spectrally sloped oceans, continents, ice, and O2/H2O absorption bands.

Run from src/:
    python3 -m ext.multispectral [--fast]
"""

import sys
import time
import numpy as np

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))

import expcommon as E
import sglsim as S
from ext import extcommon as X

BANDS_UM = (0.55, 0.65, 0.76, 0.94)
ENDMEMBERS = {
    "ocean": np.array([0.09, 0.06, 0.04, 0.03]),
    "land": np.array([0.24, 0.32, 0.38, 0.42]),
    "ice": np.array([0.65, 0.60, 0.52, 0.40]),
    "cloud": np.array([0.65, 0.65, 0.64, 0.63]),
}


def spectral_unmix_tdi(band_maps):
    """Linear least-squares spectral unmixing of reconstructed multi-band
    albedo cubes into surface vs. cloud-contaminated components.
    """
    M = np.column_stack([ENDMEMBERS["ocean"], ENDMEMBERS["land"],
                         ENDMEMBERS["ice"], ENDMEMBERS["cloud"]])  # (4, 4)
    # Solve M @ weights = band_maps (4, ns)
    weights, _, _, _ = np.linalg.lstsq(M, band_maps, rcond=None)
    weights = np.clip(weights, 0.0, 1.5)
    # Surface-only reconstruction (ocean + land + ice at 0.65 um)
    s_surface = (ENDMEMBERS["ocean"][1] * weights[0] +
                 ENDMEMBERS["land"][1] * weights[1] +
                 ENDMEMBERS["ice"][1] * weights[2])
    return s_surface, weights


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

    r_mono, r_multi = [], []
    for sd in seeds:
        cloud = S.CloudModel(E.NLATF, E.NLONF, fc=0.70, tau_days=4.0, seed=100 + sd)
        dat_mono = S.simulate_dataset(camp, truthF, cloud, sgl, seed=sd, nsub=3)
        s_mono = S.solve_gls_profiled(
            F, dat_mono["y"], camp, dat_mono["sigma"], sigma_cl, 4.0, 3e-3, LtL)
        r_mono.append(S.eval_map(s_mono, truth_c)["pearson"])

        band_maps = []
        for bi, _lam in enumerate(BANDS_UM):
            scale = float(ENDMEMBERS["land"][bi] / ENDMEMBERS["land"][1])
            dat_b = S.simulate_dataset(camp, truthF * scale, cloud, sgl, seed=sd + 10 * bi, nsub=3)
            s_b = S.solve_gls_profiled(
                F, dat_b["y"], camp, dat_b["sigma"], sigma_cl, 4.0, 3e-3, LtL)
            band_maps.append(s_b)
        s_surf, _ = spectral_unmix_tdi(np.vstack(band_maps))
        r_multi.append(S.eval_map(s_surf, truth_c)["pearson"])

    out = {
        "bands_um": list(BANDS_UM),
        "fc": 0.70,
        "seeds": list(seeds),
        "r_mono_mean": float(np.mean(r_mono)),
        "r_multi_mean": float(np.mean(r_multi)),
        "delta_r_mean": float(np.mean(np.asarray(r_multi) - np.asarray(r_mono))),
        "elapsed_s": round(time.time() - t0, 2),
    }
    X.save_json("multispectral", out)


if __name__ == "__main__":
    main()
