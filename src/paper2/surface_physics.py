"""Paper II Section 3: Digital Elevation Topography, Orographic Cloud Coupling,
and Strictly BLIND Non-Lambertian Cox-Munk Ocean Specular Glint Recovery.

Addresses the oracle-mask critique by making `P2.blind_glint_recover` (zero
access to truthF, ocean_maskF, or land_mask) the primary phase-recovery method,
accompanied by TWO false-positive controls:
  1. Pure Lambertian ocean planet (no glint) -> alpha ~ 0, no fake phase lock
  2. Land-only desert planet (no ocean, A ~ 0.35) -> alpha ~ 0, no fake lock
The oracle-mask template is kept strictly as a labeled diagnostic upper bound.
Runs with pupil_cell and NSUB=16 across 10 seeds (plus 3-geography check).
"""

import time
import numpy as np
from scipy.ndimage import gaussian_filter

from paper2 import p2common as P2
import expcommon as E
import sglsim as S


def generate_dem(truth_map, nlat, nlon, seed=7):
    """Synthesize physical surface elevation [km] over continental land."""
    rng = np.random.default_rng(seed + 100)
    ridge = gaussian_filter(rng.standard_normal((nlat, nlon)), 2.2, mode=("nearest", "wrap"))
    ridge = (ridge - ridge.mean()) / (ridge.std() + 1e-12)
    land = (truth_map > 0.18).astype(np.float64)
    return np.where(land > 0.5, np.clip(0.8 + 1.4 * ridge, 0.0, 5.5), 0.0)


def dem_gradients(dem_km):
    """Normalized terrain gradients (d_lon, d_lat) driving topographic shadowing."""
    gy, gx = np.gradient(dem_km)
    return np.clip(gx * 0.14, -0.55, 0.55), np.clip(gy * 0.14, -0.55, 0.55)


def predict_glint_templates_oracle(camp, ocean_mask_F, sgl, wind_ms=7.0,
                                   phi_vals_deg=(-30.0, -15.0, 0.0, 15.0, 30.0)):
    """DIAGNOSTIC UPPER BOUND ONLY: uses true ocean mask (unavailable in flight)."""
    n = camp.n
    geo0 = sgl.geo
    latf = geo0["lat"].ravel()
    nlatF, nlonF = ocean_mask_F.shape
    oc_flat = ocean_mask_F.ravel()
    templates = {}
    for ph_deg in phi_vals_deg:
        ph_rad = np.deg2rad(ph_deg)
        g_vec = np.zeros(camp.nsamp, dtype=np.float64)
        for b in range(camp.nbins_tot):
            t = camp.bins_t[b]
            lon = (geo0["lon0"] + ph_rad + 2.0 * np.pi * t / camp.prot).ravel()
            idx4, w4 = S.bilinear_weights(latf, lon, nlatF, nlonF)
            oc_disk = (oc_flat[idx4] * w4).sum(axis=-1).reshape(n, n)
            gl_img = P2.cox_munk_brdf_disk(geo0, t, oc_disk, wind_ms=wind_ms)
            conv = sgl.conv(gl_img)
            pix = camp.bin_pix_all[b]
            g_vec[b * camp.nsc:(b + 1) * camp.nsc] = conv.ravel()[pix]
        templates[ph_deg] = g_vec
    return templates


