"""Truth-independent regularization-parity factorial across bases and selectors.

Directly addresses Turyshev's review point: equirectangular and spherical-harmonic
(Y_lm) reconstructions must be compared using the EXACT SAME truth-independent
regularization selector on IDENTICAL data, observing geometry, and optical kernel.

Design:
  - Bases:
      * equirect_graph   : combinatorial graph Laplacian (L^T L)
      * equirect_area_lb : cos(lat) area-weighted spherical Laplace-Beltrami (L^T L)
      * ylm_p2           : orthonormal real Y_lm (lmax=20) with [l(l+1)]^2 penalty
  - Selectors (grid: np.logspace(-5, 5, 21)):
      * frozen_3e-3      : legacy fixed lambda = 3e-3
      * gcv_profiled     : exact profiled GCV with n_eff = camp.nsamp
      * gcv_neff         : exact profiled GCV with n_eff = camp.nsamp - camp.nbin*camp.mp + 1
      * cv4_profiled     : 4-fold pass-blocked CV (no slot-mean leakage across folds)
      * oracle_r         : diagnostic ceiling ONLY (never a deployable selector)
  - Sweeps:
      * Cloud fraction f_c in {0.0, 0.25, 0.40, 0.55, 0.70} on fiducial geography
        (TRUTH_SEED=7), NSUB=16, primary kernel pupil_cell (plus point control at fc=0, 0.55).
      * Independent geography sweep (seeds [7, 31, 32, 33, 34]) at f_c=0.55.
  - Metrics: Pearson r, SSIM, NRMSE, continent-vs-ocean d', ROC AUC, contrast ratio,
    albedo SD, and band-resolved spherical-harmonic correlation r(l).

Outputs: results/ext_reg_parity.{json,npz}
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.linalg import cho_factor, cho_solve
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sglsim as S
import expcommon as E
from ext import extcommon as X


LAM_GRID = E.LAM_GRID_CV4
ELL_BANDS = [(1, 3), (4, 6), (7, 10), (11, 14), (15, 18)]


def _batch_profiled_subset_passes(F, camp, dats, sigma_cl, tau_days, pass_ids,
                                  white=False, deflate=True, anchor=True, chunk_mb=220.0, need_A=True):
    """Exact whitened/profiled (A, B[m], Y2[m]) on a subset of passes for ALL seeds at once.

    Slot deflation and OU whitening are computed strictly inside `pass_ids` so
    there is zero information leakage between CV train and validation folds.
    """
    pass_ids = np.asarray(pass_ids, dtype=np.int64)
    mp_sub = int(pass_ids.size)
    tau = tau_days * 86400.0
    nbin, nsc = camp.nbin, camp.nsc
    ns = F.shape[1]
    m = len(dats)
    st = S.raster_stack(camp)
    idx_all = st["idx"][pass_ids]
    dt_all = st["dt"][np.ix_(pass_ids, pass_ids)]
    A0 = np.zeros((ns, ns), dtype=np.float64) if need_A else None
    b0 = np.zeros((m, ns), dtype=np.float64)
    y2_0 = np.zeros(m, dtype=np.float64)
    qvec = np.zeros(ns, dtype=np.float64)
    S_tot = 0.0
    m_tot = np.zeros(m, dtype=np.float64)
    per_pos = nsc * mp_sub * ns * 8.0 * 4.0
    jchunk = max(8, min(nbin, int(chunk_mb * 1e6 // per_pos)))
    di = np.arange(mp_sub)
    sig_ref = np.asarray(dats[0]["sigma"], dtype=np.float64)
    ys = np.stack([np.asarray(d["y"], dtype=np.float64) for d in dats], axis=0)
    for j0 in range(0, nbin, jchunk):
        j1 = min(j0 + jchunk, nbin)
        cj = j1 - j0
        rows = idx_all[:, j0:j1, :].reshape(-1)
        sgT = np.ascontiguousarray(sig_ref[idx_all[:, j0:j1]].transpose(1, 2, 0), dtype=np.float64)
        Fq = np.ascontiguousarray(
            np.asarray(F[rows]).reshape(mp_sub, cj, nsc, ns).transpose(1, 2, 0, 3),
            dtype=np.float64)
        if white or sigma_cl == 0.0:
            w_diag = 1.0 / (sgT ** 2 + (sigma_cl ** 2 if white else 0.0))
            Cf = Fq * w_diag[..., None]
            Fq2 = Fq.reshape(cj * nsc * mp_sub, ns)
            if need_A:
                A0 += Fq2.T @ Cf.reshape(cj * nsc * mp_sub, ns)
            y_blk = ys[:, idx_all[:, j0:j1]].transpose(0, 2, 3, 1)
            Cy = y_blk * w_diag[None, ...]
            b0 += Cy.reshape(m, cj * nsc * mp_sub) @ Fq2
            y2_0 += np.sum(y_blk * Cy, axis=(1, 2, 3))
            del Fq, Fq2
            if not deflate:
                del Cf, Cy
                continue
            Hj = np.zeros((cj, mp_sub, mp_sub), dtype=np.float64)
            Hj[:, di, di] = w_diag.sum(axis=1)
        else:
            corr = np.exp(-np.abs(dt_all[:, :, j0:j1]) / tau).transpose(2, 0, 1)
            var = np.broadcast_to(sigma_cl ** 2 * corr[:, None],
                                  (cj, nsc, mp_sub, mp_sub)).copy()
            var[:, :, di, di] += sgT ** 2
            Ci = np.linalg.inv(var)
            Cf = np.matmul(Ci, Fq)
            Fq2 = Fq.reshape(cj * nsc * mp_sub, ns)
            if need_A:
                A0 += Fq2.T @ Cf.reshape(cj * nsc * mp_sub, ns)
            y_blk = ys[:, idx_all[:, j0:j1]].transpose(0, 2, 3, 1)
            Cy = np.einsum("cnab,mcnb->mcna", Ci, y_blk)
            b0 += Cy.reshape(m, cj * nsc * mp_sub) @ Fq2
            y2_0 += np.sum(y_blk * Cy, axis=(1, 2, 3))
            del Fq, Fq2
            if not deflate:
                del Ci, Cf, Cy
                continue
            Hj = Ci.sum(axis=1)
            del Ci
        Gj = Cf.sum(axis=1)
        gj = Cy.sum(axis=2)
        del Cf, Cy
        Sj = np.linalg.inv(Hj)
        Gj2 = Gj.reshape(cj * mp_sub, ns)
        Sg = np.einsum("cab,mcb->mca", Sj, gj)
        if need_A:
            A0 -= Gj2.T @ np.matmul(Sj, Gj).reshape(cj * mp_sub, ns)
        b0 -= Sg.reshape(m, cj * mp_sub) @ Gj2
        y2_0 -= np.sum(gj * Sg, axis=(1, 2))
        if anchor:
            u1 = Sj.sum(axis=2).reshape(cj * mp_sub)
            S_tot += float(Sj.sum())
            qvec += Gj2.T @ u1
            m_tot += Sg.sum(axis=(1, 2))
    if deflate and anchor:
        if need_A:
            A0 = A0 + np.outer(qvec, qvec) / S_tot
        b0 = b0 + np.outer(m_tot / S_tot, qvec)
        y2_0 = y2_0 + (m_tot * m_tot) / S_tot
    return A0, b0, y2_0


def _profiled_subset_passes(F, y, camp, sigma, sigma_cl, tau_days, pass_ids,
                            white=False, deflate=True, anchor=True, chunk_mb=220.0):
    """Single-seed wrapper kept for compatibility with external callers."""
    A, B, Y2 = _batch_profiled_subset_passes(
        F, camp, [dict(y=y, sigma=sigma)], sigma_cl, tau_days, pass_ids,
        white=white, deflate=deflate, anchor=anchor, chunk_mb=chunk_mb)
    return A, B[0], float(Y2[0])


def _solve_spd(A, b, L_mat, lam):
    trA = float(np.trace(A))
    trL = max(float(np.trace(L_mat)), 1e-12)
    M = A + (float(lam) * trA / trL) * L_mat
    # Tiny jitter only if near-singular at lam -> 0
    try:
        cf = cho_factor(M, check_finite=False)
        return cho_solve(cf, b, check_finite=False), M
    except np.linalg.LinAlgError:
        M = M + (1e-12 * max(trA, 1.0)) * np.eye(M.shape[0])
        return np.linalg.solve(M, b), M


def _select_cv4(folds_tr, folds_va, L_mat, lam_grid, proj=None, fold_specs=None):
    """Exact 4-fold pass-blocked CV across precomputed (A, b, y2) folds."""
    n_folds = len(folds_tr)
    scores = np.zeros(len(lam_grid), dtype=np.float64)
    for k in range(n_folds):
        Atr, btr, _ = folds_tr[k]
        Ava, bva, y2va = folds_va[k]
        if proj is not None:
            Atr_p = proj.T @ Atr @ proj
            btr_p = proj.T @ btr
            Ava_p = proj.T @ Ava @ proj
            bva_p = proj.T @ bva
        else:
            Atr_p, btr_p, Ava_p, bva_p = Atr, btr, Ava, bva
        spec = fold_specs[k] if fold_specs is not None else X.SpectralNormalSolver(Atr_p, L_mat)
        z = spec.project_b(btr_p)
        for j, lam in enumerate(lam_grid):
            x = spec.solve_from_z(z, lam)
            rss_va = y2va - 2.0 * float(bva_p @ x) + float(x @ (Ava_p @ x))
            scores[j] += max(rss_va, 0.0)
    idx_best = int(np.argmin(scores))
    return float(lam_grid[idx_best]), scores


def _metrics_full(s_hat, truth_c, Y, ells, w_area, lat_max_deg=60.0):
    """Comprehensive map quality metrics including d', AUC, contrast, albedo SD, r(l)."""
    nlat, nlon = truth_c.shape
    lat = (np.arange(nlat) + 0.5) / nlat * 180.0 - 90.0
    sel = np.abs(lat) <= lat_max_deg
    ev = S.eval_map(s_hat, truth_c, lat_max_deg=lat_max_deg)
    est = s_hat.reshape(nlat, nlon)[sel].ravel()
    ref = truth_c[sel].ravel()
    # Simple land/ocean threshold separating ocean (albedo ~0.07) from continents (>0.15)
    land = ref > 0.15
    ocean = ~land
    if land.sum() > 5 and ocean.sum() > 5:
        mu_l, mu_o = float(est[land].mean()), float(est[ocean].mean())
        sd_l, sd_o = float(est[land].std()), float(est[ocean].std())
        dprime = (mu_l - mu_o) / max(np.sqrt(0.5 * (sd_l ** 2 + sd_o ** 2)), 1e-12)
        auc = float(roc_auc_score(land.astype(np.int32), est))
    else:
        dprime, auc = float("nan"), float("nan")
    # Contrast ratio & albedo SD
    ref_sd = float(ref.std())
    est_sd = float(est.std())
    contrast_ratio = float(est_sd / max(ref_sd, 1e-12))
    # Band-resolved spherical-harmonic correlation r(ell) with smooth cos^2
    # mid-latitude apodization vanishing at |lat|=60 deg so the sharp polar
    # ice-cap step (m=0) and unsampled polar rows do not induce Gibbs ringing.
    tap = np.cos(np.clip(np.abs(lat) / lat_max_deg, 0.0, 1.0) * (np.pi / 2.0)) ** 2
    w_tap = w_area * np.repeat(tap, nlon)
    c_est = Y.T @ (w_tap * s_hat.ravel())
    c_ref = Y.T @ (w_tap * truth_c.ravel())
    band_r = {}
    for l0, l1 in ELL_BANDS:
        m = (ells >= l0) & (ells <= l1)
        a, b = c_est[m], c_ref[m]
        denom = float(np.linalg.norm(a) * np.linalg.norm(b))
        band_r[f"{l0}-{l1}"] = float((a @ b) / denom) if denom > 1e-15 else 0.0
    return dict(
        r=float(ev["pearson"]),
        ssim=float(ev["ssim"]),
        nrmse=float(ev["nrmse"]),
        dprime=float(dprime),
        auc=float(auc),
        contrast_ratio=contrast_ratio,
        albedo_sd=est_sd,
        band_r=band_r,
    )


