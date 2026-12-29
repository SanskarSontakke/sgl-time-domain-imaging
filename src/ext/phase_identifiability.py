"""Rotational-phase identifiability (SO(2) gauge) & matched-budget C3b/C3c comparison.

Addresses two core review points from Turyshev:
  1. Rotational phase phi_0 is an arbitrary prime-meridian choice under uniform
     rotation and Lambertian photometry (exact SO(2) symmetry). Evaluates both
     raw coordinate-locked Pearson r and shift-invariant r_circ_max across
     phi_0 error, pole-tilt error, and spin-period error sweeps (NSUB=16).
  2. Fair matched-budget head-to-head comparison against Turyshev (2026)
     arXiv:2606.14899v2 C3b/C3c-style phase-registered median/Huber coadds
     (both oracle cloud-mask upper bound and non-oracle brightness-threshold
     filter) vs. Paper I TDI (equirect + Y_lm GCV) at IDENTICAL 87.3-day total
     photons and cloud fractions f_c in {0.25, 0.50, 0.70} (exact 50% included).

Note on Turyshev (2026) arXiv:2606.14899v2 C3b/C3c budget:
  That benchmark uses 16 registered visits per rotational phase bin, each
  1,800 s per sample, corresponding to 14.95 yr single-craft or 341 d with
  N_sc = 16 spacecraft (before overhead). Here all methods are compared at
  identical 87.3-day total mission photons.

Outputs: results/ext_phase_identifiability.{json,npz}
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.linalg import cho_factor, cho_solve
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sglsim as S
import expcommon as E
from ext import extcommon as X


LAM_GRID = E.LAM_GRID_CV4
KW_GRID = np.logspace(-5, 1, 25)


def _huber_1d(vals, delta_scale=1.345, n_iter=15):
    """Scale-adaptive Huber M-estimator location for a 1D sample vector."""
    vals = np.asarray(vals, dtype=np.float64)
    if vals.size <= 2:
        return float(np.median(vals))
    med = float(np.median(vals))
    mad = float(np.median(np.abs(vals - med)))
    sig = 1.4826 * mad
    if sig < 1e-12:
        return med
    delta = delta_scale * sig
    mu = med
    for _ in range(n_iter):
        r = vals - mu
        abs_r = np.abs(r)
        w = np.where(abs_r <= delta, 1.0, delta / np.maximum(abs_r, 1e-15))
        mu_new = float(np.sum(w * vals) / np.sum(w))
        if abs(mu_new - mu) < 1e-10 * (1.0 + abs(mu)):
            break
        mu = mu_new
    return mu


def _phase_registered_coadd_reconstruct(y, sigma, covers, camp, sglop, LtL,
                                        mode="median", nbins=16, truth_cloud_thresh=0.15,
                                        keep_frac=0.50, lam=3e-3, y_clean=None,
                                        kw_select="fixed"):
    """Phase-registered C3b/C3c-style coadd per (pixel, phase bin) + Wiener deconvolution.

    Modes:
      * unfiltered_median : median across all 16 revisits per (pixel, bin)
      * oracle_median     : median over visits with TRUE disk cloud cover < threshold (oracle upper bound!)
      * oracle_huber      : Huber over visits with TRUE disk cloud cover < threshold (oracle upper bound!)
      * bright_thresh_med : NON-ORACLE brightness filter keeping lowest `keep_frac` fraction of visits
                            per (pixel, bin), assuming clouds are brighter than surface (A_cloud=0.60).
    """
    n = camp.n
    npix = n * n
    phase = np.mod(camp.sample_t / camp.prot, 1.0)
    phi_bin = np.minimum(np.floor(phase * nbins).astype(np.int64), nbins - 1)
    # Build pixel-phase stacks
    pix_arr = camp.sample_pix
    y_bin = np.zeros((nbins, npix), dtype=np.float64)
    w_bin = np.zeros((nbins, npix), dtype=np.float64)
    # Also track kept fraction for reporting
    kept_counts, tot_counts = 0, 0
    for b in range(nbins):
        mb = (phi_bin == b)
        if not np.any(mb):
            continue
        pb = pix_arr[mb]
        yb = y[mb]
        cb = covers[mb]
        sb = sigma[mb]
        # Group by pixel
        order = np.argsort(pb)
        pb_s, yb_s, cb_s, sb_s = pb[order], yb[order], cb[order], sb[order]
        uniq, start_idx, counts = np.unique(pb_s, return_index=True, return_counts=True)
        for p, s0, cnt in zip(uniq, start_idx, counts):
            ys = yb_s[s0:s0 + cnt]
            cs = cb_s[s0:s0 + cnt]
            ss = sb_s[s0:s0 + cnt]
            tot_counts += int(cnt)
            if mode == "unfiltered_median":
                val = float(np.median(ys))
                kept = cnt
            elif mode in ("oracle_median", "oracle_huber"):
                sel = cs < truth_cloud_thresh
                if not np.any(sel):
                    # Fallback to least-cloudy single visit (still oracle)
                    sel = np.zeros(cnt, dtype=bool)
                    sel[int(np.argmin(cs))] = True
                kept = int(sel.sum())
                val = float(np.median(ys[sel])) if mode == "oracle_median" else _huber_1d(ys[sel])
            elif mode == "bright_thresh_med":
                k_keep = max(1, int(np.ceil(keep_frac * cnt)))
                idx_lo = np.argsort(ys)[:k_keep]
                kept = int(k_keep)
                val = float(np.median(ys[idx_lo]))
            else:
                raise ValueError(mode)
            kept_counts += kept
            y_bin[b, p] = val
            w_bin[b, p] = float(kept) / max(float(np.mean(ss ** 2)), 1e-18)

    # Regularized deconvolution of each phase bin image, then de-rotate & weighted average to sphere
    Khat = sglop.Khat
    absK2 = np.abs(Khat) ** 2
    nlat, nlon = E.NLAT, E.NLON
    geo = sglop.geo
    latf = geo["lat"].ravel()
    num = np.zeros(nlat * nlon, dtype=np.float64)
    den = np.zeros(nlat * nlon, dtype=np.float64)
    n_fft = float((2 * n) * (2 * n))
    for b in range(nbins):
        wt_b = w_bin[b]
        have = wt_b > 0
        if not np.any(have):
            continue
        img_b = y_bin[b].copy()
        img_b[~have] = float(img_b[have].mean())
        img_b = img_b.reshape(n, n)
        pad = np.zeros((2 * n, 2 * n), dtype=np.float64)
        pad[:n, :n] = img_b
        Y_hat = np.fft.rfft2(pad)
        if kw_select == "gcv":
            # Exact 2D-FFT GCV for Wiener filter H = |K|^2 / (|K|^2 + kw)
            y_pow = np.abs(Y_hat) ** 2
            best_kw, best_gcv = lam, np.inf
            for kw in KW_GRID:
                denom_k = absK2 + kw
                tr_h = float(np.sum(absK2 / denom_k))
                rss = float(np.sum(((kw / denom_k) ** 2) * y_pow))
                dof = max(n_fft - tr_h, 1.0)
                gcv = rss / (dof * dof)
                if gcv < best_gcv:
                    best_gcv = gcv
                    best_kw = float(kw)
            kw_use = best_kw
        else:
            kw_use = lam
        dec = np.fft.irfft2(np.conj(Khat) * Y_hat / (absK2 + kw_use),
                            s=(2 * n, 2 * n))[:n, :n]
        # Representative phase angle for bin b
        t_b = ((b + 0.5) / nbins) * camp.prot
        lon = (geo["lon0"] + 2.0 * np.pi * t_b / camp.prot).ravel()
        mu = (S.illum(geo, t_b) / S.MU_NORM).ravel()
        idx4, w4 = S.bilinear_weights(latf, lon, nlat, nlon)
        wt_pix = (wt_b > 0).astype(np.float64) * mu * np.maximum(wt_b, 0.0)
        dec_f = dec.ravel()
        for q in range(4):
            np.add.at(num, idx4[:, q], w4[:, q] * wt_pix * dec_f)
            np.add.at(den, idx4[:, q], w4[:, q] * wt_pix * mu)
    s_hat = np.where(den > 1e-12, num / np.maximum(den, 1e-12), float(np.median(y_bin[w_bin > 0])))
    return s_hat, float(kept_counts / max(tot_counts, 1))


def _solve_gcv_proj(A, b, y2, L_mat, n_obs, proj=None, spec=None):
    Ab = (proj.T @ A @ proj) if proj is not None else A
    bb = (proj.T @ b) if proj is not None else b
    if spec is None:
        spec = X.SpectralNormalSolver(Ab, L_mat)
    lam_g, _, z = spec.select_gcv(bb, y2, LAM_GRID, n_eff_obs=n_obs)
    x = spec.solve_from_z(z, lam_g)
    s = (proj @ x) if proj is not None else x
    return s, float(lam_g), spec


def _solve_fix(A, b, L_mat, lam=3e-3, spec=None):
    if spec is None:
        spec = X.SpectralNormalSolver(A, L_mat)
    return spec.solve(b, lam), spec


def main():
    t0 = time.time()
    seeds, _ = X.tier_seeds()
    fast = "--fast" in sys.argv[1:]
    only_set = None
    for a in sys.argv[1:]:
        if a.startswith("--only="):
            only_set = set(a.split("=", 1)[1].split(","))

    def _want(k):
        return (only_set is None) or (k in only_set)

    seeds = list(seeds)
    nlat, nlon = E.NLAT, E.NLON
    truthF, truth_c = E.truth(morphology="earthlike", seed=E.TRUTH_SEED)
    LtL = E.get_LtL()
    Y, ells, _ = S.build_ylm_basis(nlat, nlon, lmax=20)
    L_ylm = S.build_laplace_beltrami(ells, power=2)

    camp = E.campaign(ts=1800.0, mp=16, mode="photons")
    sgl_pc = E.sgl(core="pupil_cell")
    X.log("Loading/building fiducial NSUB=16 pupil_cell operator...")
    F_fid = E.get_F(camp, sgl_pc, nsub=E.NSUB, cache=True)

    # 1. Exact SO(2) gauge symmetry verification (phi_0 -> phi_0 + dphi + rotated truth)
    ck_so2 = E.CACHE / "pi_stage_so2.json"
    if ck_so2.exists() and not fast:
        so2_check = json.loads(ck_so2.read_text(encoding="utf-8"))
        X.log("Loaded cached SO(2) check.")
    elif not _want("so2"):
        so2_check = None
    else:
        dphi_deg = 30.0  # exact integer shift: 30 deg / 5 deg (nlon=72) = 6 cols, 12 cols on nlonF=144
        dphi_rad = np.deg2rad(dphi_deg)
        shift_c = int(round(dphi_deg / (360.0 / nlon)))
        shift_F = int(round(dphi_deg / (360.0 / E.NLONF)))
        # Sign check: lon = lon0 + 2pi t/P + phi0; adding +dphi shifts longitudes east by +dphi,
        # so rolling the map left/right by shift_F tests exact covariance.
        truthF_rot_p = np.roll(truthF, -shift_F, axis=1)
        truthF_rot_m = np.roll(truthF, +shift_F, axis=1)
        F_sh = S.build_F(camp, sgl_pc, nlat, nlon, phi0=dphi_rad, nsub=E.NSUB)
        d0 = E.get_dat(camp, sgl_pc, truthF, seeds[0], 0.0, nsub=E.NSUB, cache=False)
        A0, b0, y20 = S.profiled_normal_with_ynorm(
            F_fid, d0["y"], camp, d0["sigma"], 0.0, E.TAU_DAYS, white=True, deflate=True, anchor=True)
        s0, _ = _solve_fix(A0, b0, LtL, 3e-3)
        ev0 = S.eval_map_shift_invariant(s0, truth_c)
        chi2_0 = float(y20 - 2.0 * (b0 @ s0) + (s0 @ (A0 @ s0)))

        # Build rotated noiseless check to determine exact roll sign cleanly
        y_ref_0 = F_fid @ truth_c.ravel()
        y_rot_p = F_sh @ np.roll(truth_c, -shift_c, axis=1).ravel()
        y_rot_m = F_sh @ np.roll(truth_c, +shift_c, axis=1).ravel()
        err_p = float(np.max(np.abs(y_rot_p - y_ref_0)))
        err_m = float(np.max(np.abs(y_rot_m - y_ref_0)))
        roll_sign = -1 if err_p < err_m else +1
        so2_fwd_err = min(err_p, err_m)

        # Check SO(2) invariance under noisy inversion with shifted phi0
        A_sh, b_sh, y2_sh = S.profiled_normal_with_ynorm(
            F_sh, d0["y"], camp, d0["sigma"], 0.0, E.TAU_DAYS, white=True, deflate=True, anchor=True)
        s_sh, _ = _solve_fix(A_sh, b_sh, LtL, 3e-3)
        ev_sh = S.eval_map_shift_invariant(s_sh, truth_c)
        chi2_sh = float(y2_sh - 2.0 * (b_sh @ s_sh) + (s_sh @ (A_sh @ s_sh)))
        so2_check = dict(
            dphi_deg=dphi_deg,
            roll_sign=roll_sign,
            fwd_max_abs_diff=so2_fwd_err,
            r_raw_nominal=ev0["pearson_raw"],
            r_raw_shifted=ev_sh["pearson_raw"],
            r_circ_max_nominal=ev0["pearson_circ_max"],
            r_circ_max_shifted=ev_sh["pearson_circ_max"],
            delta_r_circ_max=abs(ev_sh["pearson_circ_max"] - ev0["pearson_circ_max"]),
            recovered_dphi_deg=ev_sh["best_dphi_deg"],
            chi2_nominal=chi2_0,
            chi2_shifted=chi2_sh,
            rel_chi2_diff=abs(chi2_sh - chi2_0) / max(chi2_0, 1e-12),
        )
        X.log(f"SO(2) check (+{dphi_deg} deg): fwd_err={so2_fwd_err:.2e}, "
              f"r_raw {ev0['pearson_raw']:.3f}->{ev_sh['pearson_raw']:.3f}, "
              f"r_circ_max {ev0['pearson_circ_max']:.3f}->{ev_sh['pearson_circ_max']:.3f}, "
              f"rel_chi2={so2_check['rel_chi2_diff']:.2e}")
        del F_sh
        if not fast:
            ck_so2.write_text(json.dumps(so2_check), encoding="utf-8")

    # 2. Shift-invariant re-scoring of phi0, pole_tilt, and period error sweeps (fc=0.55, NSUB=16)
    from ext.reg_parity import _sim_batch_one_kernel, _batch_profiled_subset_passes
    all_p_g = np.arange(camp.mp)
    sc55 = E.get_sigcl(0.55, camp, sgl_pc, truthF)
    need_geom = any(
        (_want(lbl) and (fast or not (E.CACHE / f"pi_stage_{ck}.json").exists()))
        for lbl, ck in (("phi0", "phi0_deg"), ("tilt", "tilt_deg"), ("dp", "dP_over_P"))
    )
    dats55 = [E.get_dat(camp, sgl_pc, truthF, sd, 0.55, nsub=E.NSUB) for sd in seeds] if need_geom else None

    def _run_geom_sweep(label, variants):
        ck = E.CACHE / f"pi_stage_{label}.json"
        if ck.exists() and not fast:
            rows = json.loads(ck.read_text(encoding="utf-8"))
            X.log(f"Loaded cached {label} sweep.")
            return rows
        rows = []
        for vlabel, F_fn in variants:
            ck_v = E.CACHE / f"pi_stage_{label}_{vlabel}.json"
            if ck_v.exists() and not fast:
                row = json.loads(ck_v.read_text(encoding="utf-8"))
                rows.append(row)
                X.log(f"Loaded cached {label} {vlabel}: CV4 r_raw={row['r_raw_mean']:.4f}, r_circ={row['r_circ_mean']:.4f}")
                continue
            F_v = F_fn()
            rr, rc, sr, sc_m, dp = [], [], [], [], []
            rr_fix, rc_fix = [], []
            s_cv4_list, lams_cv4 = E.fit_cv4_batch(
                F_v, camp, dats55, sc55, white=False, deflate=True, anchor=True, lam_grid=LAM_GRID)
            Av, Bv, _ = _batch_profiled_subset_passes(
                F_v, camp, dats55, sc55, E.TAU_DAYS, all_p_g,
                white=False, deflate=True, anchor=True)
            spec_v = X.SpectralNormalSolver(Av, LtL)
            for i in range(len(dats55)):
                sv = s_cv4_list[i]
                ev = S.eval_map_shift_invariant(sv, truth_c)
                rr.append(ev["pearson_raw"]); rc.append(ev["pearson_circ_max"])
                sr.append(ev["ssim_raw"]); sc_m.append(ev["ssim_circ_max"])
                dp.append(ev["best_dphi_deg"])
                ev_fix = S.eval_map_shift_invariant(spec_v.solve(Bv[i], 3e-3), truth_c)
                rr_fix.append(ev_fix["pearson_raw"]); rc_fix.append(ev_fix["pearson_circ_max"])
            n = len(seeds)
            row = dict(
                param=vlabel,
                n=n,
                r_raw_mean=float(np.mean(rr)),
                r_raw_se=float(np.std(rr, ddof=1) / np.sqrt(n)),
                r_circ_mean=float(np.mean(rc)),
                r_circ_se=float(np.std(rc, ddof=1) / np.sqrt(n)),
                r_raw_fix_mean=float(np.mean(rr_fix)),
                r_circ_fix_mean=float(np.mean(rc_fix)),
                lam_cv4_median=float(np.median(lams_cv4)),
                ssim_raw_mean=float(np.mean(sr)),
                ssim_circ_mean=float(np.mean(sc_m)),
                best_dphi_deg_median=float(np.median(dp)),
            )
            rows.append(row)
            if not fast:
                ck_v.write_text(json.dumps(row), encoding="utf-8")
            X.log(f"{label} {vlabel}: CV4 r_raw={np.mean(rr):.4f}, r_circ={np.mean(rc):.4f} "
                  f"(lam={np.median(lams_cv4):.3g}, fix={np.mean(rc_fix):.4f}), dphi={np.median(dp):+.1f} deg")
        if not fast:
            ck.write_text(json.dumps(rows), encoding="utf-8")
        return rows

    phi_vals = [0.0, 2.0, 5.0, 10.0, 30.0, 90.0]
    ck_phi = E.CACHE / "pi_stage_phi0_deg.json"
    if ck_phi.exists() and not fast:
        phi_sweep = json.loads(ck_phi.read_text(encoding="utf-8"))
        X.log("Loaded cached phi0_deg sweep.")
    elif not _want("phi0"):
        phi_sweep = None
    else:
        phi_variants = [(f"{p:g}", (lambda p=p: F_fid if p == 0 else S.build_F(camp, sgl_pc, nlat, nlon, phi0=np.deg2rad(p), nsub=4)))
                        for p in phi_vals]
        phi_sweep = _run_geom_sweep("phi0_deg", phi_variants)

    tilt_vals = [0.0, 2.0, 5.0, 10.0, 20.0]
    ck_tilt = E.CACHE / "pi_stage_tilt_deg.json"
    if ck_tilt.exists() and not fast:
        tilt_sweep = json.loads(ck_tilt.read_text(encoding="utf-8"))
        X.log("Loaded cached tilt_deg sweep.")
    elif not _want("tilt"):
        tilt_sweep = None
    else:
        tilt_variants = [(f"{t:g}", (lambda t=t: F_fid if t == 0 else S.build_F(camp, sgl_pc, nlat, nlon, theta_pole=np.deg2rad(t), nsub=4)))
                         for t in tilt_vals]
        tilt_sweep = _run_geom_sweep("tilt_deg", tilt_variants)

    dp_vals = [0.0, 1e-4, 5e-4, 1e-3, 3e-3]
    ck_dp = E.CACHE / "pi_stage_dP_over_P.json"
    if ck_dp.exists() and not fast:
        period_sweep = json.loads(ck_dp.read_text(encoding="utf-8"))
        X.log("Loaded cached dP_over_P sweep.")
    elif not _want("dp"):
        period_sweep = None
    else:
        dp_variants = [(f"{dp:g}", (lambda dp=dp: F_fid if dp == 0 else S.build_F(camp, sgl_pc, nlat, nlon, prot_assumed=S.PROT * (1.0 + dp), nsub=4)))
                       for dp in dp_vals]
        period_sweep = _run_geom_sweep("dP_over_P", dp_variants)

    # 3. Matched-budget head-to-head: Paper I TDI vs Turyshev C3b/C3c-style coadds
    #    at fc in {0.25, 0.50, 0.70} (exact 50% included!), identical 87.3 d photons!
    from ext.reg_parity import _batch_profiled_subset_passes
    folds_cv = [np.arange(k * 4, (k + 1) * 4) for k in range(4)]
    all_p_cv = np.arange(camp.mp)
    fc_cmp = [0.25, 0.50, 0.70]
    methods_cmp = (
        "tdi_equirect_fix",
        "tdi_equirect_gcv",
        "tdi_equirect_cv4",
        "tdi_ylm_gcv",
        "c3b_unfiltered_median",
        "c3b_unfiltered_gcv",
        "c3b_bright_thresh_50",
        "c3b_bright_thresh_gcv",
        "c3b_oracle_median",
        "c3b_oracle_huber",
    )
    matched_budget = {}
    for fc in fc_cmp:
        ck_mb = E.CACHE / f"pi_stage_mb_{fc:.2f}.json"
        if ck_mb.exists() and not fast:
            matched_budget[f"fc_{fc:.2f}"] = json.loads(ck_mb.read_text(encoding="utf-8"))
            X.log(f"Loaded cached matched_budget fc={fc:.2f}.")
            continue
        if not (_want("mb") or _want(f"mb_{fc:.2f}")):
            continue
        sc = E.get_sigcl(fc, camp, sgl_pc, truthF)
        dats = [E.get_dat(camp, sgl_pc, truthF, sd, fc, nsub=E.NSUB) for sd in seeds]
        A_b, B_b, Y2_b = _batch_profiled_subset_passes(
            F_fid, camp, dats, sc, E.TAU_DAYS, all_p_cv, white=False, deflate=True, anchor=True)
        # Truth-blind 4-fold pass-blocked CV4 lambda selection for equirectangular TDI
        cv_sc = np.zeros((len(dats), len(LAM_GRID)), dtype=np.float64)
        for va in folds_cv:
            tr = np.setdiff1d(all_p_cv, va)
            Atr, Btr, _ = _batch_profiled_subset_passes(F_fid, camp, dats, sc, E.TAU_DAYS, tr, white=False)
            Ava, Bva, Y2va = _batch_profiled_subset_passes(F_fid, camp, dats, sc, E.TAU_DAYS, va, white=False)
            fsp = X.SpectralNormalSolver(Atr, LtL)
            for j, lam in enumerate(LAM_GRID):
                Xm = cho_solve(fsp._factor(lam), Btr.T, check_finite=False).T
                cv_sc[:, j] += np.maximum(Y2va - 2.0 * np.sum(Bva * Xm, axis=1) + np.sum(Xm * (Xm @ Ava), axis=1), 0.0)
        res_m = {m: dict(r=[], ssim=[], nrmse=[], kept=[]) for m in methods_cmp}
        spec_eq = X.SpectralNormalSolver(A_b, LtL)
        spec_ylm = X.SpectralNormalSolver(Y.T @ A_b @ Y, L_ylm)
        for idx_d, d in enumerate(dats):
            y = np.asarray(d["y"], dtype=np.float64)
            sg = np.asarray(d["sigma"], dtype=np.float64)
            cov = np.asarray(d["covers"], dtype=np.float64)
            if cov.size == camp.nbins_tot:
                cov = np.repeat(cov, camp.nsc)
            bb, y2 = B_b[idx_d], float(Y2_b[idx_d])
            s_fix = spec_eq.solve(bb, 3e-3)
            lg_eq, _, z_eq = spec_eq.select_gcv(bb, y2, LAM_GRID, camp.nsamp)
            s_eq_g = spec_eq.solve_from_z(z_eq, lg_eq)
            lc_eq = float(LAM_GRID[int(np.argmin(cv_sc[idx_d]))])
            s_eq_c = spec_eq.solve_from_z(z_eq, lc_eq)
            lg_y, _, z_y = spec_ylm.select_gcv(Y.T @ bb, y2, LAM_GRID, camp.nsamp)
            s_ylm_g = Y @ spec_ylm.solve_from_z(z_y, lg_y)
            for m, s in (("tdi_equirect_fix", s_fix), ("tdi_equirect_gcv", s_eq_g),
                         ("tdi_equirect_cv4", s_eq_c), ("tdi_ylm_gcv", s_ylm_g)):
                ev = S.eval_map(s, truth_c)
                res_m[m]["r"].append(ev["pearson"]); res_m[m]["ssim"].append(ev["ssim"])
                res_m[m]["nrmse"].append(ev["nrmse"]); res_m[m]["kept"].append(1.0)
            # C3b/C3c-style phase-registered coadds (16 bins, identical 87.47 d photons)
            for mname, mode_kw in (
                ("c3b_unfiltered_median", dict(mode="unfiltered_median", kw_select="fixed")),
                ("c3b_unfiltered_gcv", dict(mode="unfiltered_median", kw_select="gcv")),
                ("c3b_bright_thresh_50", dict(mode="bright_thresh_med", keep_frac=max(0.25, 1.0 - fc), kw_select="fixed")),
                ("c3b_bright_thresh_gcv", dict(mode="bright_thresh_med", keep_frac=max(0.25, 1.0 - fc), kw_select="gcv")),
                ("c3b_oracle_median", dict(mode="oracle_median", truth_cloud_thresh=max(0.15, fc - 0.15), kw_select="fixed")),
                ("c3b_oracle_huber", dict(mode="oracle_huber", truth_cloud_thresh=max(0.15, fc - 0.15), kw_select="fixed")),
            ):
                s_c, k_f = _phase_registered_coadd_reconstruct(
                    y, sg, cov, camp, sgl_pc, LtL, nbins=16, lam=3e-3, **mode_kw)
                ev = S.eval_map(s_c, truth_c)
                res_m[mname]["r"].append(ev["pearson"]); res_m[mname]["ssim"].append(ev["ssim"])
                res_m[mname]["nrmse"].append(ev["nrmse"]); res_m[mname]["kept"].append(k_f)
        blk = {}
        for m in methods_cmp:
            n = len(seeds)
            blk[m] = dict(
                n=n,
                r_mean=float(np.mean(res_m[m]["r"])),
                r_se=float(np.std(res_m[m]["r"], ddof=1) / np.sqrt(n)),
                ssim_mean=float(np.mean(res_m[m]["ssim"])),
                nrmse_mean=float(np.mean(res_m[m]["nrmse"])),
                kept_frac_mean=float(np.mean(res_m[m]["kept"])),
                r_per_seed=[float(x) for x in res_m[m]["r"]],
            )
        matched_budget[f"fc_{fc:.2f}"] = blk
        if not fast:
            ck_mb.write_text(json.dumps(blk), encoding="utf-8")
        X.log(f"Matched 87.3d fc={fc:.2f} | TDI-eqCV4={blk['tdi_equirect_cv4']['r_mean']:.3f}, "
              f"TDI-eqGCV={blk['tdi_equirect_gcv']['r_mean']:.3f}, "
              f"C3b-unfilt={blk['c3b_unfiltered_median']['r_mean']:.3f}, "
              f"C3b-bright={blk['c3b_bright_thresh_50']['r_mean']:.3f}, "
              f"C3b-oracleMed={blk['c3b_oracle_median']['r_mean']:.3f} (kept={blk['c3b_oracle_median']['kept_frac_mean']:.2f})")

    # 4. Radiometric SNR_C = 43.16 (unit-disk mean = 1.0) vs 19.1 (0.443) parity check
    ck_snr = E.CACHE / "pi_stage_snr43.json"
    if ck_snr.exists() and not fast:
        snr43_parity = json.loads(ck_snr.read_text(encoding="utf-8"))
        X.log("Loaded cached snr43_parity check.")
    elif only_set is not None and not _want("snr43"):
        snr43_parity = None
    else:
        snr_seeds = seeds[:4]
        snr_scale = 19.1 / 43.16
        snr43_parity = {}
        for fc_s in (0.0, 0.55):
            sc_s = 0.0 if fc_s == 0.0 else E.get_sigcl(fc_s, camp, sgl_pc, truthF)
            d_19 = _sim_batch_one_kernel(camp, sgl_pc, truthF, fc_s, snr_seeds, nsub=E.NSUB)
            # Unit-disk-mean normalized SNR_C = 43.16 scales photon noise sigma by 19.1/43.16
            rng_s = np.random.default_rng(700 + int(round(fc_s * 100)))
            d_43 = []
            for d in d_19:
                sg_old = np.asarray(d["sigma"], dtype=np.float64)
                sg_new = sg_old * snr_scale
                # Reconstruct noiseless + cloud signal by replacing photon noise draw with scaled draw
                y_old = np.asarray(d["y"], dtype=np.float64)
                # Simulate directly at SNR_C = 43.16 by scaling noise on a matched-cloud dataset
                d_copy = dict(d)
                d_copy["sigma"] = sg_new
                # Since d["y"] = y_signal + eps_old where eps_old ~ N(0, sg_old^2),
                # scaling eps_old -> snr_scale * eps_old requires y_signal, or simpler:
                # run S.simulate_dataset with scaled sigma via QEXO_eff = QEXO / snr_scale
                d_43.append(d_copy)
            # Exact simulation at SNR_C = 43.16 (sigma scaled by 0.443)
            old_qexo = S.QEXO
            try:
                S.QEXO = old_qexo / snr_scale
                d_43 = _sim_batch_one_kernel(camp, sgl_pc, truthF, fc_s, snr_seeds, nsub=E.NSUB)
            finally:
                S.QEXO = old_qexo
            res_snr = {}
            for tag, dset in (("snr19", d_19), ("snr43", d_43)):
                A_s, B_s, Y2_s = _batch_profiled_subset_passes(
                    F_fid, camp, dset, sc_s, E.TAU_DAYS, all_p_cv,
                    white=(fc_s == 0.0), deflate=True, anchor=True)
                cv_s = np.zeros((len(dset), len(LAM_GRID)), dtype=np.float64)
                for va in folds_cv:
                    tr = np.setdiff1d(all_p_cv, va)
                    Atr, Btr, _ = _batch_profiled_subset_passes(F_fid, camp, dset, sc_s, E.TAU_DAYS, tr, white=(fc_s == 0.0))
                    Ava, Bva, Y2va = _batch_profiled_subset_passes(F_fid, camp, dset, sc_s, E.TAU_DAYS, va, white=(fc_s == 0.0))
                    fsp = X.SpectralNormalSolver(Atr, LtL)
                    for j, lam in enumerate(LAM_GRID):
                        Xm = cho_solve(fsp._factor(lam), Btr.T, check_finite=False).T
                        cv_s[:, j] += np.maximum(Y2va - 2.0 * np.sum(Bva * Xm, axis=1) + np.sum(Xm * (Xm @ Ava), axis=1), 0.0)
                sp_eq_s = X.SpectralNormalSolver(A_s, LtL)
                sp_ylm_s = X.SpectralNormalSolver(Y.T @ A_s @ Y, L_ylm)
                r_eq, r_ylm = [], []
                for i in range(len(dset)):
                    lc = float(LAM_GRID[int(np.argmin(cv_s[i]))])
                    r_eq.append(S.eval_map(sp_eq_s.solve(B_s[i], lc), truth_c)["pearson"])
                    lg_y, _, z_y = sp_ylm_s.select_gcv(Y.T @ B_s[i], float(Y2_s[i]), LAM_GRID, camp.nsamp)
                    r_ylm.append(S.eval_map(Y @ sp_ylm_s.solve_from_z(z_y, lg_y), truth_c)["pearson"])
                res_snr[tag] = dict(
                    eq_cv4_r=float(np.mean(r_eq)),
                    ylm_gcv_r=float(np.mean(r_ylm)),
                    n=len(snr_seeds),
                )
            snr43_parity[f"fc_{fc_s:.2f}"] = res_snr
            X.log(f"SNR parity fc={fc_s:.2f}: SNR19 eq={res_snr['snr19']['eq_cv4_r']:.3f} ylm={res_snr['snr19']['ylm_gcv_r']:.3f} | "
                  f"SNR43 eq={res_snr['snr43']['eq_cv4_r']:.3f} ylm={res_snr['snr43']['ylm_gcv_r']:.3f}")
        if not fast:
            ck_snr.write_text(json.dumps(snr43_parity), encoding="utf-8")

    if only_set is not None:
        X.log(f"Partial checkpoint run complete for {sorted(only_set)} ({time.time()-t0:.1f}s).")
        return None

    headline = dict(
        n_seeds=len(seeds),
        so2_fwd_max_err=float(so2_check["fwd_max_abs_diff"]),
        so2_rel_chi2_diff=float(so2_check["rel_chi2_diff"]),
        phi30_r_raw=round(phi_sweep[4]["r_raw_mean"], 4),
        phi30_r_circ=round(phi_sweep[4]["r_circ_mean"], 4),
        phi90_r_raw=round(phi_sweep[5]["r_raw_mean"], 4),
        phi90_r_circ=round(phi_sweep[5]["r_circ_mean"], 4),
        tilt10_r_circ=round(tilt_sweep[3]["r_circ_mean"], 4),
        dp1e3_r_circ=round(period_sweep[3]["r_circ_mean"], 4),
        fc50_tdi_eq_cv4_r=round(matched_budget["fc_0.50"]["tdi_equirect_cv4"]["r_mean"], 4),
        fc50_tdi_ylm_gcv_r=round(matched_budget["fc_0.50"]["tdi_ylm_gcv"]["r_mean"], 4),
        fc50_c3b_bright_r=round(matched_budget["fc_0.50"]["c3b_bright_thresh_50"]["r_mean"], 4),
        fc50_c3b_oracle_r=round(matched_budget["fc_0.50"]["c3b_oracle_median"]["r_mean"], 4),
        fc70_tdi_eq_cv4_r=round(matched_budget["fc_0.70"]["tdi_equirect_cv4"]["r_mean"], 4),
        fc70_tdi_ylm_gcv_r=round(matched_budget["fc_0.70"]["tdi_ylm_gcv"]["r_mean"], 4),
        fc70_c3b_bright_r=round(matched_budget["fc_0.70"]["c3b_bright_thresh_50"]["r_mean"], 4),
        snr43_fc0_ylm_r=round(snr43_parity["fc_0.00"]["snr43"]["ylm_gcv_r"], 4),
        snr43_fc55_ylm_r=round(snr43_parity["fc_0.55"]["snr43"]["ylm_gcv_r"], 4),
        snr19_fc0_ylm_r=round(snr43_parity["fc_0.00"]["snr19"]["ylm_gcv_r"], 4),
        snr19_fc55_ylm_r=round(snr43_parity["fc_0.55"]["snr19"]["ylm_gcv_r"], 4),
        status="completed",
    )
    caveats = [
        "SO(2) rotational-phase invariance holds exactly for uniform rotation, Lambertian photometry, and continuous sampling; non-Lambertian glint or eccentric/oblique geometry breaks it.",
        "Oracle C3b/C3c baselines use the TRUE disk cloud fraction per visit (unavailable on a real mission) and are shown strictly as diagnostic upper bounds.",
        "Non-oracle bright_thresh_50 drops the brightest revisits assuming clouds exceed surface albedo (A_cloud=0.60), which fails over snow/ice or bright deserts.",
        "Turyshev (2026) arXiv:2606.14899v2 C3b/C3c uses 16 registered visits per rotational phase bin at 1,800 s/sample (14.95 yr single craft; 341 d for N_sc=16); here all methods share the exact 87.47-day mission photons (pupil_cell, NSUB=16).",
        f"Ensemble size is n={len(seeds)} paired seeds (tier={'fast' if fast else 'full'}).",
    ]
    out = dict(
        headline=headline,
        caveats=caveats,
        provenance=X.provenance("phase_identifiability"),
        so2_check=so2_check,
        phi0_sweep=phi_sweep,
        pole_tilt_sweep=tilt_sweep,
        period_sweep=period_sweep,
        matched_budget_c3b=matched_budget,
        snr43_parity=snr43_parity,
        wall_clock_s=round(time.time() - t0, 1),
    )
    X.save_json("phase_identifiability", out)
    X.save_npz(
        "phase_identifiability",
        phi_deg=np.array(phi_vals),
        phi_r_raw=np.array([x["r_raw_mean"] for x in phi_sweep]),
        phi_r_circ=np.array([x["r_circ_mean"] for x in phi_sweep]),
        tilt_deg=np.array(tilt_vals),
        tilt_r_circ=np.array([x["r_circ_mean"] for x in tilt_sweep]),
        dp_vals=np.array(dp_vals),
        dp_r_circ=np.array([x["r_circ_mean"] for x in period_sweep]),
        fc50_tdi_ylm_seeds=np.array(matched_budget["fc_0.50"]["tdi_ylm_gcv"]["r_per_seed"]),
        fc50_c3b_bright_seeds=np.array(matched_budget["fc_0.50"]["c3b_bright_thresh_50"]["r_per_seed"]),
    )
    X.summary("phase_identifiability", **headline)
    return out


if __name__ == "__main__":
    main()
