"""Generate all four multi-panel publication PDF figures for Paper II.

Reads strictly from results/paper2/*.json (no hard-coded numbers) and writes
publication-ready vector PDFs into paper2/figures/.
"""

import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from paper2 import p2common as P2

plt.rcParams.update({
    "font.size": 8.5, "axes.titlesize": 9, "axes.labelsize": 8.5,
    "xtick.labelsize": 7.5, "ytick.labelsize": 7.5, "legend.fontsize": 7.2,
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
    return json.loads((P2.RESULTS_P2 / f"{name}.json").read_text(encoding="utf-8"))


def _ci_err(entry):
    m = entry["mean"]
    lo, hi = entry["ci95"]
    return max(0.0, m - lo), max(0.0, hi - m)


def make_fig_basis():
    d = _load("basis_and_priors")
    n_sd = len(d["seeds"])
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.2))

    # Panel (a): Cloudy (fc = 0.55) recovery across methods with 95% bootstrap CIs
    keys = [
        "equirectangular_gls",
        "equirectangular_gcv",
        "equirectangular_area_gcv",
        "box_qp",
        "cv_selected",
        "gcv_selected",
    ]
    labels = [
        "Equirect.\n(fixed $\\lambda$)",
        "Equirect.\nGCV",
        "Equirect.\n$\\cos\\phi$ GCV",
        "Box-QP\n[0.02,0.85]",
        r"$Y_{\ell m}$" + "\n4-fold CV",
        r"$Y_{\ell m}$" + "\nGCV",
    ]
    means = [d[k]["mean"] for k in keys]
    errs = np.array([_ci_err(d[k]) for k in keys]).T
    colors = [C_GRAY, "#888888", C_BLUE, C_GOLD, C_PURPLE, C_GREEN]
    bars = axes[0].bar(np.arange(len(keys)), means, yerr=errs, capsize=3,
                       color=colors, edgecolor="black", linewidth=0.5, error_kw={"lw": 0.9})
    axes[0].set_xticks(np.arange(len(keys)))
    axes[0].set_xticklabels(labels, fontsize=6.4)
    axes[0].set_ylabel(r"Pearson $r$ ($f_c=0.55$, \texttt{pupil\_cell})")
    axes[0].set_title(f"(a) Strict Parity: Basis & Blind $\\lambda$ ($n={n_sd}$)")
    axes[0].set_ylim(0, max(0.55, max(means) * 1.32))
    axes[0].grid(axis="y", alpha=0.25, lw=0.5)
    for rect, m in zip(bars, means):
        axes[0].text(rect.get_x() + rect.get_width() / 2.0, m + 0.025,
                     f"{m:.3f}", ha="center", va="bottom", fontsize=6.2)

    # Panel (b): Debiased albedo dispersion vs truth
    disp_labels = ["Truth\nstd", "Equirect.\nraw", "Box-QP\nraw", "Equirect.\ndebiased", "Box-QP\ndebiased"]
    disp_vals = [
        d["truth_std"],
        d["dispersion_std_eq"]["mean"],
        d["dispersion_std_qp"]["mean"],
        d["dispersion_std_debiased_eq"]["mean"],
        d["dispersion_std_debiased_qp"]["mean"],
    ]
    disp_cols = ["#222222", C_GRAY, C_GOLD, C_ORANGE, C_GREEN]
    b2 = axes[1].bar(np.arange(len(disp_vals)), disp_vals, color=disp_cols,
                     edgecolor="black", linewidth=0.5)
    axes[1].axhline(d["truth_std"], ls="--", color="#222222", lw=0.8, alpha=0.6)
    axes[1].set_xticks(np.arange(len(disp_vals)))
    axes[1].set_xticklabels(disp_labels, fontsize=6.8)
    axes[1].set_ylabel("Albedo Std. Dev.")
    axes[1].set_title(r"(b) Albedo Dispersion Control ($f_c=0.55$)")
    axes[1].set_ylim(0, max(disp_vals) * 1.22)
    axes[1].grid(axis="y", alpha=0.25, lw=0.5)
    for rect, v in zip(b2, disp_vals):
        axes[1].text(rect.get_x() + rect.get_width() / 2.0, v + 0.01,
                     f"{v:.3f}", ha="center", va="bottom", fontsize=6.6)

    fig.tight_layout()
    fig.savefig(P2.FIG_P2 / "fig_basis_upgrade.pdf")
    plt.close(fig)


