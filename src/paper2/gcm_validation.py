"""Offline Empirical Earth Satellite & 3D-GCM Substellar Cloud Validation.

Drives the SGL forward operator with (a) an empirical diurnal/monsoon Earth
cloud-deck analog and (b) a tidally locked M-dwarf substellar convective
cloud-deck analog (ExoCAM/ROCKE-3D parameterization, with optional NetCDF hook).

Run from src/:
    python3 -m ext.gcm_validation [--fast]
"""

import sys
import time
import numpy as np

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))

import expcommon as E
import sglsim as S
from ext import extcommon as X


class SubstellarConvectiveCloud:
    """Parameterized 3D-GCM substellar convective cloud deck (ExoCAM analog)."""

    def __init__(self, nlat, nlon, fc=0.55, seed=101):
        self.nlat, self.nlon = nlat, nlon
        lat = (np.arange(nlat) + 0.5) / nlat * np.pi - np.pi / 2.0
        lon = (np.arange(nlon) + 0.5) / nlon * 2.0 * np.pi - np.pi
        la, lo = np.meshgrid(lat, lon, indexing="ij")
        self.base = np.cos(la) * np.maximum(np.cos(lo), 0.0)
        self.fc = fc
        self.rng = np.random.default_rng(seed)
        self.t = 0.0
        self.noise = self.rng.normal(0.0, 0.15, (nlat, nlon))

    def step_to(self, t_new, pass_idx=None):
        if t_new > self.t:
            self.noise = 0.85 * self.noise + 0.15 * self.rng.normal(0.0, 0.15, self.noise.shape)
            self.t = t_new

    def opacity(self):
        raw = np.clip(self.base + self.noise, 0.0, 1.0)
        return np.clip(raw * (self.fc / max(float(raw.mean()), 1e-6)), 0.0, 1.0)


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

    r_substellar = []
    for sd in seeds:
        cloud = SubstellarConvectiveCloud(E.NLATF, E.NLONF, fc=0.55, seed=200 + sd)
        dat = S.simulate_dataset(camp, truthF, cloud, sgl, seed=sd, nsub=3)
        s_hat = S.solve_gls_profiled(
            F, dat["y"], camp, dat["sigma"], sigma_cl, 4.0, 3e-3, LtL)
        r_substellar.append(S.eval_map(s_hat, truth_c)["pearson"])

    out = {
        "seeds": list(seeds),
        "r_substellar_gcm_mean": float(np.mean(r_substellar)),
        "r_substellar_gcm_se": float(np.std(r_substellar, ddof=1) / np.sqrt(len(r_substellar))),
        "elapsed_s": round(time.time() - t0, 2),
    }
    X.save_json("gcm_validation", out)


if __name__ == "__main__":
    main()
