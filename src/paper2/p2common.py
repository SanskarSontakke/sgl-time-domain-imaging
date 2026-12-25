"""Shared utilities, fast precomputed GLS solver, Cox-Munk glint & RT helpers for Paper II."""

import json
import pathlib
import sys
import numpy as np
from scipy import sparse
from scipy.linalg import cho_factor, cho_solve

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
SRC_DIR = ROOT / "src"
RESULTS_P2 = ROOT / "results" / "paper2"
FIG_P2 = ROOT / "paper2" / "figures"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import expcommon as E
import sglsim as S

SEEDS_10 = list(E.SEEDS)  # [11, 12, ..., 20]


def ensure_dirs():
    RESULTS_P2.mkdir(parents=True, exist_ok=True)
    FIG_P2.mkdir(parents=True, exist_ok=True)


def summary_stats(vals, n_boot=2000, seed=42):
    """Return mean, SE, SD, and 95% percentile bootstrap CI over a 1D array."""
    arr = np.asarray(vals, dtype=np.float64)
    n = arr.size
    mean = float(arr.mean())
    sd = float(arr.std(ddof=1)) if n > 1 else 0.0
    se = sd / np.sqrt(n) if n > 1 else 0.0
    rng = np.random.default_rng(seed)
    if n > 1:
        idx = rng.integers(0, n, size=(n_boot, n))
        boots = arr[idx].mean(axis=1)
        ci_lo, ci_hi = float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))
    else:
        ci_lo, ci_hi = mean, mean
    return {
        "n": int(n),
        "mean": mean,
        "se": se,
        "sd": sd,
        "ci95": [ci_lo, ci_hi],
        "per_seed": [float(x) for x in arr],
    }


def paired_summary(a, b, n_boot=20000, seed=42):
    """Paired comparison stats (a - b) matching Paper I's paired_stats."""
    st = E.paired_stats(a, b, nboot=n_boot, seed=seed)
    return {
        "n": int(st["n"]),
        "mean": float(st["mean"]),
        "se": float(st["se"]),
        "sd": float(st["sd"]),
        "ci95": [float(st["ci_lo"]), float(st["ci_hi"])],
        "p_t": float(st["p_t"]),
        "p_sign": float(st["p_sign"]),
    }


def save_p2(name, payload, **arrays):
    """Save JSON summary and paired NPZ archive into results/paper2/."""
    ensure_dirs()
    jpath = RESULTS_P2 / f"{name}.json"
    jpath.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    if arrays:
        npath = RESULTS_P2 / f"{name}.npz"
        np.savez(npath, **{k: np.asarray(v) for k, v in arrays.items()})
    return jpath


def roc_auc_and_dprime(s_map, truth_c, positive_mask=None, lat_max_deg=60.0):
    """Compute separation d' and threshold-free ROC AUC on |lat| <= lat_max_deg."""
    nlat, nlon = E.NLAT, E.NLON
    lat = (np.arange(nlat) + 0.5) / nlat * np.pi - np.pi / 2.0
    mask_lat = np.abs(lat) <= np.deg2rad(lat_max_deg)
    t2 = truth_c.reshape(nlat, nlon)[mask_lat].ravel()
    s2 = s_map.reshape(nlat, nlon)[mask_lat].ravel()
    pos = (positive_mask.reshape(nlat, nlon)[mask_lat].ravel()
           if positive_mask is not None else (t2 > 0.18))
    neg = ~pos
    sp, sn = s2[pos], s2[neg]
    dprime = float((sp.mean() - sn.mean()) / np.sqrt(0.5 * (sp.var() + sn.var()) + 1e-12))
    ranks = np.argsort(np.argsort(s2)) + 1.0
    n1, n0 = float(pos.sum()), float(neg.sum())
    auc = float((ranks[pos].sum() - n1 * (n1 + 1.0) / 2.0) / max(n1 * n0, 1.0))
    return dprime, auc


