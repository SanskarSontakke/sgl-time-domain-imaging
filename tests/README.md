# Test Suite for SGL Time-Domain Imaging

Comprehensive pytest test suite covering the simulation pipeline, physics constants, statistical methods, archive integrity, and LaTeX manuscript consistency.

## Test Modules

| Module | Purpose | Count |
|--------|---------|-------|
| `test_constants.py` | First-principles physics re-derivations (z_min, D_img, kernel, SNR_C, noise floor) | 11 |
| `test_statistics.py` | Paired stats harness, exact sign-test floors, audit.json p-value consistency | 8 |
| `test_quadrature.py` | Gauss-Legendre convergence, equal-spaced 3-node aliasing | 4 |
| `test_kernel.py` | Cellmean kernel formula, degree -1 homogeneity invariance | 4 |
| `test_geometry.py` | Ecliptic latitudes for 6 targets, Chen & Kipping de-inclination, analysis and truth grid sizes | 12 |
| `test_operator_identities.py` | Operator identities derived directly from `sglsim`: Eq.(1) against the renormalised kernel, the Lambert disk average by two independent quadratures, the sigma_cl exposure rule against the data generator, `lam_eff`'s scale covariance, the scene amplitude Eq.(2) assumes, and the regulariser's index-grid graph Laplacian | 26 |
| `test_archive_schema.py` | Method/component labels, clean archive naming, PART_PREFIX | 10 |
| `test_audit_consistency.py` | Profiled vs deflate, component ablation F vs C, cloud-free r(l) min, lambda sweep, l_eff null handling | 8 |
| `test_domain_invariants.py` | Domain invariants for noise-floor dwell, lambda-sweep chi2, cloud-free r(l) lower bound, l_eff null representation, and component ablation relative deviation | 6 |
| `test_pipeline_tools.py` | Pure functions from `tools/array_manifest.py` (`digest`, portable relative manifest), CI LaTeX gate in `tools/check_pdf_build.sh`, verification stack in `tools/verify_numbers.sh`, `npm test` entry points in `web/package.json`, CI three-job split and TeX Live install cap in `.github/workflows/verify.yml`, and shipped README relative link checks | 53 |
| `test_pipeline_live.py` | Slow tier: re-runs the fiducial estimator on the cached dataset and compares against the shipped checkpoints; proves `results/` is read-only, with a cold tree's memoisation rebuild classified apart from a write into the shipped evidence | 20 |
| `test_ledger_resource.py` | Analytic resource-ledger and `N_eff` arithmetic: OU pair weights, Arm A/B photon-vs-wall-clock conservation, dose accounting | 12 |
| `test_latex_integrity.py` | Macro hygiene (`\rev` absent), ref/label integrity, cite keys, Toth (2025) and 2026 citation series, timing error arithmetic, brace/environment balance, byte-level source integrity, generated-table shape, document-mirror freshness, and absence of internal tracker IDs | 40 |
| `test_ext_archives.py` | Contract for the 17 computed extensions in `src/ext/`: every `ext_*.{npz,json}` pair exists, carries a schema, a `provenance` block with tier and argv, headline strings within length limits, and values that agree with the manuscript | 193 |
| `test_optical_kernel_study.py` | Unit and archive contract tests for the 4-rung optical kernel ladder (`pupil_cell` vs `point`, quadrature convergence, Duffy singularity) | 5 |
| `test_disk_kernel_j2.py` | Unit and archive contract tests for $J_2$ oblateness caustic displacement and ring shift | 3 |
| `test_reg_parity.py` | Unit and archive contract tests for basis $\times$ blind-selector regularization parity (`GCV` vs `CV4`) | 3 |
| `test_phase_identifiability.py` | Unit and archive contract tests for $SO(2)$ shift-invariance and matched-budget C3b/C3c comparison | 3 |
| `test_claims_ledger.py` | Provenance of every number the manuscript prints: `tools/claims.py` harvests the printed decimals, `tools/derive_stats.py` reduces the shipped archives to deterministic statistics, and each claim must resolve to an archived value or to an arithmetic relation that is re-evaluated rather than remembered. Includes tamper proofs, so the gate cannot be satisfied by an empty ledger | 140 |
| `test_cadence_law.py` | The cadence law derived from the per-seed checkpoints (`results/parts/cad_*.npz`, `cadctl_*.npz`) rather than read from a summary: seed-for-seed pairing, the 8 h and wall-clock dwell schedules, monotonicity and unanimity of every step, the saturating gain, the matched-revisit equivalence of the two arms -- and then the manuscript's own sentences, parsed out of `main.tex` and re-derived digit by digit with the tolerance set by the decimals it prints, and the rotational phase grid (168/288 degrees, 15-point and 5-point lattices) derived from the archived pass spacings rather than from $360^\circ/M_p$ | 9 |
| `test_manuscript_outline.py` | Structural audit of the document itself, from `main.aux`/`main.log` or from the tracked build record: chapter order and the documented spine, page monotonicity, float numbering, captions, citations and placement, equation numbers, unresolved references, log ceilings, PDF metadata, and the counts the README and the demo app claim, plus the diff between a freshly distilled build record and the tracked one | 92 |
| `test_doc_numbers.py` | Documentation audit: every count the README, this file, Appendix D and the CI workflow state is re-measured from the tree -- pytest collection, an AST walk, `np.load` over `results/`, the ledger and the build record -- with tamper proofs for each claim family, the per-module table audited in both directions, and the workflow checked against its own ceiling, install-step cap, tier and mirror-order comments, where a mirror-order comment counts only if it is an executed ``run:`` step rather than prose | 120 |
| `test_references.py` | Reference integrity against a curated table of the sources themselves: every entry stays findable (verified venue, first author matching the natbib label, a title where an arXiv-only entry has no venue), every ``quoted'' phrase is the source's own wording and cited within the same passage, and unsupported citation claims stay absent | 40 |
| `test_reproduce_entrypoint.py` | `reproduce_all.py` CLI surface: stage registry (8 fast / 70 full), subcommand <-> module mapping, scratch isolation, baseline freeze/check, `--figures`/`--ext` plumbing, and the slow tier's read-only guard -- its cold-rebuild classification driven through the fixture itself, so a guard that cannot fire cannot be trusted | 54 |
| `test_paper2.py` | Verification suite for companion Paper II (`results/paper2/*.{json,npz}`, `paper2/figures/*.pdf`, and `paper2/main.pdf` integrity) | 6 |
| `test_audit_regressions.py` | Referee-audit regression checks: Table 7 vs. cadence archive column consistency, non-empty Table 6 `NRMSE` and Table 9 `SSIM`/`contrast`, absence of literal `\texttt` in figure scripts/PDFs, linear $D_{\rm img}$ radial-drift formula, Sec. 3.4/4.1 `pupil_cell` $\sigma_{\rm cl}$ parity, polar row counts, $D_{\rm img}$ in Sec. 5.18, Table 13 vs. `legacy_compat` offset, `N_eff^track`/SE identity, `target_uncertainty` `draw_spec`, Kepler check (GJ 1061 d), sail areal density, `F_fix - D` `p_t`, B2 variants, B6 drift branch, B7 Eq. 15 parity, B8 phase/chi2, Round 2 checks (within-spread rule, 1845 s ledger cadence, B2 bias amplification identity, Eq. 15 whiteness & §7ii), Round 3 §5.16 checks (`rho_1` tau labels & `5.26e-5` diff vs `D'`), and Round 4 §5.16 `kernel_form` / `ou_neff_matched` check | 23 |
| `test_mission_physics.py` | Regression tests for standalone wave-optical $J_2$, Einstein-ring clearance, jitter MTF/detector, truth-free half-data FRC/$f_{\rm out}$, and extended CV4 archive | 1 |

