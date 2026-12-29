"""Shared, checkpointed experiment harness.

Design constraints (single source of truth, resumable, cache-keyed):

* Every expensive object (forward operator F, Laplacian, sigma_cl) is built once
  and cached under results/cache, keyed by the parameters that actually change
  it -- including the exposure-quadrature order and the kernel core.  A stale
  cache entry can therefore not silently serve a different physics convention.
* Long runs write one small .npz per (configuration, seed) into results/parts.
  Re-running skips completed parts, so an interrupted suite resumes instead of
  restarting, and every reported aggregate can be recomputed from the parts.
* Seeds, modes and quadrature orders are recorded INSIDE each part file, so a
  shipped number can be traced to the exact command that produced it.
"""

import json
import os
import time
from pathlib import Path

import numpy as np
import sglsim as S

HERE = Path(__file__).resolve().parent
# SGL_RESULTS_DIR redirects the whole harness (archives, checkpoints, cache) to
# another directory.  `reproduce_all` uses it to re-run the pipeline into a
# scratch copy so a verification run cannot perturb the shipped results.
DATA = Path(os.environ.get("SGL_RESULTS_DIR") or (HERE.parent / "results"))
PARTS = DATA / "parts"
CACHE = DATA / "cache"
PART_PREFIX = ""               # unprefixed checkpoint filenames
for _d in (DATA, PARTS, CACHE):
    _d.mkdir(parents=True, exist_ok=True)

# ----------------------------------------------------------------------
# Fixed conventions (single source of truth for the manuscript)
# ----------------------------------------------------------------------
NLAT, NLON = 36, 72
NLATF, NLONF = 72, 144
TRUTH_SEED = 7
CAMPAIGN_SEED = 2026
TAU_DAYS = 4.0
LAM_GLS = 3e-3
KW_B2 = 3e-3
# Phase-bin count for the coadd baselines (B2, and B1 = the nbins=1 limit).
# With the canonical 1845 s slot (1800 s dwell + 45 s overhead), each slot
# advances by 7.6875 deg (46.83 slots per 86400 s rotation); 48 phases/turn
# holds only in the zero-overhead idealization (1800 s dwell, 7.5 deg/slot).
# A bin coarser than this averages over rotation: with nbins=8 the smear is
# 45 deg of longitude and the recovered map degenerates (r ~ 0.06 on ideal
# cloud-free data, versus 0.94 at nbins=16).
# nbins=16 is the best-tuned compromise between smear and per-bin sample count
# (3 phases x mp=16 revisits per bin); it is fixed here so every table quotes the
# SAME, properly binned competitor.
NBINS_B2 = 16
NBINS_B2_COARSE = 8           # the naive choice, kept only to quantify the artifact
FC = 0.55
NSUB = 16                      # Gauss-Legendre exposure-quadrature order
SEEDS = [11, 12, 13, 14, 15, 16, 17, 18, 19, 20]
CAD_SEEDS = SEEDS[:6]
# Profile-likelihood grid: 25 trial operators, each of which must be built
# (41 s) and refit per seed, so the seed count here is deliberately smaller and
# is reported as such.
PROF_SEEDS = SEEDS[:4]
PROF_T = [1.0, 2.0, 4.0]
FCS = [0.0, 0.25, 0.40, 0.55, 0.70]
# Arm A: fixed photons per raster position (mp*ts = 8 h) -- wall clock GROWS.
ARM_PHOTONS = [(7200.0, 4), (3600.0, 8), (1800.0, 16), (900.0, 32), (450.0, 64)]
# Arm B: fixed wall clock -- exposure time FALLS, photons are not conserved.
ARM_WALL = 90.0
METHODS = ("gls", "white", "b2")

# ----------------------------------------------------------------------
# Method / component identifiers (single source of truth).
#
# The ORDER of these tuples is part of the archive schema: `*_mat` arrays store
# the method on axis 0, and `make_figures.py` indexes by METHODS.index(...).
# Renaming a label is safe; reordering is not.  Every writer uses these names,
# and tests/test_archive_schema.py asserts the stored `methods` label arrays are
# element-for-element equal to them.
# ----------------------------------------------------------------------
RECON_METHODS = ("profiled", "deflate", "white", "b2", "b1", "b2coarse")
ABLATION_COMPONENTS = ("A_white_nodefl", "B_ou_nodefl", "C_deflate",
                       "D_profiled_anchor", "E_profiled_free", "F_full_tdi")
SIGCL_ESTIMATORS = ("free", "deflate")


def log(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)


