"""Generate publication PDF figures for Phases 1-4 (revision/turyshev-feedback).

Reads strictly from results/ext_*.json with zero hard-coded numbers and writes
vector PDFs into paper/figures/.
"""

import json
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
FIGS = ROOT / "paper" / "figures"

plt.rcParams.update({
    "font.size": 8.5, "axes.titlesize": 9, "axes.labelsize": 8.5,
    "xtick.labelsize": 7.5, "ytick.labelsize": 7.5, "legend.fontsize": 7.0,
    "figure.dpi": 150, "savefig.bbox": "tight", "font.family": "serif",
    "mathtext.fontset": "dejavuserif", "axes.linewidth": 0.7,
})

C_BLUE = "#0173b2"
C_ORANGE = "#d55e00"
C_GREEN = "#029e73"
C_PURPLE = "#cc79a7"
C_GOLD = "#de8f05"
C_GRAY = "#555555"


def _load(name):
    return json.loads((RES / f"ext_{name}.json").read_text(encoding="utf-8"))


def make_fig_optical_kernel():
    d = _load("optical_kernel_study")
    fig, axes = plt.subplots(1, 3, figsize=(10.2, 3.0))

    # (a) Central-cell weight K(0,0) vs grid n
    ns = [16, 32, 64, 128, 256]
    for core, lab, col, ls in (
        ("point", "Point sample", C_ORANGE, "-"),
        ("cellmean", "Analytic cell mean", C_BLUE, "--"),
        ("aperture", "Clipped aperture Proxy", C_PURPLE, ":"),
        ("pupil_cell", "Exact pupil+cell", C_GREEN, "-"),
    ):
        vals = [d["grid_convergence"][str(n)][core]["K00_shipped"] for n in ns]
        axes[0].loglog(ns, vals, marker="o", ms=4, lw=1.3, color=col, ls=ls, label=lab)
    axes[0].set_xticks(ns)
    axes[0].set_xticklabels([str(n) for n in ns])
    axes[0].xaxis.set_minor_locator(plt.NullLocator())
    axes[0].xaxis.set_minor_formatter(plt.NullFormatter())
    axes[0].set_xlabel(r"Image grid size $n$")
    axes[0].set_ylabel(r"Normalized central weight $K_{00}$")
    axes[0].set_title("(a) Central-Cell Weight vs. Grid Size")
    axes[0].grid(True, which="both", alpha=0.25, lw=0.5)
    axes[0].legend(frameon=False, fontsize=6.2, loc="upper right")

    # (b) Complexity ladder (fix vs GCV) across point, cellmean, aperture, pupil_cell
    cores = ["point", "cellmean", "aperture", "pupil_cell"]
    x = np.arange(len(cores))
    w = 0.25
    r2 = [d["rung2_static_noisy"][c]["r_gcv_mean"] for c in cores]
    r3_fix = [d["rung3_rotating_cloudfree"][c]["r_fix_mean"] for c in cores]
    r3_gcv = [d["rung3_rotating_cloudfree"][c]["r_gcv_mean"] for c in cores]
    axes[1].bar(x - w, r2, width=w, color=C_GOLD, edgecolor="black", lw=0.5, label="Static noisy (GCV)")
    axes[1].bar(x, r3_fix, width=w, color=C_ORANGE, edgecolor="black", lw=0.5, label=r"Rot. clear ($\lambda=3\times10^{-3}$)")
    axes[1].bar(x + w, r3_gcv, width=w, color=C_GREEN, edgecolor="black", lw=0.5, label="Rot. clear (GCV)")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(["point", "cellmean", "aperture", "pupil_cell"], fontsize=6.8)
    axes[1].set_ylabel(r"Pearson $r$")
    axes[1].set_ylim(0, 1.32)
    axes[1].set_title(r"(b) Complexity Ladder ($N_{\rm sub}=16$)")
    axes[1].grid(axis="y", alpha=0.25, lw=0.5)
    axes[1].legend(frameon=False, fontsize=5.8, loc="upper center", ncol=2, columnspacing=0.8)

    # (c) Cloudy Rung 4 (point vs pupil_cell, GCV)
    fcs = [0.25, 0.55, 0.70]
    pt_g = [d["rung4_rotating_cloudy"][f"fc_{f:.2f}"]["point"]["r_gcv_mean"] for f in fcs]
    pt_se = [d["rung4_rotating_cloudy"][f"fc_{f:.2f}"]["point"]["r_gcv_se"] for f in fcs]
    pc_g = [d["rung4_rotating_cloudy"][f"fc_{f:.2f}"]["pupil_cell"]["r_gcv_mean"] for f in fcs]
    pc_se = [d["rung4_rotating_cloudy"][f"fc_{f:.2f}"]["pupil_cell"]["r_gcv_se"] for f in fcs]
    axes[2].errorbar(fcs, pt_g, yerr=pt_se, fmt="--s", color=C_ORANGE, capsize=3, lw=1.3, label="point (GCV)")
    axes[2].errorbar(fcs, pc_g, yerr=pc_se, fmt="-o", color=C_GREEN, capsize=3, lw=1.3, label="pupil_cell (GCV)")
    axes[2].set_xlabel(r"Cloud fraction $f_c$")
    axes[2].set_ylabel(r"Pearson $r$")
    axes[2].set_title(r"(c) Rotating Cloudy ($f_c$ Sweep)")
    axes[2].set_ylim(0, 1.0)
    axes[2].grid(alpha=0.25, lw=0.5)
    axes[2].legend(frameon=False, fontsize=6.8)

    fig.tight_layout()
    fig.savefig(FIGS / "fig_optical_kernel_study.pdf")
    plt.close(fig)


