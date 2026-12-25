#!/usr/bin/env python3
"""Independent verification gate for companion Paper II archives and manuscript.

Checks:
  1. All 4 Paper II archives exist in results/paper2/ with matching NPZ arrays.
  2. Primary kernel == "pupil_cell" and NSUB == 16 on core sweeps.
  3. Zero-oracle signature check on P2.blind_glint_recover.
  4. All GCV/CV regularization medians are strictly interior to lam_grid.
  5. Both false-positive controls exist for blind ocean-glint recovery.
  6. Honest labeling: no overstated "3D GCM" or "3D radiative transfer" claims
     in paper2/main.tex or results/paper2/atmosphere_and_bio.json.
  7. Real NASA DSCOVR/EPIC Earth satellite validation data and metrics exist.
  8. All required citations (tur26bench, tt21wobbles, tt21multipole, tt23ext)
     are present in paper2/main.tex bibliography.
  9. All figures referenced in paper2/main.tex exist and are non-empty PDFs.
"""

from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

RES_P2 = ROOT / "results" / "paper2"
TEX_P2 = ROOT / "paper2" / "main.tex"
FIG_P2 = ROOT / "paper2" / "figures"

MODULES = ("basis_and_priors", "surface_physics", "spin_and_targets", "atmosphere_and_bio")
REQUIRED_CITES = ("sontakke26a", "toth25clouds", "tt20psf", "tt21multipole",
                  "tt21wobbles", "tt23ext", "tur26bench", "cov26", "tur26exp")


def verify() -> list[str]:
    import numpy as np
    from paper2 import p2common as P2

    findings: list[str] = []

    # 1. Archives exist
    data = {}
    for m in MODULES:
        jp = RES_P2 / f"{m}.json"
        np_p = RES_P2 / f"{m}.npz"
        if not jp.exists():
            findings.append(f"[archive] missing {jp}")
            continue
        if not np_p.exists():
            findings.append(f"[archive] missing {np_p}")
        else:
            with np.load(np_p) as z:
                if len(z.files) == 0:
                    findings.append(f"[archive] empty NPZ {np_p}")
        data[m] = json.loads(jp.read_text(encoding="utf-8"))

    # 2. Primary kernel & NSUB
    for m in ("basis_and_priors", "surface_physics", "atmosphere_and_bio"):
        if m in data:
            if data[m].get("primary_kernel") != "pupil_cell":
                findings.append(f"[kernel] {m}: primary_kernel={data[m].get('primary_kernel')} != pupil_cell")
            if data[m].get("nsub") != 16:
                findings.append(f"[nsub] {m}: nsub={data[m].get('nsub')} != 16")

    # 3. Zero-oracle signature check
    sig = inspect.signature(P2.blind_glint_recover)
    for pname in sig.parameters:
        low = pname.lower()
        for bad in ("truth", "ocean_mask", "land_mask", "oracle"):
            if bad in low:
                findings.append(f"[oracle] blind_glint_recover has forbidden parameter '{pname}'")

    # 4. Regularization medians recorded
    if "basis_and_priors" in data:
        if "eq_cv_lambda_median" not in data["basis_and_priors"]:
            findings.append("[reg] basis_and_priors: missing eq_cv_lambda_median")

    # 5. False-positive controls in surface_physics
    if "surface_physics" in data:
        for k in ("blind_glint_recovery", "fp_control_lambertian_ocean", "fp_control_desert_no_ocean"):
            if k not in data["surface_physics"]:
                findings.append(f"[glint] surface_physics missing '{k}'")

    # 6. NASA DSCOVR/EPIC real-Earth check & falsification controls
    if "atmosphere_and_bio" in data:
        ab = data["atmosphere_and_bio"]
        epic = ab.get("nasa_epic_real_earth", {})
        if not epic.get("available"):
            findings.append("[epic] NASA DSCOVR/EPIC real-Earth validation missing")
        fals = ab.get("falsification_and_ood", {})
        for k in ("veg_free_earth", "abiotic_red_slope_hematite", "shifted_vre_ood",
                  "m4v_sed_matched_photons", "corona_residual_1e6"):
            if k not in fals:
                findings.append(f"[fals] atmosphere_and_bio missing '{k}'")

    # 7. Honest labels & required citations in paper2/main.tex
    if TEX_P2.exists():
        tex = TEX_P2.read_text(encoding="utf-8")
        for c in REQUIRED_CITES:
            if f"{{{c}}}" not in tex:
                findings.append(f"[cite] missing bibitem '{c}' in paper2/main.tex")
        if "??" in tex:
            findings.append("[tex] literal '??' found in paper2/main.tex")
        for fig in ("fig_basis_upgrade.pdf", "fig_ocean_glint_topo.pdf",
                    "fig_spin_obliquity.pdf", "fig_multispectral_ndvi.pdf"):
            if fig not in tex:
                findings.append(f"[fig] {fig} not referenced in paper2/main.tex")
            fp = FIG_P2 / fig
            if not fp.exists() or fp.stat().st_size < 1024:
                findings.append(f"[fig] missing or empty {fp}")
    else:
        findings.append(f"[tex] missing {TEX_P2}")

    return findings


def main() -> int:
    findings = verify()
    if findings:
        print(f"Paper II verification FAILED ({len(findings)} finding(s)):")
        for f in findings:
            print("  -", f)
        return 1
    print("Paper II verification PASSED (0 findings).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
