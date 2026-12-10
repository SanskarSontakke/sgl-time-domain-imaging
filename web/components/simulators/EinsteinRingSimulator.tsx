"use client";

import React, { useState, useRef, useEffect } from "react";
import { Eye, Sun, Sliders, Shield, Info, CheckCircle2, Zap } from "lucide-react";
import LatexMath from "../LatexMath";

export default function EinsteinRingSimulator() {
  const [rhoMeters, setRhoMeters] = useState<number>(0.5); // Off-axis displacement in meters
  const [coronagraph, setCoronagraph] = useState<boolean>(true); // Solar coronagraph mask active
  const [wavelengthNm, setWavelengthNm] = useState<number>(550); // Wavelength in nm
  const [dwellSec, setDwellSec] = useState<number>(1800);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  // Turyshev & Toth 2020 kernel K(rho) = d / (4 * rho)
  const d = 1.0; // 1m aperture
  const kernelVal = rhoMeters > 0.05 ? (d / (4 * rhoMeters)) : (d / (4 * 0.05));
  
  // Per-sample SNR based on dwell and rho
  const baseSnr = 43.16; // At 1800s dwell
  const snr = (baseSnr * Math.sqrt(dwellSec / 1800) * (coronagraph ? 1.0 : 0.04)).toFixed(1);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const w = canvas.width;
    const h = canvas.height;
    const cx = w / 2;
    const cy = h / 2;

    // Background deep space
    ctx.fillStyle = "#090d16";
    ctx.fillRect(0, 0, w, h);

    // If coronagraph is OFF, draw intense blinding solar corona glare
    if (!coronagraph) {
      const glare = ctx.createRadialGradient(cx, cy, 30, cx, cy, Math.min(w, h) * 0.48);
      glare.addColorStop(0, "rgba(255, 240, 200, 0.95)");
      glare.addColorStop(0.3, "rgba(255, 180, 50, 0.65)");
      glare.addColorStop(0.7, "rgba(255, 120, 20, 0.3)");
      glare.addColorStop(1, "rgba(0, 0, 0, 0)");
      ctx.fillStyle = glare;
      ctx.beginPath();
      ctx.arc(cx, cy, Math.min(w, h) * 0.48, 0, Math.PI * 2);
      ctx.fill();

      // Blinding message
      ctx.fillStyle = "#fef08a";
      ctx.font = "bold 12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("⚠️ Residual Solar Corona (7.7×10⁴× Exoplanet Signal)", cx, cy + 80);
      ctx.font = "10px sans-serif";
      ctx.fillText("Activate Coronagraph to isolate Einstein Ring", cx, cy + 96);
    } else {
      // Coronagraph occulting disk (blocking direct solar disk)
      const occRadius = Math.min(w, h) * 0.32;
      ctx.fillStyle = "#030712";
      ctx.beginPath();
      ctx.arc(cx, cy, occRadius, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "#1e293b";
      ctx.lineWidth = 1.5;
      ctx.stroke();

      // Occulter label
      ctx.fillStyle = "#475569";
      ctx.font = "10px monospace";
      ctx.textAlign = "center";
      ctx.fillText("CORONAGRAPH OCCULTER", cx, cy - 6);
      ctx.fillText("(BLOCKS SOLAR LIMB)", cx, cy + 8);

      // Einstein Ring / Arclets
      // Ring radius corresponds to solar limb deflection angle
      const ringRadius = Math.min(w, h) * 0.35;

      // When rho is zero, perfect symmetric ring
      // When rho > 0, breaks into 2 arclets separated by angle
      const arcSpread = Math.max(0.1, Math.PI - (rhoMeters / 4.0) * (Math.PI * 0.8));
      const ringAlpha = Math.min(1.0, Math.max(0.15, 1.2 / (1.0 + rhoMeters * 0.8)));

      // Color based on wavelength
      let ringColor = "rgba(56, 189, 248,"; // default visible blue
      if (wavelengthNm > 750) ringColor = "rgba(244, 63, 94,"; // NIR
      else if (wavelengthNm > 500) ringColor = "rgba(34, 197, 94,"; // Green

      ctx.save();
      ctx.lineWidth = Math.max(2, 6 - rhoMeters);
      ctx.shadowBlur = 12;
      ctx.shadowColor = ringColor + " 0.9)";
      ctx.strokeStyle = ringColor + ` ${ringAlpha})`;

      if (rhoMeters < 0.15) {
        // Complete Einstein ring
        ctx.beginPath();
        ctx.arc(cx, cy, ringRadius, 0, Math.PI * 2);
        ctx.stroke();
      } else {
        // Two arclets opposite each other
        const angleOffset = 0.2;
        ctx.beginPath();
        ctx.arc(cx, cy, ringRadius, -arcSpread / 2 + angleOffset, arcSpread / 2 + angleOffset);
        ctx.stroke();

        ctx.beginPath();
        ctx.arc(cx, cy, ringRadius, Math.PI - arcSpread / 2 + angleOffset, Math.PI + arcSpread / 2 + angleOffset);
        ctx.stroke();
      }
      ctx.restore();

      // Telescope Pupil Crosshairs
      ctx.strokeStyle = "rgba(255, 255, 255, 0.2)";
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(cx - ringRadius - 20, cy);
      ctx.lineTo(cx + ringRadius + 20, cy);
      ctx.moveTo(cx, cy - ringRadius - 20);
      ctx.lineTo(cx, cy + ringRadius + 20);
      ctx.stroke();
      ctx.setLineDash([]);

      // Status annotation
      ctx.fillStyle = "#38bdf8";
      ctx.font = "bold 11px monospace";
      ctx.textAlign = "center";
      if (rhoMeters < 0.15) {
        ctx.fillText("ON-AXIS: PERFECT EINSTEIN RING (μ ~ 10¹¹)", cx, h - 16);
      } else {
        ctx.fillText(`OFF-AXIS (ρ = ${rhoMeters.toFixed(2)}m): TWO GRAVITATIONAL ARCS`, cx, h - 16);
      }
    }
  }, [rhoMeters, coronagraph, wavelengthNm]);

  return (
    <div className="card">
      <div className="card-header flex items-center justify-between flex-wrap gap-2 border-b border-cyan-500/15">
        <div className="flex items-center gap-2">
          <div className="telemetry-badge badge-lens">
            <Eye size={12} />
            <span>Wave-Optics Simulator</span>
          </div>
          <h3 className="text-base font-bold text-white tracking-tight">
            Telescope Pupil Camera: Einstein Ring &amp; Coronagraph
          </h3>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setCoronagraph(!coronagraph)}
            className={`btn btn-sm text-xs flex items-center gap-1.5 transition-all ${
              coronagraph
                ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/40 hover:bg-emerald-500/30"
                : "bg-rose-500/20 text-rose-300 border-rose-500/40 hover:bg-rose-500/30 shadow-[0_0_15px_rgba(244,63,94,0.3)] animate-pulse"
            }`}
          >
            <Shield size={13} />
            <span>{coronagraph ? "Coronagraph: Active (Masked)" : "Coronagraph: Off (Solar Glare)"}</span>
          </button>
        </div>
      </div>

      <div className="card-body space-y-6">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
          {/* Canvas Display */}
          <div className="lg:col-span-7 flex flex-col items-center">
            <div className="w-full max-w-[420px] aspect-square rounded-2xl overflow-hidden border border-cyan-500/25 shadow-[0_0_30px_rgba(56,189,248,0.12)] bg-space-950 relative">
              <canvas ref={canvasRef} width={380} height={380} className="w-full h-full block" />
            </div>
            <div className="text-[11px] text-slate-400 mt-2.5 text-center flex items-center gap-1.5 font-mono">
              <span className="w-2 h-2 rounded-full bg-cyan-400 animate-ping inline-block" />
              Field of View: 1-meter aperture telescope at 650 AU looking back at the Sun
            </div>
          </div>

          {/* Interactive Controls & Live Physics */}
          <div className="lg:col-span-5 space-y-4 text-xs">
            {/* Off-axis slider */}
            <div className="bg-space-900/70 p-3.5 rounded-xl border border-cyan-500/15 space-y-2 backdrop-blur-sm">
              <div className="flex justify-between items-center text-xs">
                <span className="font-semibold text-slate-200">Off-Axis Displacement (<LatexMath math="\rho" />):</span>
                <span className="font-mono font-bold text-cyan-300 bg-cyan-950/70 px-2 py-0.5 rounded border border-cyan-500/30">{rhoMeters.toFixed(2)} meters</span>
              </div>
              <input
                type="range"
                min="0.0"
                max="4.0"
                step="0.05"
                value={rhoMeters}
                onChange={(e) => setRhoMeters(parseFloat(e.target.value))}
                className="w-full range-slider cursor-pointer"
              />
              <div className="grid grid-cols-3 gap-1.5 text-[10px] text-slate-400 pt-1 text-center font-mono">
                <div className="bg-space-950/80 py-1 px-1 rounded border border-white/5">
                  <span className="font-bold text-slate-200 block">0.0 m</span>
                  <span className="text-[9px] text-cyan-400/80">Perfect Ring</span>
                </div>
                <div className="bg-space-950/80 py-1 px-1 rounded border border-white/5">
                  <span className="font-bold text-slate-200 block">1.0 m</span>
                  <span className="text-[9px] text-amber-400/80">Shear Arc</span>
                </div>
                <div className="bg-space-950/80 py-1 px-1 rounded border border-white/5">
                  <span className="font-bold text-slate-200 block">4.0 m</span>
                  <span className="text-[9px] text-slate-500">Faded Arcs</span>
                </div>
              </div>
            </div>

            {/* Wavelength selector */}
            <div className="bg-space-900/70 p-3.5 rounded-xl border border-cyan-500/15 space-y-2 backdrop-blur-sm">
              <div className="flex justify-between items-center text-xs">
                <span className="font-semibold text-slate-200">Observation Wavelength (<LatexMath math="\lambda" />):</span>
                <span className="font-mono font-bold text-cyan-300 bg-cyan-950/70 px-2 py-0.5 rounded border border-cyan-500/30">{wavelengthNm} nm</span>
              </div>
              <div className="grid grid-cols-3 gap-1.5 pt-1">
                {[
                  { label: "Visible Blue (450nm)", val: 450 },
                  { label: "Visible Green (550nm)", val: 550 },
                  { label: "Near-IR (850nm)", val: 850 },
                ].map((w) => (
                  <button
                    key={w.val}
                    type="button"
                    onClick={() => setWavelengthNm(w.val)}
                    className={`py-1.5 px-1 rounded-lg text-[10px] font-bold border transition-all ${
                      wavelengthNm === w.val
                        ? "bg-cyan-500 text-space-950 border-cyan-400 font-extrabold shadow-[0_0_12px_rgba(56,189,248,0.4)]"
                        : "bg-space-950/60 text-slate-300 border-white/10 hover:border-cyan-500/30 hover:bg-space-800"
                    }`}
                  >
                    {w.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Derivation summary */}
            <div className="p-3.5 bg-cyan-950/30 border border-cyan-500/20 rounded-xl space-y-2 backdrop-blur-sm">
              <div className="font-bold text-cyan-300 flex items-center gap-1.5 text-xs">
                <CheckCircle2 size={14} className="text-cyan-400" />
                <span>Wave-Optics Kernel Law:</span>
              </div>
              <div className="bg-space-950/90 p-2.5 rounded-lg border border-cyan-500/25 font-mono text-center text-xs text-cyan-200 shadow-inner">
                <LatexMath math="K(\rho) \approx \frac{d}{4\rho} \quad \text{for } \rho \ge d/2" block />
              </div>
              <p className="text-[11px] text-slate-300 leading-relaxed">
                As the spacecraft steps off the focal line, the Einstein ring breaks into two arcs. The aperture-averaged convolution integrates this intensity, reproducing the d/4ρ tail of Turyshev &amp; Toth (2020). Our check of the discrete operator against the published deconvolution-noise scaling agrees to within tens of percent, not exactly — see Figure 2 and Section 2.3.
              </p>
            </div>

            {/* Readouts */}
            <div className="grid grid-cols-2 gap-2 pt-1 font-mono">
              <div className="bg-space-900/80 p-2.5 rounded-xl border border-white/10 shadow-sm">
                <div className="text-[10px] text-slate-400 font-bold uppercase tracking-wider">Aperture Kernel K(ρ)</div>
                <div className="text-base font-extrabold text-cyan-300 mt-0.5">
                  {kernelVal.toFixed(2)}
                </div>
                <div className="text-[9px] text-slate-500 font-sans">Integrated flux weight</div>
              </div>

              <div className="bg-space-900/80 p-2.5 rounded-xl border border-white/10 shadow-sm">
                <div className="text-[10px] text-slate-400 font-bold uppercase tracking-wider">Per-Sample SNR_C</div>
                <div className="text-base font-extrabold text-emerald-400 mt-0.5">
                  {snr}
                </div>
                <div className="text-[9px] text-slate-500 font-sans">1800s integration</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