def _eval_one_dataset(A, b, y2, folds_tr, folds_va, n_obs, n_eff_defl,
                      bases, truth_c, Y, ells, w_area, spec_cache=None):
    """Run all 3 bases x 5 selectors on ONE identical (A, b, y2) dataset."""
    out = {}
    for bname, spec_info in bases.items():
        proj = spec_info["proj"]
        L_mat = spec_info["L"]
        if proj is not None:
            Ab = proj.T @ A @ proj
            bb = proj.T @ b
        else:
            Ab, bb = A, b
        if spec_cache is not None and (bname, "main") in spec_cache:
            spec = spec_cache[(bname, "main")]
            fold_specs = spec_cache[(bname, "folds")]
        else:
            spec = X.SpectralNormalSolver(Ab, L_mat)
            fold_specs = []
            for Atr, _, _ in folds_tr:
                Atr_p = (proj.T @ Atr @ proj) if proj is not None else Atr
                fold_specs.append(X.SpectralNormalSolver(Atr_p, L_mat))
            if spec_cache is not None:
                spec_cache[(bname, "main")] = spec
                spec_cache[(bname, "folds")] = fold_specs
        # 1. GCV (nsamp)
        lam_gcv, _, z = spec.select_gcv(bb, y2, LAM_GRID, n_eff_obs=n_obs)
        # 2. GCV (n_eff after slot deflation)
        lam_gne, _, _ = spec.select_gcv(bb, y2, LAM_GRID, n_eff_obs=n_eff_defl)
        # 3. 4-fold pass-blocked CV
        lam_cv4, _ = _select_cv4(folds_tr, folds_va, L_mat, LAM_GRID, proj=proj, fold_specs=fold_specs)
        # 4. Oracle r (diagnostic only!) across grid
        best_or, lam_or = -2.0, float(LAM_GRID[0])
        for lam in LAM_GRID:
            x = spec.solve_from_z(z, lam)
            s = (proj @ x) if proj is not None else x
            r_cur = S.eval_map(s, truth_c)["pearson"]
            if r_cur > best_or:
                best_or, lam_or = r_cur, float(lam)
        sel_lams = dict(
            frozen_3e3=3e-3,
            gcv_profiled=lam_gcv,
            gcv_neff=lam_gne,
            cv4_profiled=lam_cv4,
            oracle_r=lam_or,
        )
        out[bname] = {}
        for sname, lam in sel_lams.items():
            x = spec.solve_from_z(z, lam)
            s = (proj @ x) if proj is not None else x
            m = _metrics_full(s, truth_c, Y, ells, w_area)
            m["lam"] = float(lam)
            # Check exact RSS identity: y2 - 2 b^T x + x^T Ab x >= 0
            rss = float(y2 - 2.0 * (bb @ x) + (x @ (Ab @ x)))
            m["rss"] = rss
            out[bname][sname] = m
    return out