def make_fig_surface():
    d = _load("surface_physics")
    n_sd = len(d["seeds"])
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.2))

    # Panel (a): Cox-Munk glint phase sweep vs Lambertian / Orographic / Oracle upper bound
    phis = [-30, -15, 0, 15, 30]
    r_gl = [d["cox_munk_glint_phase_sweep"][f"phi_{p}"]["mean"] for p in phis]
    e_gl = np.array([_ci_err(d["cox_munk_glint_phase_sweep"][f"phi_{p}"]) for p in phis]).T
    axes[0].errorbar(phis, r_gl, yerr=e_gl, fmt="-o", color=C_BLUE, capsize=3,
                     lw=1.3, ms=5, label="Cox--Munk glint (uncorrected)")
    axes[0].axhline(d["lambertian_baseline"]["mean"], ls="--", color=C_GRAY, lw=1.0,
                    label=f"Lambertian ($r={d['lambertian_baseline']['mean']:.3f}$)")
    axes[0].axhline(d["cox_munk_glint_oracle_corrected"]["mean"], ls=":", color=C_GREEN, lw=1.2,
                    label=f"Oracle glint-corr.* ($r={d['cox_munk_glint_oracle_corrected']['mean']:.3f}$)")
    axes[0].axhline(d["orographic_coupled"]["mean"], ls="-.", color=C_ORANGE, lw=1.0,
                    label=f"Orographic ($r={d['orographic_coupled']['mean']:.3f}$)")
    axes[0].set_xlabel(r"Assumed phase offset $\Delta\phi_0$ (deg)")
    axes[0].set_ylabel(r"Pearson $r$")
    axes[0].set_title(f"(a) Map Fidelity vs. Phase Error ($n={n_sd}$ seeds)")
    axes[0].set_xticks(phis)
    y_hi = max(0.30, max(r_gl + [d["cox_munk_glint_oracle_corrected"]["mean"]]) * 1.4)
    axes[0].set_ylim(-0.08, y_hi)
    axes[0].grid(alpha=0.25, lw=0.5)
    axes[0].legend(loc="lower center", fontsize=6.2, frameon=False)

    # Panel (b): Blind glint delta-chi2 + two false-positive controls
    dc_m = [d["blind_glint_recovery"]["dchi2_by_phi"][f"phi_{p}"]["mean"] for p in phis]
    dc_se = [d["blind_glint_recovery"]["dchi2_by_phi"][f"phi_{p}"]["se"] for p in phis]
    fp_l = [d["fp_control_lambertian_ocean"]["dchi2_by_phi"][f"phi_{p}"]["mean"] for p in phis]
    fp_d = [d["fp_control_desert_no_ocean"]["dchi2_by_phi"][f"phi_{p}"]["mean"] for p in phis]
    axes[1].errorbar(phis, dc_m, yerr=dc_se, fmt="-s", color=C_ORANGE, capsize=3,
                     lw=1.3, ms=5, label="Blind ocean-glint (zero oracle)")
    axes[1].plot(phis, fp_l, "--o", color=C_GRAY, lw=1.0, ms=4, label="FP ctrl: Lambertian ocean")
    axes[1].plot(phis, fp_d, ":^", color=C_BLUE, lw=1.0, ms=4, label="FP ctrl: desert (no ocean)")
    axes[1].axhline(0.0, ls=":", color="#222222", lw=0.7)
    axes[1].set_xlabel(r"Trial phase offset $\Delta\phi_0$ (deg)")
    axes[1].set_ylabel(r"$\Delta\chi^2 = \chi^2(\Delta\phi_0) - \chi^2(0)$")
    axes[1].set_title(r"(b) Blind Glint $\Delta\chi^2$ & FP Controls")
    axes[1].set_xticks(phis)
    axes[1].grid(alpha=0.25, lw=0.5)
    axes[1].legend(loc="upper center", fontsize=6.2, frameon=False)

    fig.tight_layout()
    fig.savefig(P2.FIG_P2 / "fig_ocean_glint_topo.pdf")
    plt.close(fig)


