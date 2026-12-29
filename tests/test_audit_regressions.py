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