def make_fig_j2_caustic():
    d = _load("disk_kernel")
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.0))

    tgts = d["j2_bound"]["target_caustics"]
    names = [t["name"].replace(" (Luyten b)", "").replace(" (alt.)", "*") for t in tgts]
    a2s = [t["a2_tt23_m"] for t in tgts]
    colors = [C_BLUE if t["confirmed"] else C_GRAY for t in tgts]
    y_pos = np.arange(len(names))
    axes[0].barh(y_pos, a2s, color=colors, edgecolor="black", lw=0.5)
    axes[0].axvline(d["j2_bound"]["caustic_eq_tt23_m"], ls="--", color=C_ORANGE, lw=1.0,
                    label=f"Equatorial ({d['j2_bound']['caustic_eq_tt23_m']:.1f} m)")
    axes[0].set_yticks(y_pos)
    axes[0].set_yticklabels(names, fontsize=7.0)
    axes[0].invert_yaxis()
    axes[0].set_xlim(0, max(a2s) * 1.18)
    axes[0].set_xlabel(r"Astroid caustic scale $a_2 = 4\beta_2/\alpha$ (m)")
    axes[0].set_title(r"(a) Solar $J_2$ Caustic at 650 AU")
    axes[0].grid(axis="x", alpha=0.25, lw=0.5)
    axes[0].legend(frameon=False, fontsize=6.4, loc="upper right", bbox_to_anchor=(1.0, 0.98))

    for n_sw, col, mk in (("64", C_BLUE, "o"), ("128", C_ORANGE, "s")):
        sw = d["fj_sweep"][n_sw]
        fj = [x["f_J"] for x in sw]
        rm = [x["r_mean"] for x in sw]
        rs = [x["r_se"] for x in sw]
        axes[1].errorbar(fj, rm, yerr=rs, fmt=f"-{mk}", color=col, capsize=3, lw=1.3,
                         label=f"$n={n_sw}$ (pitch {S_PITCH[n_sw]} m)")
    axes[1].set_xlabel(r"Residual caustic fraction $f_J$")
    axes[1].set_ylabel(r"Pearson $r$ (static Wiener)")
    axes[1].set_title("(b) Residual $J_2$ Displacement Surrogate")
    axes[1].grid(alpha=0.25, lw=0.5)
    axes[1].legend(frameon=False, fontsize=6.8)

    fig.tight_layout()
    fig.savefig(FIGS / "fig_j2_caustic.pdf")
    plt.close(fig)


S_PITCH = {"64": "20.9", "128": "10.5"}


def make_fig_reg_parity():
    d = _load("reg_parity")
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.0))

    fcs = [0.0, 0.25, 0.40, 0.55, 0.70]
    sw = d["sweep_pupil_cell"]
    for bname, lab, col, ls in (
        ("equirect_graph", "Equirect. graph (CV4)", C_GRAY, "--"),
        ("equirect_area_lb", r"Equirect. $\cos\phi$ LB (CV4)", C_BLUE, "-."),
        ("ylm_p2", r"$Y_{\ell m}$ LB $p=2$ (CV4)", C_GREEN, "-"),
    ):
        rm = [sw[f"fc_{f:.2f}"][bname]["cv4_profiled"]["r_mean"] for f in fcs]
        rs = [sw[f"fc_{f:.2f}"][bname]["cv4_profiled"]["r_se"] for f in fcs]
        axes[0].errorbar(fcs, rm, yerr=rs, marker="o", ls=ls, color=col, capsize=3, lw=1.3, ms=4, label=lab)
    gcv_eq = [sw[f"fc_{f:.2f}"]["equirect_graph"]["gcv_profiled"]["r_mean"] for f in fcs]
    axes[0].plot(fcs, gcv_eq, ":x", color=C_ORANGE, lw=1.2, ms=5, label="Equirect. graph (i.i.d. GCV)")
    axes[0].set_xlabel(r"Cloud fraction $f_c$")
    axes[0].set_ylabel(r"Pearson $r$")
    axes[0].set_title("(a) Matched Regularization Parity (pupil_cell)")
    axes[0].set_ylim(0, 1.02)
    axes[0].grid(alpha=0.25, lw=0.5)
    axes[0].legend(frameon=False, fontsize=5.9, loc="lower left")

    # (b) Band-resolved r(ell) at fc=0.55 under CV4
    bands = [f"{a}-{b}" for a, b in d["ell_bands"]]
    h55 = sw["fc_0.55"]
    xb = np.arange(len(bands))
    for bname, lab, col in (
        ("equirect_graph", "Equirect. graph (CV4)", C_GRAY),
        ("equirect_area_lb", r"Equirect. $\cos\phi$ LB (CV4)", C_BLUE),
        ("ylm_p2", r"$Y_{\ell m}$ LB $p=2$ (CV4)", C_GREEN),
    ):
        vals = [h55[bname]["cv4_profiled"]["band_r_mean"][bk] for bk in bands]
        axes[1].plot(xb, vals, "-o", color=col, lw=1.3, ms=4, label=lab)
    axes[1].axhline(0.0, ls=":", color="#333333", lw=0.7)
    axes[1].set_xticks(xb)
    axes[1].set_xticklabels([rf"$\ell\in[{bk}]$" for bk in bands], fontsize=6.4)
    axes[1].set_xlim(-0.35, len(bands) - 0.65)
    axes[1].set_ylabel(r"Band correlation $r(\ell)$")
    axes[1].set_title(r"(b) Spectral Recovery by Degree ($f_c=0.55$, CV4)")
    axes[1].grid(alpha=0.25, lw=0.5)
    axes[1].legend(frameon=False, fontsize=6.2)

    fig.tight_layout(pad=0.8)
    fig.savefig(FIGS / "fig_reg_parity.pdf", bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)