# ----------------------------------------------------------------------
# Campaign / operator / cache plumbing
# ----------------------------------------------------------------------
def campaign(ts=1800.0, mp=16, mode="photons", gap_total_s=0.0, static=False):
    """mode="photons": mp*ts fixed, wall clock free.  mode="wallclock": fit
    `wall` days, let ts fall.  Both arms charge T_OVERHEAD per dwell."""
    return S.Campaign(n=64, nsc=16, ts=ts, mp=mp, seed=CAMPAIGN_SEED,
                      mode=mode, wall_target=ARM_WALL, static=static,
                      gap_total_s=gap_total_s)


def wallclock_gap(nbin_slots, mp):
    """Inter-pass dead time implied by a `nbin_slots`-hour maneuver budget."""
    return nbin_slots * 3600.0


def sgl(core="point"):
    return S.SGLOperator(64, core=core)


def F_cache_name(camp, prot, theta, psi, phi0, nsub, core):
    return ("F_n%d_ts%d_mp%d_ns%d_core_%s_p%.6g_th%.4g_psi%.4g_phi%.4g_stat%d_gap%d"
            % (camp.n, round(camp.ts), camp.mp, nsub, core, prot, theta, psi,
               phi0, int(camp.static), round(camp.gap_total_s))).replace(".", "p")


def get_F(camp, sglop, prot=S.PROT, theta_pole=0.0, psi_pole=0.0, phi0=0.0,
          nsub=NSUB, build_ok=True, cache=True):
    """Forward operator for one (campaign, geometry, quadrature, core).

    ``cache=True`` writes/reads results/cache, which is right for the FIDUCIAL
    operator (used by several commands in separate processes).  It must NOT be
    used for the robustness variants: one float32 F at n = 64 is 0.68 GB and the
    sandbox has only a few GB free, so the geometry/climatology/profile-likelihood
    sweeps build in RAM (``cache=False``) and loop the seeds inside one process.
    """
    if not cache:
        return S.build_F(camp, sglop, NLAT, NLON, prot_assumed=prot,
                         theta_pole=theta_pole, psi_pole=psi_pole, phi0=phi0,
                         nsub=nsub)
    p = CACHE / (F_cache_name(camp, prot, theta_pole, psi_pole, phi0, nsub,
                              sglop.core) + ".npy")
    if p.exists():
        return np.load(p, mmap_mode="r")
    if not build_ok:
        raise FileNotFoundError(f"F cache missing: {p}")
    out = np.lib.format.open_memmap(p, mode="w+", dtype=np.float32,
                                    shape=(camp.nsamp, NLAT * NLON))
    S.build_F(camp, sglop, NLAT, NLON, prot_assumed=prot, theta_pole=theta_pole,
              psi_pole=psi_pole, phi0=phi0, nsub=nsub, out=out)
    out.flush()
    return np.load(p, mmap_mode="r")


def dataset(camp, sglop, truthF, seed, fc, nsub=NSUB):
    """One simulated campaign at fc, cloud field seeded 100+seed."""
    cloud = (S.CloudModel(NLATF, NLONF, fc=fc, tau_days=TAU_DAYS, seed=100 + seed)
             if fc > 0 else None)
    return S.simulate_dataset(camp, truthF, cloud, sglop, seed=seed, nsub=nsub)


def dat_key(camp, fc, seed, nsub=NSUB, tag="", core="point"):
    core_sfx = "" if core == "point" else f"_core_{core}"
    return ("dat_n%d_ts%d_mp%d_ns%d_mode%s_gap%d_stat%d_fc%g_s%d%s%s"
            % (camp.n, round(camp.ts), camp.mp, nsub, camp.mode,
               round(camp.gap_total_s), int(camp.static), fc, seed, core_sfx, tag))


def get_dat(camp, sglop, truthF, seed, fc, nsub=NSUB, cache=True, tag=""):
    """Simulated data, cached as a TRIMMED npz, keyed by sglop.core too."""
    p = CACHE / (dat_key(camp, fc, seed, nsub, tag, core=sglop.core) + ".npz") if cache else None
    if p is not None and p.exists():
        d = np.load(p)
        return {k: d[k] for k in d.files}
    dat = trim(dataset(camp, sglop, truthF, seed, fc, nsub=nsub))
    if p is not None:
        tmp = p.with_suffix(".tmp.npz")
        np.savez(tmp, **dat)
        os.replace(tmp, p)
    return dat


def trim(dat):
    """Keep only what a later pass needs from a dataset."""
    return dict(y=np.asarray(dat["y"], np.float32),
                sigma=np.asarray(dat["sigma"], np.float32),
                covers=np.asarray(dat["covers"], np.float32))


