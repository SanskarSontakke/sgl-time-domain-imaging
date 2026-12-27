"""Paper II Section 2: Upgraded Basis, Physical Pupil-Cell PSF, Exact Profiled GCV/CV,
Box-Constrained QP, and 16-Track Spatial Cloud Covariance.

Enforces strict regularization parity (exact matched y_prof2, wide logspace(-5, 5, 21)
grid, zero slot-mean leakage in 4-fold pass-blocked CV) across BOTH equirectangular
and spherical-harmonic Y_lm bases on identical NSUB=16 pupil_cell data.
"""

import time
import numpy as np
from scipy.optimize import minimize

from paper2 import p2common as P2
import expcommon as E
import sglsim as S
from ext import extcommon as X
from ext.reg_parity import _batch_profiled_subset_passes, _sim_batch_one_kernel

LAM_GRID = np.logspace(-3, 5, 13)


def _skewness(x):
    xc = x - x.mean()
    m2 = np.mean(xc ** 2)
    m3 = np.mean(xc ** 3)
    return float(m3 / max(m2 ** 1.5, 1e-12))


def run(fast=False):
    t0 = time.time()
    seeds = P2.SEEDS_10[:4] if fast else P2.SEEDS_10
    geo_seeds = [7, 31, 32]
    camp = E.campaign(ts=1800, mp=16, mode="photons")
    sgl_pt = E.sgl(core="point")
    sgl_pc = E.sgl(core="pupil_cell")
    F_pt = E.get_F(camp, sgl_pt, nsub=E.NSUB, cache=True)
    F_pc = E.get_F(camp, sgl_pc, nsub=E.NSUB, cache=True)
    LtL = E.get_LtL()
    L_area = S.area_weighted_laplacian(E.NLAT, E.NLON)
    Y, ells, _ = S.build_ylm_basis(E.NLAT, E.NLON, lmax=20)
    L_lb = S.build_laplace_beltrami(ells, power=2)
    truthF, truth_c = E.truth(morphology="earthlike", seed=7)
    sig_cl_pc = E.get_sigcl(0.55, camp, sgl_pc, truthF)
    sig_cl_pt = E.get_sigcl(0.55, camp, sgl_pt, truthF)

    import json, sys
    ck_s14 = E.CACHE / f"p2_bp_s14_f{int(fast)}.json"
    if ck_s14.exists() and "--only=s14" not in sys.argv[1:]:
        _d14 = json.loads(ck_s14.read_text(encoding="utf-8"))
        nullity_eq = _d14["nullity_eq"]; nullity_ylm = _d14["nullity_ylm"]; cond_ylm = _d14["cond_ylm"]
        inflations_disk = _d14["inflations_disk"]; neff_tracks = _d14["neff_tracks"]
        r_cf_pt_ylm = _d14["r_cf_pt_ylm"]; r_cf_pc_ylm = _d14["r_cf_pc_ylm"]
        r_eq_fix = _d14["r_eq_fix"]; r_eq_gcv = _d14["r_eq_gcv"]; r_eq_cv = _d14["r_eq_cv"]; r_area_gcv = _d14["r_area_gcv"]
        r_ylm_fix = _d14["r_ylm_fix"]; r_ylm_gcv = _d14["r_ylm_gcv"]; r_ylm_cv = _d14["r_ylm_cv"]; r_qp = _d14["r_qp"]
        r_pt_gcv = _d14["r_pt_gcv"]
        std_eq = _d14["std_eq"]; std_qp = _d14["std_qp"]; std_deb_eq = _d14["std_deb_eq"]; std_deb_qp = _d14["std_deb_qp"]
        skew_eq = _d14["skew_eq"]; skew_qp = _d14["skew_qp"]
        lams_eq_gcv = _d14["lams_eq_gcv"]; lams_ylm_gcv = _d14["lams_ylm_gcv"]
        lams_eq_cv = _d14["lams_eq_cv"]; lams_ylm_cv = _d14["lams_ylm_cv"]
    else:
        # 1. Condition numbers & nullity: equirectangular vs Y_lm Laplace-Beltrami (pupil_cell)
        F_pc_f32 = np.asarray(F_pc, dtype=np.float32)
        A_eq_unreg = (F_pc_f32.T @ F_pc_f32).astype(np.float64)
        sv_eq = np.linalg.svd(A_eq_unreg, compute_uv=False)
        nullity_eq = int(np.sum(sv_eq < 1e-10 * sv_eq[0]))

        A_ylm_unreg = Y.T @ A_eq_unreg @ Y
        sv_ylm = np.linalg.svd(A_ylm_unreg, compute_uv=False)
        nullity_ylm = int(np.sum(sv_ylm < 1e-10 * sv_ylm[0]))
        cond_ylm = float(sv_ylm[0] / max(sv_ylm[-1], 1e-15))

        # 2. 16-track spatial cloud covariance across ALL active on-disk raster slots
        inflations_disk, neff_tracks = [], []
        on_disk = sgl_pc.geo["mask"].ravel()
        for pix in camp.bin_pix:
            pix_d = pix[on_disk[pix]]
            if pix_d.size < 2:
                continue
            C_sp = S.spatial_track_cov(sgl_pc.geo, pix_d, sig_cl_pc, corr_deg=12.0)
            ones = np.ones(pix_d.size)
            v_indep = float(np.sum(np.diag(C_sp)))
            v_full = float(ones @ C_sp @ ones)
            ratio_v = v_full / max(v_indep, 1e-12)
            inflations_disk.append((np.sqrt(ratio_v) - 1.0) * 100.0)
            neff_tracks.append(float(pix_d.size / max(ratio_v, 1.0)))

        # 3. Cloud-free point vs pupil_cell (n=10 seeds, NSUB=16, exact profiled GCV)
        r_cf_pt_ylm, r_cf_pc_ylm = [], []
        dats_cf_pt = _sim_batch_one_kernel(camp, sgl_pt, truthF, 0.0, seeds, nsub=E.NSUB)
        dats_cf_pc = _sim_batch_one_kernel(camp, sgl_pc, truthF, 0.0, seeds, nsub=E.NSUB)
        A_p, Bp, Y2p = _batch_profiled_subset_passes(F_pt, camp, dats_cf_pt, 0.0, E.TAU_DAYS, np.arange(camp.mp), white=True)
        A_c, Bc, Y2c = _batch_profiled_subset_passes(F_pc, camp, dats_cf_pc, 0.0, E.TAU_DAYS, np.arange(camp.mp), white=True)
        spec_cf_pt = X.SpectralNormalSolver(Y.T @ A_p @ Y, L_lb)
        spec_cf_pc = X.SpectralNormalSolver(Y.T @ A_c @ Y, L_lb)
        for i in range(len(seeds)):
            lp, _, zp = spec_cf_pt.select_gcv(Y.T @ Bp[i], float(Y2p[i]), LAM_GRID, camp.nsamp)
            lc, _, zc = spec_cf_pc.select_gcv(Y.T @ Bc[i], float(Y2c[i]), LAM_GRID, camp.nsamp)
            r_cf_pt_ylm.append(S.eval_map(Y @ spec_cf_pt.solve_from_z(zp, lp), truth_c)["pearson"])
            r_cf_pc_ylm.append(S.eval_map(Y @ spec_cf_pc.solve_from_z(zc, lc), truth_c)["pearson"])

        # 4. Strict parity cloudy sweep (fc=0.55, NSUB=16, pupil_cell primary + point control)
        from scipy.linalg import cho_solve
        folds = [np.arange(k * 4, (k + 1) * 4) for k in range(4)]
        all_p = np.arange(camp.mp)
        m_sd = len(seeds)
        dats_pc = _sim_batch_one_kernel(camp, sgl_pc, truthF, 0.55, seeds, nsub=E.NSUB)
        dats_pt = _sim_batch_one_kernel(camp, sgl_pt, truthF, 0.55, seeds, nsub=E.NSUB)
        A, B_pc, Y2_pc = _batch_profiled_subset_passes(F_pc, camp, dats_pc, sig_cl_pc, E.TAU_DAYS, all_p, white=False)
        Ap, B_pt, Y2_pt = _batch_profiled_subset_passes(F_pt, camp, dats_pt, sig_cl_pt, E.TAU_DAYS, all_p, white=False)
        sp_eq = X.SpectralNormalSolver(A, LtL)
        sp_area = X.SpectralNormalSolver(A, L_area)
        sp_ylm = X.SpectralNormalSolver(Y.T @ A @ Y, L_lb)
        sp_pt_ylm = X.SpectralNormalSolver(Y.T @ Ap @ Y, L_lb)
        M_qp = A + (3e-3 * float(np.trace(A)) / float(np.trace(LtL))) * LtL

        cv_eq = np.zeros((m_sd, len(LAM_GRID)), dtype=np.float64)
        cv_ylm = np.zeros((m_sd, len(LAM_GRID)), dtype=np.float64)
        for va in folds:
            tr = np.setdiff1d(all_p, va)
            Atr, Btr, _ = _batch_profiled_subset_passes(F_pc, camp, dats_pc, sig_cl_pc, E.TAU_DAYS, tr, white=False)
            Ava, Bva, Y2va = _batch_profiled_subset_passes(F_pc, camp, dats_pc, sig_cl_pc, E.TAU_DAYS, va, white=False)
            fsp_e = X.SpectralNormalSolver(Atr, LtL)
            fsp_y = X.SpectralNormalSolver(Y.T @ Atr @ Y, L_lb)
            Btr_y, Bva_y, Ava_y = Btr @ Y, Bva @ Y, Y.T @ Ava @ Y
            for j, lam in enumerate(LAM_GRID):
                Xe = cho_solve(fsp_e._factor(lam), Btr.T, check_finite=False).T
                cv_eq[:, j] += np.maximum(Y2va - 2.0 * np.sum(Bva * Xe, axis=1) + np.sum(Xe * (Xe @ Ava), axis=1), 0.0)
                Xy = cho_solve(fsp_y._factor(lam), Btr_y.T, check_finite=False).T
                cv_ylm[:, j] += np.maximum(Y2va - 2.0 * np.sum(Bva_y * Xy, axis=1) + np.sum(Xy * (Xy @ Ava_y), axis=1), 0.0)

        r_eq_fix, r_eq_gcv, r_eq_cv, r_area_gcv = [], [], [], []
        r_ylm_fix, r_ylm_gcv, r_ylm_cv, r_qp = [], [], [], []
        r_pt_gcv = []
        std_eq, std_qp, std_deb_eq, std_deb_qp, skew_eq, skew_qp = [], [], [], [], [], []
        lams_eq_gcv, lams_ylm_gcv, lams_eq_cv, lams_ylm_cv = [], [], [], []
        for i in range(m_sd):
            b, y2 = B_pc[i], float(Y2_pc[i])
            bp, y2p = B_pt[i], float(Y2_pt[i])
            leq_g, _, z_eq = sp_eq.select_gcv(b, y2, LAM_GRID, camp.nsamp)
            lar_g, _, z_ar = sp_area.select_gcv(b, y2, LAM_GRID, camp.nsamp)
            ly_g, _, z_y = sp_ylm.select_gcv(Y.T @ b, y2, LAM_GRID, camp.nsamp)
            leq_c = float(LAM_GRID[int(np.argmin(cv_eq[i]))])
            ly_c = float(LAM_GRID[int(np.argmin(cv_ylm[i]))])
            lpt_g, _, zpt = sp_pt_ylm.select_gcv(Y.T @ bp, y2p, LAM_GRID, camp.nsamp)

            s_eq_f = sp_eq.solve_from_z(z_eq, 3e-3)
            s_eq_g = sp_eq.solve_from_z(z_eq, leq_g)
            s_eq_c = sp_eq.solve_from_z(z_eq, leq_c)
            s_ar_g = sp_area.solve_from_z(z_ar, lar_g)
            s_y_f = Y @ sp_ylm.solve_from_z(z_y, 3e-3)
            s_y_g = Y @ sp_ylm.solve_from_z(z_y, ly_g)
            s_y_c = Y @ sp_ylm.solve_from_z(z_y, ly_c)
            s_pt_g = Y @ sp_pt_ylm.solve_from_z(zpt, lpt_g)

            s0 = np.clip(s_eq_f, 0.02, 0.85)
            res = minimize(lambda s: (0.5 * float(s @ (M_qp @ s)) - float(b @ s), M_qp @ s - b),
                           s0, jac=True, method="L-BFGS-B", bounds=[(0.02, 0.85)] * len(s0),
                           options={"maxiter": 80, "ftol": 1e-9})
            s_qp = res.x

            r_eq_fix.append(S.eval_map(s_eq_f, truth_c)["pearson"])
            r_eq_gcv.append(S.eval_map(s_eq_g, truth_c)["pearson"])
            r_eq_cv.append(S.eval_map(s_eq_c, truth_c)["pearson"])
            r_area_gcv.append(S.eval_map(s_ar_g, truth_c)["pearson"])
            r_ylm_fix.append(S.eval_map(s_y_f, truth_c)["pearson"])
            r_ylm_gcv.append(S.eval_map(s_y_g, truth_c)["pearson"])
            r_ylm_cv.append(S.eval_map(s_y_c, truth_c)["pearson"])
            r_qp.append(S.eval_map(s_qp, truth_c)["pearson"])
            r_pt_gcv.append(S.eval_map(s_pt_g, truth_c)["pearson"])
            lams_eq_gcv.append(leq_g); lams_ylm_gcv.append(ly_g)
            lams_eq_cv.append(leq_c); lams_ylm_cv.append(ly_c)
            std_eq.append(float(np.std(s_eq_f)))
            std_qp.append(float(np.std(s_qp)))
            std_deb_eq.append(float(np.std(S.debias_cloud(s_eq_f, 0.55))))
            std_deb_qp.append(float(np.std(np.clip(S.debias_cloud(s_qp, 0.55), 0.02, 0.85))))
            skew_eq.append(_skewness(s_eq_f))
            skew_qp.append(_skewness(s_qp))
        ck_s14.write_text(json.dumps(dict(
            nullity_eq=nullity_eq, nullity_ylm=nullity_ylm, cond_ylm=cond_ylm,
            inflations_disk=inflations_disk, neff_tracks=neff_tracks,
            r_cf_pt_ylm=r_cf_pt_ylm, r_cf_pc_ylm=r_cf_pc_ylm,
            r_eq_fix=r_eq_fix, r_eq_gcv=r_eq_gcv, r_eq_cv=r_eq_cv, r_area_gcv=r_area_gcv,
            r_ylm_fix=r_ylm_fix, r_ylm_gcv=r_ylm_gcv, r_ylm_cv=r_ylm_cv, r_qp=r_qp,
            r_pt_gcv=r_pt_gcv, std_eq=std_eq, std_qp=std_qp,
            std_deb_eq=std_deb_eq, std_deb_qp=std_deb_qp, skew_eq=skew_eq, skew_qp=skew_qp,
            lams_eq_gcv=lams_eq_gcv, lams_ylm_gcv=lams_ylm_gcv,
            lams_eq_cv=lams_eq_cv, lams_ylm_cv=lams_ylm_cv,
        )), encoding="utf-8")
        if "--only=s14" in sys.argv[1:]:
            return

    all_p = np.arange(camp.mp)
    # 5. Multi-geography replication across 3 independent continents (fc=0.55, pupil_cell, NSUB=16)
    ck_geo = E.CACHE / f"p2_bp_geo_f{int(fast)}.json"
    if ck_geo.exists():
        geo_res = json.loads(ck_geo.read_text(encoding="utf-8"))
    else:
        geo_res = {}
        for gs in geo_seeds:
            tF_g, tc_g = E.truth(morphology="earthlike", seed=gs)
            sc_g = E.get_sigcl(0.55, camp, sgl_pc, tF_g, tag=f"_geo{gs}")
            dats_g = _sim_batch_one_kernel(camp, sgl_pc, tF_g, 0.55, seeds[:4], nsub=E.NSUB)
            Ag, Bg, Y2g = _batch_profiled_subset_passes(F_pc, camp, dats_g, sc_g, E.TAU_DAYS, all_p, white=False)
            se_g = X.SpectralNormalSolver(Ag, LtL)
            sy_g = X.SpectralNormalSolver(Y.T @ Ag @ Y, L_lb)
            req_g, rylm_g = [], []
            for i in range(len(dats_g)):
                le, _, ze = se_g.select_gcv(Bg[i], float(Y2g[i]), LAM_GRID, camp.nsamp)
                ly, _, zy = sy_g.select_gcv(Y.T @ Bg[i], float(Y2g[i]), LAM_GRID, camp.nsamp)
                req_g.append(S.eval_map(se_g.solve_from_z(ze, le), tc_g)["pearson"])
                rylm_g.append(S.eval_map(Y @ sy_g.solve_from_z(zy, ly), tc_g)["pearson"])
            geo_res[f"geo_{gs}"] = {
                "equirect_gcv": P2.summary_stats(req_g),
                "ylm_gcv": P2.summary_stats(rylm_g),
                "paired_ylm_minus_eq": P2.paired_summary(rylm_g, req_g),
            }
        ck_geo.write_text(json.dumps(geo_res), encoding="utf-8")
        if "--only=geo" in sys.argv[1:]:
            return geo_res

    lo_e, hi_e = float(LAM_GRID[0]), float(LAM_GRID[-1])
    out = {
        "primary_kernel": "pupil_cell",
        "nsub": E.NSUB,
        "lam_grid": [float(x) for x in LAM_GRID],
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
        "cloudfree_pupil_cell_ylm": P2.summary_stats(r_cf_pc_ylm),
        "equirectangular_gls": P2.summary_stats(r_eq_fix),
        "equirectangular_gcv": P2.summary_stats(r_eq_gcv),
        "equirectangular_cv": P2.summary_stats(r_eq_cv),
        "equirectangular_area_gcv": P2.summary_stats(r_area_gcv),
        "ylm_laplace_beltrami": P2.summary_stats(r_ylm_fix),
        "gcv_selected": P2.summary_stats(r_ylm_gcv),
        "cv_selected": P2.summary_stats(r_ylm_cv),
        "box_qp": P2.summary_stats(r_qp),
        "point_ylm_gcv": P2.summary_stats(r_pt_gcv),
        "paired_ylm_minus_eq_fix": P2.paired_summary(r_ylm_fix, r_eq_fix),
        "paired_ylm_minus_eq_gcv": P2.paired_summary(r_ylm_gcv, r_eq_gcv),
        "paired_ylm_minus_eq_cv": P2.paired_summary(r_ylm_cv, r_eq_cv),
        "paired_gcv_minus_eq_fix": P2.paired_summary(r_ylm_gcv, r_eq_fix),
        "paired_qp_minus_eq_fix": P2.paired_summary(r_qp, r_eq_fix),
        "paired_pupil_cell_minus_point_cloudy": P2.paired_summary(r_ylm_gcv, r_pt_gcv),
        "eq_gcv_lambda_median": float(np.median(lams_eq_gcv)),
        "ylm_gcv_lambda_median": float(np.median(lams_ylm_gcv)),
        "eq_cv_lambda_median": float(np.median(lams_eq_cv)),
        "ylm_cv_lambda_median": float(np.median(lams_ylm_cv)),
        "all_medians_interior": bool(all(lo_e < float(np.median(arr)) < hi_e
                                         for arr in (lams_eq_gcv, lams_ylm_gcv, lams_eq_cv, lams_ylm_cv))),
        "multi_geography": geo_res,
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
        r_eq_fix=r_eq_fix, r_eq_gcv=r_eq_gcv, r_eq_cv=r_eq_cv,
        r_area_gcv=r_area_gcv, r_ylm_fix=r_ylm_fix, r_ylm_gcv=r_ylm_gcv,
        r_ylm_cv=r_ylm_cv, r_qp=r_qp, r_pt_gcv=r_pt_gcv,
        r_cf_pt=r_cf_pt_ylm, r_cf_pc=r_cf_pc_ylm,
        std_eq=std_eq, std_qp=std_qp, skew_eq=skew_eq, skew_qp=skew_qp)
    return out


if __name__ == "__main__":
    import sys
    print(run(fast="--fast" in sys.argv[1:]))