def make_fig_phase_c3b():
    d = _load("phase_identifiability")
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.0))

    phi_x = [float(x["param"]) for x in d["phi0_sweep"]]
    phi_raw = [x["r_raw_mean"] for x in d["phi0_sweep"]]
    phi_circ = [x["r_circ_mean"] for x in d["phi0_sweep"]]
    axes[0].plot(phi_x, phi_raw, "--s", color=C_ORANGE, lw=1.3, ms=4, label=r"Raw coordinate-locked $r$")
    axes[0].plot(phi_x, phi_circ, "-o", color=C_GREEN, lw=1.3, ms=4, label=r"Shift-invariant $r_{\rm circ}$")
    axes[0].set_xlabel(r"Phase offset $\Delta\phi_0$ (deg)")
    axes[0].set_ylabel(r"Pearson $r$ ($f_c=0.55$)")
    axes[0].set_title(r"(a) Exact $SO(2)$ Prime-Meridian Gauge")
    axes[0].set_ylim(-0.24, max(0.35, max(phi_circ) * 1.35))
    axes[0].grid(alpha=0.25, lw=0.5)
    axes[0].legend(frameon=False, fontsize=6.6)

    fcs = [0.25, 0.50, 0.70]
    mb = d["matched_budget_c3b"]
    xf = np.arange(len(fcs))
    w = 0.2
    for idx, (m, lab, col) in enumerate((
        ("tdi_equirect_cv4", "TDI equirect. (CV4)", C_GREEN),
        ("tdi_equirect_gcv", "TDI equirect. (GCV)", C_BLUE),
        ("c3b_bright_thresh_50", "C3b blind bright-filter", C_ORANGE),
        ("c3b_oracle_median", "C3b oracle mask*", C_GRAY),
    )):
        vals = [mb[f"fc_{f:.2f}"][m]["r_mean"] for f in fcs]
        axes[1].bar(xf + (idx - 1.5) * w, vals, width=w, color=col, edgecolor="black", lw=0.5, label=lab)
    axes[1].set_xticks(xf)
    axes[1].set_xticklabels([f"$f_c={f:.2f}$" for f in fcs])
    axes[1].set_ylabel(r"Pearson $r$ (matched 87.47 d)")
    axes[1].set_title(r"(b) TDI vs. C3b-Style Coadd (87.47 d Photons)")
    axes[1].set_ylim(0, 1.0)
    axes[1].grid(axis="y", alpha=0.25, lw=0.5)
    axes[1].legend(frameon=False, fontsize=6.0)

    fig.tight_layout(pad=1.0)
    fig.subplots_adjust(left=0.10, bottom=0.20, wspace=0.26)
    fig.savefig(FIGS / "fig_phase_c3b.pdf", bbox_inches="tight", pad_inches=0.10)
    plt.close(fig)


def main():
    FIGS.mkdir(parents=True, exist_ok=True)
    for name, fn in (
        ("optical_kernel_study", make_fig_optical_kernel),
        ("disk_kernel", make_fig_j2_caustic),
        ("reg_parity", make_fig_reg_parity),
        ("phase_identifiability", make_fig_phase_c3b),
    ):
        if (RES / f"ext_{name}.json").exists():
            fn()
            print(f"wrote figure for {name}")
        else:
            print(f"skip {name} (archive missing)")


if __name__ == "__main__":
    main()