def _aggregate(per_seed_list, bases, selectors):
    """Aggregate mean, SE, median lambda, interior fraction across seeds."""
    agg = {}
    lo_edge, hi_edge = float(LAM_GRID[0]), float(LAM_GRID[-1])
    for bname in bases:
        agg[bname] = {}
        for sname in selectors:
            items = [d[bname][sname] for d in per_seed_list]
            n = len(items)
            lams = [x["lam"] for x in items]
            med_lam = float(np.median(lams))
            entry = dict(
                n=n,
                lam_median=med_lam,
                lam_interior=bool(lo_edge < med_lam < hi_edge),
                rss_min=float(min(x["rss"] for x in items)),
            )
            for k in ("r", "ssim", "nrmse", "dprime", "auc", "contrast_ratio", "albedo_sd"):
                vals = np.array([x[k] for x in items], dtype=np.float64)
                entry[f"{k}_mean"] = float(np.nanmean(vals))
                entry[f"{k}_se"] = float(np.nanstd(vals, ddof=1) / np.sqrt(n)) if n > 1 else 0.0
            band_avg = {}
            for l0, l1 in ELL_BANDS:
                bk = f"{l0}-{l1}"
                band_avg[bk] = float(np.mean([x["band_r"][bk] for x in items]))
            entry["band_r_mean"] = band_avg
            entry["r_per_seed"] = [float(x["r"]) for x in items]
            agg[bname][sname] = entry
    return agg


