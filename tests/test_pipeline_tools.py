"""Pipeline writer and tool tests.

Tests pure functions from tools/array_manifest.py (digest and portable
relative manifest), the CI LaTeX build gate in tools/check_pdf_build.sh,
documentation link integrity, the unified proof stack in
tools/verify_numbers.sh, web/package.json test entry points, and CI job
configuration in .github/workflows/verify.yml.
"""
import json
import sys
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from tests._data import TOOLS, RESULTS, ROOT


class TestArrayManifest:
    """Test pure functions from tools/array_manifest.py."""

    def test_digest_deterministic(self):
        sys.path.insert(0, str(TOOLS))
        from array_manifest import digest
        a = np.array([1.0, 2.0, 3.0])
        d1 = digest(a)
        d2 = digest(a)
        assert d1 == d2

    def test_digest_differs_for_different_arrays(self):
        sys.path.insert(0, str(TOOLS))
        from array_manifest import digest
        a = np.array([1.0, 2.0, 3.0])
        b = np.array([1.0, 2.0, 4.0])
        assert digest(a) != digest(b)

    def test_manifest_keys_are_relative_to_the_root(self, tmp_path):
        """A frozen baseline must survive a different checkout path.

        Manifest keys are stored relative to the results root so
        ``reproduce_all --check`` passes identically across machines.
        """
        sys.path.insert(0, str(TOOLS))
        from array_manifest import manifest
        root = tmp_path / "results"
        (root / "parts").mkdir(parents=True)
        np.savez_compressed(root / "a.npz", x=np.arange(4.0))
        np.savez_compressed(root / "parts" / "b.npz", y=np.ones(3))
        (root / "c.json").write_text('{"k": 1}')
        m = manifest(str(root))
        assert sorted(m) == ["a.npz", "c.json", "parts/b.npz"], sorted(m)
        assert not any(k.startswith("/") for k in m)

    def test_check_passes_from_a_copied_tree(self, tmp_path):
        """Write in one directory, check in another: same verdict, no MISSING."""
        import shutil
        sys.path.insert(0, str(TOOLS))
        from array_manifest import compare, manifest
        a = tmp_path / "aaa" / "results"
        a.mkdir(parents=True)
        np.savez_compressed(a / "x.npz", v=np.linspace(0, 1, 7))
        (a / "y.json").write_text('{"n": 7}')
        before = manifest(str(a))
        b = tmp_path / "bbb" / "results"
        shutil.copytree(a, b)
        problems, n = compare(str(b), before, {})
        assert problems == [], problems
        assert n == 2  # one npz array + one json archive

    def test_check_resolves_absolute_manifest_keys(self, tmp_path):
        """Absolute manifest keys resolve against the scanned root."""
        sys.path.insert(0, str(TOOLS))
        from array_manifest import compare, manifest_npz
        root = tmp_path / "results"
        root.mkdir()
        np.savez_compressed(root / "x.npz", v=np.arange(3.0))
        abs_manifest = {str(root / "x.npz"): manifest_npz(root / "x.npz")}
        problems, _ = compare(str(root), abs_manifest, {})
        assert problems == [], problems

    def test_check_reports_a_real_change(self, tmp_path):
        sys.path.insert(0, str(TOOLS))
        from array_manifest import compare, manifest
        a = tmp_path / "results"
        a.mkdir()
        np.savez_compressed(a / "x.npz", v=np.arange(3.0))
        before = manifest(str(a))
        np.savez_compressed(a / "x.npz", v=np.arange(3.0) + 1)
        problems, _ = compare(str(a), before, {})
        assert any("content differs" in p for p in problems), problems


