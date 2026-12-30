"""Regression tests for concrete SGL.pdf referee-audit fixes."""

import json
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
PAPER = ROOT / "paper" / "main.tex"
FIGS = ROOT / "paper" / "figures"
RESULTS = ROOT / "results"


def _extract_table_body(tex: str, label: str) -> str:
    m = re.search(rf"\\label\{{{re.escape(label)}\}}(.*?)\\end\{{table\*?\}}", tex, re.S)
    assert m, f"table label {label} not found"
    return m.group(1)


def test_table7_matches_cadence_archives():
    """Table 7 schedule and mean±SE columns must match cadence_{photons,wallclock}.npz."""
    tex = PAPER.read_text(encoding="utf-8")
    body = _extract_table_body(tex, "tab:cadence_ablation")
    arms = {
        "A": np.load(RESULTS / "cadence_photons.npz"),
        "B": np.load(RESULTS / "cadence_wallclock.npz"),
    }
    rows = re.findall(
        r"^\s*([AB])\s*&\s*(\d+)\s*&\s*([\d.]+)\s*&\s*([\d.]+)\s*&\s*(?:\\bfseries\s*)?([\d.]+)\s*&"
        r"\s*\$(-?[\d.]+)\\pm([\d.]+)\$\s*&\s*\$(-?[\d.]+)\\pm([\d.]+)\$\s*&"
        r"\s*\$(-?[\d.]+)\\pm([\d.]+)\$\s*&\s*\$(-?[\d.]+)\\pm([\d.]+)\$\s*&"
        r"\s*\$(-?[\d.]+)\\pm([\d.]+)\$",
        body,
        re.M,
    )
    assert len(rows) == 10, f"expected 10 rows in Table 7, found {len(rows)}"
    tol = 0.0006
    for row in rows:
        arm, mp_s, ts_s, eta_s, wall_s = row[:5]
        vals = [float(v) for v in row[5:]]
        d = arms[arm]
        idx = int(np.where(d["mp"] == int(mp_s))[0][0])
        assert abs(float(ts_s) - float(d["ts"][idx])) <= 0.1, (arm, mp_s, "ts")
        assert abs(float(eta_s) - float(d["duty"][idx])) <= 0.001, (arm, mp_s, "duty")
        assert abs(float(wall_s) - float(d["wall"][idx])) <= 0.01, (arm, mp_s, "wall")
        for col_idx, key in enumerate(("r_profiled", "r_white_cv4", "r_white", "r_b2", "r_b1")):
            arr = d[key][idx]
            mean_tex, se_tex = vals[2 * col_idx], vals[2 * col_idx + 1]
            mean_ref = float(arr.mean())
            se_ref = float(arr.std(ddof=1) / np.sqrt(len(arr)))
            assert abs(mean_tex - mean_ref) <= tol, (
                f"{arm} Mp={mp_s} {key} mean: tex={mean_tex} vs ref={mean_ref:.6f}"
            )
            assert abs(se_tex - se_ref) <= tol, (
                f"{arm} Mp={mp_s} {key} se: tex={se_tex} vs ref={se_ref:.6f}"
            )


def test_table6_and_table9_have_no_blank_cells():
    """Table 6 NRMSE and Table 9 SSIM/contrast columns must contain numeric values."""
    tex = PAPER.read_text(encoding="utf-8")

    b6 = _extract_table_body(tex, "tab:ablation")
    rows6 = re.findall(r"^(?:[A-F](?:\$'\$)?|\$\\mathrm\{F\}_\{\\rm fix\}\$):.*?\\\\$", b6, re.M)
    assert len(rows6) == 12, f"expected 12 rows in Table 6, found {len(rows6)}"
    for row in rows6:
        assert "---" not in row, f"blank cell in Table 6 row: {row}"

    b9 = _extract_table_body(tex, "tab:geom")
    rows9 = re.findall(r"^(?:none|pole tilt|phase error).*?\\\\$", b9, re.M)
    assert len(rows9) == 7
    for row in rows9:
        assert "---" not in row, f"blank cell in Table 9 row: {row}"