def _run_block_batched(F, camp, dats, sigma_cl, white, folds, all_p, n_obs, n_eff_defl,
                       bases, truth_c, Y, ells, w_area):
    """Run all 3 bases x 5 selectors across ALL seeds with ONCE-per-fold Cholesky caching."""
    m = len(dats)
    A_full, B_full, Y2_full = _batch_profiled_subset_passes(
        F, camp, dats, sigma_cl, E.TAU_DAYS, all_p, white=white, deflate=True, anchor=True)
    folds_tr, folds_va = [], []
    for va in folds:
        tr = np.setdiff1d(all_p, va)
        folds_tr.append(_batch_profiled_subset_passes(
            F, camp, dats, sigma_cl, E.TAU_DAYS, tr, white=white, deflate=True, anchor=True))
        folds_va.append(_batch_profiled_subset_passes(
            F, camp, dats, sigma_cl, E.TAU_DAYS, va, white=white, deflate=True, anchor=True))

    per_seed = [{} for _ in range(m)]
    for bname, spec_info in bases.items():
        proj = spec_info["proj"]
        L_mat = spec_info["L"]
        if proj is not None:
            Ab = proj.T @ A_full @ proj
            Bb = B_full @ proj
        else:
            Ab, Bb = A_full, B_full
        spec = X.SpectralNormalSolver(Ab, L_mat)
        # Precompute CV4 scores for all (seed, lam) using cached Cholesky per fold!
        cv_scores = np.zeros((m, len(LAM_GRID)), dtype=np.float64)
        for k in range(len(folds)):
            Atr, Btr, _ = folds_tr[k]
            Ava, Bva, Y2va = folds_va[k]
            if proj is not None:
                Atr_p = proj.T @ Atr @ proj
                Btr_p = Btr @ proj
                Ava_p = proj.T @ Ava @ proj
                Bva_p = Bva @ proj
            else:
                Atr_p, Btr_p, Ava_p, Bva_p = Atr, Btr, Ava, Bva
            fsp = X.SpectralNormalSolver(Atr_p, L_mat)
            for j, lam in enumerate(LAM_GRID):
                cf = fsp._factor(lam)
                from scipy.linalg import cho_solve
                X_mat = cho_solve(cf, Btr_p.T, check_finite=False).T  # (m, d)
                rss_v = Y2va - 2.0 * np.sum(Bva_p * X_mat, axis=1) + np.sum(X_mat * (X_mat @ Ava_p), axis=1)
                cv_scores[:, j] += np.maximum(rss_v, 0.0)
        # Warm up all factors once for main spec
        for i in range(m):
            bb = Bb[i]
            y2 = float(Y2_full[i])
            lam_gcv, _, _ = spec.select_gcv(bb, y2, LAM_GRID, n_eff_obs=n_obs)
            lam_gne, _, _ = spec.select_gcv(bb, y2, LAM_GRID, n_eff_obs=n_eff_defl)
            lam_cv4 = float(LAM_GRID[int(np.argmin(cv_scores[i]))])
            best_or, lam_or = -2.0, float(LAM_GRID[0])
            nlat_t, nlon_t = truth_c.shape
            lat_t = (np.arange(nlat_t) + 0.5) / nlat_t * 180.0 - 90.0
            sel_t = np.abs(lat_t) <= 60.0
            b_t = truth_c[sel_t].ravel()
            b_t_c = b_t - b_t.mean()
            b_t_n = float(np.linalg.norm(b_t_c))
            for lam in LAM_GRID:
                x = spec.solve(bb, lam)
                s = (proj @ x) if proj is not None else x
                a_t = s.reshape(nlat_t, nlon_t)[sel_t].ravel()
                a_t_c = a_t - a_t.mean()
                rc = float(np.dot(a_t_c, b_t_c) / max(np.linalg.norm(a_t_c) * b_t_n, 1e-15))
                if rc > best_or:
                    best_or, lam_or = rc, float(lam)
            sel_lams = dict(
                frozen_3e3=3e-3,
                gcv_profiled=lam_gcv,
                gcv_neff=lam_gne,
                cv4_profiled=lam_cv4,
                oracle_r=lam_or,
            )
            per_seed[i][bname] = {}
            for sname, lam in sel_lams.items():
                x = spec.solve(bb, lam)
                s = (proj @ x) if proj is not None else x
                met = _metrics_full(s, truth_c, Y, ells, w_area)
                met["lam"] = float(lam)
                met["rss"] = float(y2 - 2.0 * (bb @ x) + (x @ (Ab @ x)))
                per_seed[i][bname][sname] = met
    return per_seed


