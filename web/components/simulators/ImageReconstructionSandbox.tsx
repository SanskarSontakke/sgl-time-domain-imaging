"use client";

import React, { useState, useRef, useEffect } from "react";
import { Play, RotateCcw, Sliders, Cpu, Sparkles, CheckCircle2, ShieldCheck, Zap, Layers, Info } from "lucide-react";
import { RECONSTRUCTION_DATA } from "../../data/reconstructionMaps";
import LatexMath from "../LatexMath";

type ColormapMode = "natural" | "cividis";
type InversionMethod = "gls" | "white" | "b2";

export default function ImageReconstructionSandbox() {
  const [fcIndex, setFcIndex] = useState<number>(1); // Default to 25% for high clarity
  const [method, setMethod] = useState<InversionMethod>("gls");
  const [colormap, setColormap] = useState<ColormapMode>("natural");
  const [numCrafts, setNumCrafts] = useState<number>(16);
  const [isSimulating, setIsSimulating] = useState<boolean>(false);
  const [progress, setProgress] = useState<number>(100);

  const canvasTruthRef = useRef<HTMLCanvasElement | null>(null);
  const canvasObsRef = useRef<HTMLCanvasElement | null>(null);
  const canvasReconRef = useRef<HTMLCanvasElement | null>(null);

  const fcValues = [0.0, 0.25, 0.40, 0.55, 0.70];
  const activeFc = fcValues[fcIndex];
  const fcKey = `fc_${fcIndex}` as keyof typeof RECONSTRUCTION_DATA.clouds;

  // Real Pearson r and SSIM directly from publication simulation results
  // (payload rows are ordered [profiled TDI, white-noise GLS, phase-binned
  // coadd], matching the selector below; means over the 10 paired seeds).
  const methodRowIdx = method === "gls" ? 0 : method === "white" ? 1 : 2;
  const baseR = RECONSTRUCTION_DATA.pearson[methodRowIdx][fcIndex];
  const baseSSIM = RECONSTRUCTION_DATA.ssim[methodRowIdx][fcIndex];

  // Fleet size is an *illustrative* control only.  Every r and SSIM shown here
  // is an archived number computed at the nominal N_sc = 16 (Table 1); the
  // paired ablation in the paper compares slot profiling against a fit that
  // ignores the offsets at that same fleet size, so there is no archived
  // N_sc-dependence of r to plot and inventing one would be worse than
  // disclosing none.  The maps and metrics therefore do not move with the
  // slider; the caption next to the slider says so.
  const currentR = Math.max(0.01, Math.min(0.999, baseR));
  const currentSSIM = Math.max(0.01, Math.min(0.999, baseSSIM));

  const runSimulation = () => {
    setIsSimulating(true);
    setProgress(0);

    let step = 0;
    const interval = setInterval(() => {
      step += 20;
      setProgress(Math.min(100, step));

      if (step >= 100) {
        clearInterval(interval);
        setIsSimulating(false);
      }
    }, 90);
  };

  // Helper to render an RGB matrix onto a canvas with smooth scaling
  const drawRgbToCanvas = (
    canvas: HTMLCanvasElement, 
    rgbMatrix: any, 
    cloudMatrix?: any
  ) => {
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const rows = 36;
    const cols = 72;

    const offscreen = document.createElement("canvas");
    offscreen.width = cols;
    offscreen.height = rows;
    const offCtx = offscreen.getContext("2d");
    if (!offCtx) return;

    const imgData = offCtx.createImageData(cols, rows);

    for (let y = 0; y < rows; y++) {
      for (let x = 0; x < cols; x++) {
        const idx = (y * cols + x) * 4;
        const rgb = rgbMatrix[y][x];

        let r = rgb[0];
        let g = rgb[1];
        let b = rgb[2];

        // Cloud blend for Panel (b)
        if (cloudMatrix && activeFc > 0) {
          const opac = cloudMatrix[y] ? cloudMatrix[y][x] : 0;
          if (opac > 0.20) {
            const alpha = Math.min(0.88, (opac - 0.20) * 0.55 + 0.30);
            r = Math.round(r * (1 - alpha) + 245 * alpha);
            g = Math.round(g * (1 - alpha) + 248 * alpha);
            b = Math.round(b * (1 - alpha) + 255 * alpha);
          }
        }

        imgData.data[idx] = r;
        imgData.data[idx + 1] = g;
        imgData.data[idx + 2] = b;
        imgData.data[idx + 3] = 255;
      }
    }

    offCtx.putImageData(imgData, 0, 0);

    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(offscreen, 0, 0, canvas.width, canvas.height);
  };

  // Redraw whenever parameters change
  useEffect(() => {
    const isCividis = colormap === "cividis";
    const truthMatrix = isCividis ? RECONSTRUCTION_DATA.cividis_truth : RECONSTRUCTION_DATA.natural_truth;
    const cloudMatrix = RECONSTRUCTION_DATA.clouds[fcKey];

    // Method matrix selector
    let reconMatrix: any = truthMatrix;
    if (method === "gls") {
      reconMatrix = isCividis 
        ? RECONSTRUCTION_DATA.gls_cividis[fcKey] 
        : RECONSTRUCTION_DATA.gls_natural[fcKey];
    } else if (method === "white") {
      reconMatrix = isCividis 
        ? RECONSTRUCTION_DATA.white_cividis[fcKey] 
        : RECONSTRUCTION_DATA.white_natural[fcKey];
    } else {
      reconMatrix = isCividis 
        ? RECONSTRUCTION_DATA.b2_cividis[fcKey] 
        : RECONSTRUCTION_DATA.b2_natural[fcKey];
    }

    // 1. Draw Ground Truth
    if (canvasTruthRef.current) {
      drawRgbToCanvas(canvasTruthRef.current, truthMatrix);
    }

    // 2. Draw Observations with OU Clouds
    if (canvasObsRef.current) {
      drawRgbToCanvas(canvasObsRef.current, truthMatrix, cloudMatrix);
    }

    // 3. Draw Reconstructed Output
    if (canvasReconRef.current) {
      drawRgbToCanvas(canvasReconRef.current, reconMatrix);
    }
  }, [fcIndex, method, colormap, numCrafts]);

  return (
    <div className="card">
      {/* Header with clean responsive spacing and segmented colormap switch */}
      <div className="card-header flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-cyan-500/15">
        <div className="space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="telemetry-badge badge-lens">
              <Sparkles size={12} />
              <span>Interactive Laboratory</span>
            </span>
            <span className="text-xs text-slate-400 font-mono font-medium">
              Reproducible Simulation Suite
            </span>
          </div>
          <h3 className="text-base sm:text-lg font-bold text-white tracking-tight">
            End-to-End Image Reconstruction Sandbox
          </h3>
        </div>

        <div className="flex items-center gap-2.5 self-start sm:self-auto shrink-0 flex-wrap">
          {/* Segmented Colormap Toggle */}
          <div className="inline-flex rounded-lg border border-cyan-500/20 bg-space-950/80 p-0.5 text-xs shadow-inner">
            <button
              type="button"
              onClick={() => setColormap("natural")}
              className={`px-3 py-1 rounded-md transition-all text-xs ${
                colormap === "natural" 
                  ? "bg-cyan-500 text-space-950 font-extrabold shadow-[0_0_12px_rgba(56,189,248,0.4)]" 
                  : "text-slate-400 hover:text-slate-200 font-medium"
              }`}
            >
              Natural Earth
            </button>
            <button
              type="button"
              onClick={() => setColormap("cividis")}
              className={`px-3 py-1 rounded-md transition-all text-xs ${
                colormap === "cividis" 
                  ? "bg-cyan-500 text-space-950 font-extrabold shadow-[0_0_12px_rgba(56,189,248,0.4)]" 
                  : "text-slate-400 hover:text-slate-200 font-medium"
              }`}
            >
              Cividis
            </button>
          </div>

          <button
            onClick={runSimulation}
            disabled={isSimulating}
            className="btn btn-sm text-xs flex items-center gap-1.5 px-3.5 py-1.5 bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold rounded-lg shadow-[0_0_15px_rgba(56,189,248,0.35)] hover:brightness-110 active:scale-95 transition-all cursor-pointer"
          >
            {isSimulating ? (
              <>
                <RotateCcw size={13} className="animate-spin text-cyan-200" />
                <span>Inverting ({progress}%)...</span>
              </>
            ) : (
              <>
                <Play size={13} className="text-cyan-200" />
                <span>Run Inversion</span>
              </>
            )}
          </button>
        </div>
      </div>

      <div className="card-body space-y-6">
        {/* 3-Panel Physics Display */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {/* Panel 1: Ground Truth */}
          <div className="bg-space-900/60 p-3 sm:p-3.5 rounded-2xl border border-cyan-500/15 flex flex-col justify-between shadow-lg backdrop-blur-sm">
            <div className="w-full flex flex-col gap-0.5 mb-2.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 font-bold text-xs text-white">
                  <span className="w-2 h-2 rounded-full bg-emerald-400 shrink-0 shadow-[0_0_8px_#34d399]" />
                  <span>(a) Ground Truth</span>
                </div>
                <span className="text-[10px] text-cyan-300 font-mono font-semibold bg-space-950/80 border border-cyan-500/20 px-2 py-0.5 rounded-md">
                  36×72 Map
                </span>
              </div>
              <div className="text-[10px] text-slate-400 pl-3.5">Exo-Earth Surface Albedo</div>
            </div>

            <div className="w-full aspect-[2/1] rounded-xl overflow-hidden border border-cyan-500/25 shadow-inner bg-space-950">
              <canvas ref={canvasTruthRef} width={288} height={144} className="w-full h-full block" />
            </div>

            <div className="text-[11px] text-slate-400 mt-2.5 text-center leading-tight">
              Synthetic Earth-like albedo field (truth seed 7, 36×72 grid)
            </div>
          </div>

          {/* Panel 2: Cloud-Corrupted Stream */}
          <div className="bg-space-900/60 p-3 sm:p-3.5 rounded-2xl border border-cyan-500/15 flex flex-col justify-between shadow-lg backdrop-blur-sm">
            <div className="w-full flex flex-col gap-0.5 mb-2.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 font-bold text-xs text-white">
                  <span className="w-2 h-2 rounded-full bg-amber-400 shrink-0 shadow-[0_0_8px_#fbbf24]" />
                  <span>(b) Corrupted Stream</span>
                </div>
                <span className="text-[10px] text-amber-300 font-mono font-bold bg-amber-950/60 border border-amber-500/30 px-2 py-0.5 rounded-md">
                  {(activeFc * 100).toFixed(0)}% Clouds
                </span>
              </div>
              <div className="text-[10px] text-slate-400 pl-3.5">OU Stochastic Weather Field</div>
            </div>

            <div className="w-full aspect-[2/1] rounded-xl overflow-hidden border border-cyan-500/25 shadow-inner bg-space-950">
              <canvas ref={canvasObsRef} width={288} height={144} className="w-full h-full block" />
            </div>

            <div className="text-[11px] text-slate-400 mt-2.5 text-center leading-tight">
              Spatio-temporal Ornstein-Uhlenbeck cloud advection
            </div>
          </div>

          {/* Panel 3: Inversion Output */}
          <div className="bg-space-900/60 p-3 sm:p-3.5 rounded-2xl border border-cyan-500/15 flex flex-col justify-between shadow-lg backdrop-blur-sm">
            <div className="w-full flex flex-col gap-0.5 mb-2.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 font-bold text-xs text-white">
                  <span className="w-2 h-2 rounded-full bg-cyan-400 shrink-0 shadow-[0_0_8px_#38bdf8]" />
                  <span>(c) Reconstructed Map</span>
                </div>
                <span className="text-[10px] text-cyan-300 font-mono font-bold bg-cyan-950/60 border border-cyan-500/30 px-2 py-0.5 rounded-md">
                  {method === "gls" ? "TDI Deflated" : method === "white" ? "White Noise" : "Coaddition"}
                </span>
              </div>
              <div className="text-[10px] text-slate-400 pl-3.5">GLS Inverse Solution m̂</div>
            </div>

            <div className="w-full aspect-[2/1] rounded-xl overflow-hidden border border-cyan-500/25 shadow-inner bg-space-950 relative">
              <canvas ref={canvasReconRef} width={288} height={144} className="w-full h-full block" />
              {isSimulating && (
                <div className="absolute inset-0 bg-space-950/85 backdrop-blur-[3px] flex flex-col items-center justify-center text-white z-10 animate-fadeIn p-3 text-center">
                  <RotateCcw className="animate-spin text-cyan-400 mb-2" size={24} />
                  <span className="text-xs font-mono font-bold tracking-wider uppercase text-cyan-300">
                    Inverting Time-Series ({progress}%)
                  </span>
                  <div className="mt-2 px-3 py-1 bg-space-900/90 rounded-md border border-cyan-500/30 text-xs shadow-md">
                    <LatexMath math="\hat{\mathbf{m}} = \left( \mathbf{F}^T \mathbf{C}_y^{-1} \mathbf{F} + \mathbf{\Lambda} \right)^{-1} \mathbf{F}^T \mathbf{C}_y^{-1} \mathbf{y}" />
                  </div>
                </div>
              )}
            </div>

            <div className="text-[11px] text-emerald-400 font-bold mt-2.5 text-center font-mono">
              r = {currentR.toFixed(3)} | SSIM = {currentSSIM.toFixed(3)}
            </div>
          </div>
        </div>

        {/* Interactive Controls Bar */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
          {/* Cloud Cover Slider */}
          <div className="bg-space-900/70 p-3.5 rounded-xl border border-cyan-500/15 space-y-2 flex flex-col justify-between backdrop-blur-sm">
            <div>
              <div className="flex justify-between items-center text-xs mb-1.5">
                <label className="font-semibold text-slate-200">Cloud Fraction (fc):</label>
                <span className="font-mono font-bold text-cyan-300 bg-cyan-950/70 px-2 py-0.5 rounded border border-cyan-500/30">{(activeFc * 100).toFixed(0)}% cover</span>
              </div>
              <input
                type="range"
                min="0"
                max="4"
                step="1"
                value={fcIndex}
                onChange={(e) => setFcIndex(parseInt(e.target.value))}
                className="w-full range-slider cursor-pointer"
              />
            </div>
            <div className="flex justify-between text-[10px] text-slate-400 pt-1 font-mono">
              <span className={fcIndex === 0 ? "text-cyan-400 font-bold" : ""}>0%</span>
              <span className={fcIndex === 1 ? "text-cyan-400 font-bold" : ""}>25%</span>
              <span className={fcIndex === 2 ? "text-cyan-400 font-bold" : ""}>40%</span>
              <span className={fcIndex === 3 ? "text-emerald-400 font-bold underline" : ""}>55% (Earth)</span>
              <span className={fcIndex === 4 ? "text-cyan-400 font-bold" : ""}>70%</span>
            </div>
          </div>

          {/* Inversion Algorithm Selector */}
          <div className="bg-space-900/70 p-3.5 rounded-xl border border-cyan-500/15 space-y-2 flex flex-col justify-between backdrop-blur-sm">
            <div>
              <label className="font-semibold text-slate-200 block mb-1.5">Inversion Algorithm</label>
              <select
                value={method}
                onChange={(e) => setMethod(e.target.value as InversionMethod)}
                className="w-full p-2.5 rounded-lg border border-cyan-500/30 bg-space-950 text-white font-semibold text-xs leading-normal cursor-pointer focus:ring-2 focus:ring-cyan-500 focus:outline-none"
              >
                <option value="gls">TDI (Deflated GLS) [Our Method]</option>
                <option value="white">Naive White-Noise GLS</option>
                <option value="b2">Phase-Binned Coaddition</option>
              </select>
            </div>
            <div className="text-[10px] text-slate-400 leading-tight pt-1">
              {method === "gls" ? (
                <span className="flex items-center gap-1 flex-wrap text-emerald-400 font-medium">
                  Anchored profiling of simultaneous slot offsets <LatexMath math="\boldsymbol{\alpha}" /> with covariance <LatexMath math="\mathbf{C}_y" />
                </span>
              ) : method === "white" ? (
                <span className="flex items-center gap-1 flex-wrap text-slate-400">
                  Disregards cloud correlations (<LatexMath math="\mathbf{C}_y \to \sigma^2 \mathbf{I}" />)
                </span>
              ) : (
                <span className="text-rose-400">Averages observations, suffering rotational smearing</span>
              )}
            </div>
          </div>

          {/* Spacecraft Fleet Size */}
          <div className="bg-space-900/70 p-3.5 rounded-xl border border-cyan-500/15 space-y-2 flex flex-col justify-between sm:col-span-2 lg:col-span-1 backdrop-blur-sm">
            <div>
              <div className="flex justify-between items-center text-xs mb-1.5">
                <label className="font-semibold text-slate-200">Spacecraft Fleet:</label>
                <span className="font-mono font-bold text-emerald-400 bg-emerald-950/60 px-2 py-0.5 rounded border border-emerald-500/30">{numCrafts} Spacecraft</span>
              </div>
              <input
                type="range"
                min="1"
                max="32"
                step="1"
                value={numCrafts}
                onChange={(e) => setNumCrafts(parseInt(e.target.value))}
                className="w-full range-slider cursor-pointer"
              />
            </div>
            <div className="grid grid-cols-3 gap-1 text-[10px] text-slate-400 pt-1 text-center font-mono">
              <span className={numCrafts === 1 ? "text-cyan-400 font-bold" : ""}>1 (Single)</span>
              <span className={numCrafts === 16 ? "text-emerald-400 font-bold underline" : ""}>16 (Nominal)</span>
              <span className={numCrafts === 32 ? "text-cyan-400 font-bold" : ""}>32 (Dense)</span>
            </div>
            <div className="text-[10px] text-amber-300/80 leading-tight pt-1">
              Illustrative only. Every archived number on this screen was
              computed at the nominal N_sc = 16; the paper has no measured
              fleet-size dependence of r, so the maps and metrics above do not
              change with this slider.
            </div>
          </div>
        </div>

        {/* Live Metrics Readout Bar */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 sm:gap-3">
          <div className="bg-space-900/80 p-3.5 rounded-xl border border-white/10 shadow-sm backdrop-blur-sm">
            <div className="text-[10px] uppercase font-bold text-slate-400 truncate tracking-wider font-mono">Pearson Fidelity (r)</div>
            <div className={`text-xl font-extrabold font-mono mt-0.5 ${currentR > 0.3 ? "text-emerald-400" : "text-amber-400"}`}>
              {currentR.toFixed(3)}
            </div>
            <div className="text-[10px] text-slate-400">Benchmark: 0.342 at fc=0.55</div>
          </div>

          <div className="bg-space-900/80 p-3.5 rounded-xl border border-white/10 shadow-sm backdrop-blur-sm">
            <div className="text-[10px] uppercase font-bold text-slate-400 truncate tracking-wider font-mono">Structural SSIM</div>
            <div className="text-xl font-extrabold font-mono text-cyan-300 mt-0.5">{currentSSIM.toFixed(3)}</div>
            <div className="text-[10px] text-slate-400">Coastline shape index</div>
          </div>

          <div className="bg-space-900/80 p-3.5 rounded-xl border border-white/10 shadow-sm backdrop-blur-sm">
            <div className="text-[10px] uppercase font-bold text-slate-400 truncate tracking-wider font-mono">Slot-Profiling Benefit</div>
            <div className="text-xl font-extrabold font-mono text-emerald-400 mt-0.5">
              {method === "gls" ? "+0.054 Δr" : "0.000"}
            </div>
            <div className="text-[10px] text-slate-400">
              {method === "gls" ? "Paired ablation F−A: ±0.006 (10/10 seeds)" : "Inactive for this estimator"}
            </div>
          </div>

          <div className="bg-space-900/80 p-3.5 rounded-xl border border-white/10 shadow-sm backdrop-blur-sm">
            <div className="text-[10px] uppercase font-bold text-slate-400 truncate tracking-wider font-mono">Effective Harmonic Degree</div>
            <div className="text-xl font-extrabold font-mono text-cyan-400 mt-0.5">
              {activeFc === 0 ? "\u2113 \u2264 20" : "\u2113 \u2248 9"}
            </div>
            <div className="text-[10px] text-slate-400">
              {activeFc === 0 ? "Grid ceiling (36\u00d772)" : "r(\u2113) \u2265 0.5 band (\u22482200 km)"}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

