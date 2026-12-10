"""LaTeX integrity tests.

Assert paper/main.tex and paper/targets_table.tex:
- zero \\rev{ and zero \\revflag
- every \\ref/\\eqref/\\pageref target label exists, with no tolerance, and every
  label resolves in the spliced view LaTeX sees (\\input fragments included)
- \\cite keys and \\bibitem entries agree in both directions
- the 2026 author-year letter series is contiguous, fully cited, and renders no
  label twice
- the timing error sentence agrees with its own arithmetic
- brace/environment/math balance of every shipped fragment, and the column
  count of the generated target table
- byte-level source integrity: no TAB, no lone CR, pure ASCII, every command
  name carries its backslash
- the manuscript carries no internal tracker or review IDs
- the demo site's figure PDFs and document mirrors match the paper verbatim
"""
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

import make_app_docs as _make_app_docs
from tests._data import PAPER

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(_ROOT / "tools"))
import claims as _claims                     # noqa: E402


def read_tex(name):
    return (PAPER / name).read_text()


def as_built():
    """main.tex with its ``\\input`` fragments spliced in, comments dropped.

    This is the text LaTeX actually sees -- the same view the numeric ledger
    audits -- so a reference or citation that only exists in a fragment is still
    checked here.
    """
    return re.sub(r"(?<!\\)%.*", "", _claims.raw_manuscript(), flags=re.M)


def strip_comments(text):
    """Drop LaTeX comments, then escaped braces/ampersands, so that the counts
    below see only structural characters."""
    text = re.sub(r"(?<!\\)%.*", "", text, flags=re.M)
    for esc in (r"\{", r"\}", r"\&", r"\%", r"\_"):
        text = text.replace(esc, "")
    return text


class TestNoRevMarkup:
    """Assert zero \\rev{ and zero \\revflag in paper files."""

    def test_no_rev_in_main(self):
        text = read_tex("main.tex")
        assert r"\rev{" not in text, "main.tex still contains \\rev{"
        assert r"\revflag" not in text, "main.tex still contains \\revflag"

    def test_no_rev_in_targets_table(self):
        text = read_tex("targets_table.tex")
        assert r"\rev{" not in text, "targets_table.tex still contains \\rev{"
        assert r"\revflag" not in text, "targets_table.tex still contains \\revflag"


class TestRefLabelIntegrity:
    """Every \\ref/\\eqref/\\pageref target must have a matching \\label (zero tolerance)."""

    def test_refs_have_labels(self):
        text = as_built()
        labels = set(re.findall(r"\\label\{([^}]+)\}", text))
        refs = set(re.findall(r"\\(?:ref|eqref|pageref)\{([^}]+)\}", text))
        assert refs, "no cross-references parsed -- the test would pass vacuously"
        assert labels, "no labels parsed -- the test would pass vacuously"
        missing = refs - labels
        assert not missing, f"dangling cross-references: {sorted(missing)}"


class TestBibliographyKeys:
    """Every cited key must have an entry, and every entry must be cited.

    Covers natbib optional-argument and multi-key forms (e.g.
    ``\\citet*[...][]{a,b}``).
    """

    CITE_RE = re.compile(r"\\cite[a-z]*\*?(?:\[[^\]]*\]){0,2}\{([^}]*)\}")
    ITEM_RE = re.compile(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}")

    def _cited(self, text):
        keys = set()
        for m in self.CITE_RE.finditer(text):
            keys |= {k.strip() for k in m.group(1).split(",") if k.strip()}
        return keys

    def test_cite_keys_in_bibliography(self):
        text = as_built()
        bibkeys = set(self.ITEM_RE.findall(text))
        cited = self._cited(text)
        assert cited, "no citation keys parsed -- the test would pass vacuously"
        assert bibkeys, "no bibitems parsed -- the test would pass vacuously"
        missing = cited - bibkeys
        assert not missing, f"cited keys with no bibitem: {sorted(missing)}"

    def test_no_uncited_bibliography_entries(self):
        """An entry nothing cites is either a leftover or a citation that lost
        its key on the way to the reference list."""
        text = as_built()
        uncited = sorted(set(self.ITEM_RE.findall(text)) - self._cited(text))
        assert not uncited, f"bibliography entries never cited: {uncited}"


