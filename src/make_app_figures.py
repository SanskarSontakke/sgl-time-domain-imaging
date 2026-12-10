"""Refresh the demo site's figure mirrors from the manuscript PDFs.

public/figures/ is what the web app displays, mirroring paper/figures/ so the
web gallery stays synchronized with regenerated manuscript figures.

The script copies each vector PDF and rasterises a 200 dpi PNG next to it, so
the gallery always shows exactly what paper/main.tex includes.  It shells out to
poppler's pdftoppm first, because that is the renderer the repository documents;
where poppler is absent (a Windows checkout, a slim container) it falls back to
PyMuPDF, and if neither is present it exits non-zero rather than leaving an
outdated raster behind.

Run from the repository root, after python3 src/make_figures.py and
python3 src/targets.py:  python3 src/make_app_figures.py
"""

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = ROOT / "paper" / "figures"
DST = ROOT / "web" / "public" / "figures"
DPI = 200


def _have_pdftoppm() -> bool:
    try:
        subprocess.run(["pdftoppm", "-v"], capture_output=True, check=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False
    return True


def _rasterise_fitz(pdf: Path, out: Path) -> bool:
    """Render page 1 of ``pdf`` to ``out`` with PyMuPDF; False if unavailable."""
    try:
        import fitz
    except ImportError:
        return False
    doc = fitz.open(pdf)
    try:
        doc[0].get_pixmap(dpi=DPI).save(out)
    finally:
        doc.close()
    return True


def main():
    if not SRC.is_dir():
        sys.exit(f"missing {SRC} -- run src/make_figures.py and src/targets.py first")
    pdfs = sorted(SRC.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"no PDFs in {SRC}")
    DST.mkdir(parents=True, exist_ok=True)
    use_poppler = _have_pdftoppm()
    if not use_poppler:
        print("pdftoppm not found -- rasterising with PyMuPDF", flush=True)
    rendered_with = "pdftoppm" if use_poppler else None
    for pdf in pdfs:
        shutil.copy2(pdf, DST / pdf.name)
        out = DST / (pdf.stem + ".png")
        if use_poppler:
            subprocess.run(["pdftoppm", "-png", "-singlefile", "-r", str(DPI),
                            str(pdf), str(out.with_suffix(""))], check=True)
            rendered_with = "pdftoppm"
        elif _rasterise_fitz(pdf, out):
            rendered_with = "PyMuPDF"
        else:
            sys.exit(f"{pdf.name}: neither pdftoppm nor PyMuPDF can rasterise "
                     f"{out.name}")
        print(f"{pdf.name}: {pdf.stat().st_size / 1024:.0f} kB PDF, "
              f"{out.stat().st_size / 1024:.0f} kB PNG")
    # Drop mirrors whose source figure no longer exists in the paper.
    keep = {p.stem for p in pdfs}
    for stale in list(DST.glob("*.pdf")) + list(DST.glob("*.png")):
        if stale.stem not in keep:
            stale.unlink()
            print("removed stale mirror", stale.name)


if __name__ == "__main__":
    main()
