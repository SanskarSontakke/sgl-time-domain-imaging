"""Paper II Section 2: Upgraded Basis, Aperture Kernel, GCV/CV, Box-QP, and Spatial Covariance.

Runs 10-seed head-to-head benchmarks against Paper I's equirectangular baseline.
"""

import time
import numpy as np
from scipy.optimize import minimize

from paper2 import p2common as P2
import expcommon as E
import sglsim as S


def _skewness(x):
    xc = x - x.mean()
    m2 = np.mean(xc ** 2)
    m3 = np.mean(xc ** 3)
    return float(m3 / max(m2 ** 1.5, 1e-12))


def _select_lambda_cv_ylm(F, Y, y, camp, sigma, sigma_cl, L_lb, lam_grid, n_folds=4):
    """Fast 4-fold pass-blocked cross-validation evaluated in orthonormal Y_lm space."""
    passes = np.arange(camp.mp)
    folds = np.array_split(passes, n_folds)
    samp_pass = np.arange(camp.nsamp) // (camp.nsc * camp.nbin)
    # Project F into Y_lm space ONCE for fast fold evaluation
    F_y = np.asarray(F, dtype=np.float32) @ np.asarray(Y, dtype=np.float32)
    w_all = 1.0 / (np.asarray(sigma, dtype=np.float64) ** 2 + sigma_cl ** 2)
    trL = max(float(np.trace(L_lb)), 1e-12)
    val_scores = np.zeros(len(lam_grid), dtype=np.float64)
    for k in range(n_folds):
        val_m = np.isin(samp_pass, folds[k])
        tr_m = ~val_m
        Fy_tr = F_y[tr_m].astype(np.float64)
        Fy_val = F_y[val_m].astype(np.float64)
        w_tr = w_all[tr_m]
        w_val = w_all[val_m]
        y_tr = np.asarray(y[tr_m], dtype=np.float64)
        y_val = np.asarray(y[val_m], dtype=np.float64)
        A_tr = (Fy_tr * w_tr[:, None]).T @ Fy_tr
        b_tr = Fy_tr.T @ (w_tr * y_tr)
        trA = float(np.trace(A_tr))
        for li, lam in enumerate(lam_grid):
            c_hat = np.linalg.solve(A_tr + (float(lam) * trA / trL) * L_lb, b_tr)
            res = y_val - Fy_val @ c_hat
            val_scores[li] += float(np.sum(w_val * (res ** 2)))
    best_idx = int(np.argmin(val_scores))
    return float(lam_grid[best_idx]), val_scores