class TestToth2025Citation:
    """Toth (2025) bibliography entry must cite RAA 25 065007 (not 'in press')."""

    def test_toth25_not_in_press(self):
        text = read_tex("main.tex")
        # Find the toth25clouds bibitem
        match = re.search(r"\\bibitem.*?toth25clouds.*?\n(.*?)(?=\\bibitem|\Z)",
                          text, re.DOTALL)
        assert match, "toth25clouds bibitem not found"
        entry = match.group(0)
        assert "in press" not in entry.lower(), \
            f"Toth 2025 still says 'in press': {entry[:200]}"
        assert "065007" in entry or "RAA" in entry, \
            f"Toth 2025 should cite RAA 25 065007"


class TestBibliography2026Series:
    """The 2026 author-year letter series must be contiguous, cited, and unambiguous."""

    ITEMS_RE = re.compile(r"\\bibitem\[([^\]]*)\]\{([^}]+)\}")

    def _items(self, text):
        return [(m.group(1), m.group(2)) for m in self.ITEMS_RE.finditer(text)]

    def test_2026_series_is_contiguous(self):
        letters = sorted(m.group(2)
                         for lab, _k in self._items(as_built())
                         for m in [re.search(r"\((\d{4})([a-z])\)", lab)]
                         if m and m.group(1) == "2026")
        assert letters == ["a", "b", "c", "d"], (
            f"the 2026 letter series is {letters}, not a contiguous a--d")

    def test_every_2026_entry_is_cited(self):
        text = as_built()
        keys = {k for lab, k in self._items(text) if "(2026" in lab}
        assert keys, "no 2026 bibitems parsed -- the test would pass vacuously"
        cited = set()
        for m in re.finditer(r"\\cite[a-z]*\*?(?:\[[^\]]*\]){0,2}\{([^}]*)\}", text):
            cited |= {k.strip() for k in m.group(1).split(",") if k.strip()}
        uncited = sorted(keys - cited)
        assert not uncited, f"2026 entries the text never cites: {uncited}"

    def test_no_duplicate_author_year_labels(self):
        """Two entries rendering the same (authors, year) make natbib's labels
        ambiguous, which is how a missing or reused letter hides."""
        labs = [lab for lab, _k in self._items(as_built())]
        assert labs, "no labelled bibitems parsed -- the test would pass vacuously"
        dupes = sorted({l for l in labs if labs.count(l) > 1})
        assert not dupes, f"bibliography renders the same label twice: {dupes}"


class TestTimingErrorSentence:
    """The worst-case timing error must match the stated fraction of the spin period."""

    SENT_RE = re.compile(r"worst case of \$([\d.]+)\$\s*~?s,\s*"
                         r"\$10\^\{-(\d)\}\$ of the spin period")

    def test_timing_worst_case_matches_its_definition(self):
        text = re.sub(r"\s+", " ", as_built())
        hits = self.SENT_RE.findall(text)
        assert len(hits) == 1, (
            f"expected exactly one worst-case timing sentence, found {len(hits)}")
        secs, exponent = float(hits[0][0]), int(hits[0][1])
        assert secs == pytest.approx(86400.0 * 10.0 ** -exponent, rel=1e-9), (
            f"{secs} s is not 1e-{exponent} of an 86400 s spin period")


FRAGMENTS = ["main.tex", "targets_table.tex"]