def _sim_batch_one_kernel(camp, sglop, truthF, fc, seeds, nsub=E.NSUB):
    """Simulate m paired realizations (cloud_seed=100+sd, noise_seed=sd) in ONE shared geometry pass."""
    n = camp.n
    geo = sglop.geo
    latf = geo["lat"].ravel()
    nlatF, nlonF = truthF.shape
    tf = truthF.ravel()
    offs, wts = (S.gauss_legendre_offsets(nsub, camp.ts) if nsub > 1
                 else (np.zeros(1), np.ones(1)))
    m = len(seeds)
    all_clear = (fc == 0.0)
    m_eff = 1 if all_clear else m
    clouds = ([None] if all_clear
              else [S.CloudModel(nlatF, nlonF, fc=fc, tau_days=E.TAU_DAYS, seed=100 + sd) for sd in seeds])
    y_clean = np.zeros((m_eff, camp.nsamp), dtype=np.float64)
    covers = np.zeros((m_eff, camp.nbins_tot), dtype=np.float64)
    pad_buf = np.zeros((m_eff, 2 * n, 2 * n), dtype=np.float64)
    Khat = sglop.Khat[None, :, :]
    for b in range(camp.nbins_tot):
        t = camp.bins_t[b]
        if all_clear:
            Aeffs = tf[None, :]
        else:
            Aeffs = np.empty((m_eff, nlatF * nlonF), dtype=np.float64)
            for i in range(m_eff):
                clouds[i].step_to(t)
                op = clouds[i].opacity()
                covers[i, b] = float(op.mean())
                Aeffs[i] = (truthF * (1.0 - op) + S.ACLOUD * op).ravel()
        AeffsT = np.ascontiguousarray(Aeffs.T)
        acc = np.zeros((n * n, m_eff), dtype=np.float64)
        for dt, wt in zip(offs, wts):
            tt = t + dt
            lon = (geo["lon0"] + 2.0 * np.pi * tt / camp.prot).ravel()
            idx4, w4 = S.bilinear_weights(latf, lon, nlatF, nlonF)
            mu_n = (S.illum(geo, tt) / S.MU_NORM).ravel()[:, None]
            Ad = (AeffsT[idx4[:, 0]] * w4[:, 0:1]
                  + AeffsT[idx4[:, 1]] * w4[:, 1:2]
                  + AeffsT[idx4[:, 2]] * w4[:, 2:3]
                  + AeffsT[idx4[:, 3]] * w4[:, 3:4])
            acc += (wt * mu_n) * Ad
        pad_buf[:, :n, :n] = acc.T.reshape(m_eff, n, n)
        conv = np.fft.irfft2(np.fft.rfft2(pad_buf, axes=(-2, -1)) * Khat,
                             s=(2 * n, 2 * n), axes=(-2, -1))[:, :n, :n]
        pix = camp.bin_pix_all[b]
        y_clean[:, b * camp.nsc:(b + 1) * camp.nsc] = conv.reshape(m_eff, n * n)[:, pix]
    dats = []
    for i, sd in enumerate(seeds):
        idx_c = 0 if all_clear else i
        yc = y_clean[idx_c]
        sg = S.noise_sigma(yc, camp.ts)
        rng = np.random.default_rng(sd)
        dats.append(dict(y=yc + rng.standard_normal(camp.nsamp) * sg,
                         sigma=sg, covers=covers[idx_c].copy()))
    return dats


