"""The cadence law, derived from the per-seed archives and read back into the prose.

Nothing else in the suite verifies this law directly: ``audit.json`` stores
summaries, and the remaining archive checks compare summary consistency rather
than re-deriving every claim from the per-seed checkpoints. Every value here is
recomputed from ``results/parts/cad_<arm>_c<config>_s<seed>.npz`` and its
``cadctl_`` sibling, then matched against the digits the manuscript prints.

Two directions are asserted on purpose.  Structure (monotone, unanimous,
saturating, arm-equivalent) is checked against the archives alone, so it survives
a re-run that moves every digit.  The prose cross-checks pin the printed numbers,
so a re-run that moves a digit cannot land in the PDF unremarked.
"""
import re
from functools import lru_cache

import numpy as np
import pytest

from tests._data import PARTS, PAPER

ARMS = ("photons", "wallclock")
CONFIGS = (0, 1, 2, 3, 4)
N_SEEDS = 6
MP = (4, 8, 16, 32, 64)
# Two-sided Student t critical value for n = 6 paired seeds at p = 0.05.
T_CRIT_N6 = 2.571
# Arm A keeps mp*ts at 8 h; arm B fits the campaign into the wall-clock budget.
ARM_A_TS = (7200.0, 3600.0, 1800.0, 900.0, 450.0)
ARM_B_TS = (7548.8, 3751.9, 1853.4, 904.2, 429.6)


@lru_cache(maxsize=None)
def _cell(arm, cfg, kind="cad"):
    """The six paired seeds of one (arm, config) as (seed id, profiled r)."""
    out = []
    for s in range(N_SEEDS):
        name = (f"cad_{arm}_c{cfg}_s{s}.npz" if kind == "cad"
                else f"cadctl_{arm}_c{cfg}_{kind}_s{s}.npz")
        path = PARTS / name
        assert path.exists(), f"{name} is missing from results/parts"
        with np.load(path, allow_pickle=True) as z:
            key = "profiled_pearson" if kind == "cad" else "pearson"
            out.append((int(z["seed"]), float(z[key]), int(z["mp"]),
                        float(z["ts"])))
    return out


@lru_cache(maxsize=None)
def _r(arm, cfg, kind="cad"):
    return np.array([seed_r[1] for seed_r in _cell(arm, cfg, kind)])


def _flat():
    """main.tex, comments dropped and whitespace flattened to single spaces."""
    text = (PAPER / "main.tex").read_text(encoding="utf-8")
    return re.sub(r"\s+", " ", re.sub(r"(?<!\\)%.*", "", text, flags=re.M))


def _printed(pattern, what):
    """Every captured number of one unique sentence, with its print tolerance.

    The tolerance is half of the last decimal the sentence actually shows, so
    ``0.16`` may differ from the seeds by up to 0.005 while ``0.008`` may not
    differ by more than 0.0005 -- rounding is not the same licence at both
    precisions.  A pattern that stops matching is a failure, not a skip: it
    means the prose was reworded and the gate that ties it to the archives went
    stale with it.
    """
    match = re.search(pattern, _flat())
    assert match, (
        f"the manuscript no longer prints {what!r} in the form this gate reads "
        f"({pattern!r}); update the sentence and this test together")
    out = []
    for g in match.groups():
        digits = len(g.split(".")[1]) if "." in g else 0
        out.append((float(g.replace("+", "")), 0.5 * 10.0 ** -digits))
    return out


def _same(printed, derived, what):
    for (value, tol), d in zip(printed, derived):
        assert abs(value - d) <= tol, (
            f"{what}: the manuscript prints {value} (+-{tol}) but the six "
            f"paired seeds give {d:.6f}")