class TestBraceAndEnvironmentBalance:
    """Structural balance of every shipped .tex fragment.

    ``paper/targets_table.tex`` is emitted by ``src/targets.py``; checking
    brace, environment, and math-delimiter balance catches generator syntax
    errors even without a TeX toolchain.
    """

    @pytest.mark.parametrize("name", FRAGMENTS)
    def test_brace_count_matches(self, name):
        text = strip_comments(read_tex(name))
        assert text.count("{") == text.count("}"), (
            f"{name}: {text.count('{')} openers vs {text.count('}')} closers")

    @pytest.mark.parametrize("name", FRAGMENTS)
    def test_no_closer_without_an_opener(self, name):
        """Balance is necessary but not sufficient: a stray ``}`` in a caption
        is balanced overall only if an opener is also missing, and the depth
        probe catches the ordering either way."""
        text = strip_comments(read_tex(name))
        depth = 0
        for i, ch in enumerate(text):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                assert depth >= 0, (
                    f"{name}: closing brace at offset {i} has no opener; "
                    f"context: {text[max(0, i - 60):i + 20]!r}")
        assert depth == 0, f"{name}: {depth} unclosed groups at end of file"

    @pytest.mark.parametrize("name", FRAGMENTS)
    def test_environments_pair(self, name):
        text = strip_comments(read_tex(name))
        begins = Counter(re.findall(r"\\begin\{([^}]+)\}", text))
        ends = Counter(re.findall(r"\\end\{([^}]+)\}", text))
        diff = {k: (begins[k], ends[k])
                for k in set(begins) | set(ends) if begins[k] != ends[k]}
        assert begins == ends, f"{name}: begin/end mismatch {diff}"

    @pytest.mark.parametrize("name", FRAGMENTS)
    def test_math_delimiters_are_even(self, name):
        text = strip_comments(read_tex(name))
        n = len(re.findall(r"(?<!\\)\$", text))
        assert n % 2 == 0, f"{name}: odd number ({n}) of unescaped $ delimiters"

    def test_inputs_exist(self):
        """Every \\input target must be a file that ships next to main.tex."""
        text = strip_comments(read_tex("main.tex"))
        for frag in re.findall(r"\\input\{([^}]+)\}", text):
            assert (PAPER / f"{frag}.tex").exists(), (
                f"main.tex inputs {frag!r} but paper/{frag}.tex is not shipped")


class TestSourceByteIntegrity:
    """The shipped sources stay plain ASCII with uniform line endings (no TAB or lone CR)."""

    @pytest.mark.parametrize("name", FRAGMENTS)
    def test_no_tabs_and_no_lone_carriage_returns(self, name):
        raw = (PAPER / name).read_bytes()
        tabs = raw.count(b"\t")
        lone_cr = sum(1 for i, ch in enumerate(raw)
                      if ch == 13 and (i + 1 == len(raw) or raw[i + 1] != 10))
        assert tabs == 0, (
            f"{name}: {tabs} TAB byte(s); a TAB inside a macro is a mangled "
            f"escape, not indentation")
        assert lone_cr == 0, f"{name}: {lone_cr} CR outside a CRLF pair"

    @pytest.mark.parametrize("name", FRAGMENTS)
    def test_is_pure_ascii(self, name):
        raw = (PAPER / name).read_bytes()
        bad = sorted({b for b in raw if b > 126})
        assert not bad, f"{name}: non-ASCII bytes {[hex(b) for b in bad]}"

    @pytest.mark.parametrize("name", FRAGMENTS)
    def test_command_names_carry_their_backslash(self, name):
        """An orphaned command name still typesets -- as prose -- so the build
        stays green while the reader sees 'see ref{fig:x}'."""
        text = read_tex(name)
        naked = [text[max(0, m.start() - 40):m.start() + 25]
                 for m in re.finditer(
                     r"\b(ref|eqref|citep|citet|label|caption|emph|textbf|"
                     r"texttt|subsection|section|input|includegraphics|"
                     r"bibliography)\{", text)
                 if text[m.start() - 1] != "\\"]
        assert not naked, f"{name}: macros missing their backslash: {naked[:3]}"