def test_no_literal_texttt_in_figure_generators_or_pdfs():
    """Matplotlib figure titles/labels must never contain literal \\texttt."""
    for script in ("src/make_figures.py", "src/make_revision_figures.py", "src/targets.py"):
        src = (ROOT / script).read_text(encoding="utf-8")
        assert r"\texttt" not in src, f"literal \\texttt found in {script}"

    import subprocess
    for pdf in sorted(FIGS.glob("*.pdf")):
        txt = subprocess.run(
            ["pdftotext", str(pdf), "-"], capture_output=True, text=True, check=True
        ).stdout
        assert r"\texttt" not in txt, f"literal \\texttt rendered in {pdf.name}"


def test_ephemeris_dimg_expansion_is_linear_in_z():
    """D_img scales linearly with z (not sqrt(z)): check 87.47 d and 90 d drift percentages."""
    h = json.loads((RESULTS / "ext_ephemeris.json").read_text(encoding="utf-8"))["headline"]
    expected_87 = round(100.0 * h["z_drift_87_47d_32_5auyr_au"] / 650.0, 3)
    expected_90 = round(100.0 * h["z_drift_90d_32_5auyr_au"] / 650.0, 3)
    assert abs(h["dimg_expansion_32_5auyr_pct"] - expected_87) <= 0.002
    assert abs(h["dimg_expansion_90d_32_5auyr_pct"] - expected_90) <= 0.002
    assert h["dimg_expansion_32_5auyr_pct"] > 1.1


def test_sec34_and_sec41_cite_same_pupil_cell_sigma_cl():
    """Sections 3.4 and 4.1 must quote the identical primary pupil_cell sigma_cl(fc=0.55)."""
    tex = PAPER.read_text(encoding="utf-8")
    audit = json.loads((RESULTS / "audit.json").read_text(encoding="utf-8"))
    want = f"{audit['clouds']['sigma_cl'][3]:.3f}"
    sec34 = tex.split(r"\label{sec:ledger}")[1].split(r"\section{Reconstruction Methods}")[0]
    sec41 = tex.split(r"\label{sec:tdi}")[1].split(r"\subsection{Nuisance profiling")[0]
    assert want in sec34, f"Sec. 3.4 missing primary pupil_cell sigma_cl(0.55)={want}"
    assert want in sec41, f"Sec. 4.1 missing primary pupil_cell sigma_cl(0.55)={want}"


def test_sec7iv_polar_row_counts_and_sec518_dimg():
    """Verify exact 36x72 polar row counts (144=|lat|>85, 288=|lat|>80) and D_img formula."""
    tex = PAPER.read_text(encoding="utf-8")
    assert r"|\mathrm{lat}|>80^\circ$, $288$ columns" in tex
    assert r"|\mathrm{lat}|>85^\circ$, $144$ columns" in tex
    assert r"D_{\rm img}(\alpha_{\rm pl}/\theta_E)" in tex
    assert r"\Delta_{\rm img}(\alpha_{\rm pl}/\theta_E)" not in tex


def test_table13_and_legacy_compat_offset_documented():
    """Table 13 (255-slot 87.47 d) and legacy_compat (87.33 d) offset must stay explicit."""
    tex = PAPER.read_text(encoding="utf-8")
    lc = json.loads((RESULTS / "legacy_compat.json").read_text(encoding="utf-8"))
    rp = json.loads((RESULTS / "ext_reg_parity.json").read_text(encoding="utf-8"))
    r_rp = rp["sweep_point"]["fc_0.55"]["equirect_graph"]["frozen_3e3"]["r_mean"]
    assert abs(r_rp - 0.3356) < 1e-4
    assert "255-slot" in lc["reg_parity_fc55_pt_frozen_87p33d"]["note"]
    assert "87.33" in tex and "0.3422" in tex and "0.3356" in tex