def make_fig_spin():
    d = _load("spin_and_targets")
    n_sd = len(d["seeds"])
    fig, axes = plt.subplots(1, 3, figsize=(10.2, 3.1))

    # Panel (a): Matched obliquity sweep (mid-lat vs northern high-lat)
    eps_vals = [0.0, 23.5, 45.0]
    ek = [f"eps_{e:.1f}" for e in eps_vals]
    mid_m = [d["obliquity"][k]["pearson_midlat60"]["mean"] for k in ek]
    mid_se = [d["obliquity"][k]["pearson_midlat60"]["se"] for k in ek]
    npol_m = [d["obliquity"][k]["pearson_north_highlat"]["mean"] for k in ek]
    npol_se = [d["obliquity"][k]["pearson_north_highlat"]["se"] for k in ek]
    axes[0].errorbar(eps_vals, mid_m, yerr=mid_se, fmt="-o", color=C_BLUE, capsize=3,
                     lw=1.3, label=r"$|\phi|\leq 60^\circ$")
    axes[0].errorbar(eps_vals, npol_m, yerr=npol_se, fmt="--s", color=C_ORANGE, capsize=3,
                     lw=1.3, label=r"$45^\circ$--$75^\circ$ N")
    axes[0].set_xlabel(r"Obliquity $\varepsilon$ (deg)")
    axes[0].set_ylabel(r"Pearson $r$")
    axes[0].set_title(f"(a) Seasonal Obliquity ($n={n_sd}$)")
    axes[0].set_xticks(eps_vals)
    axes[0].set_ylim(-0.15, max(0.55, max(mid_m + npol_m) * 1.35))
    axes[0].grid(alpha=0.25, lw=0.5)
    axes[0].legend(fontsize=6.8, frameon=False)

    # Panel (b): M-dwarf multi-epoch campaign growth (Equirectangular vs Y_lm)
    ep = [1, 2, 4]
    pb_eq = [d["mdwarf_campaigns"]["proxima_b"]["3:2"][f"epochs_{k}"]["equirect_global"]["mean"] for k in ep]
    pb_ylm = [d["mdwarf_campaigns"]["proxima_b"]["3:2"][f"epochs_{k}"]["ylm_global"]["mean"] for k in ep]
    r128_eq = [d["mdwarf_campaigns"]["ross_128_b"]["3:2"][f"epochs_{k}"]["equirect_global"]["mean"] for k in ep]
    r128_ylm = [d["mdwarf_campaigns"]["ross_128_b"]["3:2"][f"epochs_{k}"]["ylm_global"]["mean"] for k in ep]
    axes[1].plot(ep, pb_ylm, "-o", color=C_BLUE, lw=1.3, label=r"Proxima b 3:2 ($Y_{\ell m}$)")
    axes[1].plot(ep, pb_eq, ":o", color=C_BLUE, lw=1.1, alpha=0.7, label="Proxima b 3:2 (eq.)")
    axes[1].plot(ep, r128_ylm, "--s", color=C_GREEN, lw=1.3, label=r"Ross 128 b 3:2 ($Y_{\ell m}$)")
    axes[1].plot(ep, r128_eq, ":s", color=C_GREEN, lw=1.1, alpha=0.7, label="Ross 128 b 3:2 (eq.)")
    axes[1].set_xlabel("Number of 90-d Epochs")
    axes[1].set_ylabel(r"Global Pearson $r$")
    axes[1].set_title("(b) M-Dwarf 3:2 Multi-Epoch")
    axes[1].set_xticks(ep)
    axes[1].set_ylim(-0.05, max(0.55, max(pb_ylm + r128_ylm) * 1.3))
    axes[1].grid(alpha=0.25, lw=0.5)
    axes[1].legend(fontsize=6.3, frameon=False)

    # Panel (c): 2D gradient sharpness map across (theta_pole, phi0)
    th_vals = [0.0, 7.5, 15.0]
    ph_vals = [0.0, 7.5, 15.0]
    mat = np.zeros((len(th_vals), len(ph_vals)))
    for i, th in enumerate(th_vals):
        for j, ph in enumerate(ph_vals):
            mat[i, j] = d["spin_sharpness_grid"][f"th{th:g}_ph{ph:g}"]["sharpness"]["mean"]
    im = axes[2].imshow(mat, origin="lower", cmap="viridis", aspect="auto")
    axes[2].set_xticks(range(len(ph_vals)))
    axes[2].set_xticklabels([f"{p:g}" for p in ph_vals])
    axes[2].set_yticks(range(len(th_vals)))
    axes[2].set_yticklabels([f"{t:g}" for t in th_vals])
    axes[2].set_xlabel(r"$\Delta\phi_0$ (deg)")
    axes[2].set_ylabel(r"$\Delta\theta_{\rm pole}$ (deg)")
    axes[2].set_title(r"(c) Gradient Sharpness $\mathcal{S}(\hat{s})$")
    for i in range(len(th_vals)):
        for j in range(len(ph_vals)):
            axes[2].text(j, i, f"{mat[i, j]:.4f}", ha="center", va="center",
                         color="white" if mat[i, j] < mat.mean() else "black", fontsize=6.5)
    fig.colorbar(im, ax=axes[2], fraction=0.046, pad=0.04)

    fig.tight_layout()
    fig.savefig(P2.FIG_P2 / "fig_spin_obliquity.pdf")
    plt.close(fig)