class TestPdfBuildGate:
    """The CI paper gate: tools/check_pdf_build.sh and the job that calls it.

    Verifies that whitespace is flattened before phrase matching (so line-wrapped
    titles match cleanly), that compilation runs in a scratch copy so pdfTeX
    timestamps do not invalidate mirror checksums, and that the retry loop
    forces convergence if latexmk leaves a rerun warning.
    """

    SCRIPT = ROOT / "tools" / "check_pdf_build.sh"
    WORKFLOW = ROOT / ".github" / "workflows" / "verify.yml"

    def test_gate_script_exists_and_parses(self):
        assert self.SCRIPT.is_file(), "tools/check_pdf_build.sh is missing"
        p = subprocess.run(["bash", "-n", str(self.SCRIPT)],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True)
        assert p.returncode == 0, p.stdout

    def test_gate_script_flattens_whitespace_before_grepping(self):
        """The phrase check must run on whitespace-normalised text."""
        body = self.SCRIPT.read_text()
        assert "tr '[:space:]' ' '" in body, "text is not flattened before grep"
        assert 'tr -s \' \'' in body, "runs of whitespace are not squeezed"
        # grepping the raw stream directly misses line-wrapped phrases
        assert not re.search(r"pdftotext[^\n|]*\|\s*grep", body), \
            "raw pdftotext stream piped straight into grep"

    def test_gate_script_compares_page_counts_not_bytes(self):
        """A fresh build is never byte-identical to a shipped PDF."""
        body = self.SCRIPT.read_text()
        assert "sha256sum" not in body and "md5sum" not in body
        assert re.search(r'pdfinfo "\$\(shipped\)"|pdfinfo "\$shipped"', body), \
            "the shipped PDF's length is not measured"
        assert '"$fresh" = "$pages"' in body

    def test_gate_script_forces_a_real_compile(self):
        """latexmk will call a copied PDF up to date and compile nothing."""
        body = self.SCRIPT.read_text()
        assert re.search(r"-name '\*\.pdf'.*?-delete", body, re.S), \
            "the copied PDFs are not deleted, so latexmk may skip the build"
        assert "$build/paper" in body, "the build does not happen in a scratch copy"

    def test_gate_needles_are_present_in_the_shipped_pdf(self):
        """Every phrase the gate greps for must exist in the shipped PDF.

        ``" ".join(raw.split())`` mirrors the ``tr`` pipeline the gate runs,
        since ``pdftotext`` wraps the typeset title across lines.
        """
        pdfs = {"main": ROOT / "paper" / "main.pdf"}
        body = self.SCRIPT.read_text()
        sets = re.findall(r"(\w+)_needles=\((.*?)\)\n", body, re.S)
        assert len(sets) >= 1, sets
        if shutil.which("pdftotext") is None:
            pytest.skip("pdftotext unavailable")
        for job, rhs in sets:
            if job not in pdfs:
                continue
            needles = re.findall(r'"([^"]+)"', rhs)
            assert needles, job + " declares no needles"
            pdf = pdfs[job]
            assert pdf.is_file(), str(pdf) + " is missing"
            raw = subprocess.run(["pdftotext", str(pdf), "-"],
                                 stdout=subprocess.PIPE, text=True).stdout
            flat = " ".join(raw.split())
            assert raw.strip(), str(pdf) + " has no extractable text"
            for needle in needles:
                assert needle in flat, f"{job}: '{needle}' is not in {pdf.name}"

    def test_ci_paper_job_checks_mirrors_before_building(self):
        yaml = pytest.importorskip("yaml")
        spec = yaml.safe_load(self.WORKFLOW.read_text())
        steps = spec["jobs"]["paper"]["steps"]
        runs = [s.get("name", "") + "\n" + str(s.get("run", "")) for s in steps]
        mirror = next(i for i, r in enumerate(runs) if "make_app_docs.py --check" in r)
        build = next(i for i, r in enumerate(runs) if "check_pdf_build.sh" in r)
        assert mirror < build, \
            "the mirror gate must read the untouched checkout, not a rebuilt tree"
        # nothing may compile into the checkout at all
        for s in steps:
            assert "working-directory" not in s, s.get("name")
            run = str(s.get("run", ""))
            assert "latexmk -pdf" not in run, \
                "the job compiles directly in the working tree: " + str(s.get("name"))

    def test_ci_gates_job_gives_the_fast_tier_a_numeric_tolerance(self):
        """Bit-for-bit equality is a property of one BLAS, not of the result.

        Cross-platform BLAS differences at ~1e-15 require ``--tol`` on the CI
        fast-tier reproduction gate.
        """
        yaml = pytest.importorskip("yaml")
        spec = yaml.safe_load(self.WORKFLOW.read_text())
        runs = [str(s.get("run", "")) for s in spec["jobs"]["gates"]["steps"]]
        fast = [r for r in runs if "reproduce_all --fast" in r]
        assert fast, "the gates job no longer runs the fast reproduction tier"
        for r in fast:
            assert "--tol" in r, "CI compares floats for exact equality: " + r


    def test_gate_forces_the_passes_latexmk_skips(self):
        """A log that says "Rerun to get cross-references right" is not done.

        When reflowing prose moves a float, latexmk can declare the target up to
        date while the log still requests another pass. A bounded retry loop
        forces convergence.
        """
        body = self.SCRIPT.read_text()
        assert "latexmk -pdf -g" in body, \
            "the gate never forces the extra pass the log asks for"
        assert re.search(r"for pass in 1 2 3; do", body), \
            "the retry is unbounded, so an unstable document hangs the job"

    def test_gate_refuses_a_document_that_has_not_converged(self):
        body = self.SCRIPT.read_text()
        assert "still asking for another pass" in body, \
            "a one-pass-stale build is allowed to pass the gate"

    def test_gate_and_outline_audit_agree_on_what_a_rerun_is(self):
        """Two tools count the same warning; they must not drift apart."""
        gate = self.SCRIPT.read_text()
        outline = (ROOT / "tools" / "manuscript_outline.py").read_text()
        assert 'grep -q "Rerun to get"' in gate
        assert 'count(r"Rerun to get")' in outline, \
            "the audit changed its pattern and the build gate did not follow"

    def test_the_shipped_record_reports_a_converged_build(self):
        """The artifact the repository advertises must itself be settled."""
        record = json.loads((ROOT / "tools" /
                             "manuscript_build_record.json").read_text())
        assert record["log"]["rerun_warnings"] == 0, \
            "the shipped build asked for a pass it never got"