def main():
    t0 = time.time()
    seeds, truth_seeds = X.tier_seeds()
    fast = "--fast" in sys.argv[1:]
    skip_cache = fast or ("--no-cache" in sys.argv[1:])
    seeds = list(seeds)
    nlat, nlon = E.NLAT, E.NLON
    Y, ells, w_area = S.build_ylm_basis(nlat, nlon, lmax=20)
    bases = dict(
        equirect_graph=dict(proj=None, L=S.build_laplacian(nlat, nlon)),
        equirect_area_lb=dict(proj=None, L=S.area_weighted_laplacian(nlat, nlon)),
        ylm_p2=dict(proj=Y, L=S.build_laplace_beltrami(ells, power=2)),
    )
    selectors = ("frozen_3e3", "gcv_profiled", "gcv_neff", "cv4_profiled", "oracle_r")

    camp = E.campaign(ts=1800.0, mp=16, mode="photons")
    n_obs = camp.nsamp
    n_eff_defl = camp.nsamp - camp.nbin * camp.mp + 1
    folds = [np.arange(k * 4, (k + 1) * 4) for k in range(4)]
    all_p = np.arange(camp.mp)

    truthF_fid, truth_c_fid = E.truth(morphology="earthlike", seed=E.TRUTH_SEED)
    sgl_pc = E.sgl(core="pupil_cell")
    sgl_pt = E.sgl(core="point")
    X.log("Loading/building NSUB=16 operators (pupil_cell + point)...")
    F_pc = E.get_F(camp, sgl_pc, nsub=E.NSUB, cache=True)
    F_pt = E.get_F(camp, sgl_pt, nsub=E.NSUB, cache=True)

    # Optional --only=pc_0.25,pc_0.40,... for parallel checkpoint fills
    only_set = None
    for a in sys.argv[1:]:
        if a.startswith("--only="):
            only_set = set(a.split("=", 1)[1].split(","))

    def _want(key):
        return (only_set is None) or (key in only_set)

    # 1. Cloud fraction sweep on primary kernel (pupil_cell)
    fc_list = [0.0, 0.25, 0.40, 0.55, 0.70]
    sweep_pc = {}
    for fc in fc_list:
        ck = E.CACHE / f"rp_stage_pc_{fc:.2f}.json"
        if ck.exists() and not skip_cache:
            sweep_pc[f"fc_{fc:.2f}"] = json.loads(ck.read_text(encoding="utf-8"))
            X.log(f"Loaded cached pupil_cell fc={fc:.2f}")
            continue
        if not _want(f"pc_{fc:.2f}"):
            continue
        white = (fc == 0.0)
        sc = 0.0 if white else E.get_sigcl(fc, camp, sgl_pc, truthF_fid)
        dats = [E.get_dat(camp, sgl_pc, truthF_fid, sd, fc, nsub=E.NSUB) for sd in seeds]
        per_seed = _run_block_batched(
            F_pc, camp, dats, sc, white, folds, all_p, n_obs, n_eff_defl,
            bases, truth_c_fid, Y, ells, w_area)
        agg = _aggregate(per_seed, bases, selectors)
        sweep_pc[f"fc_{fc:.2f}"] = agg
        if not fast:
            ck.write_text(json.dumps(agg), encoding="utf-8")
        X.log(f"pupil_cell fc={fc:.2f} | GCV r: eq={agg['equirect_graph']['gcv_profiled']['r_mean']:.4f} "
              f"area={agg['equirect_area_lb']['gcv_profiled']['r_mean']:.4f} "
              f"ylm={agg['ylm_p2']['gcv_profiled']['r_mean']:.4f} | "
              f"CV4 ylm={agg['ylm_p2']['cv4_profiled']['r_mean']:.4f} "
              f"(lam_med={agg['ylm_p2']['gcv_profiled']['lam_median']:.3g})")

    # 2. Compatibility control on point kernel at fc in {0.0, 0.55}
    sweep_pt = {}
    for fc in (0.0, 0.55):
        ck = E.CACHE / f"rp_stage_pt_{fc:.2f}.json"
        if ck.exists() and not skip_cache:
            sweep_pt[f"fc_{fc:.2f}"] = json.loads(ck.read_text(encoding="utf-8"))
            X.log(f"Loaded cached point fc={fc:.2f}")
            continue
        if not _want(f"pt_{fc:.2f}"):
            continue
        white = (fc == 0.0)
        sc = 0.0 if white else E.get_sigcl(fc, camp, sgl_pt, truthF_fid)
        dats = [E.get_dat(camp, sgl_pt, truthF_fid, sd, fc, nsub=E.NSUB) for sd in seeds]
        per_seed = _run_block_batched(
            F_pt, camp, dats, sc, white, folds, all_p, n_obs, n_eff_defl,
            bases, truth_c_fid, Y, ells, w_area)
        agg = _aggregate(per_seed, bases, selectors)
        sweep_pt[f"fc_{fc:.2f}"] = agg
        if not fast:
            ck.write_text(json.dumps(agg), encoding="utf-8")
        X.log(f"point      fc={fc:.2f} | GCV r: eq={agg['equirect_graph']['gcv_profiled']['r_mean']:.4f} "
              f"area={agg['equirect_area_lb']['gcv_profiled']['r_mean']:.4f} "
              f"ylm={agg['ylm_p2']['gcv_profiled']['r_mean']:.4f}")

    # 3. Multi-geography sweep (5 geographies at fc=0.55, pupil_cell)
    geo_seeds = [7, 31, 32, 33, 34] if not fast else [7, 31, 32]
    geo_sweep = {}
    geo_deltas_gcv = []
    geo_deltas_cv4 = []
    for gs in geo_seeds:
        ck = E.CACHE / f"rp_stage_geo_{gs}.json"
        if ck.exists() and not skip_cache:
            agg = json.loads(ck.read_text(encoding="utf-8"))
            X.log(f"Loaded cached geo seed={gs}")
        else:
            if not _want(f"geo_{gs}"):
                continue
            tF_g, tc_g = E.truth(morphology="earthlike", seed=gs)
            sc_g = E.get_sigcl(0.55, camp, sgl_pc, tF_g, tag=f"_geo{gs}")
            g_seeds = seeds[:4] if fast else seeds[:5]
            dats = _sim_batch_one_kernel(camp, sgl_pc, tF_g, 0.55, g_seeds, nsub=E.NSUB)
            per_seed = _run_block_batched(
                F_pc, camp, dats, sc_g, False, folds, all_p, n_obs, n_eff_defl,
                bases, tc_g, Y, ells, w_area)
            agg = _aggregate(per_seed, bases, selectors)
            if not fast:
                ck.write_text(json.dumps(agg), encoding="utf-8")
        geo_sweep[f"geo_{gs}"] = agg
        d_gcv = agg["ylm_p2"]["gcv_profiled"]["r_mean"] - agg["equirect_graph"]["gcv_profiled"]["r_mean"]
        d_cv4 = agg["ylm_p2"]["cv4_profiled"]["r_mean"] - agg["equirect_graph"]["cv4_profiled"]["r_mean"]
        geo_deltas_gcv.append(d_gcv)
        geo_deltas_cv4.append(d_cv4)
        X.log(f"geo seed={gs}: GCV ylm-eq={d_gcv:+.4f}, CV4 ylm-eq={d_cv4:+.4f}")

    if only_set is not None:
        X.log(f"Partial checkpoint run complete for {sorted(only_set)} ({time.time()-t0:.1f}s).")
        return None

    # Headline numbers at fc=0.55 on pupil_cell
    h55 = sweep_pc["fc_0.55"]
    interior_all = all(
        h55[b][s]["lam_interior"]
        for b in bases for s in ("gcv_profiled", "gcv_neff", "cv4_profiled")
    )
    headline = dict(
        n_seeds=len(seeds),
        n_geographies=len(geo_seeds),
        fc55_pc_eq_gcv_r=round(h55["equirect_graph"]["gcv_profiled"]["r_mean"], 4),
        fc55_pc_area_gcv_r=round(h55["equirect_area_lb"]["gcv_profiled"]["r_mean"], 4),
        fc55_pc_ylm_gcv_r=round(h55["ylm_p2"]["gcv_profiled"]["r_mean"], 4),
        fc55_pc_ylm_minus_eq_gcv=round(
            h55["ylm_p2"]["gcv_profiled"]["r_mean"] - h55["equirect_graph"]["gcv_profiled"]["r_mean"], 4),
        fc55_pc_ylm_minus_eq_cv4=round(
            h55["ylm_p2"]["cv4_profiled"]["r_mean"] - h55["equirect_graph"]["cv4_profiled"]["r_mean"], 4),
        fc55_pc_ylm_cv4_r=round(h55["ylm_p2"]["cv4_profiled"]["r_mean"], 4),
        fc55_pt_ylm_minus_eq_gcv=round(
            sweep_pt["fc_0.55"]["ylm_p2"]["gcv_profiled"]["r_mean"]
            - sweep_pt["fc_0.55"]["equirect_graph"]["gcv_profiled"]["r_mean"], 4),
        geo_mean_ylm_minus_eq_gcv=round(float(np.mean(geo_deltas_gcv)), 4),
        all_medians_interior=bool(interior_all),
        status="completed",
    )
    caveats = [
        "All three bases share the exact same NSUB=16 data, observing geometry, optical operator, and profiled RSS quadratic form.",
        "Oracle lambda (oracle_r) is reported strictly as a diagnostic ceiling and is never a deployable selector.",
        "4-fold pass-blocked CV ignores weak OU cloud correlations across fold boundaries (tau=4 d vs ~5.5 d pass duration); each fold is deflated independently to prevent slot-mean leakage.",
        f"Cloud-fraction sweep uses n={len(seeds)} seeds on TRUTH_SEED=7; multi-geography sweep uses {len(geo_seeds)} independent continents; tier={'fast' if fast else 'full'}.",
    ]
    out = dict(
        headline=headline,
        caveats=caveats,
        provenance=X.provenance("reg_parity"),
        lam_grid=[float(x) for x in LAM_GRID],
        ell_bands=[[a, b] for a, b in ELL_BANDS],
        sweep_pupil_cell=sweep_pc,
        sweep_point=sweep_pt,
        geo_sweep_fc55=geo_sweep,
        wall_clock_s=round(time.time() - t0, 1),
    )
    X.save_json("reg_parity", out)
    X.save_npz(
        "reg_parity",
        lam_grid=LAM_GRID,
        fc_grid=np.array(fc_list),
        pc_eq_gcv_r=np.array([sweep_pc[f"fc_{f:.2f}"]["equirect_graph"]["gcv_profiled"]["r_mean"] for f in fc_list]),
        pc_area_gcv_r=np.array([sweep_pc[f"fc_{f:.2f}"]["equirect_area_lb"]["gcv_profiled"]["r_mean"] for f in fc_list]),
        pc_ylm_gcv_r=np.array([sweep_pc[f"fc_{f:.2f}"]["ylm_p2"]["gcv_profiled"]["r_mean"] for f in fc_list]),
        pc_eq_cv4_r=np.array([sweep_pc[f"fc_{f:.2f}"]["equirect_graph"]["cv4_profiled"]["r_mean"] for f in fc_list]),
        pc_ylm_cv4_r=np.array([sweep_pc[f"fc_{f:.2f}"]["ylm_p2"]["cv4_profiled"]["r_mean"] for f in fc_list]),
        fc55_pc_eq_seeds=np.array(h55["equirect_graph"]["gcv_profiled"]["r_per_seed"]),
        fc55_pc_ylm_seeds=np.array(h55["ylm_p2"]["gcv_profiled"]["r_per_seed"]),
    )
    X.summary("reg_parity", **headline)
    return out


if __name__ == "__main__":
    main()
