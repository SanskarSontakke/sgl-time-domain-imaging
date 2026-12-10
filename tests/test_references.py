"""Reference integrity: entries must be findable, and quotes must be quotations.

Checks the bibliography and in-text citations against curated metadata in
``SOURCES`` (verified against arXiv, ADS, and NASA NIAC records), confirms
quoted phrases match their attributed sources verbatim, and prevents unsupported
or misattributed claims from entering the manuscript. Nothing reaches the
network; every record is self-contained.
"""
import re
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_TOOLS = _ROOT / "tools"
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

PAPER = _ROOT / "paper" / "main.tex"

#: key -> what the source actually is, verified against the source record.
SOURCES = {
    "toth21": dict(
        first_author="Toth",
        venue=r"Phys.\ Rev.\ D, 103, 124038",
        title="Image recovery with the solar gravitational lens"),
    "tt21quad": dict(
        first_author="Turyshev",
        venue=r"Phys.\ Rev.\ D, 103, 064076",
        title="Diffraction of electromagnetic waves by an extended "
              "gravitational lens"),
    "toth25clouds": dict(
        first_author="Toth",
        venue=r"Res.\ Astron.\ Astrophys., 25, 065007",
        title=None),
    "tur26direct": dict(
        first_author="Turyshev",
        venue=r"Phys.\ Rev.\ D, 113, 023034",
        title="Direct High-Resolution Imaging of Earth-Like Exoplanets"),
    "tur26bench": dict(
        first_author="Turyshev",
        venue=r"arXiv:2606.14899",
        title="Direct High-Resolution Imaging of Earth-like Exoplanets with "
              "the Solar Gravitational Lens"),
    "tur26prop": dict(
        first_author="Turyshev",
        venue=r"arXiv:2602.04198",
        title="Propulsion Trades for a 2035-2040 Solar Gravitational Lens "
              "Mission"),
    "cov26": dict(
        first_author="Turyshev",
        venue=r"arXiv:2606.29138",
        title="A Covariance-Aware Framework for Spatially Resolved Exoplanet "
              "Biosignature Inference with the Solar Gravitational Lens"),
    "apple22": dict(
        first_author="Nemanick",
        venue=r"NIAC Phase I",
        title="Atomic Planar Power for Lightweight Exploration (APPLE)"),
}

#: Quotations the manuscript puts in ``...'' and attributes to a key, given as
#: the source's own wording.
QUOTATIONS = {
    "toth25clouds": "a cautious assessment of the practical feasibility",
    "tur26bench": "a full dynamic retrieval pipeline",
}

#: Unsupported or misattributed claims that must not appear in the manuscript.
FORBIDDEN_CLAIMS = {
    "15-visit": "a visits-per-phase-bin count the benchmark never states",
    "15 registered visits": "ditto, in the introduction's summary of the "
                            "benchmark",
    "full spin-resolved dynamic retrieval": "not the source's wording",
    "NIAC Phase II study": "APPLE is a Phase I study (NASA's 2022 Phase I "
                           "selections)",
    "tens to hundreds of kb": "a relay capability attributed to a mission-design "
                              "paper that does not discuss relays",
    "the field agrees": "an appeal to consensus with no attributing citation",
    "recent studies identify": "the same consensus claim, in the abstract",
    "deconvolution library": "tt21quad is a diffraction paper and supplies no "
                             "such library",
}


def _raw():
    return PAPER.read_text(encoding="utf-8")


def _prose():
    """The manuscript with hard line wraps collapsed to single spaces.

    The source is wrapped near 80 columns, so a phrase long enough to cross a
    line break is invisible to a literal substring search.  Phrase-level claims
    are claims about prose, so they are checked against prose rather than against
    a column layout -- which is also why the entry parser below uses _raw().
    """
    return re.sub(r"\s+", " ", _raw())


def _entries():
    """(natbib label, key, body) for every bibitem, whitespace-normalised."""
    return [(m.group(1), m.group(2), " ".join(m.group(3).split()))
            for m in re.finditer(
                r"\\bibitem\[([^\]]*)\]\{([^}]+)\}\n(.*?)\n\n", _raw(), re.S)]


def _entry(key):
    return next((l, b) for l, k, b in _entries() if k == key)


