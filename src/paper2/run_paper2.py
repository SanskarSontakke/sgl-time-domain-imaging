"""Reproducible runner for all Paper II simulation suites.

Usage (from src/ or repo root):
    python -m paper2.run_paper2 [--fast]
"""

import sys
import time

from paper2 import basis_and_priors, surface_physics, spin_and_targets, atmosphere_and_bio, p2common


def main():
    fast = "--fast" in sys.argv[1:]
    t0 = time.time()
    print(f"Running Paper II suite (fast={fast})...")
    r2 = basis_and_priors.run(fast=fast)
    print(f"  [Sec 2] basis_and_priors done in {r2['elapsed_s']}s")
    r3 = surface_physics.run(fast=fast)
    print(f"  [Sec 3] surface_physics done in {r3['elapsed_s']}s")
    r4 = spin_and_targets.run(fast=fast)
    print(f"  [Sec 4] spin_and_targets done in {r4['elapsed_s']}s")
    r5 = atmosphere_and_bio.run(fast=fast)
    print(f"  [Sec 5] atmosphere_and_bio done in {r5['elapsed_s']}s")
    print(f"All Paper II simulations complete in {time.time() - t0:.2f}s.")


if __name__ == "__main__":
    main()
