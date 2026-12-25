"""Unit & regression tests for Phase 4 SO(2) shift invariance & zero-oracle glint API."""

import inspect
import json
import pathlib
import sys
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import sglsim as S
from paper2 import p2common as P2

RES = ROOT / "results"


def test_eval_map_shift_invariant_exact_roll():
    rng = np.random.default_rng(42)
    truth = rng.uniform(0.05, 0.5, size=(18, 36))
    rolled = np.roll(truth, 7, axis=1)
    ev = S.eval_map_shift_invariant(rolled, truth)
    assert abs(ev["pearson_circ_max"] - 1.0) < 1e-12
    assert abs(ev["nrmse_circ_min"]) < 1e-12
    assert abs(ev["best_dphi_deg"] + 70.0) < 1e-6


def test_blind_glint_recover_has_zero_oracle_parameters():
    sig = inspect.signature(P2.blind_glint_recover)
    forbidden = ("truth", "ocean_mask", "land_mask", "oracle")
    for pname in sig.parameters:
        low = pname.lower()
        for f in forbidden:
            assert f not in low, f"Forbidden oracle parameter '{pname}' in blind_glint_recover"


def test_phase_identifiability_archive_if_present():
    jp = RES / "ext_phase_identifiability.json"
    if not jp.exists():
        return
    d = json.loads(jp.read_text(encoding="utf-8"))
    assert d["so2_check"]["delta_r_circ_max"] < 1e-3
    assert "fc_0.50" in d["matched_budget_c3b"]
    # phi0 shift leaves shift-invariant r_circ_max near baseline even at 90 deg
    p0 = d["phi0_sweep"][0]["r_circ_mean"]
    p90 = d["phi0_sweep"][-1]["r_circ_mean"]
    assert abs(p90 - p0) < 0.05