def test_spatial_cov_neff_se_identity():
    """A1: N_track_eff must satisfy N_sc_on_disk_mean / (1 + se_infl/100)^2 identically."""
    cp = json.loads((RESULTS / "ext_cloud_physics.json").read_text(encoding="utf-8"))
    sc = cp["spatial_cov_summary"]
    lhs = sc["n_eff_track_unified"]
    rhs = sc["n_sc_on_disk_mean"] / (1.0 + sc["se_inflation_pct_unified"] / 100.0) ** 2
    assert abs(lhs - rhs) / lhs < 1e-2, f"identity failed: {lhs} vs {rhs}"
    assert sc["identity_rel_err"] < 1e-12
    assert abs(sc["n_eff_track_from_per_slot_se_mean"] - 1.878) < 0.01


def test_target_uncertainty_draw_spec_and_dual_probabilities():
    """A2: ext_target_uncertainty.json must expose draw_spec and both P(Prox>Ross128) models."""
    tu = json.loads((RESULTS / "ext_target_uncertainty.json").read_text(encoding="utf-8"))
    assert tu["draw_spec"]["msini"]["passed_to_chen_kipping"] is True
    assert tu["draw_spec"]["albedo"]["distribution"] == "Uniform"
    h = tu["headline"]
    assert 0.85 < h["p_proxima_beats_ross128_no_albedo"] < 0.99
    assert 0.55 < h["p_proxima_beats_ross128_full"] < 0.70
    assert h["p_proxima_beats_ross128_no_albedo"] > h["p_proxima_beats_ross128_full"]


def test_targets_kepler_consistency_flags_gj1061d():
    """A3: Kepler III check P^2 = 4 pi^2 a^3 / (G M*) passes within 0.5% except GJ 1061 d."""
    G_SI = 6.67430e-11
    M_SUN_KG = 1.98847e30
    AU_M = 1.495978707e11
    tg = json.loads((RESULTS / "targets.json").read_text(encoding="utf-8"))["targets"]
    flagged = []
    for t in tg:
        a_m = t["a_au"] * AU_M
        p_kep_d = 2.0 * np.pi * np.sqrt(a_m ** 3 / (G_SI * t["m_star_msun"] * M_SUN_KG)) / 86400.0
        rel = abs(p_kep_d - t["P_d"]) / t["P_d"]
        assert abs(t["P_kep_d"] - p_kep_d) < 0.02
        if rel > 0.005:
            assert t["kepler_within_0p5pct"] is False
            flagged.append(t["name"])
        else:
            assert t["kepler_within_0p5pct"] is True
    assert flagged == ["GJ 1061 d"], f"unexpected Kepler-flagged targets: {flagged}"


def test_sail_sigma_tot_exceeds_payload_areal_density():
    """A4: 100 kg on 140x140 m (19600 m^2) is 5.10 g/m^2 payload alone; §6.2 must reflect this."""
    sigma_payload_gm2 = (100.0 * 1e3) / (140.0 * 140.0)
    assert sigma_payload_gm2 > 5.0
    tex = PAPER.read_text(encoding="utf-8")
    sec62 = tex.split(r"\label{sec:sail}")[1].split(r"\section{Discussion")[0]
    assert "5.10" in sec62
    assert r"m_{\rm payload}+m_{\rm sail}" in sec62


def test_ffix_minus_d_pvalue_reproducible_from_archive():
    """C13: p_t=0.052 for F_fix - D must reproduce from stored 10-seed component_ablation.npz."""
    from scipy import stats
    ab = np.load(RESULTS / "component_ablation.npz")
    diff = ab["r_F_fix"] - ab["r_D_profiled_anchor"]
    t_stat, p_val = stats.ttest_rel(ab["r_F_fix"], ab["r_D_profiled_anchor"])
    assert abs(float(p_val) - 0.052) < 0.002, f"unexpected p_t={p_val}"
    assert abs(float(t_stat) - (-2.24)) < 0.05
    assert abs(float(diff.mean()) - (-0.00146)) < 1e-4