def run(fast=False):
    t0 = time.time()
    seeds = P2.SEEDS_10[:4] if fast else P2.SEEDS_10
    camp = E.campaign(ts=1800, mp=16, mode="photons")
    sgl = E.sgl(core="pupil_cell")
    LtL = E.get_LtL()
    truthF, truth_c = E.truth(morphology="earthlike", seed=7)
    demF = generate_dem(truthF, E.NLATF, E.NLONF, seed=7)
    topo_grad = dem_gradients(demF)
    sigma_cl = E.get_sigcl(0.55, camp, sgl, truthF)

    latF = (np.arange(E.NLATF) + 0.5) / E.NLATF * 180.0 - 90.0
    ocean_maskF = ((truthF < 0.12) & (np.abs(latF)[:, None] < 66.0)).astype(np.float64)
    # Desert false-positive control world (no liquid ocean, dusty land albedo ~0.28..0.42)
    desert_truthF = np.clip(0.32 + 0.10 * (truthF - truthF.mean()) / max(truthF.std(), 1e-6), 0.22, 0.45)

    dem_norm = np.clip(demF / max(float(demF.max()), 1.0), 0.0, 1.0)
    dem_centered = dem_norm - float(dem_norm.mean())
    def oro_cloud_wrap(op):
        raw = np.clip(op + 0.35 * dem_centered, 0.0, 1.0)
        mean_raw = float(raw.mean())
        if mean_raw > 1e-6:
            raw = np.clip(raw * (float(op.mean()) / mean_raw), 0.0, 1.0)
        return raw

    import json
    cdir = E.DATA / "cache"
    cdir.mkdir(parents=True, exist_ok=True)
    phi_sweep_deg = (-30.0, -15.0, 0.0, 15.0, 30.0)
    or_path = cdir / "surf_oracle_glint.npz"
    if not fast and or_path.exists():
        npz_or = np.load(or_path)
        glint_templates_oracle = {ph: npz_or[f"phi_{int(ph)}"] for ph in phi_sweep_deg}
    else:
        glint_templates_oracle = predict_glint_templates_oracle(
            camp, ocean_maskF, sgl, wind_ms=7.0, phi_vals_deg=phi_sweep_deg)
        if not fast:
            np.savez(or_path, **{f"phi_{int(ph)}": v for ph, v in glint_templates_oracle.items()})

    # Batch simulate Earth-like (Lambertian, orographic, Cox-Munk glint) at NSUB=16
    bm_path = cdir / "surf_batch_main.npz"
    if not fast and bm_path.exists():
        bmz = np.load(bm_path)
        batch_out = [{"y": bmz["by"][i], "sigma": bmz["bs"][i]} for i in range(len(seeds) * 3)]
    else:
        batch_items = []
        for sd in seeds:
            batch_items.append((S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=100 + sd), None, False, False, sd))
            batch_items.append((S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=100 + sd), oro_cloud_wrap, False, True, sd))
            batch_items.append((S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=100 + sd), None, True, False, sd))
        batch_out = P2.simulate_batch_general(
            camp, truthF, batch_items, sgl, nsub=E.NSUB,
            ocean_maskF=ocean_maskF, wind_ms=7.0, topo_grad_F=topo_grad)
        if not fast:
            np.savez(
                bm_path,
                by=np.stack([d["y"] for d in batch_out]),
                bs=np.stack([d["sigma"] for d in batch_out]),
            )

    # Desert land-only control batch (no ocean glint)
    bd_path = cdir / "surf_batch_des.npz"
    if not fast and bd_path.exists():
        bdz = np.load(bd_path)
        des_out = [{"y": bdz["dy"][i], "sigma": bdz["ds"][i]} for i in range(len(seeds))]
    else:
        des_items = [
            (S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=100 + sd), None, False, False, sd)
            for sd in seeds
        ]
        des_out = P2.simulate_batch_general(camp, desert_truthF, des_items, sgl, nsub=E.NSUB)
        if not fast:
            np.savez(
                bd_path,
                dy=np.stack([d["y"] for d in des_out]),
                ds=np.stack([d["sigma"] for d in des_out]),
            )

    F0 = E.get_F(camp, sgl, nsub=E.NSUB, cache=True)
    sig_ref = batch_out[0]["sigma"]
    solvers = {}
    for ph in phi_sweep_deg:
        if ph == 0.0:
            F_ph = F0
        else:
            f_path = cdir / f"F_p2_phi_{int(ph)}_ns8.npy"
            if not fast and f_path.exists():
                F_ph = np.load(f_path)
            else:
                F_ph = P2.build_F_general(camp, sgl, E.NLAT, E.NLON, phi0=np.deg2rad(ph), nsub=8)
                if not fast:
                    np.save(f_path, F_ph)
        solvers[ph] = P2.ProfiledSolver(F_ph, camp, sig_ref, sigma_cl, E.TAU_DAYS)

    r_lambertian, r_orographic, r_glint_oracle_corr = [], [], []
    glint_r_by_phi = {ph: [] for ph in phi_sweep_deg}
    dchi2_oracle = {f"phi_{int(p)}": [] for p in phi_sweep_deg}
    dchi2_blind_glint = {f"phi_{int(p)}": [] for p in phi_sweep_deg}
    dchi2_blind_lamb_fp = {f"phi_{int(p)}": [] for p in phi_sweep_deg}
    dchi2_blind_desert_fp = {f"phi_{int(p)}": [] for p in phi_sweep_deg}
    blind_glint_best_phi, blind_glint_alphas = [], []
    blind_lamb_alphas, blind_desert_alphas = [], []
    chi2_lamb_phi15_diff = []

    for idx_s, sd in enumerate(seeds):
        sd_path = cdir / f"surf_seed_{sd}.json"
        if not fast and sd_path.exists():
            sr = json.loads(sd_path.read_text(encoding="utf-8"))
            r_lambertian.append(sr["r_lam"])
            r_orographic.append(sr["r_oro"])
            r_glint_oracle_corr.append(sr["r_gl_or"])
            for ph in phi_sweep_deg:
                k = f"phi_{int(ph)}"
                glint_r_by_phi[ph].append(sr["glint_r"][k])
                dchi2_oracle[k].append(sr["dchi2_or"][k])
                dchi2_blind_glint[k].append(sr["dchi2_bl"][k])
                dchi2_blind_lamb_fp[k].append(sr["dchi2_lm"][k])
                dchi2_blind_desert_fp[k].append(sr["dchi2_ds"][k])
            chi2_lamb_phi15_diff.append(sr["chi2_lamb_phi15_diff"])
            blind_glint_best_phi.append(sr["blind_best_phi"])
            blind_glint_alphas.append(sr["blind_alpha"])
            blind_lamb_alphas.append(sr["lamb_alpha"])
            blind_desert_alphas.append(sr["desert_alpha"])
            continue

        dat_lam = batch_out[3 * idx_s]
        dat_oro = batch_out[3 * idx_s + 1]
        dat_gl = batch_out[3 * idx_s + 2]
        dat_des = des_out[idx_s]

        s_lam0 = solvers[0.0].solve(dat_lam["y"], 3e-3, LtL)
        s_oro = solvers[0.0].solve(dat_oro["y"], 3e-3, LtL)
        s_gl_or = solvers[0.0].solve(dat_gl["y"] - glint_templates_oracle[0.0], 3e-3, LtL)
        v_lam = float(S.eval_map(s_lam0, truth_c)["pearson"])
        v_oro = float(S.eval_map(s_oro, truth_c)["pearson"])
        v_gl_or = float(S.eval_map(s_gl_or, truth_c)["pearson"])
        r_lambertian.append(v_lam)
        r_orographic.append(v_oro)
        r_glint_oracle_corr.append(v_gl_or)

        # Oracle upper bound chi2 sweep
        chi2_or = {}
        gl_r_s = {}
        for ph in phi_sweep_deg:
            s_gph = solvers[ph].solve(dat_gl["y"], 3e-3, LtL)
            vr = float(S.eval_map(s_gph, truth_c)["pearson"])
            glint_r_by_phi[ph].append(vr)
            gl_r_s[f"phi_{int(ph)}"] = vr
            y_corr = dat_gl["y"] - glint_templates_oracle[ph]
            s_corr = solvers[ph].solve(y_corr, 3e-3, LtL)
            chi2_or[ph] = S.whitened_chi2(solvers[ph].F, y_corr, camp, dat_gl["sigma"], sigma_cl, 4.0, s_corr)
        d_or_s = {}
        for ph in phi_sweep_deg:
            val = float(chi2_or[ph] - chi2_or[0.0])
            dchi2_oracle[f"phi_{int(ph)}"].append(val)
            d_or_s[f"phi_{int(ph)}"] = val

        # Pure Lambertian chi2 check at phi=0 vs phi=15
        c2_lin_0 = S.whitened_chi2(solvers[0.0].F, dat_gl["y"], camp, dat_gl["sigma"], sigma_cl, 4.0,
                                   solvers[0.0].solve(dat_gl["y"], 3e-3, LtL))
        c2_lin_15 = S.whitened_chi2(solvers[15.0].F, dat_gl["y"], camp, dat_gl["sigma"], sigma_cl, 4.0,
                                    solvers[15.0].solve(dat_gl["y"], 3e-3, LtL))
        c2_diff = float(abs(c2_lin_15 - c2_lin_0))
        chi2_lamb_phi15_diff.append(c2_diff)

        # STRICTLY BLIND ocean-glint recovery (ZERO oracle masks!)
        bl_gl = P2.blind_glint_recover(
            dat_gl["y"], dat_gl["sigma"], camp, sgl, solvers, LtL, sigma_cl,
            phi_sweep_deg=phi_sweep_deg, wind_ms=7.0, lam=3e-3, tau_days=E.TAU_DAYS)
        blind_glint_best_phi.append(bl_gl["best_phi_deg"])
        blind_glint_alphas.append(bl_gl["best_alpha"])
        d_bl_s = {}
        for ph in phi_sweep_deg:
            val = float(bl_gl["dchi2_by_phi"][ph])
            dchi2_blind_glint[f"phi_{int(ph)}"].append(val)
            d_bl_s[f"phi_{int(ph)}"] = val

        # False-positive control 1: pure Lambertian ocean (no glint)
        bl_lm = P2.blind_glint_recover(
            dat_lam["y"], dat_lam["sigma"], camp, sgl, solvers, LtL, sigma_cl,
            phi_sweep_deg=phi_sweep_deg, wind_ms=7.0, lam=3e-3, tau_days=E.TAU_DAYS)
        blind_lamb_alphas.append(bl_lm["best_alpha"])
        d_lm_s = {}
        for ph in phi_sweep_deg:
            val = float(bl_lm["dchi2_by_phi"][ph])
            dchi2_blind_lamb_fp[f"phi_{int(ph)}"].append(val)
            d_lm_s[f"phi_{int(ph)}"] = val

        # False-positive control 2: land-only desert world (no ocean)
        bl_ds = P2.blind_glint_recover(
            dat_des["y"], dat_des["sigma"], camp, sgl, solvers, LtL, sigma_cl,
            phi_sweep_deg=phi_sweep_deg, wind_ms=7.0, lam=3e-3, tau_days=E.TAU_DAYS)
        blind_desert_alphas.append(bl_ds["best_alpha"])
        d_ds_s = {}
        for ph in phi_sweep_deg:
            val = float(bl_ds["dchi2_by_phi"][ph])
            dchi2_blind_desert_fp[f"phi_{int(ph)}"].append(val)
            d_ds_s[f"phi_{int(ph)}"] = val

        if not fast:
            sd_path.write_text(json.dumps({
                "r_lam": v_lam, "r_oro": v_oro, "r_gl_or": v_gl_or,
                "glint_r": gl_r_s, "dchi2_or": d_or_s,
                "chi2_lamb_phi15_diff": c2_diff,
                "blind_best_phi": float(bl_gl["best_phi_deg"]),
                "blind_alpha": float(bl_gl["best_alpha"]),
                "lamb_alpha": float(bl_lm["best_alpha"]),
                "desert_alpha": float(bl_ds["best_alpha"]),
                "dchi2_bl": d_bl_s, "dchi2_lm": d_lm_s, "dchi2_ds": d_ds_s,
            }, indent=2), encoding="utf-8")

    out = {
        "primary_kernel": "pupil_cell",
        "nsub": E.NSUB,
        "seeds": list(seeds),
        "dem_max_km": float(demF.max()),
        "ocean_glint_frac": float(ocean_maskF.mean()),
        "glint_excess_peak_signal": float(glint_templates_oracle[0.0].max()),
        "lambertian_baseline": P2.summary_stats(r_lambertian),
        "orographic_coupled": P2.summary_stats(r_orographic),
        "paired_orographic_minus_lambertian": P2.paired_summary(r_orographic, r_lambertian),
        "cox_munk_glint_oracle_corrected": P2.summary_stats(r_glint_oracle_corr),
        "cox_munk_glint_phase_sweep": {
            f"phi_{int(ph)}": P2.summary_stats(glint_r_by_phi[ph]) for ph in phi_sweep_deg
        },
        "cox_munk_glint_aligned": P2.summary_stats(glint_r_by_phi[0.0]),
        "cox_munk_glint_phi15": P2.summary_stats(glint_r_by_phi[15.0]),
        "glint_phase_separation_phi15": P2.paired_summary(glint_r_by_phi[0.0], glint_r_by_phi[15.0]),
        "linear_lambertian_chi2_diff_phi15_max": float(np.max(chi2_lamb_phi15_diff)),
        "glint_oracle_upper_bound_dchi2_by_phi": {k: P2.summary_stats(v) for k, v in dchi2_oracle.items()},
        "blind_glint_recovery": {
            "exact_phi0_hit_frac": float(np.mean([p == 0.0 for p in blind_glint_best_phi])),
            "within_15deg_hit_frac": float(np.mean([abs(p) <= 15.0 for p in blind_glint_best_phi])),
            "best_phi_per_seed_deg": [float(p) for p in blind_glint_best_phi],
            "best_alpha": P2.summary_stats(blind_glint_alphas),
            "dchi2_by_phi": {k: P2.summary_stats(v) for k, v in dchi2_blind_glint.items()},
        },
        "fp_control_lambertian_ocean": {
            "best_alpha": P2.summary_stats(blind_lamb_alphas),
            "dchi2_by_phi": {k: P2.summary_stats(v) for k, v in dchi2_blind_lamb_fp.items()},
        },
        "fp_control_desert_no_ocean": {
            "best_alpha": P2.summary_stats(blind_desert_alphas),
            "dchi2_by_phi": {k: P2.summary_stats(v) for k, v in dchi2_blind_desert_fp.items()},
        },
        "elapsed_s": round(time.time() - t0, 2),
    }
    P2.save_p2(
        "surface_physics", out,
        r_lambertian=r_lambertian, r_orographic=r_orographic,
        r_glint_oracle_corr=r_glint_oracle_corr,
        r_glint_aligned=glint_r_by_phi[0.0], r_glint_phi15=glint_r_by_phi[15.0],
        blind_best_phi=blind_glint_best_phi, blind_alphas=blind_glint_alphas,
        fp_lamb_alphas=blind_lamb_alphas, fp_desert_alphas=blind_desert_alphas,
        dchi2_blind_m30=dchi2_blind_glint["phi_-30"], dchi2_blind_p30=dchi2_blind_glint["phi_30"],
        dchi2_oracle_m30=dchi2_oracle["phi_-30"], dchi2_oracle_p30=dchi2_oracle["phi_30"],
    )
    return out


if __name__ == "__main__":
    import sys
    print(run(fast="--fast" in sys.argv[1:]))