class TestDocumentationLinks:
    """Every relative link in a shipped README points at an existing target.

    Also checks that no README command instructs a reader to ``cd`` into a
    machine-specific directory path.
    """

    DOCS = ("README.md", "tests/README.md", "src/README.md", "results/README.md",
            "web/README.md")
    LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")

    def _present(self):
        return [(r, (ROOT / r)) for r in self.DOCS if (ROOT / r).exists()]

    def test_shipped_docs_are_found(self):
        assert self._present(), "no README files located -- the test would " \
                                "pass vacuously"

    def test_relative_links_resolve(self):
        broken = []
        for rel, path in self._present():
            for _text, target in self.LINK_RE.findall(
                    path.read_text(encoding="utf-8", errors="replace")):
                target = target.split(" ", 1)[0]
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                if target.startswith("/"):
                    broken.append((rel, target, "absolute"))
                elif not (path.parent / target).resolve().exists():
                    broken.append((rel, target, "missing"))
        assert not broken, f"dead documentation links: {broken[:8]}"

    def test_no_machine_specific_working_directory(self):
        hits = []
        for rel, path in self._present():
            text = path.read_text(encoding="utf-8", errors="replace")
            for m in re.finditer(r"(?m)^\s*(?:cd|python3? -m?)[^\n]*?\s"
                                 r"(/(?!tmp\b|dev\b|usr\b|bin\b|etc\b)\S+)", text):
                hits.append((rel, m.group(1)[:60]))
        assert not hits, (
            f"docs tell a reader to run in a machine-specific path: {hits[:4]}")


