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
    assert d["primary_kernel"] == "pupil_cell"
    assert d["nsub"] == 16
    assert d["nullity_equirectangular"] == 288
    assert d["nullity_ylm"] == 0
    assert np.isfinite(d["cond_ylm"]) and d["cond_ylm"] > 1.0
    assert len(d["seeds"]) == 10
    assert "all_medians_interior" in d
    assert d["dispersion_std_debiased_qp"]["mean"] < d["dispersion_std_debiased_eq"]["mean"]
    assert d["track_spatial_cov_disk_se_inflation_pct"] > 0.0
    assert len(d["multi_geography"]) == 3


def test_paper2_surface_physics():
    d = _load("surface_physics")
    assert d["primary_kernel"] == "pupil_cell"
    assert d["nsub"] == 16
    assert d["glint_excess_peak_signal"] > 0.02
    assert "blind_glint_recovery" in d
    assert "fp_control_lambertian_ocean" in d
    assert "fp_control_desert_no_ocean" in d
    assert "glint_oracle_upper_bound_dchi2_by_phi" in d
    assert d["blind_glint_recovery"]["dchi2_by_phi"]["phi_0"]["mean"] == 0.0


def test_paper2_spin_and_targets():
    d = _load("spin_and_targets")
    assert d["primary_kernel"] == "pupil_cell"
    kin = d["lissajous_kinematics"]
    assert kin["dv_reduction_factor"] > 20.0
    assert "orbital_tracking_90d" in kin and len(kin["orbital_tracking_90d"]) >= 1
    assert 0.0 < d["continuous_scan"]["mean"] < 1.0
    assert "continuous_scan_legacy_mismatch" in d
    assert "whitened_chi2" in d["spin_sharpness_grid"]["th0_ph0"]
    assert "pearson_circ_max" in d["spin_sharpness_grid"]["th0_ph0"]


def test_paper2_atmosphere_and_bio():
    d = _load("atmosphere_and_bio")
    assert d["primary_kernel"] == "pupil_cell"
    assert d["nsub"] == 16
    assert d["bands_um"] == [0.55, 0.65, 0.76, 0.94]
    assert "substellar_convective_cloud" in d
    assert "substellar_3d_gcm" not in d
    assert "clear_sky_tauq_diagnostic" in d
    fals = d["falsification_and_ood"]
    for k in ("veg_free_earth", "abiotic_red_slope_hematite", "shifted_vre_ood",
              "m4v_sed_matched_photons", "corona_residual_1e6"):
        assert k in fals, f"Missing falsification control {k}"
    assert d["nasa_epic_real_earth"]["available"] is True
    assert d["nasa_epic_real_earth"]["n_frames"] >= 10


def test_paper2_figures_and_manuscript():
    for fname in FIGURES:
        fpath = FIG_P2 / fname
        assert fpath.exists() and fpath.stat().st_size > 1024, f"Missing/empty {fpath}"
    assert PDF_P2.exists() and PDF_P2.stat().st_size > 10000
    tex = TEX_P2.read_text(encoding="utf-8")
    assert "??" not in tex
    for fname in FIGURES:
        assert fname in tex, f"Figure {fname} not referenced in paper2/main.tex"

