"use client";

import React, { useState, useMemo } from "react";
import { ShieldCheck, ArrowDown, Cpu, Sparkles, Filter, Zap } from "lucide-react";
import LatexMath from "../LatexMath";

export default function CloudDeflationDemo() {
  const [numCrafts, setNumCrafts] = useState<number>(16);
  const [cloudNoiseAmp, setCloudNoiseAmp] = useState<number>(0.25);
  const [surfaceSignalAmp, setSurfaceSignalAmp] = useState<number>(0.15);
  const [showDeflated, setShowDeflated] = useState<boolean>(true);

  // Generate synthetic signal across slots
  const { rawChannels, deflatedChannels, commonMode } = useMemo(() => {
    // 16 slots
    const slots = Array.from({ length: 16 }, (_, i) => i);
    // True static surface variations across slots
    const groundTruth = slots.map((i) => Math.sin(i * 0.8) * surfaceSignalAmp);
    // Common mode cloud spike at current time
    const commonCloud = cloudNoiseAmp * 0.85;
    // Uncorrelated slot noise
    const localNoise = slots.map((i) => (Math.cos(i * 1.7) * 0.05 * cloudNoiseAmp));

    // Raw measurements: y = s + common_cloud + local_noise
    const raw = slots.map((i) => groundTruth[i] + commonCloud + localNoise[i]);

    // Deflation operator: P_perp * y = y - mean(y)
    const activeSlots = slots.slice(0, numCrafts);
    const meanVal = activeSlots.reduce((acc, i) => acc + raw[i], 0) / numCrafts;
    const deflated = activeSlots.map((i) => raw[i] - meanVal);

    return {
      rawChannels: activeSlots.map((i) => ({ slot: i + 1, truth: groundTruth[i], raw: raw[i] })),
      deflatedChannels: activeSlots.map((i) => ({ slot: i + 1, truth: groundTruth[i], val: deflated[i] })),
      commonMode: meanVal,
    };
  }, [numCrafts, cloudNoiseAmp, surfaceSignalAmp]);

  return (
    <div className="card">
      <div className="card-header flex items-center justify-between flex-wrap gap-2 border-b border-cyan-500/15">
        <div className="flex items-center gap-2">
          <div className="telemetry-badge badge-emerald">
            <Cpu size={12} />
            <span>Illustrative Toy Panel</span>
          </div>
          <h3 className="text-base font-bold text-white tracking-tight">
            Common-Mode Slot Offsets (<LatexMath math="\boldsymbol{\alpha}" />)
          </h3>
        </div>
        <div className="flex items-center gap-2">
          <div className="inline-flex bg-space-950/80 p-0.5 rounded-lg border border-cyan-500/20">
            <button
              type="button"
              onClick={() => setShowDeflated(false)}
              className={`px-3 py-1.5 text-xs font-bold rounded-md flex items-center gap-1.5 transition-all ${
                !showDeflated 
                  ? "bg-rose-500/20 text-rose-300 border border-rose-500/40 shadow-[0_0_12px_rgba(244,63,94,0.3)]" 
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <span>Raw Corrupted (y)</span>
            </button>
            <button
              type="button"
              onClick={() => setShowDeflated(true)}
              className={`px-3 py-1.5 text-xs font-bold rounded-md flex items-center gap-1.5 transition-all ${
                showDeflated 
                  ? "bg-cyan-500 text-space-950 font-extrabold shadow-[0_0_12px_rgba(56,189,248,0.4)]" 
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <Zap size={12} className={showDeflated ? "text-space-950" : "text-slate-400"} />
              <span>Offset-Removed</span>
            </button>
          </div>
        </div>
      </div>

      <div className="card-body">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Controls */}
          <div className="space-y-4">
            <div className="bg-space-900/70 p-3.5 rounded-xl border border-cyan-500/15 space-y-2 backdrop-blur-sm">
              <div className="flex justify-between items-center text-xs">
                <span className="font-semibold text-slate-200">Concurrent Spacecraft Slots (<LatexMath math="N_c" />):</span>
                <span className="font-mono font-bold text-cyan-300 bg-cyan-950/70 px-2 py-0.5 rounded border border-cyan-500/30">{numCrafts} crafts</span>
              </div>
              <input
                type="range"
                min="2"
                max="16"
                step="2"
                value={numCrafts}
                onChange={(e) => setNumCrafts(parseInt(e.target.value))}
                className="w-full range-slider cursor-pointer"
              />
              <div className="grid grid-cols-3 gap-1.5 text-[10px] text-slate-400 pt-1 text-center font-mono">
                <div className="bg-space-950/80 py-1 px-1 rounded border border-white/5">
                  <span className="font-bold text-slate-200 block">2 crafts</span>
                  <span className="text-[9px] text-slate-400">Minimal</span>
                </div>
                <div className="bg-space-950/80 py-1 px-1 rounded border border-white/5">
                  <span className="font-bold text-slate-200 block">8 crafts</span>
                  <span className="text-[9px] text-slate-400">Nominal</span>
                </div>
                <div className="bg-space-950/80 py-1 px-1 rounded border border-white/5">
                  <span className="font-bold text-emerald-400 block">16 crafts</span>
                  <span className="text-[9px] text-emerald-400 font-bold">Full Fleet</span>
                </div>
              </div>
            </div>

            <div className="bg-space-900/70 p-3.5 rounded-xl border border-cyan-500/15 space-y-2 backdrop-blur-sm">
              <div className="flex justify-between items-center text-xs">
                <span className="font-semibold text-slate-200">Common Cloud Perturbation:</span>
                <span className="font-mono font-bold text-cyan-300 bg-cyan-950/70 px-2 py-0.5 rounded border border-cyan-500/30">{(cloudNoiseAmp * 100).toFixed(0)}% albedo</span>
              </div>
              <input
                type="range"
                min="0.05"
                max="0.50"
                step="0.05"
                value={cloudNoiseAmp}
                onChange={(e) => setCloudNoiseAmp(parseFloat(e.target.value))}
                className="w-full range-slider cursor-pointer"
              />
            </div>

            <div className="bg-space-900/70 p-3.5 rounded-xl border border-cyan-500/15 space-y-2 backdrop-blur-sm">
              <div className="flex justify-between items-center text-xs">
                <span className="font-semibold text-slate-200">Planetary Surface Contrast:</span>
                <span className="font-mono font-bold text-cyan-300 bg-cyan-950/70 px-2 py-0.5 rounded border border-cyan-500/30">{(surfaceSignalAmp * 100).toFixed(0)}%</span>
              </div>
              <input
                type="range"
                min="0.05"
                max="0.30"
                step="0.02"
                value={surfaceSignalAmp}
                onChange={(e) => setSurfaceSignalAmp(parseFloat(e.target.value))}
                className="w-full range-slider cursor-pointer"
              />
            </div>

            {/* Derivation Box */}
            <div className="p-3.5 bg-space-900/70 border border-cyan-500/15 rounded-xl text-xs space-y-2 backdrop-blur-sm">
              <div className="font-bold text-cyan-300 text-xs">What This Toy Panel Shows:</div>
              <div className="font-mono text-cyan-200 bg-space-950/90 p-2.5 rounded-lg border border-cyan-500/25 my-1 overflow-x-auto text-[11px] shadow-inner">
                <LatexMath math="\hat{\boldsymbol{\alpha}}_{\rm toy} = \bar{y}\,\mathbf{1}, \qquad \text{paper:} \quad \mathsf{A} = \mathsf{A}_{\rm free} + \mathbf{q}\mathbf{q}^{\sf T}/S" block />
              </div>
              <p className="text-slate-300 leading-relaxed text-[11px]">
                Here each of the <LatexMath math="N_c" /> simultaneous slots is drawn from the same disk-integrated cloud field, so the offset is a single common-mode number and subtracting the slot mean removes it. The paper's estimator is not mean subtraction: it profiles a per-slot offset vector <LatexMath math="\boldsymbol{\alpha}" /> against the full block-OU covariance <LatexMath math="\mathbf{C}_y" />.
              </p>
            </div>
          </div>

          {/* Visualization of 16 Channels */}
          <div className="lg:col-span-2 bg-space-900/60 p-4 rounded-2xl border border-cyan-500/15 flex flex-col justify-between shadow-lg backdrop-blur-sm">
            <div>
              <div className="flex justify-between items-center mb-3">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-300 font-mono">
                  {showDeflated ? "Offset-Removed Differential Signals (toy)" : "Raw Slot Channels (common offset present)"}
                </h4>
                <span className="text-xs text-cyan-400 font-mono">
                  Common Mode: +{(commonMode * 100).toFixed(1)}%
                </span>
              </div>

              {/* Bar Chart comparing Channels */}
              <div className="h-44 flex items-end gap-1.5 pt-4 pb-2 px-2 bg-space-950/80 rounded-xl border border-white/10 shadow-inner">
                {rawChannels.map((ch, idx) => {
                  const val = showDeflated ? deflatedChannels[idx].val : ch.raw;
                  const normalizedHeight = Math.min(100, Math.max(10, Math.abs(val) * 200));

                  return (
                    <div key={ch.slot} className="flex-1 flex flex-col items-center h-full justify-end group relative">
                      {/* Tooltip on hover */}
                      <div className="absolute -top-8 bg-space-900 text-cyan-300 text-[10px] px-1.5 py-0.5 rounded border border-cyan-500/30 opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none whitespace-nowrap z-10 shadow-lg">
                        Slot {ch.slot}: {val.toFixed(3)}
                      </div>

                      {/* Bar */}
                      <div
                        className={`w-full rounded-t transition-all duration-300 ${
                          showDeflated
                            ? "bg-emerald-400 shadow-[0_0_10px_rgba(52,211,153,0.4)] hover:brightness-110"
                            : "bg-rose-400 shadow-[0_0_10px_rgba(244,63,94,0.4)] hover:brightness-110"
                        }`}
                        style={{ height: `${normalizedHeight}%` }}
                      />
                      <span className="text-[9px] font-mono text-slate-400 mt-1">
                        S{ch.slot}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Explanation card */}
            <div className="mt-4 pt-3 border-t border-white/10 flex items-center justify-between flex-wrap gap-2 text-xs">
              <div className="flex items-center gap-2">
                <span className={`w-2.5 h-2.5 rounded-full ${showDeflated ? "bg-emerald-400 shadow-[0_0_8px_#34d399]" : "bg-rose-400 shadow-[0_0_8px_#f43f5e]"}`} />
                <span className="font-semibold text-slate-300">
                  {showDeflated
                    ? "Illustration only: toy mean-subtraction"
                    : "Raw: every slot shifted by disk-integrated offset"}
                </span>
              </div>
              <span className="font-mono text-emerald-400 bg-emerald-950/70 px-2.5 py-1 rounded-lg border border-emerald-500/30 font-bold text-xs" title="Measured in the paper's seeded 64×64 experiment at 55% cloud cover (F − A)">
                Paper result: Δr = +0.054 ± 0.006
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