def test_b2_variants_archive_and_table4():
    """B9: results/b2_variants.json must reproduce B2 fc=0.70 bias and populate Table 4."""
    d = json.loads((RESULTS / "b2_variants.json").read_text(encoding="utf-8"))["by_fc"]
    assert abs(d["fc_0.70"]["none"]["bias_post_debias_mean"] - 1.185) < 0.005
    assert abs(d["fc_0.70"]["slot_demean"]["bias_post_debias_mean"]) < 0.25
    assert d["fc_0.70"]["slot_demean"]["r_mean"] > d["fc_0.70"]["none"]["r_mean"]
    tex = PAPER.read_text(encoding="utf-8")
    assert "B2 (photo-norm)" in tex and "B2 (slot-demean)" in tex


def test_b6_drift_branch_archive():
    """B6: ext_ephemeris.json:drift_branch must record 10-seed z(t) drift impact."""
    db = json.loads((RESULTS / "ext_ephemeris.json").read_text(encoding="utf-8"))["drift_branch"]
    assert db["n_seeds"] == 10
    assert abs(db["scale_expansion_pct"] - 1.197) < 0.005
    assert abs(db["edge_displacement_pitches"] - 0.383) < 0.005
    assert abs(db["frozen_z_r_mean"] - 0.5252) < 0.001
    assert abs(db["drift_r_mean"] - db["frozen_z_r_mean"] - db["delta_r_mean"]) < 0.001


def test_b7_cov_parity_eq15_archive():
    """B7: ext_reg_parity.json:cov_parity_eq15 must store Mp=16/64 parity and fold corr."""
    cp = json.loads((RESULTS / "ext_reg_parity.json").read_text(encoding="utf-8"))["cov_parity_eq15"]
    for key, n_exp in (("mp_16", 10), ("mp_64", 6)):
        blk = cp[key]
        assert blk["n_seeds"] == n_exp
        assert 0.0 < blk["tau_eq15_eff_days"] < blk["tau_ou_days"]
        assert 0.0 <= blk["fold_cloud_abs_corr_mean"] < 0.5


def test_b8_phase_shift_and_between_chi2_archive():
    """B8: ext_phase_identifiability.json must carry operator-only shift and unreferenced chi2."""
    pi = json.loads((RESULTS / "ext_phase_identifiability.json").read_text(encoding="utf-8"))
    op = pi["operator_only_phase_shift"]
    assert op["dphi_applied_deg"] == 30.0
    assert abs(op["r_raw_mean"] - 0.2336) < 0.002
    assert abs(op["r_circ_mean"] - 0.5302) < 0.002
    bp = pi["between_period_chi2"]
    bt = pi["between_tilt_chi2"]
    assert len(bp) == 5 and bp[-1]["delta_chi2_vs_zero_mean"] > 50.0
    assert len(bt) == 5 and bt[-1]["delta_chi2_vs_zero_mean"] > 10.0


def test_sec514_no_false_within_each_other_claim():
    """Round 2 #1: No 'within X of each other' sentence may understate the archived max-min spread."""
    tex = PAPER.read_text(encoding="utf-8")
    # Ensure §5.14 reports exact deltas vs fiducial and full spread 0.0106
    assert "within $0.006$ of the fiducial" in tex
    assert "full spread $0.0106$" in tex
    assert not re.search(r"within\s+\$?0\.006\$?\s+of\s+each\s+other", tex)
    # Generic guard: Table 11 cloud-free spread must match 0.0106
    t11 = _extract_table_body(tex, "tab:morph")
    r_cf = [float(x) for x in re.findall(r"&\s*\$?(0\.9\d+)\s*\\pm", t11)]
    assert len(r_cf) == 3
    spread = max(r_cf) - min(r_cf)
    assert abs(spread - 0.0106) < 1e-4


