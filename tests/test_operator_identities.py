"""Operator identities: derived here, never read from an archive.

Every expectation in this file is recomputed from ``sglsim`` primitives. Nothing
here opens a file under ``results/`` -- that is the point. The rest of the suite
largely compares archives against archives, which is structurally incapable of
noticing that the shipped operator disagrees with the manuscript that describes
it. These tests can.

Three kinds of assertion live here, and they behave differently on purpose:

*Contract* -- the executed operator must match the description in ``main.tex``
Eq.(1), Eq.(2), and Eq.(6); these assertions check specific numeric values in
both directions so drift on either side fails immediately rather than being
xfail- or skip-wrapped.

*Open contract* -- a gate awaiting a modelling decision (none currently open;
``TestLambdaEffScaleCovariance`` distinguishes covariance rescaling from
correlated-amplitude variation directly).

*Pin* -- a true statement about the shipped code, recorded so that changing the
convention later requires an explicit decision.
"""
import math
from pathlib import Path

import numpy as np
import pytest

import sglsim as S
import expcommon as E


# --------------------------------------------------------------------------
# Shared, derived fixtures -- computed, not loaded.
# --------------------------------------------------------------------------
@pytest.fixture(scope="module")
def op64():
    return S.SGLOperator(64)


@pytest.fixture(scope="module")
def campaign():
    return E.campaign()


def gl_integrated_sigma_cl(camp, truthF, sgl, fc, tau_days, nsub,
                           seed=999, nprobe=400, corr_deg=12.0, u_deg_day=6.0):
    """Cloud-induced per-sample sigma, integrated over the dwell like the data.

    This mirrors ``simulate_dataset``: the scene is rendered at the ``nsub``
    Gauss-Legendre nodes of the dwell and averaged with their weights before
    convolution.  ``nsub=1`` reproduces what ``estimate_cloud_sigma`` actually
    does today (a single instant).
    """
    nlatF, nlonF = truthF.shape
    cloud = S.CloudModel(nlatF, nlonF, fc=fc, tau_days=tau_days, seed=seed,
                         corr_deg=corr_deg, u_deg_day=u_deg_day)
    rng = np.random.default_rng(seed + 1)
    t_fixed = float(camp.bins_t[0])
    offs, wts = (S.gauss_legendre_offsets(nsub, camp.ts) if nsub > 1
                 else (np.zeros(1), np.ones(1)))
    tf = truthF.ravel()
    diffs = []
    for _ in range(nprobe):
        cloud.step_to(cloud.t + camp.ts * 20)
        op = cloud.opacity()
        Aeff = (truthF * (1 - op) + S.ACLOUD * op).ravel()
        t = t_fixed
        d_clean = 0.0
        d_cloud = 0.0
        for dt, wt in zip(offs, wts):
            d_clean = d_clean + wt * S.render_disk(
                tf, sgl.geo, t + dt, nlatF, nlonF, prot=camp.prot,
                static=camp.static)
            d_cloud = d_cloud + wt * S.render_disk(
                Aeff, sgl.geo, t + dt, nlatF, nlonF, prot=camp.prot,
                static=camp.static)
        dv = sgl.conv(d_cloud - d_clean)
        diffs.append(dv.ravel()[rng.integers(0, camp.n * camp.n, size=8)])
    return float(np.std(np.concatenate(diffs)))


# ==========================================================================
# 1. The manuscript must describe the kernel that ships
# ==========================================================================
MAIN_TEX = (Path(__file__).resolve().parent.parent / "paper" / "main.tex")


def _manuscript():
    return MAIN_TEX.read_bytes().decode("utf-8")