class TestEveryEntryIsFindable:
    """No bare entries: an author, a year, and something to actually look up."""

    def test_curated_table_covers_the_reference_list(self):
        keys = {k for _l, k, _b in _entries()}
        assert len(keys) == 28, (
            "the reference list changed size; SOURCES is curated per entry, so "
            "it has to be reviewed together with the change")
        missing = sorted(set(SOURCES) - keys)
        assert not missing, f"curated keys no longer in the list: {missing}"

    @pytest.mark.parametrize("key", sorted(SOURCES))
    def test_curated_entry_still_states_its_verified_venue(self, key):
        _label, body = _entry(key)
        assert SOURCES[key]["venue"] in body, (
            f"{key}: the entry no longer states {SOURCES[key]['venue']!r}")

    @pytest.mark.parametrize("key", sorted(SOURCES))
    def test_first_author_matches_the_rendered_label(self, key):
        """natbib builds the in-text name from the label, so a reordered author
        list silently attributes a finding to the wrong lead author."""
        label = _entry(key)[0]
        want = SOURCES[key]["first_author"]
        assert label.startswith(want), (
            f"{key}: label {label!r} no longer begins with the source's first "
            f"author {want!r}")

    @pytest.mark.parametrize("key", sorted(SOURCES))
    def test_title_is_on_record_where_one_is_claimed(self, key):
        title = SOURCES[key]["title"]
        if title:
            assert title in _entry(key)[1], f"{key}: the entry lost its title"

    def test_arxiv_only_entries_carry_a_title(self):
        """An eprint with no venue is only findable through its title, so a
        short body there means the entry cannot be resolved by a reader."""
        bare = []
        for _l, k, b in _entries():
            if "arXiv:" not in b or "http" in b:
                continue
            if re.search(r"Rev\.|Astrophys|Nature|Science|MNRAS|Spacecr"
                         r"|Exp\.|Report|study|Phase", b):
                continue        # has a venue of its own besides the preprint
            words = len(re.findall(r"[A-Za-z]{4,}", b))
            if words < 8:
                bare.append((k, words))
        assert not bare, f"arXiv-only entries too short to name the work: {bare}"

    def test_no_entry_is_just_a_name_and_year(self):
        thin = [k for _l, k, b in _entries() if len(b) < 40 and "http" not in b]
        assert not thin, f"entries too thin to resolve: {thin}"


class TestQuotationsAreVerbatim:
    """Anything inside ``...'' must be the source's own words."""

    @pytest.mark.parametrize("key,phrase", sorted(QUOTATIONS.items()))
    def test_quoted_phrase_is_present_and_attributed(self, key, phrase):
        text = _prose()
        quoted = f"``{phrase}''"
        assert quoted in text, (
            f"{key}: {phrase!r} is no longer quoted; if the wording changed, "
            "re-check it against the source before editing this test")
        # Every quotation of a source's words must name that source in the same
        # passage -- not merely somewhere in the paper, and not in the abstract,
        # where there is no room to cite.
        at = [m.start() for m in re.finditer(re.escape(quoted), text)]
        unattributed = []
        for pos in at:
            window = text[max(0, pos - 900):pos + 900]
            if not re.search(r"\\cite[tp]?\*?(?:\[[^\]]*\])?\{[^}]*"
                             + re.escape(key), window):
                unattributed.append(text[max(0, pos - 60):pos + 60])
        assert not unattributed, (
            f"{phrase!r} is quoted {len(at)} time(s) and {len(unattributed)} "
            f"of those do not cite {key} nearby: {unattributed[:2]}")

    def test_no_quotation_spans_more_than_a_sentence(self):
        """A multi-sentence ``quote'' is almost always a paraphrase wearing
        quotation marks."""
        long = [q for q in re.findall(r"``(.+?)''", _prose(), re.S)
                if q.count(". ") > 1]
        assert not long, f"suspiciously long quotations: {long[:2]}"


class TestUnsupportedClaimsAbsent:
    @pytest.mark.parametrize("phrase,why", sorted(FORBIDDEN_CLAIMS.items()))
    def test_phrase_absent(self, phrase, why):
        # Case-insensitive so reworded sentences remain covered.
        assert phrase.lower() not in _prose().lower(), (
            f"unsupported citation claim found ({phrase!r}): {why}")


class TestCitationCommandsAreWellFormed:
    def test_no_citation_with_an_empty_key_list(self):
        bad = re.findall(r"\\cite[a-z]*\*?(?:\[[^\]]*\])?\{\s*\}", _raw())
        assert not bad, f"{len(bad)} citation command(s) with no key"

    def test_every_cited_key_has_an_entry(self):
        text = _raw()
        keys = set(re.findall(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}", text))
        used = set()
        for m in re.finditer(
                r"\\cite[a-z]*\*?(?:\[[^\]]*\]){0,2}\{([^}]*)\}", text):
            used |= {k.strip() for k in m.group(1).split(",") if k.strip()}
        assert used, "no citations parsed -- the test would pass vacuously"
        assert not (used - keys), f"cited without an entry: {sorted(used - keys)}"
