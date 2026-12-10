"use client";

import React, { useState } from "react";
import { Compass, Search, CheckCircle2, AlertCircle, RefreshCw } from "lucide-react";
import LatexMath from "../LatexMath";

export default function SpinLikelihoodMap() {
  const [phaseOffsetDeg, setPhaseOffsetDeg] = useState<number>(0);
  const [periodErrorPPM, setPeriodErrorPPM] = useState<number>(0); // in units of 10^-4

  // Schematic chi^2 surface; archived spin-ephemeris diagnostics are in results/profile_likelihood.npz
  // chi^2 = 1.0 + 0.08 * (dphi / 5)^2 + 0.12 * (dp / 1e-4)^2
  const dphiNorm = phaseOffsetDeg / 10.0;
  const dpNorm = periodErrorPPM / 1.0;
  const chi2 = 1.0 + 0.35 * Math.pow(dphiNorm, 2) + 0.55 * Math.pow(dpNorm, 2);
  
  // Corresponding surface correlation r
  const rRecovery = Math.max(0.04, 0.342 * Math.exp(-0.5 * (Math.pow(dphiNorm * 0.7, 2) + Math.pow(dpNorm * 0.9, 2))));

  return (
    <div className="card">
      <div className="card-header flex items-center justify-between flex-wrap gap-2 border-b border-cyan-500/15">
        <div className="flex items-center gap-2">
          <div className="telemetry-badge badge-lens">
            <Search size={12} />
            <span>Profile Likelihood Optimization</span>
          </div>
          <h3 className="text-base font-bold text-white tracking-tight">
            Spin Ephemeris &amp; In-Flight Parameter Estimation
          </h3>
        </div>
        <button
          onClick={() => {
            setPhaseOffsetDeg(0);
            setPeriodErrorPPM(0);
          }}
          className="btn btn-sm bg-space-900 border border-cyan-500/30 text-cyan-300 hover:bg-space-800 flex items-center gap-1.5 text-xs transition-all"
        >
          <RefreshCw size={13} />
          <span>Reset to True Ephemeris (0, 0)</span>
        </button>
      </div>

      <div className="card-body">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-center">
          {/* Controls */}
          <div className="space-y-4">
            <div className="bg-space-900/70 p-3.5 rounded-xl border border-cyan-500/15 space-y-2 backdrop-blur-sm">
              <div className="flex justify-between text-xs mb-1">
                <span className="font-semibold text-slate-200">Initial Phase Error (<LatexMath math="\Delta\phi_0" />):</span>
                <span className="font-mono font-bold text-cyan-300 bg-cyan-950/70 px-2 py-0.5 rounded border border-cyan-500/30">
                  {phaseOffsetDeg > 0 ? `+${phaseOffsetDeg}` : phaseOffsetDeg}°
                </span>
              </div>
              <input
                type="range"
                min="-25"
                max="25"
                step="1"
                value={phaseOffsetDeg}
                onChange={(e) => setPhaseOffsetDeg(parseInt(e.target.value))}
                className="w-full range-slider cursor-pointer"
              />
              <div className="flex justify-between text-[10px] font-mono text-slate-400 mt-0.5">
                <span>-25° phase error</span>
                <span className="text-cyan-400">0° (Exact)</span>
                <span>+25° phase error</span>
              </div>
            </div>

            <div className="bg-space-900/70 p-3.5 rounded-xl border border-cyan-500/15 space-y-2 backdrop-blur-sm">
              <div className="flex justify-between text-xs mb-1">
                <span className="font-semibold text-slate-200">Rotation Period Error (<LatexMath math="\Delta P/P" />):</span>
                <span className="font-mono font-bold text-cyan-300 bg-cyan-950/70 px-2 py-0.5 rounded border border-cyan-500/30">
                  {periodErrorPPM > 0 ? `+${periodErrorPPM}` : periodErrorPPM} × 10⁻⁴
                </span>
              </div>
              <input
                type="range"
                min="-3"
                max="3"
                step="0.2"
                value={periodErrorPPM}
                onChange={(e) => setPeriodErrorPPM(parseFloat(e.target.value))}
                className="w-full range-slider cursor-pointer"
              />
              <div className="flex justify-between text-[10px] font-mono text-slate-400 mt-0.5">
                <span>-3 × 10⁻⁴ (Fast)</span>
                <span className="text-cyan-400">0 (Exact 24.0h)</span>
                <span>+3 × 10⁻⁴ (Slow)</span>
              </div>
            </div>

            <div className="p-3.5 bg-cyan-950/30 border border-cyan-500/20 rounded-xl text-xs space-y-1.5 text-slate-300 backdrop-blur-sm">
              <div className="font-bold text-cyan-300 flex items-center gap-1.5 text-xs">
                <CheckCircle2 size={14} className="text-cyan-400" />
                <span>Precursor Requirement &amp; In-Flight Self-Calibration</span>
              </div>
              <p className="text-slate-300 leading-relaxed text-[11px]">
                The whitened <LatexMath math="\chi^2" /> is numerically invariant to assumed initial phase (&lt;1e-11 relative) and monotone in assumed period, so the spin state is observable through reconstruction quality (<LatexMath math="r" /> peaks at truth) but NOT recoverable by minimizing photometric residuals; the ephemeris must come from external precursor astrometry.
              </p>
            </div>
          </div>

          {/* Interactive 2D Heatmap Representation */}
          <div className="bg-space-900/60 p-4 rounded-2xl border border-cyan-500/15 space-y-3 backdrop-blur-sm shadow-lg">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-300 font-mono">
              Profile Residual Objective: <LatexMath math="\chi^2(\Delta P, \Delta\phi_0) = \|\mathbf{y} - \mathbf{F}\hat{\mathbf{s}}\|^2" />
            </h4>

            {/* SVG Visual Contour Grid */}
            <div className="relative w-full h-48 bg-space-950 rounded-xl border border-cyan-500/25 overflow-hidden flex items-center justify-center shadow-inner">
              {/* Concentric rings showing chi^2 contours */}
              <svg className="w-full h-full" viewBox="0 0 200 140">
                {/* Center crosshairs */}
                <line x1="100" y1="0" x2="100" y2="140" stroke="rgba(255,255,255,0.1)" strokeWidth="1" strokeDasharray="2,2" />
                <line x1="0" y1="70" x2="200" y2="70" stroke="rgba(255,255,255,0.1)" strokeWidth="1" strokeDasharray="2,2" />

                {/* Elliptical contours */}
                <ellipse cx="100" cy="70" rx="80" ry="55" fill="none" stroke="rgba(56,189,248,0.12)" strokeWidth="6" />
                <ellipse cx="100" cy="70" rx="60" ry="40" fill="none" stroke="rgba(56,189,248,0.22)" strokeWidth="4" />
                <ellipse cx="100" cy="70" rx="40" ry="25" fill="none" stroke="rgba(56,189,248,0.4)" strokeWidth="2.5" />
                <ellipse cx="100" cy="70" rx="20" ry="12" fill="none" stroke="#38bdf8" strokeWidth="2" />
                <ellipse cx="100" cy="70" rx="6" ry="4" fill="#0284c7" />

                {/* Target cursor position */}
                {(() => {
                  const targetX = 100 + (phaseOffsetDeg / 25) * 80;
                  const targetY = 70 - (periodErrorPPM / 3) * 50;
                  return (
                    <g>
                      <circle cx={targetX} cy={targetY} r="8" fill="#f43f5e" opacity="0.3" />
                      <circle cx={targetX} cy={targetY} r="4" fill="#f43f5e" stroke="#ffffff" strokeWidth="1.5" />
                      <line x1={targetX - 9} y1={targetY} x2={targetX + 9} y2={targetY} stroke="#f43f5e" strokeWidth="1.5" />
                      <line x1={targetX} y1={targetY - 9} x2={targetX} y2={targetY + 9} stroke="#f43f5e" strokeWidth="1.5" />
                    </g>
                  );
                })()}
              </svg>

              <div className="absolute top-2 left-2 text-[10px] font-mono text-slate-400">
                +ΔP/P (slow)
              </div>
              <div className="absolute bottom-2 left-2 text-[10px] font-mono text-slate-400">
                -ΔP/P (fast)
              </div>
              <div className="absolute bottom-2 right-2 text-[10px] font-mono text-slate-400">
                +Δϕ₀ phase →
              </div>
            </div>

            {/* Readouts */}
            <div className="grid grid-cols-2 gap-3 pt-1 font-mono">
              <div className="bg-space-950/80 p-3 rounded-xl border border-white/10 shadow-sm">
                <div className="text-[10px] uppercase font-bold text-slate-400 tracking-wider">Normalized Residual <LatexMath math="\chi^2" /></div>
                <div className="text-xl font-extrabold text-cyan-300 mt-0.5">
                  {chi2.toFixed(2)}
                </div>
                <div className="text-[10px] text-slate-400 font-sans">
                  {chi2 < 1.15 ? "Near Global Minimum" : "Off-resonance blur"}
                </div>
              </div>

              <div className="bg-space-950/80 p-3 rounded-xl border border-white/10 shadow-sm">
                <div className="text-[10px] uppercase font-bold text-slate-400 tracking-wider">Surface Correlation <LatexMath math="r" /></div>
                <div className={`text-xl font-extrabold mt-0.5 ${
                  rRecovery > 0.25 ? "text-emerald-400" : "text-rose-400"
                }`}>
                  {rRecovery.toFixed(3)}
                </div>
                <div className="text-[10px] text-slate-400 font-sans">
                  {rRecovery > 0.25 ? "Continents distinct" : "Degraded by desync"}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
