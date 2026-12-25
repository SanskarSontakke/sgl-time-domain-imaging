"""Unit & regression tests for Phase 1 SGL optical kernel & finite-cell study."""

import json
import pathlib
import sys
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import sglsim as S
import expcommon as E
from ext import optical_kernel_study as OKS

RES = ROOT / "results"


def test_h_circular_pupil_limits_and_continuity():
    assert np.isclose(S.h_circular_pupil(0.0, 1.0), 1.0, atol=1e-12)
    r_edge = 0.5
    h_in = S.h_circular_pupil(r_edge - 1e-7, 1.0)
    h_out = S.h_circular_pupil(r_edge + 1e-7, 1.0)
    assert np.isclose(h_in, 2.0 / np.pi, atol=1e-4)
    assert np.isclose(h_out, 2.0 / np.pi, atol=1e-4)
    # Far field approaches d / (4 * rho)
    rho = 20.913
    assert np.isclose(S.h_circular_pupil(rho, 1.0) / (1.0 / (4.0 * rho)), 1.0, atol=5e-4)


def test_pupil_cell_symmetry_positivity_and_normalization():
    K = S.make_kernel(32, S.DIMG / 32.0, S.DTEL, core="pupil_cell")
    assert np.all(K >= 0.0)
    Ksub = K[1:, 1:]
    assert np.allclose(Ksub, np.flipud(Ksub), atol=1e-12)
    assert np.allclose(Ksub, np.fliplr(Ksub), atol=1e-12)
    assert np.allclose(Ksub, Ksub.T, atol=1e-12)
    op = S.SGLOperator(32, pitch=S.DIMG / 32.0, d=S.DTEL, core="pupil_cell")
    ref = S.AREF * op.geo["Zc"] * op.geo["mask"] / S.MU_NORM
    assert np.isclose(op.conv(ref).mean(where=op.geo["mask"]), 1.0, atol=1e-12)
    # Central cell weight much smaller than unphysical point spike
    op_pt = S.SGLOperator(32, pitch=S.DIMG / 32.0, d=S.DTEL, core="point")
    assert op.K[32, 32] < 0.1 * op_pt.K[32, 32]


def test_duffy_polar_quadrature_exact():
    pitch = S.DIMG / 64.0
    analytic = S.DTEL * np.log(1.0 + np.sqrt(2.0)) / pitch
    duffy = OKS._duffy_central_cell_d4r(pitch, S.DTEL, nq=24)
    assert abs(duffy / analytic - 1.0) < 1e-12


def test_cache_key_isolates_kernel_core():
    camp = E.campaign(ts=1800, mp=16, mode="photons")
    k_pt = E.dat_key(camp, 0.55, 11, core="point")
    k_pc = E.dat_key(camp, 0.55, 11, core="pupil_cell")
    assert k_pt != k_pc
    assert "_core_pupil_cell" in k_pc
    assert "_core_" not in k_pt


def test_optical_kernel_study_archive_if_present():
    jp = RES / "ext_optical_kernel_study.json"
    if not jp.exists():
        return
    d = json.loads(jp.read_text(encoding="utf-8"))
    assert d["midpoint_diag"]["duffy_rel_err"] < 1e-12
    assert d["headline"]["nsub"] == 16
    assert d["grid_convergence"]["256"]["pupil_cell"]["K00_shipped"] < 0.01
    # Ensure cellmean and pupil_cell converge closely at fine grid
    cm256 = d["grid_convergence"]["256"]["cellmean"]["K00_shipped"]
    pc256 = d["grid_convergence"]["256"]["pupil_cell"]["K00_shipped"]
    assert abs(pc256 - cm256) < 5e-4