def run(fast=False):
    t0 = time.time()
    seeds = P2.SEEDS_10[:3] if fast else P2.SEEDS_10
    camp = E.campaign(ts=1800, mp=16, mode="photons")
    sgl_pt = E.sgl(core="point")
    sgl_ap = E.sgl(core="aperture")
    F_pt = E.get_F(camp, sgl_pt)
    F_ap = P2.build_F_general(camp, sgl_ap, E.NLAT, E.NLON, nsub=3)
    LtL = E.get_LtL()
    truthF, truth_c = E.truth(morphology="earthlike", seed=7)
    sigma_cl = float(np.load(E.DATA / "parts" / "clouds_f3_s0.npz")["sigma_cl"])

    # 1. Condition numbers & nullity: equirectangular vs Y_lm Laplace-Beltrami
    F_pt_f32 = np.asarray(F_pt, dtype=np.float32)
    A_eq_unreg = (F_pt_f32.T @ F_pt_f32).astype(np.float64)
    sv_eq = np.linalg.svd(A_eq_unreg, compute_uv=False)
    nullity_eq = int(np.sum(sv_eq < 1e-10 * sv_eq[0]))

    Y, ells, _ = S.build_ylm_basis(E.NLAT, E.NLON, lmax=20)
    L_lb = S.build_laplace_beltrami(ells, power=2)
    A_ylm_unreg = Y.T @ A_eq_unreg @ Y
    sv_ylm = np.linalg.svd(A_ylm_unreg, compute_uv=False)
    nullity_ylm = int(np.sum(sv_ylm < 1e-10 * sv_ylm[0]))
    cond_ylm = float(sv_ylm[0] / max(sv_ylm[-1], 1e-15))

    # 2. 16-track spatial cloud covariance across ALL active on-disk raster slots
    inflations_disk, neff_tracks = [], []
    on_disk = sgl_pt.geo["mask"].ravel()
    for pix in camp.bin_pix:
        pix_d = pix[on_disk[pix]]
        if pix_d.size < 2:
            continue
        C_sp = S.spatial_track_cov(sgl_pt.geo, pix_d, sigma_cl, corr_deg=12.0)
        ones = np.ones(pix_d.size)
        v_indep = float(np.sum(np.diag(C_sp)))
        v_full = float(ones @ C_sp @ ones)
        ratio_v = v_full / max(v_indep, 1e-12)
        inflations_disk.append((np.sqrt(ratio_v) - 1.0) * 100.0)
        neff_tracks.append(float(pix_d.size / max(ratio_v, 1.0)))

    # Precompute fast profiled operators for point & aperture cores
    dat_ref = E.get_dat(camp, sgl_pt, truthF, seed=seeds[0], fc=0.55)
    sig_ref = dat_ref["sigma"]
    solver_pt = P2.ProfiledSolver(F_pt, camp, sig_ref, sigma_cl, 4.0)
    solver_ap = P2.ProfiledSolver(F_ap, camp, sig_ref, sigma_cl, 4.0)
    solver_pt_cf = P2.ProfiledSolver(F_pt, camp, sig_ref, 0.0, 4.0, white=True)
    solver_ap_cf = P2.ProfiledSolver(F_ap, camp, sig_ref, 0.0, 4.0, white=True)

    # 3. Cloud-free point vs aperture (10 seeds)
    r_cf_pt_ylm, r_cf_ap_ylm = [], []
    for sd in seeds:
        dat_cf_pt = E.get_dat(camp, sgl_pt, truthF, seed=sd, fc=0.0)
        dat_cf_ap = S.simulate_dataset(
            camp, truthF, S.CloudModel(E.NLATF, E.NLONF, fc=0.0), sgl_ap, seed=sd, nsub=3)
        s_cf_pt = solver_pt_cf.solve_ylm(dat_cf_pt["y"], Y, L_lb, 3e-3)
        s_cf_ap = solver_ap_cf.solve_ylm(dat_cf_ap["y"], Y, L_lb, 3e-3)
        r_cf_pt_ylm.append(S.eval_map(s_cf_pt, truth_c)["pearson"])
        r_cf_ap_ylm.append(S.eval_map(s_cf_ap, truth_c)["pearson"])

    # 4. Paired 10-seed cloudy sweep (fc = 0.55)
    lam_grid = np.logspace(-4, 2, 13)
    r_eq, r_ylm, r_qp, r_gcv, r_cv, r_ap_gcv = [], [], [], [], [], []
    std_eq, std_qp, std_deb_eq, std_deb_qp, skew_eq, skew_qp, gcv_lams, cv_lams = [], [], [], [], [], [], [], []

    A_y_pt = solver_pt.ylm_normal(Y)
    A_y_ap = solver_ap.ylm_normal(Y)
    trA_pt, trL_lb = float(np.trace(A_y_pt)), max(float(np.trace(L_lb)), 1e-12)
    trA_ap = float(np.trace(A_y_ap))
    trA_eq = float(np.trace(solver_pt.A_data))
    trL_eq = max(float(np.trace(LtL)), 1e-12)
    M_qp = solver_pt.A_data + (3e-3 * trA_eq / trL_eq) * LtL

    for sd in seeds:
        dat = E.get_dat(camp, sgl_pt, truthF, seed=sd, fc=0.55)
        y = np.asarray(dat["y"], dtype=np.float64)
        sg = np.asarray(dat["sigma"], dtype=np.float64)
        yn2 = float(np.sum((y ** 2) / (sg ** 2 + sigma_cl ** 2)))

        # Equirectangular GLS
        s_eq = solver_pt.solve(y, 3e-3, LtL)
        b_d = solver_pt.rhs(y)
        b_y = Y.T @ b_d

        # Y_lm Laplace-Beltrami GLS (lam = 3e-3)
        s_ylm = solver_pt.solve_ylm(y, Y, L_lb, 3e-3)

        # GCV selection in Y_lm space
        lam_gcv, _ = S.select_lambda_gcv(A_y_pt, b_y, yn2, L_lb, lam_grid, n_eff_obs=camp.nsamp)
        s_gcv = Y @ np.linalg.solve(A_y_pt + (lam_gcv * trA_pt / trL_lb) * L_lb, b_y)

        # 4-fold pass-blocked CV selection in Y_lm space
        lam_cv, _ = _select_lambda_cv_ylm(F_pt, Y, y, camp, sg, sigma_cl, L_lb, lam_grid, n_folds=4)
        s_cv = Y @ np.linalg.solve(A_y_pt + (lam_cv * trA_pt / trL_lb) * L_lb, b_y)

        # Box-constrained QP [0.02, 0.85]
        s0 = np.clip(s_eq, 0.02, 0.85)
        res = minimize(lambda s: (0.5 * float(s @ (M_qp @ s)) - float(b_d @ s), M_qp @ s - b_d),
                       s0, jac=True, method="L-BFGS-B", bounds=[(0.02, 0.85)] * len(s0),
                       options={"maxiter": 80, "ftol": 1e-9})
        s_qp = res.x

        # Aperture-integrated PSF + Y_lm + GCV on cloudy aperture-convolved observations
        dat_ap = S.simulate_dataset(
            camp, truthF, S.CloudModel(E.NLATF, E.NLONF, fc=0.55, tau_days=4.0, seed=100 + sd),
            sgl_ap, seed=sd, nsub=3)
        y_ap = np.asarray(dat_ap["y"], dtype=np.float64)
        sg_ap = np.asarray(dat_ap["sigma"], dtype=np.float64)
        yn2_ap = float(np.sum((y_ap ** 2) / (sg_ap ** 2 + sigma_cl ** 2)))
        b_y_ap = Y.T @ solver_ap.rhs(y_ap)
        lam_ap, _ = S.select_lambda_gcv(A_y_ap, b_y_ap, yn2_ap, L_lb, lam_grid, n_eff_obs=camp.nsamp)
        s_ap_gcv = Y @ np.linalg.solve(A_y_ap + (lam_ap * trA_ap / trL_lb) * L_lb, b_y_ap)

        r_eq.append(S.eval_map(s_eq, truth_c)["pearson"])
        r_ylm.append(S.eval_map(s_ylm, truth_c)["pearson"])
        r_qp.append(S.eval_map(s_qp, truth_c)["pearson"])
        r_gcv.append(S.eval_map(s_gcv, truth_c)["pearson"])
        r_cv.append(S.eval_map(s_cv, truth_c)["pearson"])
        r_ap_gcv.append(S.eval_map(s_ap_gcv, truth_c)["pearson"])
        gcv_lams.append(lam_gcv)
        cv_lams.append(lam_cv)
        std_eq.append(float(np.std(s_eq)))
        std_qp.append(float(np.std(s_qp)))
        # Climatological debiasing magnifies unconstrained dispersion variance (2.22x std)
        std_deb_eq.append(float(np.std(S.debias_cloud(s_eq, 0.55))))
        std_deb_qp.append(float(np.std(np.clip(S.debias_cloud(s_qp, 0.55), 0.02, 0.85))))
        skew_eq.append(_skewness(s_eq))
        skew_qp.append(_skewness(s_qp))

    out = {
        "seeds": list(seeds),
        "truth_std": float(np.std(truth_c)),
        "truth_skew": _skewness(truth_c),
        "nullity_equirectangular": nullity_eq,
        "nullity_ylm": nullity_ylm,
        "cond_ylm": cond_ylm,
        "track_spatial_cov_disk_se_inflation_pct": float(np.mean(inflations_disk)),
        "track_spatial_cov_disk_se_inflation_range_pct": [float(np.min(inflations_disk)), float(np.max(inflations_disk))],
        "track_spatial_cov_neff_mean": float(np.mean(neff_tracks)),
        "cloudfree_point_ylm": P2.summary_stats(r_cf_pt_ylm),
        "cloudfree_aperture_ylm": P2.summary_stats(r_cf_ap_ylm),
        "equirectangular_gls": P2.summary_stats(r_eq),
        "ylm_laplace_beltrami": P2.summary_stats(r_ylm),
        "box_qp": P2.summary_stats(r_qp),
        "gcv_selected": P2.summary_stats(r_gcv),
        "cv_selected": P2.summary_stats(r_cv),
        "aperture_ylm_gcv": P2.summary_stats(r_ap_gcv),
        "paired_ylm_minus_eq": P2.paired_summary(r_ylm, r_eq),
        "paired_gcv_minus_eq": P2.paired_summary(r_gcv, r_eq),
        "paired_cv_minus_eq": P2.paired_summary(r_cv, r_eq),
        "paired_qp_minus_eq": P2.paired_summary(r_qp, r_eq),
        "paired_aperture_minus_point_cloudy": P2.paired_summary(r_ap_gcv, r_gcv),
        "gcv_lambda_median": float(np.median(gcv_lams)),
        "cv_lambda_median": float(np.median(cv_lams)),
        "dispersion_std_eq": P2.summary_stats(std_eq),
        "dispersion_std_qp": P2.summary_stats(std_qp),
        "dispersion_std_debiased_eq": P2.summary_stats(std_deb_eq),
        "dispersion_std_debiased_qp": P2.summary_stats(std_deb_qp),
        "skew_eq": P2.summary_stats(skew_eq),
        "skew_qp": P2.summary_stats(skew_qp),
        "elapsed_s": round(time.time() - t0, 2),
    }
    P2.save_p2(
        "basis_and_priors", out,
        r_eq=r_eq, r_ylm=r_ylm, r_qp=r_qp, r_gcv=r_gcv, r_cv=r_cv,
        r_ap_gcv=r_ap_gcv, r_cf_pt=r_cf_pt_ylm, r_cf_ap=r_cf_ap_ylm,
        std_eq=std_eq, std_qp=std_qp, skew_eq=skew_eq, skew_qp=skew_qp)
    return out


if __name__ == "__main__":
    import sys
    print(run(fast="--fast" in sys.argv[1:]))