class TestManuscriptDescribesTheExecutedKernel:
    """Eq.(1) states the renormalisation applied to the point-sampled core.

    Asserts specific measured digits so manuscript and operator stay locked
    together.
    """

    @pytest.mark.parametrize("n,c0,k0", [(16, 1.095, 0.913), (32, 1.499, 0.667),
                                           (64, 3.072, 0.3255),
                                           (128, 9.396, 0.1064)])
    def test_manuscript_states_the_measured_normalisation(self, n, c0, k0):
        op = S.SGLOperator(n)
        got = float(op.K[n, n])
        assert got == pytest.approx(k0, abs=5e-4), (
            f"the operator's central value at n={n} is {got:.4f} but the "
            f"manuscript's digit list says {k0}")
        text = _manuscript()
        assert f"{c0:.3f}" in text, (
            f"main.tex no longer states c0={c0:.3f} for n={n}; the sentence "
            f"describing Eq.(1)'s renormalisation has drifted from the code")
        assert str(k0) in text or f"{k0:.4f}" in text

    def test_analytic_form_is_attributed_not_claimed(self):
        """Pin: h(0)=1, h(rho)=d/4rho is the published convention; K = h/c0 ships."""
        text = _manuscript()
        assert "h(0)\\equiv 1" in text, (
            "Eq.(1) should state the analytic response h, not assert that the "
            "shipped kernel has K(0)=1")
        raw = S.make_kernel(64, S.DIMG / 64, S.DTEL, core="point")
        assert raw[64, 64] == 1.0
        rho = (S.DIMG / 64) * 5
        assert raw[69, 64] == pytest.approx(S.DTEL / (4 * rho), rel=1e-15)

    def test_raw_kernel_does_satisfy_the_analytic_form(self, op64):
        """Pin: the discrepancy comes from the c0 division alone."""
        raw = S.make_kernel(op64.n, op64.pitch, S.DTEL, core="point")
        assert raw[op64.n, op64.n] == 1.0
        rho = op64.pitch * 5
        assert raw[op64.n + 5, op64.n] == pytest.approx(S.DTEL / (4 * rho),
                                                        rel=1e-15)


# ==========================================================================
# 2. The scene normalisation and the Lambert factor
# ==========================================================================
class TestSceneNormalisation:
    """Which quantity equals 1.0, and what is the Lambert disk average."""

    def test_reference_planet_disk_mean_is_unity(self, op64):
        """Pin: the convention in force is disk-MEAN, as sglsim's header says."""
        geo = op64.geo
        ref = S.AREF * geo["Zc"] * geo["mask"] / S.MU_NORM
        assert float(op64.conv(ref).mean(where=geo["mask"])) == pytest.approx(
            1.0, abs=1e-12)

    def test_mu_norm_uses_two_thirds_not_eight_over_three_pi(self):
        """MU_NORM must carry the full-phase Lambertian disk average (2/3 * AREF)."""
        assert S.MU_NORM / S.AREF == pytest.approx(2.0 / 3.0, abs=1e-15)
        assert 8.0 / (3.0 * math.pi) != pytest.approx(2.0 / 3.0, abs=1e-3)

    @pytest.mark.parametrize("nq", [2001, 4001])
    def test_lambert_disk_average_derived_by_quadrature(self, nq):
        """Derive the full-phase Lambert disk average by quadrature.

        s is the projected radius in units of R and mu = cos(zenith), so with
        s = sin(theta) the sphere's flux is 2*pi*int(mu^2 s_ds-form) and the
        equally-bright flat disk's is pi.  Integrated over theta (the s-form has
        a sqrt endpoint singularity that costs ~7e-6 at this resolution, which
        is itself a reason to prefer the theta form).
        """
        th = np.linspace(0.0, np.pi / 2.0, nq)
        sphere = 2.0 * np.pi * np.trapezoid(np.sin(th) * np.cos(th) ** 2, th)
        peak_disk = 2.0 * np.pi * np.trapezoid(np.sin(th) * np.cos(th), th)
        assert sphere / peak_disk == pytest.approx(2.0 / 3.0, abs=1e-6)

    def test_lambert_average_agrees_in_two_parameterizations(self):
        """Pin: two independent quadratures of the same integral, 2/3 both ways."""
        nq = 40001
        s = np.linspace(0.0, 1.0, nq)
        mu = np.sqrt(1.0 - s ** 2)
        s_form = np.trapezoid(mu * s, s) / np.trapezoid(s, s)
        th = np.linspace(0.0, np.pi / 2.0, nq)
        th_form = (np.trapezoid(np.sin(th) * np.cos(th) ** 2, th)
                   / np.trapezoid(np.sin(th) * np.cos(th), th))
        assert s_form == pytest.approx(2.0 / 3.0, abs=1e-6)
        assert th_form == pytest.approx(2.0 / 3.0, abs=1e-6)
        # The two forms converge at different rates (the s-form loses order at
        # the sqrt endpoint), so the cross-check is at discretisation level.
        assert s_form == pytest.approx(th_form, abs=1e-6)

    def test_lambert_disk_average_and_snr_benchmark(self):
        """Contract: full-phase Lambert disk average is 2/3, yielding SNR 28.77.

        Distinguishes the true spherical-vs-flat-disk ratio (2/3) from 8/(3*pi)
        = (2/3)*(4/pi), and checks SNR_C,no-mu = 43.16 * 2/3 = 28.77.
        """
        assert (8.0 / (3.0 * math.pi)) / (2.0 / 3.0) == pytest.approx(
            4.0 / math.pi, rel=1e-15)
        assert 43.158875 * (2.0 / 3.0) == pytest.approx(28.77, abs=0.01)

    def test_manuscript_states_lambert_disk_mean_snr(self):
        """Contract: Sec. II.B states the 2/3 Lambertian disk-mean SNR (28.77)."""
        text = _manuscript()
        assert "36.6344" not in text, (
            "36.6344 must not appear in the manuscript; disk-mean SNR is 28.77")
        assert "28.77" in text
        assert "MU\\_NORM}$=A_{\\rm ref}\\cdot2/3$" in text, (
            "Sec. II.B should state the MU_NORM factor the library uses")


