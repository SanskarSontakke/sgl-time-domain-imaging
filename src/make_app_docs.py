"""Refresh the demo site's document mirrors from the repository's own sources.

public/docs/ is what the web app links, and every file in it is a byte-identical
copy of paper/main.pdf so the test in tests/test_latex_integrity.py and the CI
paper job can verify each mirror by checksum using the MIRRORS mapping below.

Run from the repository root after compiling paper/main.tex:
    python3 src/make_app_docs.py
Check without writing:
    python3 src/make_app_docs.py --check
"""

import hashlib
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

#: source -> mirror names, as (relative-to-root) paths.
MIRRORS = {
    "paper/main.pdf": ["web/public/docs/sgl_time_domain_imaging.pdf"],
}


def digest(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def stale():
    """Mirror names whose bytes differ from (or which lack) their source."""
    bad = []
    for src, mirrors in MIRRORS.items():
        sp = ROOT / src
        if not sp.exists():
            raise SystemExit(f"missing source {src}; compile it first")
        for rel in mirrors:
            dp = ROOT / rel
            if not dp.exists() or digest(rel) != digest(src):
                bad.append(rel)
    return bad


def sync():
    for src, mirrors in MIRRORS.items():
        for rel in mirrors:
            dp = ROOT / rel
            dp.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / src, dp)
            size = dp.stat().st_size / 1024
            print(f"{rel} <- {src} ({size:.0f} kB)")
    print("mirrors are byte-identical to their sources")


def main():
    if "--check" in sys.argv[1:]:
        bad = stale()
        if bad:
            sys.exit("stale document mirrors (run src/make_app_docs.py): "
                     + ", ".join(bad))
        print("document mirrors match their sources")
        return
    sync()


if __name__ == "__main__":
    main()
