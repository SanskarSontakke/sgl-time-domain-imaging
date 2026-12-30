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

## Paper I Audit Repair Changelog

No validated spine number was changed; `results/legacy_compat.json` remains frozen.

| Item | Archive Key | Old -> New |
| --- | --- | --- |
| A1 | `ext_cloud_physics.json:spatial_cov_summary` | Per-slot means `191.9%` / `1.57` (Jensen mismatch; `191.9%` implies `1.88` at `N_sc=16`) -> unified `195.3%` / `1.569` on `N_sc_on_disk_mean=13.678` (identity exact to `1.42e-16`) |
| A2 | `ext_target_uncertainty.json:{draw_spec,headline}` | Scalar `msini` bug, single `P(Prox>Ross128)=0.622` -> `msini_draws` passed to Chen & Kipping; `draw_spec` exposed; `no_albedo=0.916`, `full=0.618` |
| A3 | `targets.json:targets[*].{P_kep_d,kepler_within_0p5pct,dv90_face_on_from_mstar_kms}` | No eccentricity or Kepler check -> `e` column added, Table 15 regenerated; GJ 1061 d flagged (`13.23 d` vs `13.03 d`, `+1.54%`; `dv 1.63` vs `1.68 km/s`) |
| A4 | `paper/main.tex` §6.2 | `2.3–4.9 g/m²` on `140×140 m` (`100 kg`) -> explicit `sigma_tot=(m_payload+m_sail)/A`; `5.10 g/m²` payload alone on `19,600 m²`, `~158×158 m` for `4.9 g/m²` with `22 kg` sail |
| A5 | `src/expcommon.py` | `48 distinct sample phases` -> `7.6875 deg`, `46.83 slots/turn` at `1845 s` slot (`48` only in zero-overhead `1800 s` limit) |
| B6 | `ext_ephemeris.json:drift_branch` | Absent -> 10-seed `z(t)` drift (`7.78 AU`, `1.197%`, `0.383 px` edge): `r = 0.5252 -> 0.5214` (`Δr = -0.0038 ± 0.0006`) |
| B7 | `ext_reg_parity.json:cov_parity_eq15` | Absent -> `Mp=16` (`n=10`): `OU=0.5252 vs Eq15=0.5105` (`Δr=-0.0146±0.0042`, `τ_eff=0.683 d`, `|fold corr|=0.1308`); `Mp=64` (`n=6`): `0.5189 vs 0.4933` (`Δr=-0.0256±0.0503`, `τ_eff=0.520 d`, `|fold corr|=0.2078`) |
| B8 | `ext_phase_identifiability.json:{operator_only_phase_shift,between_period_chi2,between_tilt_chi2}` | Absent -> `+30°` op-only `r_raw=0.2336`, `r_circ=0.5302`; between-period `Δχ²=+13.61` (`1e-3`), `+126.50` (`3e-3`); between-tilt `Δχ²=+5.13` (`10°`), `+20.21` (`20°`) |
| B9 | `results/b2_variants.json` | Single B2 row -> added `photo-norm` (`bias +1.027` at `f_c=0.70`) and `slot-demean` (`bias -0.185`, `r=0.1733` at `f_c=0.70`) in Table 4 |
| C10–C20 | `paper/main.tex` | Restricted `0.002` oracle ceiling to `pupil_cell` (`point=0.0045`); pooled SE `0.0335` in §5.13; exact `F_fix-D` `-0.00146±0.00065` (`p_t=0.052`); `163 km` Rayleigh aperture; `~10^3 eps_mach`; `2023a`/`2023b` disambiguation; `16`-craft track spacing; `0.532` (6 seeds) vs `0.4928` (10 seeds); `SO(2)` longitude-registration phrasing; honest `10^-12` / `5-of-709` CI wording in Table 18 |

### Round 2 Residual Fixes

| Item | Archive Key / Location | Old -> New |
| --- | --- | --- |
| R2-1 | `paper/main.tex` §5.14 + `tests/test_audit_regressions.py` + `tools/claims.py` | `"all within 0.006 of each other"` -> `"within 0.006 of the fiducial (supercontinent +0.0058, archipelago -0.0048; full spread 0.0106)"` |
| R2-2 | `results/b2_variants.json:ledger_phase_cadence` + §4.6 | `1800 s` / `48 phases` -> `1845 s` slot (`7.6875°`, `46.83` slots/turn, `gcd(1845,86400)=45 s` -> `1920` distinct phases over `4096` slots); `48` labeled zero-overhead idealization in both occurrences |
| R2-3 | `results/b2_variants.json:by_fc.*.{apparent_map_offset_mean,debias_factor,bias_from_offset_pred}` + §4.6 / §5.2 / Table 4 | Added exact definitions of `B2 (photo-norm)` and `B2 (slot-demean)` + exact bias identity `+0.308153 × 3.3333 = +1.027176` at `f_c=0.70`; explained super-unity artifacts and slot-demean disk-mean loss |
| R2-4 | `paper/main.tex` §4.1 / §5.16 / §7(ii) | Dropped `"conservative"` for Eq. 7; noted `rho_1 = 4.21e-15` (numerically white) at `M_p=16` (`cov_parity_eq15` = Row `D'` = `0.5105`, `Δr = -0.0146 = -(F-D')`); split §7(ii) drift (`-0.0038`) from `f_J=0.05` static-Wiener surrogate (`-0.038`, `4.3%`) |

### Round 3 §5.16 Label & Equality Reconciliation

| Item | Archive Key / Location | Old -> New |
| --- | --- | --- |
| R3-1 | `ext_reg_parity.json:cov_parity_eq15.rho1_eq15` + §5.16 | Mislabelled `(tau=8 d; 1.07e-15 at tau=4 d)` -> archive-derived `4.21e-15` at fiducial `tau_cloud=4 d` (`8.34e-15` at `8 d`; `1.07e-15` at `2 d`) |
| R3-2 | `ext_reg_parity.json:cov_parity_eq15.mp_16` + §5.16 + `tools/claims.py` | `"reproduces Row D' (0.5105) exactly and Δr=-0.0146 equals -(F-D')"` -> measured `r_eq15 = 0.510524` vs `D' = 0.510501` (`delta_eq15 = -0.014632` vs `-(F-D') = -0.014656`; max per-seed diff `5.26e-5`, residual `rho_1 = 3.33e-4` at `tau_eff = 0.683 d`) |

### Round 4 §5.16 Kernel Declaration & Two-Step Causal Clause

| Item | Archive Key / Location | Old -> New |
| --- | --- | --- |
| R4-1 | `ext_reg_parity.json:cov_parity_eq15_neff_matched` (alias `cov_parity_eq15`) + §5.16 | Conflated literal Eq. 15 (`rho_1=4.21e-15`) with implemented OU surrogate (`rho_1=3.33e-4`) -> emitted `kernel_form="ou_neff_matched"`, `tau_cloud_used=4.0`, `tau_eff` (`0.6828`/`0.5203 d`), `rho1_implemented` (`3.33e-4`/`5.97e-2`), `rho1_eq15_literal` (`4.21e-15`/`5.39e-20`), `neff_pf_target` (`15.99`/`56.90`), and rewrote §5.16 as explicit two-step statement |