# --------------------------------------------------------------------------
# shape: the pairing the law's statistics depend on
# --------------------------------------------------------------------------
class TestCadenceArchivesHaveTheClaimedShape:
    """'Six paired seeds' is a claim about the archives, not a figure of speech."""

    def test_every_config_has_the_same_six_seed_ids(self):
        for arm in ARMS:
            ids = [sorted(s for s, *_ in _cell(arm, cfg)) for cfg in CONFIGS]
            assert all(x == ids[0] for x in ids), (
                f"{arm}: the cadence sweep is not paired seed-for-seed: {ids}")
            assert len(ids[0]) == N_SEEDS, f"{arm}: expected {N_SEEDS} seeds"

    def test_visit_count_and_dwell_follow_the_declared_ledgers(self):
        for arm, expected in zip(ARMS, (ARM_A_TS, ARM_B_TS)):
            for cfg in CONFIGS:
                _s, _r, mp, ts = _cell(arm, cfg)[0]
                assert mp == MP[cfg], f"{arm} c{cfg}: mp={mp}, expected {MP[cfg]}"
                assert abs(ts - expected[cfg]) < 0.25, (
                    f"{arm} c{cfg}: ts={ts} disagrees with the ledger's "
                    f"{expected[cfg]} s")
            if arm == "photons":
                for cfg in CONFIGS:
                    _s, _r, mp, ts = _cell(arm, cfg)[0]
                    assert abs(mp * ts - 8 * 3600) < 1.0, (
                        f"arm A must hold 8 h of photons per raster position, "
                        f"got {mp * ts / 3600:.3f} h at mp={mp}")


# --------------------------------------------------------------------------
# structure: true whatever the next re-run does to the digits
# --------------------------------------------------------------------------
class TestCadenceLawStructure:
    @pytest.mark.parametrize("arm", ARMS)
    def test_r_increases_with_revisit_count(self, arm):
        means = [_r(arm, cfg).mean() for cfg in CONFIGS]
        steps = np.diff(means)
        assert (steps > 0).all(), (
            f"{arm}: the cadence law is not monotone: {np.round(means, 4)}")

    @pytest.mark.parametrize("arm", ARMS)
    def test_every_step_is_unanimous_across_the_paired_seeds(self, arm):
        for cfg in range(1, len(CONFIGS)):
            d = _r(arm, cfg) - _r(arm, cfg - 1)
            assert (d > 0).all(), (
                f"{arm}: mp {MP[cfg - 1]}->{MP[cfg]} is not unanimous, "
                f"{int((d > 0).sum())}/{len(d)} seeds in favour")

    @pytest.mark.parametrize("arm", ARMS)
    def test_the_gain_saturates(self, arm):
        means = [_r(arm, cfg).mean() for cfg in CONFIGS]
        steps = np.diff(means)
        assert steps[-1] < steps[-2], (
            f"{arm}: the last doubling no longer buys less than the previous "
            f"one: {np.round(steps, 4)}")

    def test_last_doubling_buys_less_than_half_the_previous(self):
        """Knife-edge by construction, and reported as such.

        The margin is under two percent of the gap itself, so this is the
        cadence claim most likely to be broken by a re-run rather than by a
        typo.  The message carries both numbers so a failure reads as a
        measurement, not a mystery.
        """
        steps = np.diff([_r("photons", cfg).mean() for cfg in CONFIGS])
        half = steps[-2] / 2.0
        assert steps[-1] < half, (
            f"'the last doubling buys less than half of the previous one' is "
            f"now false: {steps[-1]:.5f} vs half of {steps[-2]:.5f} = "
            f"{half:.5f}, a margin of {half - steps[-1]:.5f}")

    def test_arms_agree_at_matched_revisit_count(self):
        """The two resource ledgers answer different questions and, at matched
        revisit count, barely differ: within one paired SE at three of the five
        counts, within 2.5 at the rest, and significant nowhere."""
        within_one, within_two_fifty, significant = [], [], []
        for cfg in CONFIGS:
            d = _r("photons", cfg) - _r("wallclock", cfg)
            se = d.std(ddof=1) / np.sqrt(len(d))
            t = abs(d.mean()) / se
            within_one.append(t < 1.0)
            within_two_fifty.append(t <= 2.5)
            significant.append(t >= T_CRIT_N6)
        assert sum(within_one) == 3, (
            f"expected exactly three of five counts within one paired SE, got "
            f"{sum(within_one)}")
        assert all(within_two_fifty), "an arm difference exceeds 2.5 paired SE"
        assert not any(significant), (
            f"an arm difference is now significant at n={N_SEEDS} "
            f"(critical |t| = {T_CRIT_N6})")