class TestVerifyNumbersStack:
    """tools/verify_numbers.sh -- the proof stack as one command.

    Pins the verification layers, strict flags, and scratch-build isolation of
    the unified proof stack, and verifies parity with the CI numbers job.
    """

    SCRIPT = ROOT / "tools" / "verify_numbers.sh"
    WORKFLOW = ROOT / ".github" / "workflows" / "verify.yml"

    def body(self) -> str:
        return self.SCRIPT.read_text()

    def test_it_exists_and_parses(self):
        assert self.SCRIPT.is_file(), "the one-command proof stack is missing"
        p = subprocess.run(["bash", "-n", str(self.SCRIPT)],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True)
        assert p.returncode == 0, p.stdout

    def test_it_is_executable(self):
        """The committed bit, not this platform's opinion about it.

        NTFS has no execute permission and ``core.filemode`` is false in a Windows
        checkout, so ``st_mode`` cannot show the bit here even while the blob is
        tracked 100755 -- and every clone that would run the script is POSIX.
        Asking the index keeps the assertion able to fail on both.
        """
        if self.SCRIPT.stat().st_mode & 0o111:
            return
        rel = self.SCRIPT.relative_to(ROOT).as_posix()
        listed = subprocess.run(["git", "ls-files", "-s", "--", rel],
                                capture_output=True, text=True, cwd=ROOT)
        fields = listed.stdout.split()
        assert fields and fields[0] == "100755", \
            "a gate nobody can run without typing bash is a gate people skip"

    def test_it_reports_a_count_and_fails_on_one(self):
        body = self.body()
        assert '[ "$fails" -eq 0 ] || exit 1' in body, \
            "the script must not end green when a step went red"
        assert 'printf' in body and "passed," in body

    def test_every_proof_layer_is_in_the_stack(self):
        body = self.body()
        for tool, flag in (("tools/derive_stats.py", "--check"),
                           ("tools/claims.py", "--check"),
                           ("tools/claims.py", "--coverage"),
                           ("tools/manuscript_outline.py", ""),
                           ("tools/doc_numbers.py", ""),
                           ("src/make_app_docs.py", "--check")):
            assert tool in body and flag in body, f"{tool} {flag} is not run"

    def test_the_ledger_is_run_strictly_not_loosely(self):
        """``--max-untraceable 0`` is the standard the manuscript claims."""
        body = self.body()
        assert "--max-untraceable 0" in body
        assert re.search(r"--min-claims +\d+", body), \
            "an empty ledger would pass a check with no floor"

    def test_the_suites_that_test_the_tools_are_included(self):
        body = self.body()
        for suite in ("tests/test_claims_ledger.py", "tests/test_manuscript_outline.py",
                      "tests/test_doc_numbers.py"):
            assert suite in body, f"{suite} is not part of the stack"
        assert "--strict-markers" in body and "--strict-config" in body

    def test_it_delegates_the_build_rather_than_compiling(self):
        """Same rule as CI: pdfTeX stamps a creation date, so the checkout is not
        a build directory."""
        body = self.body()
        assert re.search(r"\blatexmk -pdf\b", body) is None, \
            "the stack compiles on its own; it must call tools/check_pdf_build.sh"
        assert "command -v latexmk" in body, "the toolchain is assumed, not probed"
        assert "tools/check_pdf_build.sh" in body
        assert "--with-pdf" in body, "the rebuild is opt-in, not skipped silently"
        assert "mktemp -d" in body and 'rm -rf "$scratch"' in body

    def test_the_pdf_branch_audits_the_fresh_build(self):
        body = self.body()
        assert "--build-dir" in body and "--pdf-text" in body
        assert re.search(r"--compare-record[\s\S]{0,90}manuscript_build_record\.json",
                         body), "the tracked record is not diffed against the build"

    def test_quick_only_skips_the_slow_layers(self):
        body = self.body()
        assert "--quick" in body
        assert body.count('[ "$QUICK" -eq 0 ]') == 1, \
            "--quick must guard only the pytest suites, not the numeric gates"
        first_guard = body.index('[ "$QUICK" -eq 0 ]')
        for tool in ("derive_stats.py", "claims.py", "doc_numbers.py",
                     "manuscript_outline.py"):
            assert body.index(tool) < first_guard, \
                f"{tool} sits behind --quick, so a quick run skips a number gate"

    def test_ci_runs_the_same_layers_the_script_does(self):
        """The script is the local entry point and the ``numbers`` job is the
        remote one; a step present in only half of them is a step that will pass
        locally and surprise nobody until it is the only evidence."""
        yaml = pytest.importorskip("yaml")
        spec = yaml.safe_load(self.WORKFLOW.read_text())
        steps = spec["jobs"]["numbers"]["steps"]
        runs = "\n".join(str(s.get("run", "")) for s in steps)
        body = self.body()
        for tool in ("tools/derive_stats.py", "tools/claims.py",
                     "tools/doc_numbers.py", "tools/manuscript_outline.py"):
            assert (tool in runs) == (tool in body), f"{tool} is in one gate only"


