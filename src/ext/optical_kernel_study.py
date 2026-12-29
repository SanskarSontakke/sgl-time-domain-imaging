"""Dedicated SGL optical-response, finite-cell integration, and discretization study.

Directly addresses the central-cell sensitivity (r: 0.98 -> 0.76 between
point-sampled and cell-averaged cores) flagged in review:

  1. Quadrature convergence of the central cell and near field across GL orders
     (4, 8, 16, 24) and diagnosis of the 1.92% midpoint-vs-analytic error in
     kernel_convergence.json (using exact polar/Duffy quadrature).
  2. Grid refinement n in {16, 32, 64, 128, 256} and aperture sweep
     d in {0.5, 1.0, 2.0} m: c0, energy fractions, MTF at 0.5/1.0 Nyquist,
     condition number, and noise-amplification penalty (2x vs 4x padding).
  3. Complexity ladder (static noise-free -> static noisy -> rotating clear ->
     rotating cloudy) with NSUB=16 for all rotating runs and paired seeds,
     comparing {point, cellmean, aperture, pupil_cell} under both frozen
     lam=3e-3 and exact matched truth-blind GCV.
  4. Cross-kernel mismatch matrix (data generated with kernel i, inverted with
     kernel j) to separate true physical conditioning from discretization bias
     and inverse crime.

Outputs: results/ext_optical_kernel_study.{json,npz}
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.linalg import cho_factor, cho_solve

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sglsim as S
import expcommon as E
from ext import extcommon as X


def _duffy_central_cell_d4r(pitch, d=S.DTEL, nq=24):
    """Exact integral of d/(4*r) over [-pitch/2, pitch/2]^2 via 8-fold symmetry.

    Maps the triangle 0 <= y <= x <= pitch/2 to polar coords (r, theta) with
    r in [0, (pitch/2)/cos(theta)], removing the 1/r singularity analytically
    since dA / r = dr dtheta!
    """
    xg, wg = np.polynomial.legendre.leggauss(nq)
    # theta in [0, pi/4]
    th = 0.5 * (xg + 1.0) * (np.pi / 4.0)
    wt = 0.5 * wg * (np.pi / 4.0)
    # Integral over triangle: int_0^{pi/4} int_0^{p/(2 cos th)} (d/4) dr dth
    # Divided by triangle area p^2 / 8:
    # = (8 / p^2) * (d / 4) * (p / 2) * int_0^{pi/4} sec(th) dth
    # = (d / p) * int_0^{pi/4} sec(th) dth  == d * ln(1 + sqrt(2)) / p
    val = (d / pitch) * float(np.sum(wt / np.cos(th)))
    return val


def _static_normal(sglop, geo, nlat, nlon):
    """Build static projection matrix P (npix x ns) and full operator H = K P."""
    n = sglop.n
    npix = n * n
    ns = nlat * nlon
    latf = geo["lat"].ravel()
    lonf = geo["lon0"].ravel()
    idx4, w4 = S.bilinear_weights(latf, lonf, nlat, nlon)
    mu = (S.illum(geo, 0.0).ravel()) / S.MU_NORM
    from scipy import sparse
    rows = np.repeat(np.arange(npix), 4)
    P = sparse.csr_matrix(((w4 * mu[:, None]).ravel(), (rows, idx4.ravel())),
                          shape=(npix, ns))
    Kfull = sglop.K
    H = np.empty((npix, ns), dtype=np.float64)
    for p in range(npix):
        jy, jx = p // n, p % n
        krow = Kfull[n - jy:2 * n - jy, n - jx:2 * n - jx].ravel()
        H[p] = krow @ P
    return H


def _solve_gcv_static(H, y, sigma, L_mat, lam_grid, spec=None, A_pre=None):
    """Exact whitened static GLS with truth-blind GCV selection."""
    w = 1.0 / (sigma ** 2)
    Hw = H * w[:, None]
    A = (Hw.T @ H) if A_pre is None else A_pre
    b = Hw.T @ y
    y2 = float(np.sum(w * (y ** 2)))
    if spec is None:
        spec = X.SpectralNormalSolver(A, L_mat)
    best_lam, scores, z = spec.select_gcv(b, y2, lam_grid, n_eff_obs=y.size)
    s_best = spec.solve_from_z(z, best_lam)
    s_fixed = spec.solve_from_z(z, 3e-3)
    return s_best, s_fixed, float(best_lam), scores


def _build_F_multi_kernels(camp, sgl_dict, nlat, nlon, nsub=E.NSUB):
    """Build forward operators F for multiple kernels in ONE shared geometry pass."""
    n = camp.n
    ns = nlat * nlon
    npix = n * n
    names = list(sgl_dict.keys())
    geo = sgl_dict[names[0]].geo
    latf = geo["lat"].ravel()
    offs, wts = (S.gauss_legendre_offsets(nsub, camp.ts) if nsub > 1
                 else (np.zeros(1), np.ones(1)))
    from scipy import sparse
    rows = np.repeat(np.arange(npix), 4)
    F_dict = {k: np.zeros((camp.nsamp, ns), dtype=np.float32) for k in names}
    for b in range(camp.nbins_tot):
        t = camp.bins_t[b]
        P_acc = None
        for dt, wt in zip(offs, wts):
            tt = 0.0 if camp.static else (t + dt)
            lon = (geo["lon0"] + 2.0 * np.pi * tt / camp.prot).ravel()
            idx4, w4 = S.bilinear_weights(latf, lon, nlat, nlon)
            mu = S.illum(geo, tt).ravel() / S.MU_NORM
            P_sub = sparse.csr_matrix(((w4 * mu[:, None]).ravel(), (rows, idx4.ravel())),
                                      shape=(npix, ns))
            P_acc = wt * P_sub if P_acc is None else P_acc + wt * P_sub
        pix = camp.bin_pix_all[b]
        jy, jx = pix // n, pix % n
        s0, s1 = b * camp.nsc, (b + 1) * camp.nsc
        for k in names:
            Kfull = sgl_dict[k].K
            Krows = np.empty((camp.nsc, npix), dtype=np.float64)
            for q in range(camp.nsc):
                Krows[q] = Kfull[n - jy[q]:2 * n - jy[q], n - jx[q]:2 * n - jx[q]].ravel()
            F_dict[k][s0:s1] = (Krows @ P_acc).astype(np.float32)
    return F_dict


def _sim_multi_kernels(camp, sgl_dict, truthF, cloud_factory, seeds, nsub=E.NSUB):
    """Simulate datasets for multiple kernels in ONE shared scene/cloud pass."""
    names = list(sgl_dict.keys())
    n = camp.n
    geo = sgl_dict[names[0]].geo
    latf = geo["lat"].ravel()
    nlatF, nlonF = truthF.shape
    tf = truthF.ravel()
    offs, wts = (S.gauss_legendre_offsets(nsub, camp.ts) if nsub > 1
                 else (np.zeros(1), np.ones(1)))
    m = len(seeds)
    clouds = [cloud_factory(sd) for sd in seeds]
    all_clear = all(c is None for c in clouds)
    m_eff = 1 if all_clear else m
    y_clean = {k: np.zeros((m_eff, camp.nsamp), dtype=np.float64) for k in names}
    pad_buf = np.zeros((m_eff, 2 * n, 2 * n), dtype=np.float64)

    for b in range(camp.nbins_tot):
        t = camp.bins_t[b]
        Aeffs = np.empty((m_eff, nlatF * nlonF), dtype=np.float64)
        for i in range(m_eff):
            if clouds[i] is None:
                Aeffs[i] = tf
            else:
                clouds[i].step_to(t)
                op = clouds[i].opacity()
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
        fft_acc = np.fft.rfft2(pad_buf, axes=(-2, -1))
        pix = camp.bin_pix_all[b]
        s0, s1 = b * camp.nsc, (b + 1) * camp.nsc
        for k in names:
            conv = np.fft.irfft2(fft_acc * sgl_dict[k].Khat[None, :, :],
                                 s=(2 * n, 2 * n), axes=(-2, -1))[:, :n, :n]
            y_clean[k][:, s0:s1] = conv.reshape(m_eff, n * n)[:, pix]

    out = {k: [] for k in names}
    for i, sd in enumerate(seeds):
        rng = np.random.default_rng(sd)
        z = rng.standard_normal(camp.nsamp)
        idx_c = 0 if all_clear else i
        for k in names:
            yc = y_clean[k][idx_c]
            sg = S.noise_sigma(yc, camp.ts)
            out[k].append(dict(y=yc + z * sg, sigma=sg))
    return out


def _batch_profiled_b_y2(F, camp, dats, sigma_cl, white=False, deflate=True, anchor=True, chunk_mb=220.0):
    """Assemble exact profiled normal matrix A ONCE and (b_i, y2_i) for all seeds."""
    tau = E.TAU_DAYS * 86400.0
    nbin, mp, nsc = camp.nbin, camp.mp, camp.nsc
    ns = F.shape[1]
    m = len(dats)
    st = S.raster_stack(camp)
    idx, dtabs = st["idx"], st["dt"]
    A0 = np.zeros((ns, ns), dtype=np.float64)
    b0 = np.zeros((m, ns), dtype=np.float64)
    y2_0 = np.zeros(m, dtype=np.float64)
    qvec = np.zeros(ns, dtype=np.float64)
    S_tot = 0.0
    m_tot = np.zeros(m, dtype=np.float64)
    per_pos = nsc * mp * ns * 8.0 * 4.0
    jchunk = max(8, min(nbin, int(chunk_mb * 1e6 // per_pos)))
    di = np.arange(mp)
    sig_ref = np.asarray(dats[0]["sigma"], dtype=np.float64)
    ys = np.stack([np.asarray(d["y"], dtype=np.float64) for d in dats], axis=0)
    for j0 in range(0, nbin, jchunk):
        j1 = min(j0 + jchunk, nbin)
        cj = j1 - j0
        rows = idx[:, j0:j1, :].reshape(-1)
        sgT = np.ascontiguousarray(sig_ref[idx[:, j0:j1]].transpose(1, 2, 0), dtype=np.float64)
        Fq = np.ascontiguousarray(
            np.asarray(F[rows]).reshape(mp, cj, nsc, ns).transpose(1, 2, 0, 3),
            dtype=np.float64)
        if white or sigma_cl == 0.0:
            Ci = np.zeros((cj, nsc, mp, mp), dtype=np.float64)
            Ci[:, :, di, di] = 1.0 / (sgT ** 2 + (sigma_cl ** 2 if white else 0.0))
        else:
            corr = np.exp(-np.abs(dtabs[:, :, j0:j1]) / tau).transpose(2, 0, 1)
            var = np.broadcast_to(sigma_cl ** 2 * corr[:, None], (cj, nsc, mp, mp)).copy()
            var[:, :, di, di] += sgT ** 2
            Ci = np.linalg.inv(var)
        Cf = np.matmul(Ci, Fq)
        Fq2 = Fq.reshape(cj * nsc * mp, ns)
        A0 += Fq2.T @ Cf.reshape(cj * nsc * mp, ns)
        # Process all m seeds simultaneously
        y_blk = ys[:, idx[:, j0:j1]].transpose(0, 2, 3, 1)  # (m, cj, nsc, mp)
        Cy = np.einsum("cnab,mcnb->mcna", Ci, y_blk)
        b0 += np.einsum("pq,mp->mq", Fq2, Cy.reshape(m, cj * nsc * mp))
        y2_0 += np.sum(y_blk * Cy, axis=(1, 2, 3))
        del Fq, Fq2
        if not deflate:
            continue
        Hj = Ci.sum(axis=1)
        Gj = Cf.sum(axis=1)
        gj = Cy.sum(axis=2)  # (m, cj, mp)
        del Ci, Cf, Cy
        Sj = np.linalg.inv(Hj)
        Gj2 = Gj.reshape(cj * mp, ns)
        Sg = np.einsum("cab,mcb->mca", Sj, gj)
        A0 -= Gj2.T @ np.matmul(Sj, Gj).reshape(cj * mp, ns)
        b0 -= np.einsum("pq,mp->mq", Gj2, Sg.reshape(m, cj * mp))
        y2_0 -= np.sum(gj * Sg, axis=(1, 2))
        if anchor:
            u1 = Sj.sum(axis=2).reshape(cj * mp)
            S_tot += float(Sj.sum())
            qvec += Gj2.T @ u1
            m_tot += Sg.sum(axis=(1, 2))
    if deflate and anchor:
        A0 = A0 + np.outer(qvec, qvec) / S_tot
        b0 = b0 + np.outer(m_tot / S_tot, qvec)
        y2_0 = y2_0 + (m_tot * m_tot) / S_tot
    return A0, b0, y2_0


def main():
    t0 = time.time()
    seeds, _ = X.tier_seeds()
    fast = "--fast" in sys.argv[1:]
    seeds = list(seeds)
    nlat, nlon = E.NLAT, E.NLON
    truthF, truth_c = E.truth(morphology="earthlike", seed=E.TRUTH_SEED)
    LtL = E.get_LtL()
    lam_grid = E.LAM_GRID_CV4

    # 1. Diagnose central-cell quadrature & midpoint error
    pitch64 = S.DIMG / 64.0
    analytic_cm = float(S.DTEL * np.log(1.0 + np.sqrt(2.0)) / pitch64)
    duffy_cm = _duffy_central_cell_d4r(pitch64, S.DTEL, nq=24)
    # Reproduce legacy 24x24 midpoint check
    u24 = (np.arange(24) + 0.5) / 24.0 - 0.5
    R24 = np.hypot(u24[:, None] * pitch64, u24[None, :] * pitch64)
    mid24_cm = float((S.DTEL / (4.0 * R24)).mean())
    midpoint_diag = dict(
        pitch64_m=pitch64,
        analytic_cellmean=analytic_cm,
        duffy_polar_gl24=duffy_cm,
        duffy_rel_err=abs(duffy_cm / analytic_cm - 1.0),
        legacy_midpoint24=mid24_cm,
        legacy_midpoint_rel_err=abs(analytic_cm / mid24_cm - 1.0),
    )
    X.log(f"Central-cell check: duffy rel err={midpoint_diag['duffy_rel_err']:.2e}, "
          f"legacy midpoint24 err={midpoint_diag['legacy_midpoint_rel_err']*100:.3f}%")

    # 2. Quadrature convergence for aperture (clipped proxy) vs pupil_cell (exact elliptic)
    quad_orders = [4, 8, 16, 24]
    quad_conv = {"aperture": {}, "pupil_cell": {}}
    for core_name in ("aperture", "pupil_cell"):
        K_ref = S.make_kernel(64, pitch64, S.DTEL, core=core_name, quad_order=32)
        for nq in quad_orders:
            K_q = S.make_kernel(64, pitch64, S.DTEL, core=core_name, quad_order=nq)
            quad_conv[core_name][str(nq)] = dict(
                K00=float(K_q[64, 64]),
                K00_rel_err=float(abs(K_q[64, 64] - K_ref[64, 64]) / K_ref[64, 64]),
                l2_rel_err=float(np.linalg.norm(K_q - K_ref) / np.linalg.norm(K_ref)),
                l1_rel_err=float(np.abs(K_q - K_ref).sum() / np.abs(K_ref).sum()),
            )
    # 3. Grid refinement n in {16, 32, 64, 128, 256} and MTF + padding check
    grid_conv = {}
    cores = ("point", "cellmean", "aperture", "pupil_cell")
    for n_g in (16, 32, 64, 128, 256):
        pitch_g = S.DIMG / n_g
        grid_conv[str(n_g)] = {}
        for c in cores:
            op = S.SGLOperator(n_g, pitch=pitch_g, d=S.DTEL, core=c)
            K = op.K
            Khat = np.abs(np.fft.fftshift(np.fft.fft2(np.roll(K, (-n_g, -n_g), axis=(0, 1)))))
            k0 = max(float(Khat[n_g, n_g]), 1e-15)
            mtf_half_nyq = float(Khat[n_g, n_g + n_g // 2] / k0)
            mtf_nyq = float(Khat[n_g, 0] / k0)
            # Energy fractions
            e3 = float(np.abs(K[n_g - 1:n_g + 2, n_g - 1:n_g + 2]).sum() / np.abs(K).sum())
            e4 = float(np.abs(K[max(0, n_g - 4):n_g + 5, max(0, n_g - 4):n_g + 5]).sum() / np.abs(K).sum())
            # 2x vs 4x zero-padded deconvolution penalty check (n<=128 to stay fast)
            snr_ratio_2x, snr_ratio_4x = None, None
            if n_g in (32, 64, 128):
                rng = np.random.default_rng(5)
                scene = S.render_disk(truthF.ravel(), op.geo, 0.0, E.NLATF, E.NLONF, static=True)
                conv = op.conv(scene)
                sig = S.noise_sigma(1.0, 1800.0)
                rec_c = op.wiener(conv, 1e-9)
                vals_2x = []
                for _ in range(4):
                    nsy = conv + rng.standard_normal(conv.shape) * sig
                    vals_2x.append(sig / (op.wiener(nsy, 1e-9) - rec_c)[op.geo["mask"]].std())
                snr_ratio_2x = float(np.mean(vals_2x))
                # 4x padded FFT check
                n4 = 4 * n_g
                K4 = np.zeros((n4, n4), dtype=np.float64)
                K4[:2 * n_g, :2 * n_g] = K
                H4 = np.fft.rfft2(np.roll(K4, (-n_g, -n_g), axis=(0, 1)))
                pad4 = np.zeros((n4, n4), dtype=np.float64)
                pad4[:n_g, :n_g] = scene
                conv4 = np.fft.irfft2(np.fft.rfft2(pad4) * H4, s=(n4, n4))[:n_g, :n_g]
                p_c = np.zeros((n4, n4), dtype=np.float64); p_c[:n_g, :n_g] = conv4
                w_c = np.fft.irfft2(np.conj(H4) * np.fft.rfft2(p_c) / (np.abs(H4)**2 + 1e-9), s=(n4, n4))[:n_g, :n_g]
                vals_4x = []
                for _ in range(4):
                    p_n = np.zeros((n4, n4), dtype=np.float64)
                    p_n[:n_g, :n_g] = conv4 + rng.standard_normal(conv4.shape) * sig
                    w_n = np.fft.irfft2(np.conj(H4) * np.fft.rfft2(p_n) / (np.abs(H4)**2 + 1e-9), s=(n4, n4))[:n_g, :n_g]
                    vals_4x.append(sig / (w_n - w_c)[op.geo["mask"]].std())
                snr_ratio_4x = float(np.mean(vals_4x))
            grid_conv[str(n_g)][c] = dict(
                pitch_m=float(pitch_g),
                c0=float(op.c0),
                K00_raw=float(op.Kraw[n_g, n_g]),
                K00_shipped=float(K[n_g, n_g]),
                energy_3x3=e3,
                energy_r4=e4,
                mtf_half_nyq=mtf_half_nyq,
                mtf_nyq=mtf_nyq,
                snr_ratio_2x=snr_ratio_2x,
                snr_ratio_4x=snr_ratio_4x,
                theory_0891=float(min(1.0, 0.891 * pitch_g / (S.DTEL * n_g))),
                theory_uncapped=float(0.891 * pitch_g / (S.DTEL * n_g)),
            )
        X.log(f"Grid n={n_g}: K00_shipped pt={grid_conv[str(n_g)]['point']['K00_shipped']:.4f}, "
              f"cm={grid_conv[str(n_g)]['cellmean']['K00_shipped']:.4f}, "
              f"pc={grid_conv[str(n_g)]['pupil_cell']['K00_shipped']:.4f}")

    # Aperture diameter sweep at n=64
    aperture_sweep = {}
    for d_ap in (0.5, 1.0, 2.0):
        aperture_sweep[str(d_ap)] = {}
        for c in ("point", "pupil_cell"):
            op = S.SGLOperator(64, pitch=pitch64, d=d_ap, core=c)
            aperture_sweep[str(d_ap)][c] = dict(
                c0=float(op.c0),
                K00_raw=float(op.Kraw[64, 64]),
                K00_shipped=float(op.K[64, 64]),
                ratio_K00_to_K01=float(op.K[64, 64] / op.K[64, 65]),
            )

    sgl_dict = {c: S.SGLOperator(64, pitch=pitch64, d=S.DTEL, core=c) for c in cores}
    ckpt_st = E.CACHE / "ok_stage_static.json"
    ckpt_r3 = E.CACHE / "ok_stage_r3.json"
    skip_cache = "--no-cache" in sys.argv[1:] or fast
    if ckpt_st.exists() and not skip_cache:
        st_b = json.loads(ckpt_st.read_text(encoding="utf-8"))
        midpoint_diag = st_b["midpoint_diag"]
        quad_conv = st_b["quad_conv"]
        grid_conv = st_b["grid_conv"]
        aperture_sweep = st_b["aperture_sweep"]
        rung1_cond = st_b["rung1_cond"]
        rung1_closure = st_b["rung1_closure"]
        rung1_mismatch = st_b["rung1_mismatch"]
        rung2_static_noisy = st_b["rung2_static_noisy"]
        X.log("Loaded cached static/grid/rung1/rung2 checkpoint.")
    else:
        H_dict = {c: _static_normal(sgl_dict[c], sgl_dict[c].geo, nlat, nlon) for c in cores}
        scene_static = S.render_disk(truthF.ravel(), sgl_dict["point"].geo, 0.0,
                                     E.NLATF, E.NLONF, static=True)
        sig_static = np.full(64 * 64, S.noise_sigma(1.0, 1800.0), dtype=np.float64)
        rung1_cond, rung1_closure, rung1_mismatch = {}, {}, {}
        A_static, spec_static = {}, {}
        w_st = 1.0 / (sig_static ** 2)
        for c in cores:
            sv = np.linalg.svd(H_dict[c], compute_uv=False)
            Ac = (H_dict[c] * w_st[:, None]).T @ H_dict[c]
            A_static[c] = Ac
            spec_static[c] = X.SpectralNormalSolver(Ac, LtL)
            HTH = H_dict[c].T @ H_dict[c]
            rung1_cond[c] = dict(
                sv_max=float(sv[0]),
                sv_min_nonzero=float(sv[sv > 1e-10 * sv[0]][-1]),
                nullity=int(np.sum(sv <= 1e-10 * sv[0])),
                eff_cond_reg3e3=float(np.linalg.cond(
                    HTH + (3e-3 * np.trace(HTH) / np.trace(LtL)) * LtL)),
            )
        X.log("Rung 1 static SVD and spectral factorizations complete.")
        for c_true in cores:
            y_nf = sgl_dict[c_true].conv(scene_static).ravel()
            rung1_mismatch[c_true] = {}
            for c_inv in cores:
                s_gcv, s_fix, lam_g, _ = _solve_gcv_static(
                    H_dict[c_inv], y_nf, sig_static, LtL, lam_grid,
                    spec=spec_static[c_inv], A_pre=A_static[c_inv])
                ev_fix = S.eval_map(s_fix, truth_c)
                ev_gcv = S.eval_map(s_gcv, truth_c)
                rung1_mismatch[c_true][c_inv] = dict(
                    r_fix=ev_fix["pearson"], ssim_fix=ev_fix["ssim"], nrmse_fix=ev_fix["nrmse"],
                    r_gcv=ev_gcv["pearson"], ssim_gcv=ev_gcv["ssim"], lam_gcv=lam_g,
                )
                if c_true == c_inv:
                    rung1_closure[c_true] = rung1_mismatch[c_true][c_inv]
        rung2_static_noisy = {c: {} for c in cores}
        y_clean_st = {c: sgl_dict[c].conv(scene_static).ravel() for c in cores}
        for c in cores:
            r_fix, r_gcv, ssim_fix, ssim_gcv, lams = [], [], [], [], []
            for sd in seeds:
                rng = np.random.default_rng(sd)
                y_n = y_clean_st[c] + rng.standard_normal(y_clean_st[c].size) * sig_static
                s_g, s_f, lg, _ = _solve_gcv_static(
                    H_dict[c], y_n, sig_static, LtL, lam_grid,
                    spec=spec_static[c], A_pre=A_static[c])
                ef, eg = S.eval_map(s_f, truth_c), S.eval_map(s_g, truth_c)
                r_fix.append(ef["pearson"]); ssim_fix.append(ef["ssim"])
                r_gcv.append(eg["pearson"]); ssim_gcv.append(eg["ssim"])
                lams.append(lg)
            rung2_static_noisy[c] = dict(
                n=len(seeds),
                r_fix_mean=float(np.mean(r_fix)), r_fix_se=float(np.std(r_fix, ddof=1) / np.sqrt(len(seeds))),
                ssim_fix_mean=float(np.mean(ssim_fix)),
                r_gcv_mean=float(np.mean(r_gcv)), r_gcv_se=float(np.std(r_gcv, ddof=1) / np.sqrt(len(seeds))),
                ssim_gcv_mean=float(np.mean(ssim_gcv)),
                lam_gcv_median=float(np.median(lams)),
            )
            X.log(f"Rung 2 static noisy {c:10s}: fix r={rung2_static_noisy[c]['r_fix_mean']:.4f}, "
                  f"GCV r={rung2_static_noisy[c]['r_gcv_mean']:.4f} (med lam={np.median(lams):.3g})")
        if not fast:
            ckpt_st.write_text(json.dumps(dict(
                midpoint_diag=midpoint_diag, quad_conv=quad_conv, grid_conv=grid_conv,
                aperture_sweep=aperture_sweep, rung1_cond=rung1_cond,
                rung1_closure=rung1_closure, rung1_mismatch=rung1_mismatch,
                rung2_static_noisy=rung2_static_noisy,
            )), encoding="utf-8")

    # 5. Rung 3 & Rung 4: Rotating campaigns with NSUB=16 (strict Paper I parity!)
    camp = E.campaign(ts=1800.0, mp=16, mode="photons")
    X.log("Loading cached NSUB=16 point & pupil_cell operators...")
    F_pt_c = E.get_F(camp, sgl_dict["point"], nsub=E.NSUB, cache=True)
    F_pc_c = E.get_F(camp, sgl_dict["pupil_cell"], nsub=E.NSUB, cache=True)
    if ckpt_r3.exists() and not skip_cache:
        r3_b = json.loads(ckpt_r3.read_text(encoding="utf-8"))
        rung3_rot_cf = r3_b["rung3_rot_cf"]
        rung3_mismatch_pc_to_pt = r3_b["rung3_mismatch_pc_to_pt"]
        F_dict = dict(point=F_pt_c, pupil_cell=F_pc_c)
        X.log("Loaded cached Rung 3 checkpoint.")
    else:
        F_sub = _build_F_multi_kernels(camp, {k: sgl_dict[k] for k in ("cellmean", "aperture")}, nlat, nlon, nsub=E.NSUB)
        F_dict = dict(point=F_pt_c, cellmean=F_sub["cellmean"], aperture=F_sub["aperture"], pupil_cell=F_pc_c)
        X.log("Simulating Rung 3 (rotating cloud-free, NSUB=16)...")
        dats_cf = _sim_multi_kernels(camp, {k: sgl_dict[k] for k in ("cellmean", "aperture")}, truthF, lambda _s: None, seeds, nsub=E.NSUB)
        for k in ("point", "pupil_cell"):
            dats_cf[k] = [E.get_dat(camp, sgl_dict[k], truthF, sd, 0.0, nsub=E.NSUB) for sd in seeds]
        rung3_rot_cf = {}
        spec_r3 = {}
        for c in cores:
            A_c, B_c, Y2_c = _batch_profiled_b_y2(F_dict[c], camp, dats_cf[c], 0.0, white=True)
            sp_c = X.SpectralNormalSolver(A_c, LtL)
            spec_r3[c] = sp_c
            rf, rg, sf, sg_l, lams = [], [], [], [], []
            for i, sd in enumerate(seeds):
                lg, _, _ = sp_c.select_gcv(B_c[i], Y2_c[i], lam_grid, n_eff_obs=camp.nsamp)
                s_g = sp_c.solve(B_c[i], lg)
                s_f = sp_c.solve(B_c[i], 3e-3)
                ef, eg = S.eval_map(s_f, truth_c), S.eval_map(s_g, truth_c)
                rf.append(ef["pearson"]); sf.append(ef["ssim"])
                rg.append(eg["pearson"]); sg_l.append(eg["ssim"])
                lams.append(lg)
            rung3_rot_cf[c] = dict(
                n=len(seeds),
                r_fix_mean=float(np.mean(rf)), r_fix_se=float(np.std(rf, ddof=1) / np.sqrt(len(seeds))),
                ssim_fix_mean=float(np.mean(sf)),
                r_gcv_mean=float(np.mean(rg)), r_gcv_se=float(np.std(rg, ddof=1) / np.sqrt(len(seeds))),
                ssim_gcv_mean=float(np.mean(sg_l)),
                lam_gcv_median=float(np.median(lams)),
                r_fix_per_seed=[float(x) for x in rf],
                r_gcv_per_seed=[float(x) for x in rg],
            )
            X.log(f"Rung 3 rot clear {c:10s}: fix r={np.mean(rf):.4f} ssim={np.mean(sf):.4f} | "
                  f"GCV r={np.mean(rg):.4f} (med lam={np.median(lams):.3g})")
        _, B_mm, Y2_mm = _batch_profiled_b_y2(F_dict["point"], camp, dats_cf["pupil_cell"], 0.0, white=True)
        sp_pt = spec_r3["point"]
        rf_m, rg_m = [], []
        for i, sd in enumerate(seeds):
            lg, _, _ = sp_pt.select_gcv(B_mm[i], Y2_mm[i], lam_grid, n_eff_obs=camp.nsamp)
            rf_m.append(S.eval_map(sp_pt.solve(B_mm[i], 3e-3), truth_c)["pearson"])
            rg_m.append(S.eval_map(sp_pt.solve(B_mm[i], lg), truth_c)["pearson"])
        rung3_mismatch_pc_to_pt = dict(
            n=len(seeds),
            r_fix_mean=float(np.mean(rf_m)), r_fix_se=float(np.std(rf_m, ddof=1) / np.sqrt(len(seeds))),
            r_gcv_mean=float(np.mean(rg_m)), r_gcv_se=float(np.std(rg_m, ddof=1) / np.sqrt(len(seeds))),
        )
        X.log(f"Rung 3 mismatch (data=pupil_cell, inv=point): fix r={np.mean(rf_m):.4f}, GCV r={np.mean(rg_m):.4f}")
        if not fast:
            ckpt_r3.write_text(json.dumps(dict(
                rung3_rot_cf=rung3_rot_cf, rung3_mismatch_pc_to_pt=rung3_mismatch_pc_to_pt,
            )), encoding="utf-8")

    # Rung 4: Rotating + clouds (fc in {0.25, 0.55, 0.70}), point vs pupil_cell
    rung4_cloudy = {}
    for fc in (0.25, 0.55, 0.70):
        ckpt_r4 = E.CACHE / f"ok_stage_r4_{fc:.2f}.json"
        if ckpt_r4.exists() and not skip_cache:
            rung4_cloudy[f"fc_{fc:.2f}"] = json.loads(ckpt_r4.read_text(encoding="utf-8"))
            X.log(f"Loaded cached Rung 4 fc={fc:.2f} checkpoint.")
            continue
        sig_pt = E.get_sigcl(fc, camp, sgl_dict["point"], truthF)
        sig_pc = E.get_sigcl(fc, camp, sgl_dict["pupil_cell"], truthF)
        dats_cl = {
            k: [E.get_dat(camp, sgl_dict[k], truthF, sd, fc, nsub=E.NSUB) for sd in seeds]
            for k in ("point", "pupil_cell")
        }
        blk = {}
        for k, sc in (("point", sig_pt), ("pupil_cell", sig_pc)):
            A_k, B_k, Y2_k = _batch_profiled_b_y2(F_dict[k], camp, dats_cl[k], sc, white=False)
            sp_k = X.SpectralNormalSolver(A_k, LtL)
            rf, rg, lams = [], [], []
            for i, sd in enumerate(seeds):
                lg, _, _ = sp_k.select_gcv(B_k[i], Y2_k[i], lam_grid, n_eff_obs=camp.nsamp)
                rf.append(S.eval_map(sp_k.solve(B_k[i], 3e-3), truth_c)["pearson"])
                rg.append(S.eval_map(sp_k.solve(B_k[i], lg), truth_c)["pearson"])
                lams.append(lg)
            blk[k] = dict(
                sigma_cl=float(sc),
                r_fix_mean=float(np.mean(rf)), r_fix_se=float(np.std(rf, ddof=1) / np.sqrt(len(seeds))),
                r_gcv_mean=float(np.mean(rg)), r_gcv_se=float(np.std(rg, ddof=1) / np.sqrt(len(seeds))),
                lam_gcv_median=float(np.median(lams)),
                r_fix_per_seed=[float(x) for x in rf],
                r_gcv_per_seed=[float(x) for x in rg],
            )
            X.log(f"Rung 4 cloudy fc={fc:.2f} {k:10s}: fix r={np.mean(rf):.4f}, GCV r={np.mean(rg):.4f} (lam={np.median(lams):.3g})")
        rung4_cloudy[f"fc_{fc:.2f}"] = blk
        if not fast:
            ckpt_r4.write_text(json.dumps(blk), encoding="utf-8")

    # Headline summary
    pt_fix = rung3_rot_cf["point"]["r_fix_mean"]
    cm_fix = rung3_rot_cf["cellmean"]["r_fix_mean"]
    pc_fix = rung3_rot_cf["pupil_cell"]["r_fix_mean"]
    pc_gcv = rung3_rot_cf["pupil_cell"]["r_gcv_mean"]
    cm_gcv = rung3_rot_cf["cellmean"]["r_gcv_mean"]
    headline = dict(
        n_seeds=len(seeds),
        nsub=E.NSUB,
        point_vs_cellmean_fix_drop=round(cm_fix - pt_fix, 4),
        rot_clear_point_fix_r=round(pt_fix, 4),
        rot_clear_cellmean_fix_r=round(cm_fix, 4),
        rot_clear_cellmean_gcv_r=round(cm_gcv, 4),
        rot_clear_pupil_cell_fix_r=round(pc_fix, 4),
        rot_clear_pupil_cell_gcv_r=round(pc_gcv, 4),
        mismatch_pc_to_pt_fix_r=round(rung3_mismatch_pc_to_pt["r_fix_mean"], 4),
        status="completed",
    )
    caveats = [
        "All kernels remain scalar monopole aperture-averaged proxy envelopes (no solar J2/J4 or Bessel ring-sector wave optics).",
        "Static rungs use a full 64x64 image-plane grid whereas rotating rungs use the fiducial 16-spacecraft boustrophedon campaign with NSUB=16 GL-16 quadrature.",
        f"Ensemble size is n={len(seeds)} paired seeds on a single fiducial geography (TRUTH_SEED=7); tier={'fast' if fast else 'full'}.",
        "Legacy point core is retained for direct compatibility with Turyshev (2026) arXiv:2606.14899v2.",
    ]
    out = dict(
        headline=headline,
        caveats=caveats,
        provenance=X.provenance("optical_kernel_study"),
        midpoint_diag=midpoint_diag,
        quadrature_convergence=quad_conv,
        grid_convergence=grid_conv,
        aperture_sweep=aperture_sweep,
        rung1_conditioning=rung1_cond,
        rung1_closure=rung1_closure,
        rung1_mismatch=rung1_mismatch,
        rung2_static_noisy=rung2_static_noisy,
        rung3_rotating_cloudfree=rung3_rot_cf,
        rung3_mismatch_pc_to_pt=rung3_mismatch_pc_to_pt,
        rung4_rotating_cloudy=rung4_cloudy,
        wall_clock_s=round(time.time() - t0, 1),
    )
    X.save_json("optical_kernel_study", out)
    X.save_npz(
        "optical_kernel_study",
        r3_point_fix=np.array(rung3_rot_cf["point"]["r_fix_per_seed"]),
        r3_cellmean_fix=np.array(rung3_rot_cf["cellmean"]["r_fix_per_seed"]),
        r3_cellmean_gcv=np.array(rung3_rot_cf["cellmean"]["r_gcv_per_seed"]),
        r3_pupil_cell_fix=np.array(rung3_rot_cf["pupil_cell"]["r_fix_per_seed"]),
        r3_pupil_cell_gcv=np.array(rung3_rot_cf["pupil_cell"]["r_gcv_per_seed"]),
        r4_fc55_pt_gcv=np.array(rung4_cloudy["fc_0.55"]["point"]["r_gcv_per_seed"]),
        r4_fc55_pc_gcv=np.array(rung4_cloudy["fc_0.55"]["pupil_cell"]["r_gcv_per_seed"]),
        r4_fc70_pt_gcv=np.array(rung4_cloudy["fc_0.70"]["point"]["r_gcv_per_seed"]),
        r4_fc70_pc_gcv=np.array(rung4_cloudy["fc_0.70"]["pupil_cell"]["r_gcv_per_seed"]),
    )
    X.summary("optical_kernel_study", **headline)
    return out


if __name__ == "__main__":
    main()
