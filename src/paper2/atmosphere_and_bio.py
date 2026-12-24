"""Paper II Section 5: 3D Multi-Layer Radiative Transfer, Substellar Cloud Deck,
Joint Spectral-Spatial Asymmetric IRLS Unmixing, and Exo-NDVI Mapping.
"""

import time
import numpy as np

from paper2 import p2common as P2
import expcommon as E
import sglsim as S

BANDS_UM = (0.55, 0.65, 0.76, 0.94)
# Rayleigh optical depth ~ lambda^-4 + two-way molecular transmittance (0.76 um O2, 0.94 um H2O)
RAYLEIGH_TAU = np.array([0.090, 0.046, 0.024, 0.011])
MOL_TRANS = np.array([0.98, 0.96, 0.78, 0.68])
# Spectral surface + cloud endmembers (columns = ocean, bare rock, vegetation, ice, cloud)
ENDMEMBER_MAT = np.array([
    [0.09, 0.24, 0.10, 0.65, 0.65],  # 0.55 um
    [0.06, 0.32, 0.08, 0.60, 0.65],  # 0.65 um (Red)
    [0.04, 0.38, 0.45, 0.52, 0.64],  # 0.76 um (NIR / VRE)
    [0.03, 0.42, 0.42, 0.40, 0.63],  # 0.94 um
], dtype=np.float64)


class SubstellarConvectiveCloud:
    """Tidally locked 3D-GCM substellar convective cloud deck (ExoCAM analog)."""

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


def simulate_batch_rt_4band(camp, surf_4band_F, broad_truth_F, clouds, obs_seeds, sgl, nsub=3):
    """Simulate m independent synoptic cloud seeds in ONE shared geometry + RT pass,
    returning 4 spectral RT bands plus an apples-to-apples Paper I 1.0 um broadband scalar stream.
    """
    m = len(obs_seeds)
    n = camp.n
    nb = len(BANDS_UM)
    nch = nb + 1  # 4 spectral RT bands + 1 broadband 1.0 um scalar reference
    _, nlatF, nlonF = surf_4band_F.shape
    sf_flat = surf_4band_F.reshape(nb, -1)
    bf_flat = broad_truth_F.ravel()
    geo = sgl.geo
    latf = geo["lat"].ravel()
    X, Zc = geo["X"], geo["Zc"]
    mask_f = geo["mask"]
    mu_v = np.clip(Zc, 0.15, 1.0)
    tau_mol = -np.log(np.clip(MOL_TRANS, 0.05, 1.0))
    tau_tot = (RAYLEIGH_TAU + tau_mol)[:, None, None]
    tau_r3 = RAYLEIGH_TAU[:, None, None]
    offs, wts = (S.gauss_legendre_offsets(nsub, camp.ts) if nsub > 1
                 else (np.zeros(1), np.ones(1)))

    all_clear = all(cl is None for cl in clouds)
    m_eff = 1 if all_clear else m
    Khat4 = sgl.Khat[None, :, :]
    pad_buf = np.zeros((m_eff * nch, 2 * n, 2 * n), dtype=np.float64)
    y_clean_eff = np.zeros((m_eff, nch, camp.nsamp), dtype=np.float64)

    for b in range(camp.nbins_tot):
        t = camp.bins_t[b]
        pass_idx = b // camp.nbin
        ops = []
        if not all_clear:
            for cl in clouds:
                if cl is not None and not camp.static:
                    if "pass_idx" in cl.step_to.__code__.co_varnames:
                        cl.step_to(t, pass_idx=pass_idx)
                    else:
                        cl.step_to(t)
                    ops.append(cl.opacity().ravel())
                else:
                    ops.append(None)

        acc = np.zeros((m_eff, nch, n, n), dtype=np.float64)
        for dt, wt in zip(offs, wts):
            tt = 0.0 if camp.static else (t + dt)
            lon = (geo["lon0"] + 2.0 * np.pi * tt / camp.prot).ravel()
            idx4, w4 = S.bilinear_weights(latf, lon, nlatF, nlonF)
            alpha = S.ALPHA0 + 2.0 * np.pi * tt / S.PORB
            mu_s = np.clip(np.sin(alpha) * X + np.cos(alpha) * Zc, 0.0, None) * mask_f
            mu_n = mu_s / S.MU_NORM
            airmass = np.where(mu_s > 0.02,
                               np.minimum(0.5 * (1.0 / np.maximum(mu_s, 0.15) + 1.0 / mu_v), 4.0),
                               0.0)[None, :, :]

            s4 = np.sum(sf_flat[:, idx4] * w4[None, :, :], axis=-1).reshape(nb, n, n)
            sb_clr = (bf_flat[idx4] * w4).sum(axis=-1).reshape(n, n)
            ray_path = 0.06 * tau_r3 * (1.0 - np.exp(-airmass))
            trans_surf = np.exp(-0.5 * airmass * tau_tot)
            I_clear = s4 * trans_surf + ray_path
            clear_term = wt * (I_clear * mu_n[None, :, :])
            broad_clear = wt * (sb_clr * mu_n)

            if all_clear:
                acc[0, :nb] += clear_term
                acc[0, nb] += broad_clear
            else:
                trans_top = np.exp(-0.22 * airmass * tau_tot)
                I_cloud = S.ACLOUD * trans_top + 0.02 * tau_r3 * (1.0 - np.exp(-airmass))
                dI = I_cloud - I_clear
                for i in range(m_eff):
                    if ops[i] is None:
                        acc[i, :nb] += clear_term
                        acc[i, nb] += broad_clear
                    else:
                        op_d = (ops[i][idx4] * w4).sum(axis=-1).reshape(n, n)
                        acc[i, :nb] += clear_term + wt * (op_d[None, :, :] * dI * mu_n[None, :, :])
                        acc[i, nb] += wt * (((1.0 - op_d) * sb_clr + op_d * S.ACLOUD) * mu_n)

        pad_buf[:, :n, :n] = acc.reshape(m_eff * nch, n, n)
        conv = np.fft.irfft2(np.fft.rfft2(pad_buf, axes=(-2, -1)) * Khat4,
                             s=(2 * n, 2 * n), axes=(-2, -1))[:, :n, :n]
        pix = camp.bin_pix_all[b]
        y_clean_eff[:, :, b * camp.nsc:(b + 1) * camp.nsc] = conv.reshape(m_eff, nch, n * n)[:, :, pix]

    y_clean = np.broadcast_to(y_clean_eff, (m, nch, camp.nsamp)) if all_clear else y_clean_eff

    results = []
    for i, sd in enumerate(obs_seeds):
        rng = np.random.default_rng(sd)
        bys, bsigs = [], []
        for ch in range(nch):
            sig_c = S.noise_sigma(y_clean[i, ch], camp.ts)
            yc = y_clean[i, ch] + rng.standard_normal(camp.nsamp) * sig_c
            bys.append(yc)
            bsigs.append(sig_c)
        results.append((bys[:nb], bsigs[:nb], bys[nb], bsigs[nb]))
    return results