class TestPackageTestEntryPoints:
    PKG_PATH = ROOT / "web" / "package.json" if (ROOT / "web" / "package.json").exists() else ROOT / "package.json"
    PKG = json.loads(PKG_PATH.read_text())

    def test_the_app_scripts_are_untouched(self):
        scripts = self.PKG["scripts"]
        for name, value in (("dev", "next dev"), ("build", "next build"),
                            ("start", "next start")):
            assert scripts[name] == value, name

    def test_a_test_script_exists_for_each_tier(self):
        scripts = self.PKG["scripts"]
        assert "test" in scripts and "test:slow" in scripts
        assert "test:numbers" in scripts and "test:paper" in scripts

    def test_the_default_test_script_is_the_fast_tier(self):
        run = self.PKG["scripts"]["test"]
        assert "-m \"not slow\"" in run, "npm test would re-run the simulation"
        assert "--strict-markers" in run and "--strict-config" in run

    def test_the_slow_script_selects_only_the_slow_tier(self):
        assert "-m slow" in self.PKG["scripts"]["test:slow"]

    def test_the_number_scripts_call_the_stack(self):
        assert "tools/verify_numbers.sh" in self.PKG["scripts"]["test:numbers"]
        assert "tools/verify_numbers.sh --with-pdf" in self.PKG["scripts"]["test:paper"]

    def test_the_proof_scripts_climb_out_of_the_app_directory(self):
        """npm runs a script with the working directory set to the package itself.

        Every proof entry point names a repository-root path -- ``tests``,
        ``tools/verify_numbers.sh`` -- so each has to leave ``web/`` first, or the
        command a reader copies from the dashboard's own manifest fails for a
        reason that reads like a broken suite rather than a wrong directory.
        """
        for name, run in self.PKG["scripts"].items():
            if "pytest tests" in run or "tools/verify_numbers.sh" in run:
                assert run.startswith("cd .. &&"), f"{name} would run inside web/"

    def test_the_ci_gates_job_and_npm_test_ask_for_the_same_thing(self):
        yaml = pytest.importorskip("yaml")
        spec = yaml.safe_load((ROOT / ".github" / "workflows" / "verify.yml").read_text())
        runs = [str(s.get("run", "")) for s in spec["jobs"]["gates"]["steps"]]
        pytest_runs = [r for r in runs if "pytest tests" in r]
        assert len(pytest_runs) == 1, "the gates job runs pytest more than once"
        for flag in ("-q", '-m "not slow"', "--strict-markers", "--strict-config"):
            assert flag in pytest_runs[0], f"CI does not pass {flag}: {pytest_runs[0]}"
            assert flag in self.PKG["scripts"]["test"], f"npm test lacks {flag}"


class TestCiNumbersJob:
    """The numbers job: verifying numeric provenance, structure, and documentation."""

    WORKFLOW = ROOT / ".github" / "workflows" / "verify.yml"

    def spec(self):
        yaml = pytest.importorskip("yaml")
        return yaml.safe_load(self.WORKFLOW.read_text())

    def test_the_three_jobs_exist_and_are_split_by_dependency(self):
        spec = self.spec()
        assert set(spec["jobs"]) == {"gates", "numbers", "paper", "paper2"}
        paper_runs = "\n".join(str(s.get("run", ""))
                               for s in spec["jobs"]["paper"]["steps"])
        numbers_runs = "\n".join(str(s.get("run", ""))
                                 for s in spec["jobs"]["numbers"]["steps"])
        assert "apt-get" in paper_runs and "texlive-latex-base" in paper_runs, \
            "TeX Live belongs to the paper job"
        assert "apt-get" not in numbers_runs, \
            "the numbers job must not pay for a distribution install"

    def test_every_job_declares_its_own_ceiling(self):
        for job, spec_ in self.spec()["jobs"].items():
            assert "timeout-minutes" in spec_, job + " inherits the six-hour default"

    def test_the_paper_ceiling_clears_the_install_that_cancelled_it(self):
        """Paper job timeout clears the TeX Live installation budget."""
        assert self.spec()["jobs"]["paper"]["timeout-minutes"] >= 40

    def test_pushes_cancel_the_previous_run(self):
        conc = self.spec().get("concurrency")
        assert isinstance(conc, dict) and conc.get("cancel-in-progress") is True, \
            "a series of pushes queues identical TeX Live installs"

    def test_the_numbers_job_is_a_build_and_test_cycle(self):
        runs = "\n".join(str(s.get("run", ""))
                         for s in self.spec()["jobs"]["numbers"]["steps"])
        assert runs.index("derive_stats.py --check") < runs.index("claims.py --check"), \
            "the ledger is checked before the statistics it cites are rebuilt"
        assert "doc_numbers.py" in runs and "manuscript_outline.py" in runs
        assert "tests/test_doc_numbers.py" in runs

    def test_the_documentation_audit_has_a_floor_in_ci(self):
        runs = "\n".join(str(s.get("run", ""))
                         for s in self.spec()["jobs"]["numbers"]["steps"])
        m = re.search(r"doc_numbers\.py.*?--min-claims (\d+)", runs, re.S)
        assert m, "the documentation audit runs in CI without a floor on its size"
        assert int(m.group(1)) >= 30

    def test_the_paper_job_uploads_what_it_built(self):
        steps = self.spec()["jobs"]["paper"]["steps"]
        upload = [s for s in steps
                  if "upload-artifact" in str(s.get("uses", ""))]
        assert len(upload) == 1
        with_ = upload[0]["with"]
        assert with_["if-no-files-found"] == "error", \
            "a build that produced nothing must not look like a pass"
        assert any("main.log" in p for p in str(with_["path"]).split()), \
            "the log is the only evidence about overfull boxes and references"

    def test_the_build_is_audited_not_only_compiled(self):
        runs = "\n".join(str(s.get("run", "")) for s in self.spec()["jobs"]["paper"]["steps"])
        assert "--pdf-text" in runs, "the built PDF's digits are never checked"
        assert "--strict-metadata" in runs
        assert "--compare-record" in runs, \
            "the tracked build record is never diffed against the real build"

    def test_step_summaries_carry_verification_counts(self):
        runs = "\n".join(str(s.get("run", "")) for s in
                         self.spec()["jobs"]["numbers"]["steps"] +
                         self.spec()["jobs"]["paper"]["steps"])
        assert runs.count("GITHUB_STEP_SUMMARY") >= 3
        assert "Unexplained" in runs and "fingerprint" not in runs


