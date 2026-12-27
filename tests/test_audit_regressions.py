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
    """Table 7 r_white and r_B2 columns must match cadence_{photons,wallclock}.npz."""
    tex = PAPER.read_text(encoding="utf-8")
    body = _extract_table_body(tex, "tab:cadence_ablation")
    arms = {
        "A": np.load(RESULTS / "cadence_photons.npz"),
        "B": np.load(RESULTS / "cadence_wallclock.npz"),
    }
    rows = re.findall(
        r"^\s*([AB])\s*&\s*(\d+)\s*&\s*[\d.]+\s*&\s*[\d.]+\s*&\s*(?:\\bfseries\s*)?[\d.]+\s*&"
        r"\s*\$(-?[\d.]+)\\pm[\d.]+\$\s*&\s*\$(-?[\d.]+)\\pm[\d.]+\$\s*&"
        r"\s*\$(-?[\d.]+)\\pm[\d.]+\$\s*&\s*\$(-?[\d.]+)\\pm[\d.]+\$",
        body,
        re.M,
    )
    assert len(rows) == 9, f"expected 9 rows in Table 7, found {len(rows)}"
    for arm, mp_s, r_tdi, r_white, r_b2, r_b1 in rows:
        d = arms[arm]
        idx = int(np.where(d["mp"] == int(mp_s))[0][0])
        assert abs(float(r_tdi) - float(d["r_profiled"][idx].mean())) < 0.002, (arm, mp_s, "tdi")
        assert abs(float(r_white) - float(d["r_white"][idx].mean())) < 0.002, (arm, mp_s, "white")
        assert abs(float(r_b2) - float(d["r_b2"][idx].mean())) < 0.002, (arm, mp_s, "b2")
        assert abs(float(r_b1) - float(d["r_b1"][idx].mean())) < 0.002, (arm, mp_s, "b1")


def test_table6_and_table9_have_no_blank_cells():
    """Table 6 NRMSE and Table 9 SSIM/contrast columns must contain numeric values."""
    tex = PAPER.read_text(encoding="utf-8")

    b6 = _extract_table_body(tex, "tab:ablation")
    rows6 = re.findall(r"^[A-F]:.*?\\\\$", b6, re.M)
    assert len(rows6) == 6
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