**Total: 656 test functions, 906 collected checks** (884 in the default fast
tier, 22 marked `slow`).

## Running the Tests

### Full suite
```bash
# run from the repository root
python3 -m pytest tests -q
```

### Exclude slow tests (default CI tier; 884 of 906 checks)
```bash
python3 -m pytest tests -q -m "not slow"
```

### Slow tier only (the 22 end-to-end re-simulation checks)
```bash
python3 -m pytest tests -q -m slow
```

### Verbose output
```bash
python3 -m pytest tests -v
```

### Run specific module
```bash
python3 -m pytest tests/test_constants.py -v
```

## Test Tiers

**Fast (default)**: 884 checks. No simulation is re-run; every value is read
  from a shipped archive, `results/audit.json`, or the manuscript source, or --
  in `test_operator_identities.py` -- recomputed from `sglsim` directly, which is
  the only way to notice an operator that disagrees with the text describing it.
- **Slow (> 5s)**: 22 checks marked `@pytest.mark.slow` — 20 in
  `test_pipeline_live.py`, which re-runs GLS solves against the shipped
  checkpoints and is the tier that catches drift between `src/` and `results/`,
  and 2 in `test_reproduce_entrypoint.py`, which invoke the real
  `reproduce_all` entry point in a scratch directory.

## Configuration

- `pytest.ini`: Defines the `slow` marker and test paths (at repository root)
- `conftest.py`: Adds `src/` and repository root to `sys.path` for imports

## Data Dependencies

Tests read from (but never write to):
- `results/*.npz` (48 shipped archives, 17 of them `ext_*` extension archives)
- `results/*.json` (28 headline files — all 17 `ext_*` archives ship an
  `npz`/`json` pair, plus `audit`, `precision`, `targets`, `kinematics`,
  `core_ablation`, `deflation_diag`, `kernel_convergence`, `uniform_disk`)
- `results/parts/*.npz` (582 checkpoint files)
- `results/cache/` (memoised forward operators and photon streams)
- `paper/main.tex`
- `paper/targets_table.tex`
- `paper/main.pdf` and the `web/public/docs/` mirror (freshness gate)
- `tools/*.py` (verification utilities)

## Runtime Performance

Measured on the four-core / 7 GB reference workstation with the memoised forward
operators present under `results/cache/`:

- **Fast tier** (`-m "not slow"`, 884 checks): ~5 s
- **Slow tier** (`-m slow`, 22 checks): ~120 s
- **Both tiers**: ~3 min

`results/cache/` is 731 MB and is deliberately *not* shipped (`.gitignore`), so on
a fresh clone the slow tier rebuilds it first and costs hours rather than minutes.
The `results_read_only` guard in `test_pipeline_live.py` knows the difference: a
new key under `results/cache/` is reported as a rebuild, while any created,
deleted or modified file anywhere else under `results/` -- or a cache key outside
the four memoisation families -- fails the tier. The fast tier never touches the
cache, which is why CI runs only the fast tier plus `reproduce_all --fast`.

## Notes

- All tests are deterministic (no wall-clock or random dependence)
- `expcommon.paired_stats` uses `nboot=20000`, `seed=42` (bootstrap is seeded)
- Tests use cached objects from `results/cache` where available
- No tests modify `src/`, `results/`, or `paper/` (read-only against repository data)
