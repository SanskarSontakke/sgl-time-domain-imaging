"use client";

import React, { useState } from "react";
import Image from "next/image";
import { Image as ImageIcon, Download, ZoomIn, CheckCircle2, ChevronRight } from "lucide-react";

interface FigureItem {
  id: string;
  num: number;
  title: string;
  filename: string;
  pdfFilename: string;
  caption: string;
  takeaway: string;
  keyMetric: string;
}

const FIGURES: FigureItem[] = [
  {
    id: "fig1",
    num: 1,
    title: "SGL Forward Model & Stochastic Cloud Physics",
    filename: "/figures/fig_model.png",
    pdfFilename: "/figures/fig_model.pdf",
    caption: "Model overview. (a) Discrete aperture-averaged SGL kernel used in this work (points) against the analytic d/(4ρ) tail (line). (b) Synthetic truth surface albedo map (fine grid, seeded, with oceans, continents, and polar caps). (c) A single instantaneous scene during the campaign at mean cloud cover fc ≈ 0.55: rotated, partially illuminated, and modulated by the advecting cloud field. (d) The same scene after convolution with the SGL kernel: the measurement raster sampled across the image cylinder.",
    takeaway: "Sets out the forward model actually inverted: a discrete aperture-averaged kernel, a rotating illuminated scene, and a stochastic OU cloud field, with the convolved raster in (d) as the observable.",
    keyMetric: "Kernel: K(ρ) ∝ d/(4ρ) Aperture-Averaged",
  },
  {
    id: "fig2",
    num: 2,
    title: "Operator Validation Against Analytic Estimates",
    filename: "/figures/fig_validation.png",
    pdfFilename: "/figures/fig_validation.pdf",
    caption: "Validation of the discrete operator: measured deconvolution noise penalty vs. the analytic estimate of Toth & Turyshev (2021). The ~45% difference at n = 128 reflects discrete pixel-averaging of the central singularity and finite-domain boundary attenuation.",
    takeaway: "The discrete operator reproduces the analytic deconvolution-noise scaling, but not to machine precision: the deviation at the largest grid is ~45% and is stated, attributed, and bounded in the caption.",
    keyMetric: "Noise Penalty vs. Analytic; 45% Gap at n=128",
  },
  {
    id: "fig3",
    num: 3,
    title: "Exoplanet Surface Recovery Gallery",
    filename: "/figures/fig_gallery.png",
    pdfFilename: "/figures/fig_gallery.pdf",
    caption: "Reconstruction gallery for the fiducial 87.33-day campaign (n = 64, M_p = 16, t_s = 1800 s, 16-node exposure quadrature). Top row: truth albedo; TDI reconstruction of the rotating cloud-free planet (r = 0.979, SSIM = 0.848); phase-blind coadd (B1) at realized cover 0.56, essentially featureless (r = 0.042). Bottom row, all at realized cover ≈ 0.56: 16-bin phase-binned coadd (B2), white-noise GLS (B3), and TDI.",
    takeaway: "At ~56% realized cloud cover the TDI map recovers the gross hemispheric dichotomy (r = 0.342), while the phase-blind coadd does not — but fine surface features are erased by weather, not recovered.",
    keyMetric: "r = 0.342 at 56% Realized Cover",
  },
  {
    id: "fig4",
    num: 4,
    title: "Reconstruction Fidelity vs. Cloud Cover",
    filename: "/figures/fig_ssim_fc.png",
    pdfFilename: "/figures/fig_ssim_fc.pdf",
    caption: "(a) SSIM and (b) Pearson correlation r as functions of realized cloud cover, across 10 paired seeds; error bars are ±1 SE. Curves: TDI with exact slot profiling (blue), clouds-as-white-noise GLS, 16-bin phase-binned coadd, and the phase-blind coadd.",
    takeaway: "TDI with slot profiling is the best estimator above ~40% cover, but the 16-bin phase-binned coadd matches or beats it at low cover — the gain is weather-driven, not uniform across all conditions.",
    keyMetric: "Pearson r = 0.342 ± 0.008 at 55% Clouds",
  },
  {
    id: "fig5",
    num: 5,
    title: "Factorial Cadence Mechanism Ablation",
    filename: "/figures/fig_cadence.png",
    pdfFilename: "/figures/fig_cadence.pdf",
    caption: "(a) Fidelity r vs. registered revisits per pixel M_p and dwell time t_s at fixed photon budget, for both resource arms (A: 8 h per raster position; B: 90-day wall clock). (b) Effective number of independent looks N_eff against the M_p line for τ_cloud = 1, 2, 4 d, with the arm-A duty cycle η for 45 s/dwell overhead on the second axis.",
    takeaway: "Frequent revisits beat a single long dwell, but the gain saturates: the OU model caps the effective independent looks well below M_p, and in the fixed-wall-clock arm the same doublings buy far less.",
    keyMetric: "r: 0.049 → 0.571 from M_p = 4 → 64 (arm A)",
  },
  {
    id: "fig6",
    num: 6,
    title: "Robustness Suite: Spin Ephemeris & Scale Resolution",
    filename: "/figures/fig_robust.png",
    pdfFilename: "/figures/fig_robust.pdf",
    caption: "(a) Correlation vs. spin-pole tilt and assumed initial-phase error (10 paired seeds). (b) Whitened χ² re-referenced to its own value at zero phase against assumed phase offset for every trial period: the objective is exactly flat (≤10⁻¹¹), while r (right axis) peaks at the truth. (c) Scale-dependent correlation r(ℓ) for the cloud-free and cloudy campaigns (10 seeds, ±1 SE) with the ℓ ≤ 20 grid ceiling marked.",
    takeaway: "r peaks at the true spin state while the likelihood is exactly flat in phase, so the ephemeris must come from an external precursor; resolution is capped by the grid (ℓ ≈ 18–20), and clouds cut the usable band at ℓ ≈ 9.",
    keyMetric: "r Peaks at Truth; Ephemeris from Precursor",
  },
  {
    id: "fig7",
    num: 7,
    title: "Regularization and Cloud-Amplitude Sensitivity",
    filename: "/figures/fig_lamsigma.png",
    pdfFilename: "/figures/fig_lamsigma.pdf",
    caption: "Regularization and assumed-cloud-amplitude sensitivity (10 seeds). (a) Paired Δr against the frozen λ = 3×10⁻³: cloud-free quality peaks near λ = 0.3 and then declines, while cloudy quality keeps rising to the largest weight tested (+0.178 at λ = 10). Bars are ±1 SE. (b) The whitened objective χ²/χ²(3×10⁻³) cannot make that choice: flat to ~0.1% over five decades in the cloudy case. (c) The assumed cloud amplitude: mean paired change in r is ≤ 2.6×10⁻⁴ from 0.25× to 16× the calibrated σ_cl, while χ² spans a factor 8×10⁴.",
    takeaway: "Image quality can improve where the likelihood is blind: neither χ² nor the assumed cloud amplitude selects the regularization weight, so λ is chosen on image quality and disclosed as a tuned prior, not fitted from the data.",
    keyMetric: "r Insensitive to σ_cl (≤2.6×10⁻⁴); χ² Blind",
  },
  {
    id: "fig8",
    num: 8,
    title: "Objective vs. Image Quality, One Panel per Regime",
    filename: "/figures/fig_objective.png",
    pdfFilename: "/figures/fig_objective.pdf",
    caption: "The objective and image quality plotted against each other, one panel per regime (10 seeds each; results/lambda_sweep_f3.npz, lambda_sweep_f0.npz). Each point is one λ, joined in increasing λ; error bars are the seed-to-seed spread of r. Open boxes mark the χ² optimum, the r optimum and the frozen λ = 3×10⁻³. (a) Cloudy: χ² has a shallow interior minimum at λ = 0.1 (43,019.9, 0.13% below the frozen value) while r rises monotonically to the right edge of the tested grid. (b) Cloud-free: the disagreement reverses — χ² increases monotonically with λ, so its optimum is the left edge (λ = 10⁻⁵, where r = 0.9752), while r peaks at λ = 0.3 (0.9916) and SSIM at λ = 1.",
    takeaway: "In neither regime does a truth-blind reading of the objective select the quality optimum: cloudy χ² prefers λ = 0.1 where r = 0.374, two decades below the best quality reachable here (0.520), and cloud-free χ² prefers the boundary λ = 10⁻⁵.",
    keyMetric: "χ² Optimum ≠ r Optimum in Both Regimes",
  },
  {
    id: "fig9",
    num: 9,
    title: "Candidate Exo-Earth Targets & Focal-Line Placement",
    filename: "/figures/fig_targets.png",
    pdfFilename: "/figures/fig_targets.pdf",
    caption: "Celestial placement (equatorial Mollweide) of the five confirmed targets (blue circles), the refuted τ Cet e signal (green square), and their SGL focal directions (orange stars, purple triangle). The gray line marks the ecliptic plane; Ross 128 and Teegarden c focal lines lie in the ecliptic (β_ecl ≈ 0°).",
    takeaway: "Focal-line ecliptic latitude, not distance, sets the departure cost: two of the five confirmed targets are essentially in-plane, while the along-track 90-day tracking requirement for the confirmed set spans 1.34–5.81 km/s. The τ Cet row is illustrative dynamics only — its planet signal has been refuted.",
    keyMetric: "5 Confirmed Targets; Δv 1.34–5.81 km/s",
  },
];