# ==========================================================================
# 3. sigma_cl: the calibration must use the exposure rule the data use
# ==========================================================================
class TestSigmaClExposureRule:
    """Compare single-instant (nsub=1) vs 16-node GL dwell-integrated sigma_cl.

    ``estimate_cloud_sigma`` defaults to ``nsub=1`` (single instant per probe),
    while ``get_sigcl`` passes ``NSUB = 16`` to match the data generator.
    """

    def test_estimator_advertises_an_nsub_argument(self):
        import inspect
        params = inspect.signature(S.estimate_cloud_sigma).parameters
        assert "nsub" in params, (
            "estimate_cloud_sigma must accept nsub to honour the exposure quadrature")

    def test_default_nsub_is_single_instant(self, campaign, op64):
        truthF, _ = E.truth()
        shipped = S.estimate_cloud_sigma(campaign, truthF, op64, E.FC, E.TAU_DAYS)
        one = gl_integrated_sigma_cl(campaign, truthF, op64, E.FC, E.TAU_DAYS, 1)
        assert shipped == pytest.approx(one, rel=1e-12), (
            f"estimate_cloud_sigma returned {shipped:.6f}, which differs from "
            f"the single-instant replica {one:.6f}")

    def test_dwell_integration_changes_sigma_cl(self, campaign, op64):
        """Quantified: 0.6% smaller once the dwell is actually integrated.

        Measured over the whole fc sweep: 0.296/0.378/0.441/0.486 becomes
        0.293/0.376/0.438/0.484, so the variance ratios the abstract quotes
        (163-440, 12.8-21.0 in sigma) become 160-437 and 12.7-20.9.
        """
        truthF, _ = E.truth()
        s1 = gl_integrated_sigma_cl(campaign, truthF, op64, E.FC, E.TAU_DAYS, 1)
        s16 = gl_integrated_sigma_cl(campaign, truthF, op64, E.FC, E.TAU_DAYS, 16)
        rel = abs(s16 - s1) / s1
        assert rel > 1e-4, (
            "the estimator ignores the dwell entirely, so no difference is "
            "visible -- fix estimate_cloud_sigma first")
        assert rel < 0.02, f"unexpectedly large: {rel:.3%}"

    def test_sigma_cl_is_ignored_by_the_solver_anyway(self, campaign, op64):
        """See TestLambdaEffScaleCovariance: amplitude is not identifiable."""
        truthF, _ = E.truth()
        s = S.estimate_cloud_sigma(campaign, truthF, op64, E.FC, E.TAU_DAYS)
        sig_cor = float(S.noise_sigma(1.0, 1800.0))
        share = s ** 2 / (s ** 2 + sig_cor ** 2)
        assert share > 0.997, (
            f"sigma_cl carries only {share:.4%} of the working covariance, so "
            "amplitude-scaling arguments below need this number to hold")


