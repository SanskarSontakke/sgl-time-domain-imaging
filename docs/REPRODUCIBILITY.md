# Reproducibility Contract & Verification Gates

This document collects the operational CI and verification details moved out of Appendix D of Paper I (`paper/main.tex`) to keep the manuscript concise and focused on the science.

## Entry points

```bash
# Fast tier (minutes): rebuilds fast fixtures in a scratch tree & diffs against shipped results/
python -m reproduce_all --fast --tol 1e-12

# Byte-level drift check against the frozen baseline manifest
python -m reproduce_all --check

# Full verification stack (derived stats, claims ledger, outline, doc numbers, mirrors, PDF rebuild)
bash tools/verify_numbers.sh --with-pdf

# Paper II suite (pupil_cell, NSUB=16, blind glint, EPIC Earth validation)
python -m paper2.run_paper2
python tools/verify_paper2.py
```

## Pinned environment

Reproducing shipped numbers exactly requires the pinned stack in `requirements.txt` (Python 3.12, NumPy 2.5.3, SciPy 1.18.1, Matplotlib 3.11.2, scikit-image 0.26.0, scikit-learn 1.9.1) plus `pytest` and `pyyaml`. Across different BLAS/libm builds, the fast tier agrees to `~4.2e-15` relative, well inside the `--tol 1e-12` CI tolerance.

## Scratch-tree PDF builds

Because pdfTeX embeds a creation date and file ID, building directly inside `paper/` alters PDF bytes and trips the byte-for-byte mirror check (`src/make_app_docs.py --check`). All automated builds copy sources into a temporary scratch directory, strip stale build artifacts, compile with `latexmk -pdf`, and compare page counts and flattened text via `pdftotext` and `tools/manuscript_outline.py --strict-metadata`.

## Paper II Open Earth Satellite Data

Paper II includes an open Earth validation check using 13 public-domain NASA DSCOVR/EPIC vernal-equinox (`2026-03-20`) full-disk frames fetched by `src/paper2/fetch_epic_earth.py` and stored compactly in `results/paper2/earth_epic_20260320.{npz,json}` with per-frame SHA-256 prefixes.