export default function FigureGallery() {
  const [selectedFig, setSelectedFig] = useState<FigureItem>(FIGURES[2]); // Default to Gallery (Fig 3)

  return (
    <div className="card p-5 sm:p-6 space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-3 pb-4 border-b border-white/10">
        <div className="flex items-center gap-2">
          <div className="telemetry-badge">
            <ImageIcon size={14} />
            <span>Publication Figures</span>
          </div>
          <h3 className="text-lg sm:text-xl font-serif font-normal text-white">
            High-Resolution Manuscript Figures
          </h3>
        </div>
        <a
          href={selectedFig.pdfFilename}
          download
          className="btn btn-sm btn-primary text-xs flex items-center gap-1.5 font-medium"
        >
          <Download size={13} />
          <span>Download Figure {selectedFig.num} Vector PDF</span>
        </a>
      </div>

      <div>
        {/* Figure Selector Pills */}
        <div className="flex flex-wrap gap-2 mb-5 pb-3 border-b border-white/10">
          {FIGURES.map((fig) => (
            <button
              key={fig.id}
              onClick={() => setSelectedFig(fig)}
              className={`px-3 py-1.5 rounded-lg text-xs font-mono font-medium transition-all border ${
                selectedFig.id === fig.id
                  ? "bg-blue-600 text-white border-blue-500 shadow-paper font-semibold"
                  : "bg-space-950/80 text-slate-400 hover:text-white border-white/5"
              }`}
            >
              Fig {fig.num}: {fig.title.split(":")[0]}
            </button>
          ))}
        </div>

        {/* Active Figure Card */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Image Display */}
          <div className="lg:col-span-8 bg-space-950 p-4 rounded-xl border border-white/10 flex flex-col items-center justify-center shadow-inner">
            <div className="relative w-full rounded-lg overflow-hidden bg-space-900 border border-white/5 flex items-center justify-center">
              <img
                src={selectedFig.filename}
                alt={selectedFig.title}
                className="w-full h-auto object-contain max-h-[520px]"
              />
            </div>
          </div>

          {/* Details & Takeaway */}
          <div className="lg:col-span-4 space-y-4">
            <div>
              <span className="text-xs font-mono font-medium text-blue-400 uppercase tracking-wider">
                Figure {selectedFig.num} of {FIGURES.length}
              </span>
              <h4 className="text-base sm:text-lg font-serif font-normal text-white mt-1">
                {selectedFig.title}
              </h4>
            </div>

            <div className="p-4 bg-space-900 rounded-xl border border-white/10 text-xs space-y-1.5">
              <div className="font-semibold text-slate-200 flex items-center gap-1.5 font-mono">
                <CheckCircle2 size={14} className="text-blue-400" />
                <span>Executive Finding:</span>
              </div>
              <p className="text-slate-300 leading-relaxed font-sans">
                {selectedFig.takeaway}
              </p>
            </div>

            <div className="bg-space-950/90 p-4 rounded-xl border border-white/5 text-xs space-y-1.5">
              <div className="text-slate-400 font-mono font-medium uppercase tracking-wider text-[10px]">
                Formal Paper Caption:
              </div>
              <p className="font-serif italic text-slate-300/90 leading-relaxed text-xs">
                {selectedFig.caption}
              </p>
            </div>

            <div className="bg-space-950 p-3.5 rounded-xl border border-white/10 flex justify-between items-center text-xs">
              <span className="text-slate-400 font-medium">Quantitative Metric:</span>
              <span className="font-mono font-semibold text-blue-300 bg-space-900 px-2.5 py-1 rounded-md border border-white/10">
                {selectedFig.keyMetric}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
