"""Unit & regression tests for Phase 2 solar J2/J4 caustic scale (arXiv:2301.07495v3 Eq. 18)."""

import json
import pathlib
import sys
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import sglsim as S
from ext import disk_kernel as DK

RES = ROOT / "results"


def test_eq18_j2_caustic_scale_matches_tt23():
    a2_tt23, a4_tt23, b_m = DK.quadrupole_caustic_scale(
        S.Z, DK.J2_TT23, DK.J4_ABS_TT23, 0.5 * np.pi)
    a2_fid, _, _ = DK.quadrupole_caustic_scale(
        S.Z, DK.J2_FID, DK.J4_ABS_TT23, 0.5 * np.pi)
    # Turyshev & Toth (2023) Eq. (18): 287.39 m for J2=2.25e-7, 281.00 m for J2=2.20e-7
    assert abs(a2_tt23 - 287.39) < 0.25
    assert abs(a2_fid - 281.00) < 0.25
    # Regression guard: never revert to legacy 5.89e-4 m bug
    assert a2_tt23 > 100.0
    assert 5.0 < a4_tt23 < 15.0
    assert 1.0 < b_m / S.RSUN < 1.2


def test_j2_caustic_pole_limit_zero():
    a2_pole, a4_pole, _ = DK.quadrupole_caustic_scale(S.Z, DK.J2_TT23, DK.J4_ABS_TT23, 0.0)
    assert abs(a2_pole) < 1e-12
    assert abs(a4_pole) < 1e-12


def test_disk_kernel_archive_and_fj_monotonicity():
    jp = RES / "ext_disk_kernel.json"
    assert jp.exists()
    d = json.loads(jp.read_text(encoding="utf-8"))
    assert d["headline"]["j2_caustic_eq_tt23_m"] > 280.0
    assert d["headline"]["legacy_bug_factor"] > 4e5
    assert len(d["j2_bound"]["target_caustics"]) >= 5
    # f_J sweep at n=64 must show clear degradation from f_J=0 to f_J=1.0
    sw64 = d["fj_sweep"]["64"]
    r_map = {x["f_J"]: x["r_mean"] for x in sw64}
    assert r_map[0.0] > r_map[0.1] > r_map[1.0]
