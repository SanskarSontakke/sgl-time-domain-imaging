"""Paper II Section 3: Digital Elevation Topography, Orographic Cloud Coupling,
and Non-Lambertian Cox-Munk Ocean Specular Glint BRDF.

Models terrain elevation, topographic slope shadowing, altitude-dependent
orographic cloud nucleation, and instantaneous Cox-Munk Fresnel ocean glint,
quantifying how glint breaks both map-domain and chi2 phase degeneracies.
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


def predict_glint_templates(camp, ocean_mask_F, sgl, wind_ms=7.0,
                            phi_vals_deg=(-30.0, -15.0, 0.0, 15.0, 30.0)):
    """Precompute pure noiseless Cox-Munk ocean glint excess light curves g(phi0)."""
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
    seeds = P2.SEEDS_10[:3] if fast else P2.SEEDS_10
    camp = E.campaign(ts=1800, mp=16, mode="photons")
    sgl = E.sgl(core="point")
    LtL = E.get_LtL()
    truthF, truth_c = E.truth(morphology="earthlike", seed=7)
    demF = generate_dem(truthF, E.NLATF, E.NLONF, seed=7)
    topo_grad = dem_gradients(demF)
    sigma_cl = float(np.load(E.DATA / "parts" / "clouds_f3_s0.npz")["sigma_cl"])

    # Ice-free liquid ocean mask (|lat| < 66 deg, albedo < 0.12)
    latF = (np.arange(E.NLATF) + 0.5) / E.NLATF * 180.0 - 90.0
    ocean_maskF = ((truthF < 0.12) & (np.abs(latF)[:, None] < 66.0)).astype(np.float64)

    # Altitude-dependent orographic cloud nucleation preserving global cloud cover
    dem_norm = np.clip(demF / max(float(demF.max()), 1.0), 0.0, 1.0)
    dem_centered = dem_norm - float(dem_norm.mean())
    def oro_cloud_wrap(op):
        raw = np.clip(op + 0.35 * dem_centered, 0.0, 1.0)
        mean_raw = float(raw.mean())
        if mean_raw > 1e-6:
            raw = np.clip(raw * (float(op.mean()) / mean_raw), 0.0, 1.0)
        return raw

    F0 = E.get_F(camp, sgl)
    phi_sweep_deg = (-30.0, -15.0, 0.0, 15.0, 30.0)
    glint_templates = predict_glint_templates(camp, ocean_maskF, sgl, wind_ms=7.0,
                                              phi_vals_deg=phi_sweep_deg)

    dat_ref = E.get_dat(camp, sgl, truthF, seed=seeds[0], fc=0.55)
    sig_ref = dat_ref["sigma"]
    F0_n1 = P2.build_F_general(camp, sgl, E.NLAT, E.NLON, phi0=0.0, nsub=1)
    solvers = {0.0: P2.ProfiledSolver(F0, camp, sig_ref, sigma_cl, 4.0)}
    solvers_n1 = {0.0: P2.ProfiledSolver(F0_n1, camp, sig_ref, sigma_cl, 4.0)}
    for ph in phi_sweep_deg:
        if ph == 0.0:
            continue
        F_ph = P2.build_F_general(camp, sgl, E.NLAT, E.NLON, phi0=np.deg2rad(ph), nsub=1)
        sol_ph = P2.ProfiledSolver(F_ph, camp, sig_ref, sigma_cl, 4.0)
        solvers[ph] = sol_ph
        solvers_n1[ph] = sol_ph

    r_lambertian, r_orographic, r_glint_corrected = [], [], []
    glint_r_by_phi = {ph: [] for ph in phi_sweep_deg}
    chi2_lamb_phi15_diff = []
    dchi2_glint_model = {f"phi_{int(p)}": [] for p in phi_sweep_deg}

    # Batch simulate all seeds x 3 regimes (lambertian, orographic, cox-munk glint) in ONE shared geometry pass!
    batch_items = []
    for sd in seeds:
        c_base = S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=100 + sd)
        c_oro = S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=100 + sd)
        c_gl = S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=100 + sd)
        batch_items.append((c_base, None, False, False, sd))
        batch_items.append((c_oro, oro_cloud_wrap, False, True, sd))
        batch_items.append((c_gl, None, True, False, sd))

    batch_out = P2.simulate_batch_general(
        camp, truthF, batch_items, sgl, nsub=3,
        ocean_maskF=ocean_maskF, wind_ms=7.0, topo_grad_F=topo_grad)

    for idx_s, sd in enumerate(seeds):
        dat_lam = batch_out[3 * idx_s]
        dat_oro = batch_out[3 * idx_s + 1]
        dat_gl = batch_out[3 * idx_s + 2]

        s_lam0 = solvers[0.0].solve(dat_lam["y"], 3e-3, LtL)
        s_oro = solvers[0.0].solve(dat_oro["y"], 3e-3, LtL)
        s_gl_corr = solvers[0.0].solve(dat_gl["y"] - glint_templates[0.0], 3e-3, LtL)
        r_lambertian.append(S.eval_map(s_lam0, truth_c)["pearson"])
        r_orographic.append(S.eval_map(s_oro, truth_c)["pearson"])
        r_glint_corrected.append(S.eval_map(s_gl_corr, truth_c)["pearson"])

        # Raw phase sweep on glint data & uniform-nsub=1 Lambertian+Glint chi2 likelihood
        chi2_joint = {}
        for ph in phi_sweep_deg:
            s_gph = solvers[ph].solve(dat_gl["y"], 3e-3, LtL)
            glint_r_by_phi[ph].append(S.eval_map(s_gph, truth_c)["pearson"])
            y_corr = dat_gl["y"] - glint_templates[ph]
            s_corr_ph = solvers_n1[ph].solve(y_corr, 3e-3, LtL)
            chi2_joint[ph] = S.whitened_chi2(
                solvers_n1[ph].F, y_corr, camp, dat_gl["sigma"], sigma_cl, 4.0, s_corr_ph)

        base_c2 = chi2_joint[0.0]
        for ph in phi_sweep_deg:
            dchi2_glint_model[f"phi_{int(ph)}"].append(float(chi2_joint[ph] - base_c2))

        # Uniform-quadrature (nsub=1) pure Lambertian chi2 check on glinting data
        c2_lin_0 = S.whitened_chi2(solvers_n1[0.0].F, dat_gl["y"], camp, dat_gl["sigma"], sigma_cl, 4.0,
                                   solvers_n1[0.0].solve(dat_gl["y"], 3e-3, LtL))
        c2_lin_15 = S.whitened_chi2(solvers_n1[15.0].F, dat_gl["y"], camp, dat_gl["sigma"], sigma_cl, 4.0,
                                    solvers_n1[15.0].solve(dat_gl["y"], 3e-3, LtL))
        chi2_lamb_phi15_diff.append(abs(c2_lin_15 - c2_lin_0))

    glint_sep_15 = P2.paired_summary(glint_r_by_phi[0.0], glint_r_by_phi[15.0])
    oro_diff = P2.paired_summary(r_orographic, r_lambertian)
    out = {
        "seeds": list(seeds),
        "dem_max_km": float(demF.max()),
        "ocean_glint_frac": float(ocean_maskF.mean()),
        "glint_excess_peak_signal": float(glint_templates[0.0].max()),
        "lambertian_baseline": P2.summary_stats(r_lambertian),
        "orographic_coupled": P2.summary_stats(r_orographic),
        "paired_orographic_minus_lambertian": oro_diff,
        "cox_munk_glint_corrected": P2.summary_stats(r_glint_corrected),
        "cox_munk_glint_phase_sweep": {
            f"phi_{int(ph)}": P2.summary_stats(glint_r_by_phi[ph]) for ph in phi_sweep_deg
        },
        "cox_munk_glint_aligned": P2.summary_stats(glint_r_by_phi[0.0]),
        "cox_munk_glint_phi15": P2.summary_stats(glint_r_by_phi[15.0]),
        "glint_phase_separation_phi15": glint_sep_15,
        "linear_lambertian_chi2_diff_phi15_max": float(np.max(chi2_lamb_phi15_diff)),
        "glint_forward_dchi2_by_phi": {
            k: P2.summary_stats(v) for k, v in dchi2_glint_model.items()
        },
        "elapsed_s": round(time.time() - t0, 2),
    }
    P2.save_p2(
        "surface_physics", out,
        r_lambertian=r_lambertian, r_orographic=r_orographic,
        r_glint_corrected=r_glint_corrected,
        r_glint_aligned=glint_r_by_phi[0.0], r_glint_phi15=glint_r_by_phi[15.0],
        r_glint_m30=glint_r_by_phi[-30.0], r_glint_p30=glint_r_by_phi[30.0],
        dchi2_m30=dchi2_glint_model["phi_-30"], dchi2_m15=dchi2_glint_model["phi_-15"],
        dchi2_p15=dchi2_glint_model["phi_15"], dchi2_p30=dchi2_glint_model["phi_30"])
    return out


if __name__ == "__main__":
    import sys
    print(run(fast="--fast" in sys.argv[1:]))