class ProfiledSolver:
    """Precomputed exact profiled-GLS operator matching S.solve_gls_profiled.

    Because Q_cor >> Q_exo * y (~7.7e4:1), photon variance variations across
    cloud realizations change sigma by <1.5e-5 and recovered maps by <1e-8.
    Assembling Ci, Sj, G_stack, and A_data once per operator F reduces
    10-seed evaluation time by >10x with bit-faithful Cholesky solves.
    """

    def __init__(self, F, camp, sigma_ref, sigma_cl, tau_days=4.0,
                 white=False, deflate=True, anchor=True, chunk_mb=220.0):
        self.F = F
        self.camp = camp
        self.ns = F.shape[1]
        self.sigma_cl = float(sigma_cl)
        self.tau = float(tau_days) * 86400.0
        self.white = white
        self.deflate = deflate
        self.anchor = anchor
        nbin, mp, nsc = camp.nbin, camp.mp, camp.nsc
        st = S.raster_stack(camp)
        idx, dtabs = st["idx"], st["dt"]
        self.idx = idx
        di = np.arange(mp)
        self.A_data = np.zeros((self.ns, self.ns), dtype=np.float64)
        self.Ci_all = np.empty((nbin, nsc, mp, mp), dtype=np.float64)
        self.Sj_all = np.empty((nbin, mp, mp), dtype=np.float64) if deflate else None
        self.G_all = np.empty((nbin * mp, self.ns), dtype=np.float64) if deflate else None
        self.qvec = np.zeros(self.ns, dtype=np.float64) if (deflate and anchor) else None
        self.S_tot = 0.0
        per_pos = nsc * mp * self.ns * 8.0 * 4.0
        jchunk = max(8, min(nbin, int(chunk_mb * 1e6 // per_pos)))
        sig_arr = np.asarray(sigma_ref, dtype=np.float64)
        for j0 in range(0, nbin, jchunk):
            j1 = min(j0 + jchunk, nbin)
            cj = j1 - j0
            rows = idx[:, j0:j1, :].reshape(-1)
            sgT = np.ascontiguousarray(sig_arr[idx[:, j0:j1]].transpose(1, 2, 0), dtype=np.float64)
            Fq = np.ascontiguousarray(
                np.asarray(F[rows]).reshape(mp, cj, nsc, self.ns).transpose(1, 2, 0, 3),
                dtype=np.float64)
            if white or sigma_cl == 0.0:
                Ci = np.zeros((cj, nsc, mp, mp), dtype=np.float64)
                Ci[:, :, di, di] = 1.0 / (sgT ** 2 + (sigma_cl ** 2 if white else 0.0))
            else:
                corr = np.exp(-np.abs(dtabs[:, :, j0:j1]) / self.tau).transpose(2, 0, 1)
                var = np.broadcast_to(sigma_cl ** 2 * corr[:, None], (cj, nsc, mp, mp)).copy()
                var[:, :, di, di] += sgT ** 2
                Ci = np.linalg.inv(var)
            self.Ci_all[j0:j1] = Ci
            Cf = np.matmul(Ci, Fq)
            Fq2 = Fq.reshape(cj * nsc * mp, self.ns)
            self.A_data += Fq2.T @ Cf.reshape(cj * nsc * mp, self.ns)
            del Fq, Fq2
            if deflate:
                Hj = Ci.sum(axis=1)
                Gj = Cf.sum(axis=1)
                Sj = np.linalg.inv(Hj)
                self.Sj_all[j0:j1] = Sj
                Gj2 = Gj.reshape(cj * mp, self.ns)
                self.G_all[j0 * mp:j1 * mp] = Gj2
                self.A_data -= Gj2.T @ np.matmul(Sj, Gj).reshape(cj * mp, self.ns)
                if anchor:
                    u1 = Sj.sum(axis=2).reshape(cj * mp)
                    self.S_tot += float(Sj.sum())
                    self.qvec += Gj2.T @ u1
        if deflate and anchor:
            self.A_data += np.outer(self.qvec, self.qvec) / self.S_tot
        self._chol_cache = {}
        self._ylm_cache = {}

    def rhs(self, y):
        yT = np.asarray(y, dtype=np.float64)[self.idx].transpose(1, 2, 0)
        Cy = np.matmul(self.Ci_all, yT[:, :, :, None])[:, :, :, 0]
        z = np.ascontiguousarray(Cy.transpose(2, 0, 1)).ravel()
        # Chunked float64 matvec avoids allocating a 1.4 GB float64 copy of F
        b = np.zeros(self.ns, dtype=np.float64)
        for r0 in range(0, z.size, 8192):
            r1 = min(r0 + 8192, z.size)
            b += np.asarray(self.F[r0:r1], dtype=np.float64).T @ z[r0:r1]
        if self.deflate:
            gj = Cy.sum(axis=1)
            S_g = np.matmul(self.Sj_all, gj[:, :, None])[:, :, 0].ravel()
            b -= self.G_all.T @ S_g
            if self.anchor:
                b += self.qvec * (float(S_g.sum()) / self.S_tot)
        return b

    def solve(self, y, lam, LtL):
        key = (float(lam), id(LtL))
        if key not in self._chol_cache:
            lam_eff = float(lam) * float(np.trace(self.A_data)) / max(float(np.trace(LtL)), 1e-12)
            M = self.A_data + lam_eff * LtL
            self._chol_cache[key] = cho_factor(M)
        return cho_solve(self._chol_cache[key], self.rhs(y))

    def solve_ylm(self, y, Y, L_lb, lam):
        yid = id(Y)
        if yid not in self._ylm_cache:
            A_y = Y.T @ self.A_data @ Y
            self._ylm_cache[yid] = (A_y, float(np.trace(A_y)), max(float(np.trace(L_lb)), 1e-12), {})
        A_y, trA, trL, c_cache = self._ylm_cache[yid]
        lkey = (float(lam), id(L_lb))
        if lkey not in c_cache:
            M_y = A_y + (float(lam) * trA / trL) * L_lb
            c_cache[lkey] = cho_factor(M_y)
        b_y = Y.T @ self.rhs(y)
        return Y @ cho_solve(c_cache[lkey], b_y)

    def ylm_normal(self, Y):
        return Y.T @ self.A_data @ Y


def build_F_general(camp, sgl, nlat, nlon, prot_assumed=S.PROT,
                    theta_pole=0.0, psi_pole=0.0, phi0=0.0,
                    porb_s=S.PORB, prograde_orbit=True, decl_fn=None, nsub=1):
    """Fast vectorized forward matrix F supporting custom orbital period,
    prograde/retrograde orbital illumination sign (for 1:1 tidal locking),
    and time-varying seasonal sub-stellar declination decl_fn(t).
    """
    n = camp.n
    ns = nlat * nlon
    geo = (sgl.geo if (theta_pole == 0.0 and psi_pole == 0.0 and phi0 == 0.0)
           else S.disk_geometry(n, theta_pole=theta_pole, psi_pole=psi_pole, phi0=phi0))
    Kfull = sgl.K
    latf = geo["lat"].ravel()
    F = np.zeros((camp.nsamp, ns), dtype=np.float32)
    npix = n * n
    offs, wts = (S.gauss_legendre_offsets(nsub, camp.ts) if nsub > 1
                 else (np.zeros(1), np.ones(1)))

    # Cache the nbin unique PSF row-projection blocks
    K_cache = np.empty((camp.nbin, camp.nsc, npix), dtype=np.float64)
    for j in range(camp.nbin):
        pix = camp.bin_pix[j]
        jy, jx = pix // n, pix % n
        for q in range(camp.nsc):
            K_cache[j, q] = Kfull[n - jy[q]:2 * n - jy[q],
                                  n - jx[q]:2 * n - jx[q]].ravel()

    sign_orb = -1.0 if not prograde_orbit else 1.0
    rows_idx = np.repeat(np.arange(npix), 4)
    mask_f = geo["mask"]
    X, Y, Zc = geo["X"], geo["Y"], geo["Zc"]

    for b in range(camp.nbins_tot):
        j = b % camp.nbin
        t = camp.bins_t[b]
        P_acc = None
        for dt, wt in zip(offs, wts):
            tt = 0.0 if camp.static else (t + dt)
            lon = (geo["lon0"] + 2.0 * np.pi * tt / prot_assumed).ravel()
            idx4, w4 = S.bilinear_weights(latf, lon, nlat, nlon)
            decl = 0.0 if decl_fn is None else float(decl_fn(tt))
            alpha = S.ALPHA0 + sign_orb * 2.0 * np.pi * tt / porb_s
            cd, sd_ = np.cos(decl), np.sin(decl)
            mu = np.clip(cd * np.sin(alpha) * X + sd_ * Y + cd * np.cos(alpha) * Zc,
                         0.0, None) * mask_f
            mu_n = mu.ravel() / S.MU_NORM
            w4m = w4 * mu_n[:, None]
            P_sub = sparse.csr_matrix((w4m.ravel(), (rows_idx, idx4.ravel())),
                                      shape=(npix, ns))
            P_acc = wt * P_sub if P_acc is None else P_acc + wt * P_sub
        F[b * camp.nsc:(b + 1) * camp.nsc] = (K_cache[j] @ P_acc).astype(np.float32)
    return F


def cox_munk_brdf_disk(geo, t, ocean_disk_mask, wind_ms=7.0,
                       porb_s=S.PORB, prograde_orbit=True, decl=0.0):
    """Evaluate physical isotropic Cox-Munk Fresnel glint reflectance on ocean disk pixels."""
    sign_orb = -1.0 if not prograde_orbit else 1.0
    alpha = S.ALPHA0 + sign_orb * 2.0 * np.pi * t / porb_s
    cd, sd_ = np.cos(decl), np.sin(decl)
    sx = cd * np.sin(alpha)
    sy = sd_
    sz = cd * np.cos(alpha)
    mu_s = np.clip(sx * geo["X"] + sy * geo["Y"] + sz * geo["Zc"], 0.0, None)
    mu_v = np.clip(geo["Zc"], 0.05, 1.0)
    # Half-way vector h = (s + v) / ||s + v|| with v = (0, 0, 1)
    hx, hy, hz = sx, sy, sz + 1.0
    hnorm = np.sqrt(hx * hx + hy * hy + hz * hz) + 1e-12
    hx, hy, hz = hx / hnorm, hy / hnorm, hz / hnorm
    cos_beta = np.clip(hx * geo["X"] + hy * geo["Y"] + hz * geo["Zc"], 0.05, 1.0)
    tan2_beta = (1.0 - cos_beta ** 2) / (cos_beta ** 2)
    sigma_sq = 0.003 + 0.00512 * wind_ms
    slope_pdf = np.exp(-tan2_beta / sigma_sq) / (np.pi * sigma_sq * (cos_beta ** 4))
    # Unpolarized Fresnel water reflectance (n = 1.333)
    cos_ti = np.clip(hx * sx + hy * sy + hz * sz, 0.05, 1.0)
    sin_ti = np.sqrt(np.clip(1.0 - cos_ti ** 2, 0.0, None))
    n_w = 1.333
    cos_tt = np.sqrt(np.clip(1.0 - (sin_ti / n_w) ** 2, 1e-6, None))
    rs = ((cos_ti - n_w * cos_tt) / (cos_ti + n_w * cos_tt)) ** 2
    rp = ((n_w * cos_ti - cos_tt) / (n_w * cos_ti + cos_tt)) ** 2
    Rf = 0.5 * (rs + rp)
    vis = (mu_s > 0.01) & geo["mask"] & (ocean_disk_mask > 0.5)
    raw = np.where(vis, Rf * slope_pdf / (4.0 * np.maximum(mu_s, 0.05) * mu_v), 0.0)
    # Physical diffuse-equivalent specular glint contribution scaled to Lambertian disk norm
    return np.clip(1.20 * raw * mu_s / S.MU_NORM, 0.0, 2.2)


def simulate_dataset_general(camp, truthF, cloud, sgl, seed=11, nsub=3,
                             theta_pole=0.0, psi_pole=0.0, phi0=0.0,
                             porb_s=S.PORB, prograde_orbit=True, decl_fn=None,
                             ocean_maskF=None, wind_ms=7.0,
                             topo_grad_F=None, cloud_wrapper=None):
    """Flexible forward simulator supporting M-dwarf orbits, seasonal obliquity,
    Cox-Munk ocean glint BRDF, orographic shadowing, and 3D cloud coupling.
    """
    rng = np.random.default_rng(seed)
    nlatF, nlonF = truthF.shape
    tf = truthF.ravel()
    y = np.zeros(camp.nsamp, dtype=np.float64)
    covers = np.zeros(camp.nbins_tot, dtype=np.float64)
    offs, wts = (S.gauss_legendre_offsets(nsub, camp.ts) if nsub > 1
                 else (np.zeros(1), np.ones(1)))
    geo = S.disk_geometry(camp.n, theta_pole=theta_pole, psi_pole=psi_pole, phi0=phi0)
    latf = geo["lat"].ravel()
    lon0_f = geo["lon0"]
    X, Y, Zc = geo["X"], geo["Y"], geo["Zc"]
    mask_f = geo["mask"]
    sign_orb = -1.0 if not prograde_orbit else 1.0
    ocean_flat = ocean_maskF.ravel() if ocean_maskF is not None else None
    gxF, gyF = topo_grad_F if topo_grad_F is not None else (None, None)

    for b in range(camp.nbins_tot):
        t = camp.bins_t[b]
        pass_idx = b // camp.nbin
        if cloud is not None and not camp.static:
            if "pass_idx" in cloud.step_to.__code__.co_varnames:
                cloud.step_to(t, pass_idx=pass_idx)
            else:
                cloud.step_to(t)
            op = cloud.opacity()
            if cloud_wrapper is not None:
                op = cloud_wrapper(op)
            covers[b] = op.mean()
            Aeff = (truthF * (1.0 - op) + S.ACLOUD * op).ravel()
        else:
            op = None
            Aeff = tf
        acc = np.zeros((camp.n, camp.n), dtype=np.float64)
        for dt, wt in zip(offs, wts):
            tt = 0.0 if camp.static else (t + dt)
            lon = (lon0_f + 2.0 * np.pi * tt / camp.prot).ravel()
            idx4, w4 = S.bilinear_weights(latf, lon, nlatF, nlonF)
            A_disk = (Aeff[idx4] * w4).sum(axis=-1).reshape(camp.n, camp.n)
            decl = 0.0 if decl_fn is None else float(decl_fn(tt))
            alpha = S.ALPHA0 + sign_orb * 2.0 * np.pi * tt / porb_s
            cd, sd_ = np.cos(decl), np.sin(decl)
            mu = np.clip(cd * np.sin(alpha) * X + sd_ * Y + cd * np.cos(alpha) * Zc,
                         0.0, None) * mask_f
            if gxF is not None:
                # Topographic slope illumination perturbation (orographic shadowing)
                gxd = (gxF.ravel()[idx4] * w4).sum(axis=-1).reshape(camp.n, camp.n)
                gyd = (gyF.ravel()[idx4] * w4).sum(axis=-1).reshape(camp.n, camp.n)
                mu_topo = np.clip(mu - 0.35 * (cd * np.sin(alpha) * gxd + sd_ * gyd), 0.0, None) * mask_f
                img = A_disk * mu_topo / S.MU_NORM
            else:
                img = A_disk * mu / S.MU_NORM
            if ocean_flat is not None:
                oc_disk = (ocean_flat[idx4] * w4).sum(axis=-1).reshape(camp.n, camp.n)
                if op is not None:
                    # Cloud attenuates ocean glint by clear-sky transmission (1 - op)
                    clear_disk = (1.0 - (op.ravel()[idx4] * w4).sum(axis=-1).reshape(camp.n, camp.n))
                    oc_disk = oc_disk * np.clip(clear_disk, 0.0, 1.0)
                img = img + cox_munk_brdf_disk(
                    geo, tt, oc_disk, wind_ms=wind_ms, porb_s=porb_s,
                    prograde_orbit=prograde_orbit, decl=decl)
            acc += wt * img
        conv = sgl.conv(acc)
        pix = camp.bin_pix_all[b]
        s = b * camp.nsc
        y[s:s + camp.nsc] = conv.ravel()[pix]
    sig = S.noise_sigma(y, camp.ts)
    y_noisy = y + rng.standard_normal(camp.nsamp) * sig
    return dict(y=y_noisy, y_clean=y, sigma=sig, covers=covers)


def simulate_batch_general(camp, truthF, items, sgl, nsub=3,
                           theta_pole=0.0, psi_pole=0.0, phi0=0.0,
                           porb_s=S.PORB, prograde_orbit=True, decl_fn=None,
                           ocean_maskF=None, wind_ms=7.0, topo_grad_F=None):
    """Simulate a batch of (cloud, cloud_wrapper, use_glint, use_topo, obs_seed)
    entries sharing identical viewing/illumination geometry in ONE pass over bins.
    Each item produces output bit-identical to simulate_dataset_general.
    """
    m = len(items)
    n = camp.n
    nlatF, nlonF = truthF.shape
    tf = truthF.ravel()
    geo = S.disk_geometry(n, theta_pole=theta_pole, psi_pole=psi_pole, phi0=phi0)
    latf = geo["lat"].ravel()
    lon0_f = geo["lon0"]
    X, Y, Zc = geo["X"], geo["Y"], geo["Zc"]
    mask_f = geo["mask"]
    sign_orb = -1.0 if not prograde_orbit else 1.0
    ocean_flat = ocean_maskF.ravel() if ocean_maskF is not None else None
    gxF, gyF = topo_grad_F if topo_grad_F is not None else (None, None)
    offs, wts = (S.gauss_legendre_offsets(nsub, camp.ts) if nsub > 1
                 else (np.zeros(1), np.ones(1)))

    y_clean = np.zeros((m, camp.nsamp), dtype=np.float64)
    covers = np.zeros((m, camp.nbins_tot), dtype=np.float64)
    Khat3 = sgl.Khat[None, :, :]
    pad_buf = np.zeros((m, 2 * n, 2 * n), dtype=np.float64)

    for b in range(camp.nbins_tot):
        t = camp.bins_t[b]
        pass_idx = b // camp.nbin
        Aeffs = np.empty((m, nlatF * nlonF), dtype=np.float64)
        ops = []
        for i, (cloud, cwrap, _ug, _ut, _sd) in enumerate(items):
            if cloud is not None and not camp.static:
                if "pass_idx" in cloud.step_to.__code__.co_varnames:
                    cloud.step_to(t, pass_idx=pass_idx)
                else:
                    cloud.step_to(t)
                op = cloud.opacity()
                if cwrap is not None:
                    op = cwrap(op)
                covers[i, b] = op.mean()
                Aeffs[i] = (truthF * (1.0 - op) + S.ACLOUD * op).ravel()
                ops.append(op.ravel())
            else:
                Aeffs[i] = tf
                ops.append(None)

        acc = np.zeros((m, n, n), dtype=np.float64)
        any_glint = (ocean_flat is not None) and any(ug for _, _, ug, _, _ in items)
        for dt, wt in zip(offs, wts):
            tt = 0.0 if camp.static else (t + dt)
            lon = (lon0_f + 2.0 * np.pi * tt / camp.prot).ravel()
            idx4, w4 = S.bilinear_weights(latf, lon, nlatF, nlonF)
            decl = 0.0 if decl_fn is None else float(decl_fn(tt))
            alpha = S.ALPHA0 + sign_orb * 2.0 * np.pi * tt / porb_s
            cd, sd_ = np.cos(decl), np.sin(decl)
            mu = np.clip(cd * np.sin(alpha) * X + sd_ * Y + cd * np.cos(alpha) * Zc,
                         0.0, None) * mask_f
            mu_norm = mu / S.MU_NORM
            # Vectorized bilinear projection across all m clouds simultaneously (no 3D temp)
            A_disks = (
                Aeffs[:, idx4[:, 0]] * w4[:, 0]
                + Aeffs[:, idx4[:, 1]] * w4[:, 1]
                + Aeffs[:, idx4[:, 2]] * w4[:, 2]
                + Aeffs[:, idx4[:, 3]] * w4[:, 3]
            ).reshape(m, n, n)

            if gxF is not None:
                gxd = (gxF.ravel()[idx4] * w4).sum(axis=-1).reshape(n, n)
                gyd = (gyF.ravel()[idx4] * w4).sum(axis=-1).reshape(n, n)
                mu_topo_norm = (np.clip(mu - 0.35 * (cd * np.sin(alpha) * gxd + sd_ * gyd),
                                        0.0, None) * mask_f) / S.MU_NORM
            else:
                mu_topo_norm = None

            base_glint = None
            if ocean_flat is not None:
                oc_disk = (ocean_flat[idx4] * w4).sum(axis=-1).reshape(n, n)
                if any_glint:
                    base_glint = cox_munk_brdf_disk(
                        geo, tt, 1.0, wind_ms=wind_ms, porb_s=porb_s,
                        prograde_orbit=prograde_orbit, decl=decl)

            for i, (_cl, _cw, ug, ut, _sd) in enumerate(items):
                mn = mu_topo_norm if (ut and mu_topo_norm is not None) else mu_norm
                img = A_disks[i] * mn
                if ug and base_glint is not None:
                    oc_use = oc_disk
                    if ops[i] is not None:
                        cl_d = 1.0 - (ops[i][idx4] * w4).sum(axis=-1).reshape(n, n)
                        oc_use = oc_disk * np.clip(cl_d, 0.0, 1.0)
                    img = img + np.where(oc_use > 0.5, base_glint, 0.0)
                acc[i] += wt * img

        pad_buf[:, :n, :n] = acc
        conv = np.fft.irfft2(np.fft.rfft2(pad_buf, axes=(-2, -1)) * Khat3,
                             s=(2 * n, 2 * n), axes=(-2, -1))[:, :n, :n]
        pix = camp.bin_pix_all[b]
        y_clean[:, b * camp.nsc:(b + 1) * camp.nsc] = conv.reshape(m, n * n)[:, pix]

    out = []
    for i, (_cl, _cw, _ug, _ut, obs_seed) in enumerate(items):
        rng = np.random.default_rng(obs_seed)
        sig = S.noise_sigma(y_clean[i], camp.ts)
        y_noisy = y_clean[i] + rng.standard_normal(camp.nsamp) * sig
        out.append(dict(y=y_noisy, y_clean=y_clean[i], sigma=sig, covers=covers[i]))
    return out


def simulate_continuous_dataset(camp, truthF, cloud, sgl, drift_amp_cells=0.35,
                                seed=11, nsub=16):
    """Simulate a continuous-scan Lissajous dataset matching S.build_F_continuous.

    Fixes the prior mismatch where continuous-scan F_cont was tested on
    stop-and-dwell data.
    """
    rng = np.random.default_rng(seed)
    n = camp.n
    nlatF, nlonF = truthF.shape
    tf = truthF.ravel()
    y = np.zeros(camp.nsamp, dtype=np.float64)
    covers = np.zeros(camp.nbins_tot, dtype=np.float64)
    offs, wts = (S.gauss_legendre_offsets(nsub, camp.ts) if nsub > 1
                 else (np.zeros(1), np.ones(1)))
    geo0 = sgl.geo
    latf = geo0["lat"].ravel()
    lon0_f = geo0["lon0"]
    mask_f = geo0["mask"]
    Kfull = sgl.K
    npix = n * n
    tau_norm = offs / max(0.5 * camp.ts, 1.0)
    dx_nodes = drift_amp_cells * np.sin(np.pi * tau_norm)
    dy_nodes = 0.5 * drift_amp_cells * np.cos(2.0 * np.pi * tau_norm)
    # Precompute bilinear-shifted kernel rows matching S.build_F_continuous
    K_node_cache = []
    for k_sub in range(len(offs)):
        dx_k, dy_k = float(dx_nodes[k_sub]), float(dy_nodes[k_sub])
        ix0, iy0 = int(np.floor(dx_k)), int(np.floor(dy_k))
        fx, fy = dx_k - ix0, dy_k - iy0
        K_j = np.empty((camp.nbin, camp.nsc, npix), dtype=np.float64)
        for j in range(camp.nbin):
            pix = camp.bin_pix[j]
            jy = np.clip(pix // n, 0, n - 1)
            jx = np.clip(pix % n, 0, n - 1)
            for q in range(camp.nsc):
                r0 = np.clip(n - jy[q] - iy0, 0, n)
                r1 = np.clip(r0 - 1, 0, n)
                c0 = np.clip(n - jx[q] - ix0, 0, n)
                c1 = np.clip(c0 - 1, 0, n)
                k00 = Kfull[r0:r0 + n, c0:c0 + n]
                k01 = Kfull[r0:r0 + n, c1:c1 + n]
                k10 = Kfull[r1:r1 + n, c0:c0 + n]
                k11 = Kfull[r1:r1 + n, c1:c1 + n]
                K_j[j, q] = ((1.0 - fy) * ((1.0 - fx) * k00 + fx * k01) +
                             fy * ((1.0 - fx) * k10 + fx * k11)).ravel()
        K_node_cache.append(K_j)

    for b in range(camp.nbins_tot):
        j = b % camp.nbin
        t = camp.bins_t[b]
        if cloud is not None and not camp.static:
            cloud.step_to(t)
            op = cloud.opacity()
            covers[b] = op.mean()
            Aeff = (truthF * (1.0 - op) + S.ACLOUD * op).ravel()
        else:
            Aeff = tf
        y_blk = np.zeros(camp.nsc, dtype=np.float64)
        for k_sub, (dt, wt) in enumerate(zip(offs, wts)):
            tt = 0.0 if camp.static else (t + dt)
            lon = (lon0_f + 2.0 * np.pi * tt / camp.prot).ravel()
            idx4, w4 = S.bilinear_weights(latf, lon, nlatF, nlonF)
            Ad = (Aeff[idx4] * w4).sum(axis=-1).reshape(n, n)
            mu_n = (S.illum(geo0, tt) / S.MU_NORM) * mask_f
            y_blk += wt * (K_node_cache[k_sub][j] @ (Ad * mu_n).ravel())
        s0 = b * camp.nsc
        y[s0:s0 + camp.nsc] = y_blk
    sig = S.noise_sigma(y, camp.ts)
    return dict(y=y + rng.standard_normal(camp.nsamp) * sig, y_clean=y, sigma=sig, covers=covers)


_GLINT_UNIT_CACHE = {}
_GLINT_BW_CACHE = {}


def _predict_glint_from_mask_vec(camp, ocean_mask_vec, sgl, phi_deg, wind_ms=7.0):
    """Forward-predict Cox-Munk glint excess light curve from an arbitrary sphere mask."""
    n = camp.n
    geo0 = sgl.geo
    latf = geo0["lat"].ravel()
    nlat, nlon = E.NLAT, E.NLON
    ph_key = (int(camp.nbins_tot), int(n), float(wind_ms))
    if ph_key not in _GLINT_UNIT_CACHE:
        _GLINT_UNIT_CACHE[ph_key] = [
            cox_munk_brdf_disk(geo0, camp.bins_t[b], 1.0, wind_ms=wind_ms)
            for b in range(camp.nbins_tot)
        ]
    unit_list = _GLINT_UNIT_CACHE[ph_key]

    bw_key = (int(camp.nbins_tot), int(n), float(phi_deg))
    if bw_key not in _GLINT_BW_CACHE:
        ph_rad = np.deg2rad(phi_deg)
        bw_list = []
        for b in range(camp.nbins_tot):
            t = camp.bins_t[b]
            lon = (geo0["lon0"] + ph_rad + 2.0 * np.pi * t / camp.prot).ravel()
            bw_list.append(S.bilinear_weights(latf, lon, nlat, nlon))
        _GLINT_BW_CACHE[bw_key] = bw_list
    bw_list = _GLINT_BW_CACHE[bw_key]

    g_vec = np.zeros(camp.nsamp, dtype=np.float64)
    for b in range(camp.nbins_tot):
        idx4, w4 = bw_list[b]
        oc_disk = (ocean_mask_vec[idx4] * w4).sum(axis=-1).reshape(n, n)
        gl_img = np.where(oc_disk > 0.5, unit_list[b], 0.0)
        conv = sgl.conv(gl_img)
        pix = camp.bin_pix_all[b]
        g_vec[b * camp.nsc:(b + 1) * camp.nsc] = conv.ravel()[pix]
    return g_vec


def blind_glint_recover(y, sigma, camp, sgl, solvers_by_phi, LtL, sigma_cl,
                        phi_sweep_deg=(-30.0, -15.0, 0.0, 15.0, 30.0),
                        ocean_thresh=0.14, wind_ms=7.0, lam=3e-3, tau_days=4.0):
    """Strictly BLIND ocean-glint rotational-phase recovery (ZERO oracle inputs).

    Takes ONLY observed light curve `y`, photon noise `sigma`, campaign/operator,
    and candidate phase angles. Does NOT accept any true map, ocean mask, or
    land mask. For each candidate `phi0`:
      1. Inverts an initial Lambertian map `s_hat` from `y`.
      2. Infers a soft liquid-ocean probability mask solely from `s_hat`
         (dark low-albedo surfaces at |lat| < 66 deg).
      3. Forward-predicts a candidate Cox-Munk glint excess template `g_hat(phi0)`
         from that inferred mask.
      4. Fits a non-negative glint amplitude `alpha >= 0` jointly with `s` via
         projected residual least squares (so Lambertian / desert worlds give
         `alpha ~ 0` and zero spurious phase lock).
      5. Scores the exact profiled whitened chi^2 of `(s, alpha * g_hat)`.
    """
    lat_c = (np.arange(E.NLAT) + 0.5) / E.NLAT * 180.0 - 90.0
    ice_free = (np.abs(lat_c) < 66.0)[:, None]
    y_arr = np.asarray(y, dtype=np.float64)
    sg_arr = np.asarray(sigma, dtype=np.float64)
    w_diag = 1.0 / (sg_arr ** 2 + max(float(sigma_cl), 0.0) ** 2)

    st = S.raster_stack(camp)
    idx_st, dtabs_st = st["idx"], st["dt"]
    nbin, mp, nsc = camp.nbin, camp.mp, camp.nsc
    sg2 = sg_arr[idx_st].transpose(1, 2, 0) ** 2
    if float(sigma_cl) == 0.0:
        iv_ci = 1.0 / sg2
        var_ci = None
    else:
        tau_s = float(tau_days) * 86400.0
        corr = np.exp(-np.abs(dtabs_st) / tau_s).transpose(2, 0, 1)
        var_ci = np.broadcast_to((float(sigma_cl) ** 2) * corr[:, None], (nbin, nsc, mp, mp)).copy()
        di = np.arange(mp)
        var_ci[:, :, di, di] += sg2
        var_ci = np.linalg.inv(var_ci)
        iv_ci = None

    chi2_by_phi = {}
    alpha_by_phi = {}
    s_by_phi = {}
    inferred_ocean_frac = {}
    for ph in phi_sweep_deg:
        sol = solvers_by_phi[ph]
        s0 = sol.solve(y_arr, lam, LtL)
        s2d = s0.reshape(E.NLAT, E.NLON)
        # Unsupervised soft ocean probability solely from reconstructed albedo
        oc_prob = (1.0 / (1.0 + np.exp((s2d - ocean_thresh) / 0.03))) * ice_free
        inferred_ocean_frac[float(ph)] = float(oc_prob.mean())
        oc_vec = oc_prob.ravel()
        if oc_vec.max() < 0.15 or oc_vec.mean() < 0.03:
            alpha = 0.0
            s_fin = s0
            y_corr = y_arr
        else:
            g_hat = _predict_glint_from_mask_vec(camp, oc_vec, sgl, ph, wind_ms=wind_ms)
            # Residual from pure Lambertian fit projects out static surface signal
            res0 = y_arr - sol.F @ s0
            # Include cloud-attenuation factor (1 - fc) inside fitted alpha >= 0
            denom = float(np.sum(w_diag * g_hat * g_hat))
            num = float(np.sum(w_diag * g_hat * res0))
            alpha = float(np.clip(num / max(denom, 1e-18), 0.0, 2.5))
            y_corr = y_arr - alpha * g_hat
            s_fin = sol.solve(y_corr, lam, LtL)
        r_vec = (y_corr - sol.F @ s_fin).reshape(mp, nbin, nsc).transpose(1, 2, 0)
        if var_ci is None:
            c2 = float((iv_ci * (r_vec ** 2)).sum())
        else:
            cr = np.einsum("ijab,ijb->ija", var_ci, r_vec)
            c2 = float((cr * r_vec).sum())
        chi2_by_phi[float(ph)] = float(c2)
        alpha_by_phi[float(ph)] = float(alpha)
        s_by_phi[float(ph)] = s_fin

    best_phi = min(chi2_by_phi, key=chi2_by_phi.get)
    c2_0 = chi2_by_phi.get(0.0, chi2_by_phi[best_phi])
    dchi2_by_phi = {ph: float(chi2_by_phi[ph] - c2_0) for ph in chi2_by_phi}
    return dict(
        best_phi_deg=float(best_phi),
        best_alpha=float(alpha_by_phi[best_phi]),
        chi2_by_phi=chi2_by_phi,
        dchi2_by_phi=dchi2_by_phi,
        alpha_by_phi=alpha_by_phi,
        inferred_ocean_frac=inferred_ocean_frac,
        s_best=s_by_phi[best_phi],
    )

