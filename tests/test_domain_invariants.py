"""Domain invariant tests for physical constants, solver behavior, and archive schema."""
import json
import math
import numpy as np
import pytest

import sglsim as S
from tests._data import load_audit, load_npz, RESULTS


class TestNoiseFloorDwell:
    """Coronal photon noise floor sigma_k = 0.023170 at fiducial dwell t_b = 1800 s."""

    def test_fiducial_value_reproduced_at_1800(self):
        tb = 1800.0
        sigma_k = math.sqrt(S.QCOR / (S.QEXO**2 * tb))
        assert abs(sigma_k - 0.023170) < 1e-5

    def test_fiducial_value_differs_at_7200(self):
        tb = 7200.0
        sigma_k = math.sqrt(S.QCOR / (S.QEXO**2 * tb))
        assert abs(sigma_k - 0.023170) > 0.005


class TestLambdaSweepChi2:
    """Cloudy chi2 varies by > 0.1% (~0.13%) across lambda = 1e-5 to 0.3."""

    def test_chi2_variation(self):
        sw = load_npz("lambda_sweep_f3.npz")
        chi2 = sw["chi2"]  # (10, 12)
        chi2_base = chi2[:, 4]  # lambda=3e-3
        ratio = chi2 / chi2_base[:, None]
        # max deviation over lambda=1e-5 to 0.3 (indices 0..8)
        max_dev = max(abs(ratio[:, :9] - 1.0).max(),
                      abs(ratio[:, :9] - 1.0).min())
        # Variation across lambda=1e-5..0.3 exceeds 0.1% (~0.13%)
        assert max_dev > 0.001, f"max deviation {max_dev} should exceed 0.1%"


class TestCloudFreeRLower:
    """Cloud-free spatial-resolution correlation r(l) reaches minimum ~0.9866 at l=17."""

    def test_minimum_below_099(self):
        res = load_npz("spatial_resolution.npz")
        r_cf_mean = res["r_cf"].mean(axis=0)
        assert r_cf_mean.min() < 0.99
        assert abs(r_cf_mean.min() - 0.9866) < 0.001


class TestLeffNullNotNaN:
    """audit.json stores resolution.l_eff_cf as JSON null rather than NaN."""

    def test_audit_l_eff_cf_null(self):
        audit = load_audit()
        for v in audit["resolution"]["l_eff_cf"]:
            assert v is None


class TestComponentAblationRelDev:
    """Component ablation reldev_diff_F_minus_C matches reldev_F_full_tdi - reldev_C_deflate."""

    def test_reldev_diff_definition(self):
        """reldev_diff_F_minus_C equals reldev_F_full_tdi - reldev_C_deflate."""
        comp = load_npz("component_ablation.npz")
        reldev_F = comp["reldev_F_full_tdi"]
        reldev_C = comp["reldev_C_deflate"]
        reldev_diff = comp["reldev_diff_F_minus_C"]
        np.testing.assert_allclose(reldev_diff, reldev_F - reldev_C, atol=1e-12)

        mean_diff = comp["mean_reldev_diff_F_minus_C"]
        sem_diff = comp["sem_reldev_diff_F_minus_C"]
        assert abs(mean_diff - reldev_diff.mean()) < 1e-12
        assert abs(sem_diff - reldev_diff.std(ddof=1) / np.sqrt(len(reldev_diff))) < 1e-12