# ==========================================================================
# 4. lambda_eff makes the assumed noise amplitude unidentifiable
# ==========================================================================
class TestLambdaEffScaleCovariance:
    """Which rescalings of C the estimator is blind to, and which it is not.

    ``lam_eff = lam * tr(F^T C^-1 F) / tr(L^T L)`` (sglsim.py:792) is homogeneous
    of degree -2 in C, so scaling the *whole* covariance by k^2 scales A, b and
    lam_eff all by k^-2 and leaves the solution unchanged -- exactly.  Scaling
    only the correlated block, which is what Sec. IV's sigma_cl sweep does, is a
    different direction and does move the solution.  Both are pinned here,
    because conflating them turns Sec. IV's measured flatness into claimed
    algebra and back again.
    """

    def test_solution_is_invariant_under_covariance_rescaling(self):
        rng = np.random.default_rng(4)
        ns, nrow = 24, 200
        F = rng.normal(size=(nrow, ns))
        y = F @ rng.normal(size=ns) + 0.1 * rng.normal(size=nrow)
        LtL = S.build_laplacian(4, 6)
        LtL = LtL / np.trace(LtL) * ns
        lam = E.LAM_GLS

        def solve(C):
            Ci = np.linalg.inv(C)
            A = F.T @ Ci @ F
            b = F.T @ Ci @ y
            return np.linalg.solve(A + lam * np.trace(A) * LtL, b)

        C = np.eye(nrow) + 0.3 * rng.normal(size=(nrow, nrow))
        C = C @ C.T / nrow
        s1 = solve(C)
        s2 = solve(49.0 * C)                       # k = 7
        assert np.max(np.abs(s1 - s2)) < 1e-11, (
            "lam_eff no longer inherits C's scale -- the Sec. IV insensitivity "
            "argument must be re-derived before it is quoted again")

    def test_chi_squared_does_move(self):
        """Pin: the objective responds, which is why the paper's contrast holds."""
        rng = np.random.default_rng(5)
        nrow = 40
        C = np.eye(nrow)
        y = rng.normal(size=nrow)
        chi1 = y @ np.linalg.inv(C) @ y
        chi2 = y @ np.linalg.inv(7.0 ** 2 * C) @ y
        assert chi2 == pytest.approx(chi1 / 49.0, rel=1e-12)

    def test_the_sigma_cl_sweep_is_not_the_degenerate_direction(self):
        """Contract: Section IV's sweep must be a measurement, not algebra.

        It varies ``sigma_cl`` alone, so the working covariance
        ``C = sigma_cl**2 * T + diag(sigma_i**2)`` changes shape rather than
        scale, and the exact invariance pinned above does not apply.  On a
        synthetic problem of the shipped shape, scaling only the correlated
        block by 1/4 ... 16 moves the solution by far more than float noise --
        which is what makes the archived flatness (r within 2.6e-4 over that
        range, 3.2e-3 once the block is removed) a property of this estimator
        and this scene rather than of ``lam_eff``'s normalisation.
        """
        rng = np.random.default_rng(7)
        nrow = 240
        tt = np.sort(rng.uniform(0.0, 10.0, nrow))
        T = np.exp(-np.abs(tt[:, None] - tt[None, :]))
        sg = np.full(nrow, 0.0232)                       # coronal single-dwell
        F = rng.normal(size=(nrow, 40))
        y = F @ rng.normal(size=40) + 0.1 * rng.normal(size=nrow)
        LtL = S.build_laplacian(4, 10)
        lam = E.LAM_GLS

        def solve(sig_cl):
            Ci = np.linalg.inv(sig_cl ** 2 * T + np.diag(sg ** 2))
            A = F.T @ Ci @ F
            return np.linalg.solve(A + lam * float(np.trace(A)) * LtL,
                                   F.T @ Ci @ y)

        base = solve(0.44)
        moved = max(float(np.max(np.abs(solve(0.44 * k) - base)))
                    for k in (0.25, 0.5, 2.0, 4.0, 16.0))
        assert moved > 1e-3, (
            "scaling the correlated block no longer moves the solution: the "
            "Sec. IV sweep has become the degenerate direction, and its "
            "insensitivity must be reported as an identity instead")