LAM_GRID_CV4 = np.logspace(-3, 5, 9)
CORE_PRIMARY = "pupil_cell"


def fit(solver, F, dat, camp, sigma_cl, white=False, deflate=True, anchor=True, lam=None):
    """Solve from a trimmed dataset; the float64 cast happens inside sglsim."""
    y = np.asarray(dat["y"], dtype=np.float64)
    sg = np.asarray(dat["sigma"], dtype=np.float64)
    lam_use = LAM_GLS if lam is None else float(lam)
    if solver == "profiled":
        return S.solve_gls_profiled(F, y, camp, sg, sigma_cl, TAU_DAYS, lam_use,
                                    get_LtL(), white=white, deflate=deflate,
                                    anchor=anchor)
    if solver == "deflate":
        return S.solve_gls(F, y, camp, sg, sigma_cl, TAU_DAYS, lam_use,
                           get_LtL(), white=white, deflate=deflate)
    raise ValueError(solver)


def fit_cv4_batch(F, camp, dats, sigma_cl, white=False, deflate=True, anchor=True,
                  lam_grid=None, cache_prefix=None, chunk_mb=400.0):
    """Batched truth-blind 4-fold pass-blocked CV4 over LAM_GRID_CV4 for all seeds sharing (F, camp, sigma_cl)."""
    from scipy.linalg import cho_solve
    from ext import extcommon as X
    from ext.reg_parity import _batch_profiled_subset_passes
    grid = LAM_GRID_CV4 if lam_grid is None else np.asarray(lam_grid, dtype=np.float64)
    LtL = get_LtL()
    all_p = np.arange(camp.mp)
    nfolds = min(4, camp.mp)
    folds = np.array_split(all_p, nfolds)
    m = len(dats)
    ck_full = Path(f"{cache_prefix}_full.npz") if cache_prefix else None
    if ck_full is not None and ck_full.exists():
        z = np.load(ck_full)
        A_full, B_full = z["A"], z["B"]
    else:
        A_full, B_full, _ = _batch_profiled_subset_passes(
            F, camp, dats, sigma_cl, TAU_DAYS, all_p, white=white, deflate=deflate, anchor=anchor, chunk_mb=chunk_mb)
        if ck_full is not None:
            np.savez(ck_full, A=A_full, B=B_full)
    cv_scores = np.zeros((m, len(grid)), dtype=np.float64)
    for fi, va in enumerate(folds):
        ck_f = Path(f"{cache_prefix}_f{fi}.npz") if cache_prefix else None
        if ck_f is not None and ck_f.exists():
            cv_scores += np.load(ck_f)["scores"]
            continue
        tr = np.setdiff1d(all_p, va)
        Atr, Btr, _ = _batch_profiled_subset_passes(
            F, camp, dats, sigma_cl, TAU_DAYS, tr, white=white, deflate=deflate, anchor=anchor, chunk_mb=chunk_mb)
        Ava, Bva, Y2va = _batch_profiled_subset_passes(
            F, camp, dats, sigma_cl, TAU_DAYS, va, white=white, deflate=deflate, anchor=anchor, chunk_mb=chunk_mb)
        fsp = X.SpectralNormalSolver(Atr, LtL)
        f_scores = np.zeros((m, len(grid)), dtype=np.float64)
        for j, lam in enumerate(grid):
            Xm = cho_solve(fsp._factor(float(lam)), Btr.T, check_finite=False).T
            rss = Y2va - 2.0 * np.sum(Bva * Xm, axis=1) + np.sum(Xm * (Xm @ Ava), axis=1)
            f_scores[:, j] = np.maximum(rss, 0.0)
        if ck_f is not None:
            np.savez(ck_f, scores=f_scores)
        cv_scores += f_scores
    sp = X.SpectralNormalSolver(A_full, LtL)
    s_list, lam_list = [], []
    for i in range(m):
        lam_best = float(grid[int(np.argmin(cv_scores[i]))])
        s_list.append(sp.solve(B_full[i], lam_best))
        lam_list.append(lam_best)
    return s_list, lam_list


def get_LtL():
    p = CACHE / "LtL_36_72.npy"
    if not p.exists():
        np.save(p, S.build_laplacian(NLAT, NLON))
    return np.load(p)


def sigcl_cache():
    p = CACHE / "sigma_cl.json"
    return json.loads(p.read_text()) if p.exists() else {}


