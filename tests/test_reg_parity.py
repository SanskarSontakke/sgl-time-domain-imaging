"""Unit & regression tests for Phase 3 exact profiled GCV & regularization parity."""

import json
import pathlib
import sys
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import sglsim as S
from ext import extcommon as X

RES = ROOT / "results"


def test_area_weighted_laplacian_properties():
    L = S.area_weighted_laplacian(12, 24)
    assert np.allclose(L, L.T, atol=1e-10)
    ones = np.ones(12 * 24)
    assert np.max(np.abs(L @ ones)) < 1e-10
    eig_min = np.linalg.eigvalsh(L)[0]
    assert eig_min > -1e-10


def test_exact_gcv_solver_matches_reference():
    rng = np.random.default_rng(7)
    H = rng.standard_normal((160, 48))
    y = rng.standard_normal(160)
    L = S.build_laplacian(6, 8)
    A = H.T @ H
    b = H.T @ y
    y2 = float(y @ y)
    grid = np.logspace(-4, 4, 17)
    l_ref, sc_ref = S.select_lambda_gcv(A, b, y2, L, grid, n_eff_obs=160)
    sp = X.SpectralNormalSolver(A, L)
    l_new, sc_new, _ = sp.select_gcv(b, y2, grid, n_eff_obs=160)
    assert l_new == l_ref
    assert np.allclose(sc_new, sc_ref, rtol=1e-10, atol=1e-12)
    # Exact RSS identity >= 0
    s_hat = sp.solve(b, l_new)
    rss = y2 - 2.0 * float(b @ s_hat) + float(s_hat @ (A @ s_hat))
    rss_direct = float(np.sum((H @ s_hat - y) ** 2))
    assert rss >= 0.0
    assert abs(rss - rss_direct) < 1e-10


def test_reg_parity_archive_if_present():
    jp = RES / "ext_reg_parity.json"
    if not jp.exists():
        return
    d = json.loads(jp.read_text(encoding="utf-8"))
    assert d["headline"]["n_geographies"] >= 3
    h55 = d["sweep_pupil_cell"]["fc_0.55"]
    for b in ("equirect_graph", "equirect_area_lb", "ylm_p2"):
        for s in ("gcv_profiled", "cv4_profiled"):
            assert h55[b][s]["rss_min"] >= 0.0
    # Key finding: pass-blocked CV4 rescues cloudy pupil_cell far above i.i.d. GCV
    assert h55["equirect_graph"]["cv4_profiled"]["r_mean"] > h55["equirect_graph"]["gcv_profiled"]["r_mean"] + 0.25
    # Under matched CV4, physical pupil_cell tracks point within 0.03 at fc=0.55
    pt55 = d["sweep_point"]["fc_0.55"]["equirect_graph"]["cv4_profiled"]["r_mean"]
    pc55 = h55["equirect_graph"]["cv4_profiled"]["r_mean"]
    assert abs(pt55 - pc55) < 0.03
    # Basis parity under oracle/CV4 ceiling
    assert abs(h55["equirect_graph"]["oracle_r"]["r_mean"] - h55["ylm_p2"]["oracle_r"]["r_mean"]) < 0.03