def test_sec46_ledger_phase_cadence_includes_overhead():
    """Round 2 #2: §4.6 phase-count math must include 45 s overhead (1845 s slot, 1920 phases)."""
    import math
    b2 = json.loads((RESULTS / "b2_variants.json").read_text(encoding="utf-8"))
    cad = b2["ledger_phase_cadence"]
    assert cad["slot_s"] == cad["ts_s"] + cad["overhead_s"] == 1845
    assert cad["gcd_s"] == math.gcd(cad["slot_s"], cad["prot_s"]) == 45
    assert cad["distinct_phases_mod_prot"] == 1920
    assert abs(cad["phase_step_deg"] - 7.6875) < 1e-4
    assert abs(cad["slots_per_turn"] - 46.83) < 0.01
    tex = PAPER.read_text(encoding="utf-8")
    sec46 = tex.split(r"\label{sec:baselines}")[1].split(r"\section{Results}")[0]
    for tok in ("1845", "7.6875", "46.83", "1920", "zero-overhead"):
        assert tok in sec46, f"§4.6 missing {tok!r}"


def test_b2_photo_norm_bias_amplification_identity():
    """Round 2 #3: B2 post-debias bias must equal apparent_map_offset_mean / (1 - fc) exactly."""
    b2 = json.loads((RESULTS / "b2_variants.json").read_text(encoding="utf-8"))["by_fc"]
    for fc_key, fc in (("fc_0.00", 0.0), ("fc_0.25", 0.25), ("fc_0.40", 0.40),
                       ("fc_0.55", 0.55), ("fc_0.70", 0.70)):
        for mode in ("none", "photometric"):
            row = b2[fc_key][mode]
            pred = row["apparent_map_offset_mean"] / (1.0 - fc)
            assert abs(row["bias_post_debias_mean"] - pred) < 1e-5, (
                f"{fc_key} {mode}: {row['bias_post_debias_mean']} vs {pred}"
            )
            assert abs(row["bias_from_offset_pred"] - row["bias_post_debias_mean"]) < 1e-5
    tex = PAPER.read_text(encoding="utf-8")
    assert "normalization and debiasing artifacts" in tex


def test_eq15_whiteness_and_sec7ii_drift_vs_j2():
    """Round 2 #4: Eq.-15 Mp=16 kernel is numerically white (rho_1 < 1e-12) and §7(ii) separates drift vs J2."""
    lz = np.load(RESULTS / "ledger.npz")
    assert float(lz["neff_pf_rho1"][1, 2]) < 1e-12  # tau=4d, mp=16
    assert float(lz["neff_pf_rho1"][2, 2]) < 1e-12  # tau=8d, mp=16
    cp = json.loads((RESULTS / "ext_reg_parity.json").read_text(encoding="utf-8"))["cov_parity_eq15"]["mp_16"]
    assert abs(cp["r_eq15_mean"] - 0.5105) < 0.001
    tex = PAPER.read_text(encoding="utf-8")
    sec41 = tex.split(r"\label{sec:tdi}")[1].split(r"\subsection{Nuisance profiling")[0]
    assert "conservative fixed-pixel" not in sec41
    sec7 = tex.split(r"\label{sec:discussion}")[1].split(r"\section{Conclusions")[0]
    assert "0.038" in sec7 and "4.3" in sec7 and "does not relax the few-percent" in sec7