def joint_spectral_spatial_irls_ylm(F_y, Y, band_ys, band_sigs, L_lb,
                                    lam_spatial=1.2, tau_q=0.25, n_iter=5):
    """Joint multi-band asymmetric IRLS in orthonormal Y_lm space.

    Uses a shared achromatic multi-band cloud-outlier weight vector across all
    4 bands so clear-sky revisits are locked cleanly across 0.55-0.94 um.
    """
    A0 = F_y.T @ F_y
    trL = max(float(np.trace(L_lb)), 1e-12)
    lam0 = lam_spatial * float(np.trace(A0)) / trL
    M0 = A0 + lam0 * L_lb
    inv_v = 1.0 / (np.asarray(band_sigs[1], dtype=np.float64) ** 2 + 1e-6)
    ys = np.column_stack([np.asarray(y, dtype=np.float64) for y in band_ys])

    C_coeffs = np.linalg.solve(M0, F_y.T @ ys)
    w = inv_v.copy()
    for _ in range(n_iter):
        res_all = ys - F_y @ C_coeffs
        res_mean = np.mean(res_all, axis=1)
        asym = np.where(res_mean < 0.0, 1.0 - tau_q, tau_q)
        w = asym / (np.maximum(np.abs(res_mean), 2e-3) * (np.asarray(band_sigs[1], dtype=np.float64) ** 2 + 1e-6))
        A_w = (F_y * w[:, None]).T @ F_y
        lam_eff = lam_spatial * float(np.trace(A_w)) / trL
        b_w = F_y.T @ (w[:, None] * ys)
        C_coeffs = np.linalg.solve(A_w + lam_eff * L_lb, b_w)

    maps = (Y @ C_coeffs).T
    return np.clip(maps, 0.02, 0.85)


def compute_exo_ndvi(r_red, r_nir):
    denom = np.maximum(r_nir + r_red, 1e-6)
    return np.clip((r_nir - r_red) / denom, -1.0, 1.0)