class TestGeneratedTableShape:
    """The generated target table must stay internally consistent."""

    def test_column_count_matches_alignment_spec(self):
        text = read_tex("targets_table.tex")
        spec = re.search(r"\\begin\{tabular\}\{([^}]*)\}", text).group(1)
        ncols = len(re.findall(r"[lcrX]|p\{[^}]*\}", spec))
        assert ncols, f"could not parse tabular spec {spec!r}"
        body = text[text.index("\\begin{tabular}"):text.index("\\end{tabular}")]
        rows = [r for r in re.split(r"\\\\\n", strip_comments(body))
                if r.strip() and "\\citet" in r]
        assert len(rows) >= 5, f"expected the catalogue rows, found {len(rows)}"
        bad = [(r.strip()[:40], r.count("&") + 1) for r in rows
               if r.count("&") != ncols - 1]
        assert not bad, f"rows with != {ncols} columns: {bad}"

    def test_generated_by_marker(self):
        """The table is machine-owned; manual edits are not permitted."""
        assert "Generated by src/targets.py" in read_tex("targets_table.tex")


ROOT = PAPER.parent


class TestDocumentMirrorsAreFresh:
    """Every shipped copy must be byte-identical to the file it mirrors.

    The ``web/public/docs/`` PDF mirror is copied from ``paper/main.pdf`` by
    ``src/make_app_docs.py``, which owns the mapping. Byte equality is checked
    directly against the generator's mirror table.
    """

    MIRRORS = _make_app_docs.MIRRORS

    def test_sources_exist(self):
        for src in self.MIRRORS:
            assert (ROOT / src).exists(), f"{src} is not shipped"

    def test_no_unmirrored_duplicates_in_public_docs(self):
        produced = {m for mirrors in self.MIRRORS.values() for m in mirrors}
        docs_dir = ROOT / "web" / "public" / "docs"
        extra = [p.relative_to(ROOT).as_posix()
                 for p in docs_dir.iterdir()
                 if p.relative_to(ROOT).as_posix() not in produced]
        assert not extra, (f"web/public/docs/ holds copies with no source: {extra}; "
                           "they will go stale silently")

    @pytest.mark.parametrize("mirror", sorted(sum(MIRRORS.values(), [])))
    def test_mirror_is_byte_identical(self, mirror):
        src = next(s for s, ds in self.MIRRORS.items() if mirror in ds)
        assert _make_app_docs.digest(mirror) == _make_app_docs.digest(src), (
            f"{mirror} is not the current build of {src}; "
            f"run python3 src/make_app_docs.py")

    def test_figure_pdf_mirrors_are_byte_identical(self):
        """``src/make_app_figures.py`` copies ``paper/figures/*.pdf`` into the
        demo site verbatim, so a figure regenerated for the paper but not
        re-mirrored leaves the gallery contradicting its own caption -- the
        failure that script was written to end.  Its PNGs are rasterisations
        rather than copies, so only the PDFs are byte-checkable."""
        for pdf in sorted((ROOT / "paper" / "figures").glob("*.pdf")):
            rel = pdf.relative_to(ROOT).as_posix()
            mirror = f"web/public/figures/{pdf.name}"
            assert (ROOT / mirror).exists(), f"{mirror} is missing"
            assert _make_app_docs.digest(mirror) == _make_app_docs.digest(rel), (
                f"{mirror} is not the current build of {rel}; "
                f"run python3 src/make_app_figures.py")


class TestNoRevisionTrackerIds:
    """The manuscript must not contain internal tracker IDs or review phrasing."""

    PATTERNS = [r"referee", r"reviewer", r"\bPart V[IU]+\b", r"\bF-\d\d\b",
                r"\bG-\d\b", r"\bR\d\d\b", r"eq\.~?R", r"minor comment",
                r"major comment"]

    def _body(self):
        return read_tex("main.tex")

    @pytest.mark.parametrize("pattern", PATTERNS)
    def test_pattern_absent(self, pattern):
        body = self._body()
        hits = [m.group(0).replace("\n", " ") for m in
                re.finditer(r".{0,45}" + pattern + r".{0,45}", body, re.I)]
        assert not hits, f"{pattern!r} found in the manuscript: {hits}"