def get_sigcl(fc, camp, sglop, truthF, tau=TAU_DAYS, geometry="fixed", tag="",
              **ckw):
    """Cloud-induced per-sample sigma, keyed by quadrature AND kernel core."""
    d = sigcl_cache()
    core_sfx = "" if sglop.core == "point" else f"_core_{sglop.core}"
    key = ("fc%g_n%d_ts%g_mp%g_tau%g_%s_nsub%d%s%s"
           % (fc, camp.n, camp.ts, camp.mp, tau, geometry, NSUB, core_sfx, tag))
    for k in sorted(ckw):
        key += "_%s%g" % (k, ckw[k])
    if key not in d:
        d[key] = S.estimate_cloud_sigma(camp, truthF, sglop, fc, tau,
                                        geometry=geometry, nsub=NSUB, **ckw)
        p = CACHE / "sigma_cl.json"
        p.write_text(json.dumps(d, indent=1))
    return d[key]


def truth(morphology="earthlike", seed=None):
    """Truth map on the fine grid + the coarsened analysis grid.

    `seed` defaults to TRUTH_SEED (the shipped fiducial map).  Passing an
    explicit seed is what makes the truth-map ensemble possible: the same
    campaign, the same noise seeds and the same solvers, only a different
    surface, so the between-map spread can be reported separately from the
    Monte-Carlo error.
    """
    tF = S.make_truth_map(NLATF, NLONF, seed=(TRUTH_SEED if seed is None else seed),
                          morphology=morphology)
    return tF, S.coarsen(tF, 2)


def part_path(name):
    """Path of one checkpoint part.

    Parts are named by (configuration, seed) only; PART_PREFIX exists so a
    parallel sweep (for example the truth-map ensemble, which varies
    TRUTH_SEED) can write into the same directory without colliding with the
    fiducial checkpoints.  An empty prefix is the shipped suite.
    """
    return PARTS / f"{PART_PREFIX}{name}.npz"


def part(name):
    p = part_path(name)
    return np.load(p) if p.exists() else None


def part_done(name):
    return part_path(name).exists()


def save_part(name, **kw):
    tmp = part_path(name).with_suffix(".tmp.npz")
    np.savez(tmp, **kw)
    os.replace(tmp, part_path(name))


def solve(solver, F, dat, camp, sigma_cl, white=False, deflate=True, anchor=True):
    """One reconstruction entry point so 'TDI' cannot mean two things."""
    return fit(solver, F, dat, camp, sigma_cl, white=white, deflate=deflate,
               anchor=anchor)


def evaluate(map_flat, truth_c):
    e = S.eval_map(map_flat, truth_c)
    e["bias"] = float(np.mean(map_flat) - float(truth_c.mean()))
    e["contrast"] = _contrast(map_flat, truth_c)
    return e


def _contrast(map_flat, truth_c):
    """Measured land/ocean contrast of the debiased map vs truth."""
    nl, nn = truth_c.shape
    lat = (np.arange(nl) + 0.5) / nl * 180.0 - 90.0
    sel = np.abs(lat) <= 60.0
    a = map_flat.reshape(nl, nn)[sel]
    b = truth_c[sel]
    la, lo = a[b > 0.15], a[b <= 0.15]
    if la.size < 2 or lo.size < 2:
        return float("nan")
    return float((la.mean() - lo.mean()) / (b[b > 0.15].mean() - b[b <= 0.15].mean()))


def paired_stats(x, y, nboot=20000, seed=42):
    """Paired difference statistics: mean, SE, t-test p, exact sign-flip p,
    percentile bootstrap CI.  All reported together, because with 10 pairs the
    exact minimum attainable p is 2/2**n = 1.95e-3 and a bootstrap CI cannot
    reach zero either."""
    d = np.asarray(x) - np.asarray(y)
    n = d.size
    mean = float(d.mean())
    se = float(d.std(ddof=1) / np.sqrt(n))
    from scipy import stats
    t, p_t = stats.ttest_rel(np.asarray(x), np.asarray(y))
    from math import comb
    npos = int(np.sum(d > 0))
    nneg = int(np.sum(d < 0))
    # Exact two-sided sign test under the usual central convention: twice the
    # smaller binomial tail, capped at 1.  (The alternative "twice the point
    # probability at the observed split" is cheaper but anti-conservative: for
    # n = 10, k = 8 it gives 0.088 where the central tail gives 0.109.)
    k = min(npos, nneg)
    tail = sum(comb(n, i) for i in range(k + 1)) / 2.0 ** n
    p_sign = min(1.0, 2.0 * tail)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(nboot, n))
    boots = d[idx].mean(axis=1)
    return dict(mean=mean, se=se, ci_lo=float(np.percentile(boots, 2.5)),
                ci_hi=float(np.percentile(boots, 97.5)), p_t=float(p_t),
                p_sign=p_sign, n=n, sd=float(d.std(ddof=1)))