def test_sec516_rho1_tau_labels_match_eq15():
    """Round 3 #1: Every printed rho_1 in §5.16 must match Eq. 15 at its stated tau to 3 sig figs."""
    import math
    dt = 256 * (1800 + 45) / 86400.0
    dphi1 = abs(((dt * 354.0 + 180.0) % 360.0) - 180.0)
    expected = {
        tau: float(math.exp(-dt / tau) * math.exp(-0.5 * (dphi1 / 12.0) ** 2 / 2.0))
        for tau in (2, 4, 8)
    }
    cp = json.loads((RESULTS / "ext_reg_parity.json").read_text(encoding="utf-8"))["cov_parity_eq15"]
    assert cp["tau_cloud_fiducial_days"] == 4.0
    for tau in (2, 4, 8):
        got = cp["rho1_eq15"][str(tau)]
        assert abs(got - expected[tau]) / expected[tau] < 1e-12, (tau, got, expected[tau])
    tex = PAPER.read_text(encoding="utf-8")
    sec516 = tex.split(r"\label{sec:lamsens}")[1].split(r"\begin{table}")[0]
    assert r"4.21\times10^{-15}$ at the fiducial $\tau_{\rm cloud}=4$~d" in sec516
    assert r"8.34\times10^{-15}$ at $8$~d" in sec516
    assert r"1.07\times10^{-15}$ at $2$~d" in sec516


def test_sec516_cov_parity_eq15_vs_neg_F_minus_Dp_honest():
    """Round 3 #2: §5.16 must not falsely claim exact equality; report measured 5.26e-5 diff."""
    cp = json.loads((RESULTS / "ext_reg_parity.json").read_text(encoding="utf-8"))["cov_parity_eq15"]["mp_16"]
    assert cp["equals_Dp_tol_1e12"] is False
    assert abs(cp["max_abs_diff_vs_Dp"] - 5.257847e-05) < 1e-7
    assert abs(cp["delta_r_mean_exact"] - (-0.0146324011)) < 1e-8
    assert abs(cp["neg_F_minus_Dp_mean_exact"] - (-0.0146558025)) < 1e-8
    tex = PAPER.read_text(encoding="utf-8")
    sec516 = tex.split(r"\label{sec:lamsens}")[1].split(r"\begin{table}")[0]
    assert "reproduces Row" not in sec516.replace("rather than exactly reproduces Row", "")
    assert "equals $-(\\mathrm{F}-\\mathrm{D}')$" not in sec516
    assert r"5.26\times10^{-5}" in sec516
    assert "0.510524" in sec516 and "0.510501" in sec516


def test_cov_parity_kernel_form_and_white_claim():
    """Round 4: Verify kernel_form='ou_neff_matched', rho1_implemented==exp(-dt/tau_eff) to 1e-12, and white-claim scoping."""
    import math
    rp = json.loads((RESULTS / "ext_reg_parity.json").read_text(encoding="utf-8"))
    cp = rp["cov_parity_eq15_neff_matched"]
    alias = rp["cov_parity_eq15"]
    assert cp["kernel_form"] == "ou_neff_matched"
    assert alias["kernel_form"] == "ou_neff_matched"
    for key, neff_exp in (("mp_16", 15.99), ("mp_64", 56.90)):
        blk = cp[key]
        assert blk["kernel_form"] == "ou_neff_matched"
        assert blk["tau_cloud_used"] == 4.0
        assert blk["neff_pf_target"] == neff_exp
        expected_rho1 = math.exp(-blk["dt_pass_days"] / blk["tau_eff"])
        assert abs(blk["rho1_implemented"] - expected_rho1) < 1e-12, (key, blk["rho1_implemented"], expected_rho1)
        assert blk["rho1_eq15_literal"] < 1e-10
    tex = PAPER.read_text(encoding="utf-8")
    sec516 = tex.split(r"\label{sec:lamsens}")[1].split(r"\begin{table}")[0]
    assert "cov\\_parity\\_eq15\\_neff\\_matched" in sec516
    assert "ou\\_neff\\_matched" in sec516
    # Ensure 'numerically white' is attached to literal Eq. 15 (rho_1 < 1e-10), not to ou_neff_matched
    assert "(a)~literal Eq.~\\ref{eq:neffpf}" in sec516
    idx_white = sec516.index("numerically white")
    idx_step_b = sec516.index("(b)~the parity arm actually implements")
    assert idx_white < idx_step_b
    assert r"3.33\times10^{-4}" in sec516[idx_step_b:]
    assert r"5.97\times10^{-2}" in sec516[idx_step_b:]






