"""Verification test suite for Paper II archives, figures, and manuscript."""

import json
import pathlib
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
RES_P2 = ROOT / "results" / "paper2"
FIG_P2 = ROOT / "paper2" / "figures"
TEX_P2 = ROOT / "paper2" / "main.tex"
PDF_P2 = ROOT / "paper2" / "main.pdf"

MODULES = (
    "basis_and_priors",
    "surface_physics",
    "spin_and_targets",
    "atmosphere_and_bio",
)
FIGURES = (
    "fig_basis_upgrade.pdf",
    "fig_ocean_glint_topo.pdf",
    "fig_spin_obliquity.pdf",
    "fig_multispectral_ndvi.pdf",
)


def _load(name):
    return json.loads((RES_P2 / f"{name}.json").read_text(encoding="utf-8"))


def test_paper2_archives_exist():
    for name in MODULES:
        jpath = RES_P2 / f"{name}.json"
        npath = RES_P2 / f"{name}.npz"
        assert jpath.exists(), f"Missing {jpath}"
        assert npath.exists(), f"Missing {npath}"
        data = np.load(npath)
        assert len(data.files) > 0, f"Empty NPZ archive {npath}"


def test_paper2_basis_and_priors():
    d = _load("basis_and_priors")
    assert d["nullity_equirectangular"] == 288
    assert d["nullity_ylm"] == 0
    assert np.isfinite(d["cond_ylm"]) and d["cond_ylm"] > 1.0
    assert len(d["seeds"]) == 10
    assert d["gcv_selected"]["mean"] > d["ylm_laplace_beltrami"]["mean"]
    assert d["ylm_laplace_beltrami"]["mean"] > d["equirectangular_gls"]["mean"]
    assert d["dispersion_std_debiased_qp"]["mean"] < d["dispersion_std_debiased_eq"]["mean"]
    assert d["track_spatial_cov_disk_se_inflation_pct"] > 0.0


def test_paper2_surface_physics():
    d = _load("surface_physics")
    assert d["glint_excess_peak_signal"] > 0.05
    assert d["cox_munk_glint_aligned"]["mean"] > d["cox_munk_glint_phi15"]["mean"]
    assert d["glint_phase_separation_phi15"]["mean"] > 0.0
    assert d["glint_forward_dchi2_by_phi"]["phi_0"]["mean"] == 0.0
    assert d["glint_forward_dchi2_by_phi"]["phi_-30"]["mean"] > 0.0
    assert d["glint_forward_dchi2_by_phi"]["phi_30"]["mean"] > 0.0


def test_paper2_spin_and_targets():
    d = _load("spin_and_targets")
    kin = d["lissajous_kinematics"]
    assert kin["dv_reduction_factor"] > 50.0
    assert 0.0 < d["continuous_scan"]["mean"] < 1.0
    # Y_lm eliminates Proxima b 3:2 stroboscopic resonance at 4 epochs
    pb_eq4 = d["mdwarf_campaigns"]["proxima_b"]["3:2"]["epochs_4"]["equirect_global"]["mean"]
    pb_ylm4 = d["mdwarf_campaigns"]["proxima_b"]["3:2"]["epochs_4"]["ylm_global"]["mean"]
    assert pb_ylm4 > pb_eq4 + 0.30
    # Sharpness peaks at aligned pole tilt (0 deg) vs 15 deg tilt
    sh0 = d["spin_sharpness_grid"]["th0_ph0"]["sharpness"]["mean"]
    sh15 = d["spin_sharpness_grid"]["th15_ph0"]["sharpness"]["mean"]
    assert sh0 > sh15


def test_paper2_atmosphere_and_bio():
    d = _load("atmosphere_and_bio")
    assert d["bands_um"] == [0.55, 0.65, 0.76, 0.94]
    for fc_key in ("fc_0.55", "fc_0.70"):
        blk = d["fc_sweep"][fc_key]
        assert blk["r_multi_surface"]["mean"] > blk["r_mono_band"]["mean"] + 0.30
        assert blk["auc_veg"]["mean"] > 0.90
    gcm = d["substellar_3d_gcm"]
    assert gcm["multi_irls_ylm"]["mean"] > gcm["scalar_mono"]["mean"] + 0.40
    assert gcm["auc_veg"]["mean"] > 0.85


def test_paper2_figures_and_manuscript():
    for fname in FIGURES:
        fpath = FIG_P2 / fname
        assert fpath.exists() and fpath.stat().st_size > 1024, f"Missing/empty {fpath}"
    assert PDF_P2.exists() and PDF_P2.stat().st_size > 10000
    tex = TEX_P2.read_text(encoding="utf-8")
    assert "??" not in tex
    for fname in FIGURES:
        assert fname in tex, f"Figure {fname} not referenced in paper2/main.tex"