def _unmix_surface(cube_surf):
    weights, _, _, _ = np.linalg.lstsq(ENDMEMBER_MAT, cube_surf, rcond=None)
    weights = np.clip(weights, 0.0, 1.5)
    broad_albedo = np.array([0.06, 0.32, 0.35, 0.60], dtype=np.float64)
    w_surf_sum = np.maximum(weights[:4].sum(axis=0), 1e-6)
    s_surf = np.sum(broad_albedo[:, None] * (weights[:4] / w_surf_sum[None, :]), axis=0)
    return np.clip(s_surf, 0.02, 0.85)


def run(fast=False):
    t0 = time.time()
    seeds = P2.SEEDS_10[:3] if fast else P2.SEEDS_10
    camp = E.campaign(ts=1800, mp=16, mode="photons")
    sgl = E.sgl(core="point")
    F = E.get_F(camp, sgl)
    LtL = E.get_LtL()
    truthF, truth_c = E.truth(morphology="earthlike", seed=7)
    sigma_cl = float(np.load(E.DATA / "parts" / "clouds_f3_s0.npz")["sigma_cl"])

    Y, ells, _ = S.build_ylm_basis(E.NLAT, E.NLON, lmax=20)
    L_lb = S.build_laplace_beltrami(ells, power=2)
    F_y = (np.asarray(F, dtype=np.float32) @ np.asarray(Y, dtype=np.float32)).astype(np.float64)

    dat_ref = E.get_dat(camp, sgl, truthF, seed=seeds[0], fc=0.55)
    sol_mono = P2.ProfiledSolver(F, camp, dat_ref["sigma"], sigma_cl, 4.0)

    veg_mask_c = (truth_c > 0.20) & (truth_c < 0.50)
    veg_mask_F = (truthF > 0.20) & (truthF < 0.50)
    truth_red_c = np.where(veg_mask_c, 0.08, truth_c)
    truth_nir_c = np.where(veg_mask_c, 0.45, truth_c)
    ndvi_true = compute_exo_ndvi(truth_red_c, truth_nir_c)

    band_surf_4 = np.stack([
        np.clip(np.where(veg_mask_F, 0.10, np.where(truthF < 0.12, 0.09, truthF * 0.85)), 0.02, 0.85),
        np.clip(np.where(veg_mask_F, 0.08, truthF), 0.02, 0.85),
        np.clip(np.where(veg_mask_F, 0.45, np.where(truthF < 0.12, 0.04, truthF * 1.10)), 0.02, 0.85),
        np.clip(np.where(veg_mask_F, 0.42, np.where(truthF < 0.12, 0.03, truthF * 1.15)), 0.02, 0.85),
    ], axis=0)
    eff_trans = np.exp(-1.1 * (RAYLEIGH_TAU - np.log(MOL_TRANS)))

    # Cloud-free clean stream evaluated ONCE when clouds is None (broadcast across seeds)
    red_truth_c = S.coarsen(band_surf_4[1], 2)

    fcs = (0.0, 0.25, 0.40, 0.55, 0.70)
    fc_sweep = {}
    for fc in fcs:
        r_ndvi, dp_veg, auc_veg = [], [], []
        dp_land, auc_land, r_multi_surf, r_mono_broad, r_mono_red = [], [], [], [], []
        if fc == 0.0:
            clouds_list = [None for _ in seeds]
        else:
            clouds_list = [S.CloudModel(E.NLATF, E.NLONF, fc=fc, tau_days=4.0, seed=100 + sd) for sd in seeds]
        batch_res = simulate_batch_rt_4band(camp, band_surf_4, truthF, clouds_list, seeds, sgl, nsub=3)

        for band_ys, band_sigs, y_broad, _sig_broad in batch_res:
            cube = joint_spectral_spatial_irls_ylm(
                F_y, Y, band_ys, band_sigs, L_lb, lam_spatial=1.2, tau_q=0.25, n_iter=5)
            cube_surf = np.clip(cube / eff_trans[:, None], 0.01, 0.90)
            ndvi_hat = compute_exo_ndvi(cube_surf[1], cube_surf[2])
            s_multi = _unmix_surface(cube_surf)

            r_ndvi.append(S.eval_map(ndvi_hat, ndvi_true)["pearson"])
            dv, av = P2.roc_auc_and_dprime(ndvi_hat, truth_c, positive_mask=veg_mask_c)
            dp_veg.append(dv)
            auc_veg.append(av)

            dl, al = P2.roc_auc_and_dprime(s_multi, truth_c)
            dp_land.append(dl)
            auc_land.append(al)
            r_multi_surf.append(S.eval_map(s_multi, truth_c)["pearson"])

            # Apples-to-apples Paper I 1.0 um broadband scalar GLS vs 4-band multi-spectral surface
            s_m_broad = sol_mono.solve(y_broad, 3e-3, LtL)
            r_mono_broad.append(S.eval_map(s_m_broad, truth_c)["pearson"])

            s_m_red = sol_mono.solve(band_ys[1], 3e-3, LtL)
            r_mono_red.append(S.eval_map(s_m_red, red_truth_c)["pearson"])

        fc_sweep[f"fc_{fc:.2f}"] = {
            "fc": fc,
            "r_exo_ndvi": P2.summary_stats(r_ndvi),
            "dprime_veg": P2.summary_stats(dp_veg),
            "auc_veg": P2.summary_stats(auc_veg),
            "dprime_land_ocean": P2.summary_stats(dp_land),
            "auc_land_ocean": P2.summary_stats(auc_land),
            "r_multi_surface": P2.summary_stats(r_multi_surf),
            "r_mono_band": P2.summary_stats(r_mono_broad),
            "r_mono_red_self": P2.summary_stats(r_mono_red),
            "paired_multi_minus_mono": P2.paired_summary(r_multi_surf, r_mono_broad),
        }

    # Substellar 3D GCM convective cloud deck (fc = 0.55)
    sub_clouds = [SubstellarConvectiveCloud(E.NLATF, E.NLONF, fc=0.55, seed=200 + sd) for sd in seeds]
    sub_res = simulate_batch_rt_4band(camp, band_surf_4, truthF, sub_clouds, seeds, sgl, nsub=3)
    r_sub_mono, r_sub_multi, r_sub_ndvi, dp_sub_veg, auc_sub_veg = [], [], [], [], []
    for band_ys, band_sigs, y_broad, _sig_broad in sub_res:
        s_sub_m = sol_mono.solve(y_broad, 3e-3, LtL)
        r_sub_mono.append(S.eval_map(s_sub_m, truth_c)["pearson"])

        cube = joint_spectral_spatial_irls_ylm(F_y, Y, band_ys, band_sigs, L_lb, lam_spatial=1.2, tau_q=0.25, n_iter=5)
        cube_surf = np.clip(cube / eff_trans[:, None], 0.01, 0.90)
        ndvi_sub = compute_exo_ndvi(cube_surf[1], cube_surf[2])
        s_sub_multi = _unmix_surface(cube_surf)
        r_sub_multi.append(S.eval_map(s_sub_multi, truth_c)["pearson"])
        r_sub_ndvi.append(S.eval_map(ndvi_sub, ndvi_true)["pearson"])
        dv, av = P2.roc_auc_and_dprime(ndvi_sub, truth_c, positive_mask=veg_mask_c)
        dp_sub_veg.append(dv)
        auc_sub_veg.append(av)

    out = {
        "seeds": list(seeds),
        "bands_um": list(BANDS_UM),
        "rayleigh_tau": RAYLEIGH_TAU.tolist(),
        "molecular_transmittance": MOL_TRANS.tolist(),
        "fc_sweep": fc_sweep,
        "substellar_3d_gcm": {
            "scalar_mono": P2.summary_stats(r_sub_mono),
            "multi_irls_ylm": P2.summary_stats(r_sub_multi),
            "r_exo_ndvi": P2.summary_stats(r_sub_ndvi),
            "paired_multi_minus_scalar": P2.paired_summary(r_sub_multi, r_sub_mono),
            "dprime_veg": P2.summary_stats(dp_sub_veg),
            "auc_veg": P2.summary_stats(auc_sub_veg),
        },
        "elapsed_s": round(time.time() - t0, 2),
    }
    npz_arrays = {
        "r_sub_mono": r_sub_mono,
        "r_sub_multi": r_sub_multi,
        "r_sub_ndvi": r_sub_ndvi,
        "auc_sub_veg": auc_sub_veg,
    }
    for fc in fcs:
        tag = f"fc{int(round(fc * 100))}"
        blk = fc_sweep[f"fc_{fc:.2f}"]
        npz_arrays[f"r_ndvi_{tag}"] = blk["r_exo_ndvi"]["per_seed"]
        npz_arrays[f"auc_veg_{tag}"] = blk["auc_veg"]["per_seed"]
        npz_arrays[f"r_multi_{tag}"] = blk["r_multi_surface"]["per_seed"]
        npz_arrays[f"r_mono_{tag}"] = blk["r_mono_band"]["per_seed"]
    P2.save_p2("atmosphere_and_bio", out, **npz_arrays)
    return out


if __name__ == "__main__":
    import sys
    print(run(fast="--fast" in sys.argv[1:]))