# --------------------------------------------------------------------------
# the phase grid the aliasing argument rests on
# --------------------------------------------------------------------------
class TestPhaseGridIsCommensurateNotUniform:
    """Passes are uniform in time; in rotational phase they step by 168 or 288 degrees.

    A fixed-observation-time campaign would sample at $360^\\circ/M_p$, whereas
    passes separated by days modulo the 24 h rotation period advance by the
    residual phase step. That arithmetic decides which harmonics are aliased and
    is derived here from the archived pass spacings.
    """

    @staticmethod
    def _spacing():
        import sglsim as S
        from tests._data import load_npz
        led = load_npz("ledger.npz")
        mp = [int(x) for x in np.asarray(led["mp"], int)[:5]]
        sp = np.asarray(led["neff_spacing_d"], float)[0][:5]
        inc = [(float(d) * 86400.0 % S.PROT) / S.PROT * 360.0 for d in sp]
        return mp, sp, inc

    def test_phase_increment_is_168_or_288_not_360_over_mp(self):
        mp, _sp, inc = self._spacing()
        want = {4: 168.0, 8: 288.0, 16: 168.0, 32: 288.0, 64: 168.0}
        for m, theta in zip(mp, inc):
            assert abs(theta - want[m]) < 0.5, (
                f"mp={m}: phase increment {theta:.2f} deg, expected {want[m]} "
                f"from the archived pass spacing")
            assert abs(theta - 360.0 / m) > 20.0, (
                f"mp={m}: phase increment must differ from uniform 360/M_p")

    def test_grids_and_alias_separations_close_as_derived(self):
        """A step of theta degrees confounds harmonics differing by
        360/gcd(theta,360), and the sampled phases close onto that many points."""
        from math import gcd
        mp, _sp, inc = self._spacing()
        sep = {m: 360 // gcd(int(round(t)), 360) for m, t in zip(mp, inc)}
        assert sep == {4: 15, 8: 5, 16: 15, 32: 5, 64: 15}, sep
        # Distinct phases actually sampled: min(M_p, lattice size).
        distinct = {m: min(m, sep[m]) for m in mp}
        assert distinct == {4: 4, 8: 5, 16: 15, 32: 5, 64: 15}, distinct
        # The load-bearing consequence: coverage gets WORSE from mp 16 to 32
        # while the reconstruction gets better, so the cadence gain cannot be
        # phase coverage.  Checked against the seeds, not against the prose.
        assert distinct[32] < distinct[16]
        r16, r32 = (_r("photons", 2).mean(), _r("photons", 3).mean())
        assert r32 > r16, f"r fell with cadence: {r16:.4f} -> {r32:.4f}"

    def test_manuscript_states_the_commensurate_phase_grid(self):
        text = _flat()
        assert "168^\\circ$" in text and "288^\\circ$" in text, (
            "phase increments 168 and 288 deg are missing from manuscript")
        assert "sampling interval is $360^\\circ/M_p$" not in text, (
            "uniform 360/M_p sampling interval appears in manuscript")
        assert "$15$-point" in text and "$5$-point" in text, (
            "the 15-point and 5-point grid sizes are not stated")
        assert "$4,5,15,5,15$" in text, (
            "the distinct-phase sequence $4,5,15,5,15$ is missing")
# --------------------------------------------------------------------------
# prose: the printed digits must be the seeds' digits
# --------------------------------------------------------------------------
class TestCadenceProseMatchesTheSeeds:
    def test_arm_a_endpoints(self):
        derived = [_r("photons", cfg).mean() for cfg in CONFIGS]
        _same(_printed(
            r"In arm A, \$r\$ rises \$([\d.]+)\\to([\d.]+)\$ as \$M_p\$ goes",
            "the arm A cadence endpoints"),
            [derived[0], derived[-1]], "arm A endpoints")
        assert (np.diff(derived) > 0).all(), "arm A is no longer monotone"

    def test_marginal_gaps_and_t_range(self):
        means = [_r("photons", cfg).mean() for cfg in CONFIGS]
        _same(_printed(
            r"marginal gaps \$\+([\d.]+),\+([\d.]+),\+([\d.]+),\+([\d.]+)\$",
            "the four marginal cadence gaps"),
            list(np.diff(means)), "marginal gaps")
        printed = [v for v, _ in _printed(
            r"unanimous across the six paired seeds \(\$t=([\d.]+)\$ to "
            r"\$([\d.]+)\$;", "the step t range")]
        ts = []
        for cfg in range(1, len(CONFIGS)):
            d = _r("photons", cfg) - _r("photons", cfg - 1)
            ts.append(d.mean() / (d.std(ddof=1) / np.sqrt(N_SEEDS)))
        assert abs(min(ts) - printed[0]) <= 0.05, f"smallest step t is {min(ts):.2f}"
        assert abs(max(ts) - printed[1]) <= 0.05, f"largest step t is {max(ts):.2f}"

    def test_cloudy_and_iid_and_cloud_free_curves(self):
        five = r"\$([\d.]+)\$, \$([\d.]+)\$, \$([\d.]+)\$, \$([\d.]+)\$"
        _same(_printed(
            r"against the correlated-OU values \$([\d.]+)\$, " + five,
            "the correlated-OU curve"),
            [_r("photons", cfg).mean() for cfg in CONFIGS],
            "correlated-OU cadence curve")
        _same(_printed(
            r"Per-pass independent weather: \$([\d.]+)\$, " + five,
            "the per-pass-independent control curve"),
            [_r("photons", cfg, "iid").mean() for cfg in CONFIGS],
            "iid control curve")
        _same(_printed(
            r'Cloud-free \$r\$: \$([\d.]+)\\pm[\d.]+\$,'
            r' \$([\d.]+)\\pm[\d.]+\$, and then '
            r'\$([\d.]+)\$, \$([\d.]+)\$, \$([\d.]+)\$',
            "the cloud-free control curve"),
            [_r("photons", cfg, "cf").mean() for cfg in CONFIGS],
            "cloud-free control curve")

    def test_conditioning_split(self):
        rise, first, last = _printed(
            r"the cloud-free curve\s+still rises with \$M_p\$, by \$([\d.]+)\$ "
            r"over.*?it gains \$([\d.]+)\$ in the first doubling .*?and only "
            r"\$([\d.]+)\$ from \$M_p=16\\to64\$",
            "the conditioning-versus-weather split")
        cf = [_r("photons", cfg, "cf").mean() for cfg in CONFIGS]
        for printed, derived, what in (
                (rise, cf[-1] - cf[0], "cloud-free total rise"),
                (first, cf[1] - cf[0], "cloud-free first doubling"),
                (last, cf[-1] - cf[2], "cloud-free 16->64")):
            assert abs(printed[0] - derived) <= printed[1], (
                f"{what}: prose {printed[0]} (+-{printed[1]}), seeds {derived:.6f}")

    def test_arm_b_cloud_free_control_is_close(self):
        """'with arm B within $0.04$ of each' -- the widest arm gap on the
        cloud-free control, not an average."""
        limit, tol = _printed(r"with arm B within \$([\d.]+)\$ of each",
                              "the arm B control tolerance")[0]
        worst = max(abs(_r("photons", cfg, "cf").mean()
                        - _r("wallclock", cfg, "cf").mean())
                    for cfg in CONFIGS)
        assert worst <= limit + tol, (
            f"arm B's cloud-free control is {worst:.4f} from arm A at some "
            f"cadence, above the {limit} the manuscript allows")