def make_fig_ndvi():
    d = _load("atmosphere_and_bio")
    n_sd = len(d["seeds"])
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.2))

    fcs = [0.0, 0.25, 0.40, 0.55, 0.70]
    fk = [f"fc_{fc:.2f}" for fc in fcs]
    ndvi_r = [d["fc_sweep"][k]["r_exo_ndvi"]["mean"] for k in fk]
    ndvi_se = [d["fc_sweep"][k]["r_exo_ndvi"]["se"] for k in fk]
    multi_r = [d["fc_sweep"][k]["r_multi_surface"]["mean"] for k in fk]
    multi_se = [d["fc_sweep"][k]["r_multi_surface"]["se"] for k in fk]
    mono_r = [d["fc_sweep"][k]["r_mono_band"]["mean"] for k in fk]
    mono_se = [d["fc_sweep"][k]["r_mono_band"]["se"] for k in fk]

    axes[0].errorbar(fcs, multi_r, yerr=multi_se, fmt="-o", color=C_BLUE, capsize=3,
                     lw=1.3, label="4-band IRLS surface (G2V)")
    axes[0].errorbar(fcs, ndvi_r, yerr=ndvi_se, fmt="-^", color=C_GREEN, capsize=3,
                     lw=1.3, label="Exo-NDVI (VRE)")
    axes[0].errorbar(fcs, mono_r, yerr=mono_se, fmt="--s", color=C_ORANGE, capsize=3,
                     lw=1.2, label=r"Scalar 1.0\,$\mu$m (\texttt{pupil\_cell})")
    axes[0].set_xlabel(r"Nominal cloud fraction $f_c$")
    axes[0].set_ylabel(r"Pearson $r$")
    axes[0].set_title(f"(a) Multispectral vs. Scalar ($n={n_sd}$ seeds)")
    axes[0].set_ylim(0.0, 1.05)
    axes[0].grid(alpha=0.25, lw=0.5)
    axes[0].legend(fontsize=6.4, frameon=False, loc="lower left")

    auc_veg = [d["fc_sweep"][k]["auc_veg"]["mean"] for k in fk]
    auc_veg_se = [d["fc_sweep"][k]["auc_veg"]["se"] for k in fk]
    auc_land = [d["fc_sweep"][k]["auc_land_ocean"]["mean"] for k in fk]
    auc_land_se = [d["fc_sweep"][k]["auc_land_ocean"]["se"] for k in fk]
    axes[1].errorbar(fcs, auc_veg, yerr=auc_veg_se, fmt="-^", color=C_GREEN, capsize=3,
                     lw=1.3, label="Vegetation (VRE)")
    axes[1].errorbar(fcs, auc_land, yerr=auc_land_se, fmt="--o", color=C_BLUE, capsize=3,
                     lw=1.3, label="Land vs. ocean")
    axes[1].plot([0.55], [d["substellar_convective_cloud"]["auc_veg"]["mean"]], "*",
                 color=C_ORANGE, ms=9, label="Convective deck (veg.)")
    if "falsification_and_ood" in d:
        axes[1].plot([0.55], [d["falsification_and_ood"]["m4v_sed_matched_photons"]["auc_veg_region"]["mean"]],
                     "D", color=C_PURPLE, ms=6, label="M4V SED (matched ph.)")
    axes[1].axhline(0.5, ls=":", color=C_GRAY, lw=0.8)
    axes[1].set_xlabel(r"Nominal cloud fraction $f_c$")
    axes[1].set_ylabel("ROC AUC")
    axes[1].set_title("(b) Biosignature & Continent Detectability")
    axes[1].set_ylim(0.45, 1.02)
    axes[1].grid(alpha=0.25, lw=0.5)
    axes[1].legend(fontsize=6.2, frameon=False, loc="lower left")

    fig.tight_layout()
    fig.savefig(P2.FIG_P2 / "fig_multispectral_ndvi.pdf")
    plt.close(fig)


def main():
    P2.ensure_dirs()
    make_fig_basis()
    make_fig_surface()
    make_fig_spin()
    make_fig_ndvi()
    print("Generated 4 Paper II PDF figures in paper2/figures/")


if __name__ == "__main__":
    main()