class TestCiTexInstallStep:
    """The TeX Live install step carries a bounded timeout and apt retries.

    A step-level timeout below the job ceiling plus apt retries ensures a stalled
    package mirror fails quickly and clearly at the install step.
    """

    WORKFLOW = ROOT / ".github" / "workflows" / "verify.yml"

    def spec(self):
        yaml = pytest.importorskip("yaml")
        return yaml.safe_load(self.WORKFLOW.read_text())

    def install_step(self):
        steps = [s for s in self.spec()["jobs"]["paper"]["steps"]
                 if s.get("name") == "Install TeX Live"]
        assert len(steps) == 1, f"expected one install step, found {len(steps)}"
        return steps[0]

    def test_the_install_is_capped_below_the_job_ceiling(self):
        step = self.install_step()
        cap = step.get("timeout-minutes")
        ceiling = self.spec()["jobs"]["paper"]["timeout-minutes"]
        assert isinstance(cap, int) and 0 < cap < ceiling, \
            f"cap {cap!r} is not a positive budget below the {ceiling}-minute job"

    def test_apt_is_told_to_retry_before_it_hangs(self):
        run = self.install_step()["run"]
        assert "Acquire::Retries" in run, "a transient mirror fault becomes a hang"
        assert "Acquire::http::Timeout" in run, \
            "with no per-request timeout, retries cannot bound anything"

    def test_the_install_runs_noninteractively(self):
        """An apt prompt is the other way this step becomes a twenty-minute hang."""
        env = self.install_step().get("env") or {}
        assert env.get("DEBIAN_FRONTEND") == "noninteractive"

    def test_the_cap_is_documented_where_it_is_set(self):
        text = self.WORKFLOW.read_text()
        cap = self.install_step()["timeout-minutes"]
        assert f"its own {cap}-minute cap" in text, \
            "the number needs a reason next to it, as the job ceiling has"

    def test_the_installed_set_is_the_measured_closure_and_nothing_bigger(self):
        """Install only the TeX Live package closure required by the manuscript build."""
        run = self.install_step()["run"]
        # texlive-base is not listed: apt pulls it as a dependency of
        # texlive-latex-base, and naming a dependency the resolver already
        # resolves is how an install list quietly stops matching reality.
        for deb in ("texlive-latex-base", "texlive-latex-recommended",
                    "texlive-fonts-recommended", "latexmk", "poppler-utils"):
            assert deb in run, f"{deb} is needed by the build but not installed"
        assert "texlive-latex-extra" not in run, \
            "the install grew back the 13 MB+ package no document loads"
        assert "GITHUB_STEP_SUMMARY" in run, \
            "the step no longer reports what its download cost"

    def test_the_install_does_not_hide_apt_behind_a_pipe(self):
        """A ``apt | tee`` step reports tee's exit status, not apt's."""
        run = self.install_step()["run"]
        assert "| tee" not in run, "apt's failure would be masked by the pipeline"
        assert "if ! sudo apt-get" in run, "the install has no explicit failure path"

    def test_no_other_step_in_the_paper_job_is_uncapped_by_accident(self):
        """Only the mirror-dependent step is capped; the rest are local cost."""
        steps = self.spec()["jobs"]["paper"]["steps"]
        capped = [s.get("name") for s in steps if "timeout-minutes" in s]
        assert capped == ["Install TeX Live"], capped
