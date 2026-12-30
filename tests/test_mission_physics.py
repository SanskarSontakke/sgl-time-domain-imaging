"""Regression tests for standalone mission-physics & truth-free diagnostics."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RES_JSON = ROOT / "results" / "mission_physics.json"
RES_NPZ = ROOT / "results" / "mission_physics.npz"


def test_mission_physics_archive_exists_and_valid():
    assert RES_JSON.exists(), "Run python3 src/mission_physics.py first"
    assert RES_NPZ.exists(), "Run python3 src/mission_physics.py first"
    d = json.loads(RES_JSON.read_text(encoding="utf-8"))

    # 1. Wave-optical monopole integral matches J0^2 to machine precision
    wo = d["wave_optical_j2"]
    assert wo["monopole_validation_max_abs_err"] < 1e-12
    assert abs(wo["a2_equatorial_m"] - 287.39) < 0.2
    assert wo["phi2_equatorial_rad"] > 3000.0
    assert wo["beta_sweep"][0]["on_axis_gain_ratio"] == 1.0
    assert wo["beta_sweep"][-1]["on_axis_gain_ratio"] < 1e-3

    # 2. Einstein-ring clearance matches Turyshev (2026b) 6.39 um / 0.524 Airy
    er = d["einstein_ring_clearance"]
    assert abs(er["fiducial_650au_delta_r_um"] - 6.39) < 0.05
    assert abs(er["fiducial_650au_1m_airy_radii"] - 0.524) < 0.005
    z900 = [r for r in er["grid"] if r["z_au"] == 900.0][0]
    assert z900["sep_in_airy_radii"]["d_1m"] > 1.0

    # 3. Detector flat-field conversion & jitter MTF
    ndw = d["navigation_detector_wobble"]
    assert abs(ndw["detector"]["delta_planet_at_ppm"]["1.0_ppm"] - 0.0774) < 0.001
    assert abs(ndw["detector"]["delta_planet_at_ppm"]["0.1_ppm"] - 0.00774) < 0.0001
    n128_4m = [e for e in ndw["jitter_mtf"]["n_128"]["entries"] if e["sigma_rho_m"] == 4.0][0]
    assert 0.45 < n128_4m["T_jit_nyq"] < 0.55

    # 4. Truth-free half-data FRC & f_out
    tf = d["truth_free_and_extended_cv4"]["half_data_truth_free"]
    assert tf["clear_fc00"]["ell_frc50_half_data"] > tf["cloudy_fc55"]["ell_frc50_half_data"]
    assert 0.0 <= tf["clear_fc00"]["f_out_full_map"] <= 1.0
    assert 0.0 <= tf["cloudy_fc55"]["f_out_full_map"] <= 1.0

    # 5. Extended CV4 grid hits interior optima on all 3 fc=0.70 seeds
    fc70 = d["truth_free_and_extended_cv4"]["extended_cv4_grid"]["fc70_seeds_11_13"]
    assert fc70["n_interior_21pt"] == 3

    with np.load(RES_NPZ) as z:
        assert "lam_grid_ext" in z.files
        assert "frc_clear_fc00" in z.files
        assert "frc_cloudy_fc55" in z.files
        assert np.all(np.isfinite(z["lam_grid_ext"]))