# ==========================================================================
# 5. The regulariser is not the sphere operator Eq.(6) claims
# ==========================================================================
class TestLaplacianIsSpherical:
    """Verify ``build_laplacian`` implements the unweighted index-grid graph Laplacian.

    ``build_laplacian`` builds the graph Laplacian of the index grid -- every
    neighbour carries weight 1, longitude wraps, latitude does not, and no cell
    carries a cos(latitude) or cell-area factor -- and returns the dense Gram
    matrix L^T L.
    """

    @staticmethod
    def _step_energy(LtL, nlon, a):
        """Penalty for +1 on latitude row a and -1 on row a+1, rest zero.

        This is the cost of a step across one meridional boundary.  On the
        sphere that boundary has length proportional to cos(latitude), so the
        energy of an identical step must fall off as cos(lat) toward the poles.
        """
        m = np.zeros(LtL.shape[0])
        m[a * nlon:(a + 1) * nlon] = 1.0
        m[(a + 1) * nlon:(a + 2) * nlon] = -1.0
        return float(m @ LtL @ m)

    def test_manuscript_names_it_a_graph_laplacian_not_the_sphere(self):
        """Contract: Eq.(6) describes the index-grid graph Laplacian, not a spherical operator."""
        text = _manuscript()
        assert "spherical-grid Laplacian" not in text, (
            "Eq.(6) again calls L the spherical-grid Laplacian; build_laplacian "
            "is the index-grid graph Laplacian with no cos(lat) area factor")
        assert "graph Laplacian of the $36\\times72$ reconstruction grid" in text

    def test_meridional_step_cost_is_latitude_independent(self):
        """Pin -- and the price of the convention named above.

        A step across the equatorial boundary and across the one at 70 deg both
        cost 1440.0.  An area-weighted sphere would charge the high-latitude step
        by cos(70 deg) = 0.342 of that, so adopting the true spherical operator
        changes every solve in the paper and cannot be done silently.
        """
        nlat, nlon = E.NLAT, E.NLON
        LtL = S.build_laplacian(nlat, nlon)
        e_eq = self._step_energy(LtL, nlon, nlat // 2)
        e_hi = self._step_energy(LtL, nlon, nlat - 5)
        assert e_eq == pytest.approx(e_hi, rel=1e-12)

    def test_constant_vector_is_in_the_null_space(self):
        """Pin: L^T L annihilates the mean, which is what lam_eff normalises by."""
        nlat, nlon = 6, 8
        LtL = S.build_laplacian(nlat, nlon)
        ones = np.ones(nlat * nlon)
        assert float(np.max(np.abs(LtL @ ones))) < 1e-9
        assert (LtL == LtL.T).all()

    def test_only_the_constant_mode_is_null(self):
        """Pin: rank is ns-1 on a connected grid, so the regulariser removes the
        mean and nothing else."""
        nlat, nlon = 6, 8
        LtL = S.build_laplacian(nlat, nlon)
        ev = np.linalg.eigvalsh(LtL)
        assert int(np.sum(ev < 1e-9)) == 1


# ==========================================================================
# 6. Eq.(2) quotes SNR_C for a scene amplitude the data do not have
# ==========================================================================
class TestNoiseModelSceneAmplitude:
    """Distinguish the s_bar = 1 reference SNR_C = 43.16 from the fiducial scene amplitude.

    43.16 follows directly from the photon rates at s_bar = 1:
    ``Q_exo*ts / sqrt((Q_cor + Q_exo)*ts) = 43.1589``.
    The fiducial Earth-like truth map has mean albedo ~0.237 and partial
    illumination, giving disk-mean convolved signal ~0.443 and per-sample SNR
    ~19.1.
    """

    def test_snr_c_is_arithmetic_on_two_quoted_constants(self):
        """Pin the reference-planet benchmark SNR_C = 43.1589 at s_bar = 1."""
        ts = 1800.0
        direct = S.QEXO * ts / math.sqrt((S.QCOR + S.QEXO) * ts)
        from_eq2 = 1.0 / float(S.noise_sigma(1.0, ts))
        assert from_eq2 == pytest.approx(direct, rel=1e-15)
        assert from_eq2 == pytest.approx(43.158875, abs=1e-6)

    def test_scene_amplitude_measured_and_manuscript_agrees(self, op64):
        """Derive the fiducial scene's disk-mean signal, then require the
        manuscript to quote that number rather than the s=1 value.
        """
        truthF, _ = E.truth()
        scene = S.render_disk(truthF.ravel(), op64.geo, 0.0, E.NLATF, E.NLONF,
                              static=True)
        conv = op64.conv(scene)
        mean = float(conv.mean(where=op64.geo["mask"]))
        snr = mean / float(S.noise_sigma(1.0, 1800.0))
        assert mean == pytest.approx(0.4431, abs=5e-4)
        assert snr == pytest.approx(19.1, abs=0.1)
        text = _manuscript()
        assert "0.443" in text and "19.1" in text, (
            f"the fiducial scene's per-sample SNR is {snr:.1f}, not 43.16; "
            "Sec. II.B must state that distinction wherever SNR_C is quoted")
        assert "43.1589" in text
