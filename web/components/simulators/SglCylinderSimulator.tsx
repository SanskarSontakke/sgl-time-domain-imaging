"use client";

import React, { useRef, useEffect, useState } from "react";
import { Play, Pause, RotateCcw, Eye, ShieldCheck, Zap, Info } from "lucide-react";

export default function SglCylinderSimulator() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(true);
  const [mode, setMode] = useState<"fleet" | "single">("fleet");
  const [rotSpeed, setRotSpeed] = useState(1.0);
  const [cloudSpeed, setCloudSpeed] = useState(1.5);
  const [activeSlot, setActiveSlot] = useState(0);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animId: number;
    let time = 0;

    // Fixed continental coordinates for a realistic mini-planet map
    const continents = [
      { x: 0.25, y: 0.45, r: 0.18, shape: [[0, -0.15], [0.12, -0.05], [0.08, 0.15], [-0.1, 0.12], [-0.14, -0.08]] },
      { x: 0.65, y: 0.35, r: 0.22, shape: [[0, -0.18], [0.15, -0.1], [0.18, 0.12], [-0.05, 0.2], [-0.16, 0.05]] },
      { x: 0.75, y: 0.65, r: 0.12, shape: [[0, -0.08], [0.1, -0.02], [0.06, 0.1], [-0.08, 0.06]] },
    ];

    const render = () => {
      if (isPlaying) {
        time += 0.015;
      }

      const w = canvas.width;
      const h = canvas.height;

      // Background deep space
      ctx.fillStyle = "#070b14";
      ctx.fillRect(0, 0, w, h);

      // Section 1: The Distant Rotating Exo-Earth (Left third)
      const cx1 = w * 0.22;
      const cy1 = h * 0.5;
      const r1 = Math.min(w, h) * 0.28;

      ctx.save();
      ctx.beginPath();
      ctx.arc(cx1, cy1, r1, 0, Math.PI * 2);
      ctx.clip();

      // Deep ocean blue
      const oceanGrad = ctx.createRadialGradient(cx1 - r1 * 0.3, cy1 - r1 * 0.3, 10, cx1, cy1, r1);
      oceanGrad.addColorStop(0, "#1d4ed8");
      oceanGrad.addColorStop(0.7, "#1e40af");
      oceanGrad.addColorStop(1, "#070b14");
      ctx.fillStyle = oceanGrad;
      ctx.fillRect(cx1 - r1, cy1 - r1, r1 * 2, r1 * 2);

      // Rotating continents
      const planetPhase = (time * rotSpeed * 0.2) % 1;
      continents.forEach((cont) => {
        for (let copy = -1; copy <= 1; copy++) {
          const px = cx1 + ((cont.x + planetPhase + copy) % 1 - 0.5) * r1 * 2;
          const py = cy1 + (cont.y - 0.5) * r1 * 1.8;

          // Spherical projection factor
          const dx = px - cx1;
          const dy = py - cy1;
          if (dx * dx + dy * dy < r1 * r1) {
            ctx.fillStyle = "#15803d"; // Vegetation green
            ctx.beginPath();
            ctx.moveTo(px + cont.shape[0][0] * r1, py + cont.shape[0][1] * r1);
            for (let i = 1; i < cont.shape.length; i++) {
              ctx.lineTo(px + cont.shape[i][0] * r1, py + cont.shape[i][1] * r1);
            }
            ctx.closePath();
            ctx.fill();
          }
        }
      });

      // Advecting clouds (white semi-transparent swirling bands)
      const cloudPhase = (time * (rotSpeed * 0.2 + cloudSpeed * 0.05)) % 1;
      ctx.fillStyle = "rgba(255, 255, 255, 0.7)";
      for (let i = 0; i < 6; i++) {
        const cpy = cy1 + ((i / 6) - 0.5) * r1 * 1.6;
        const cpx = cx1 + (((i * 0.3 + cloudPhase) % 1) - 0.5) * r1 * 2;
        ctx.beginPath();
        ctx.ellipse(cpx, cpy, r1 * 0.35, r1 * 0.08, 0.1, 0, Math.PI * 2);
        ctx.fill();
      }

      // Day/Night terminator shading
      const shadowGrad = ctx.createLinearGradient(cx1 - r1, cy1, cx1 + r1, cy1);
      shadowGrad.addColorStop(0, "rgba(0, 0, 0, 0)");
      shadowGrad.addColorStop(0.65, "rgba(0, 0, 0, 0.15)");
      shadowGrad.addColorStop(1, "rgba(2, 6, 23, 0.85)");
      ctx.fillStyle = shadowGrad;
      ctx.fillRect(cx1 - r1, cy1 - r1, r1 * 2, r1 * 2);

      ctx.restore();

      // Atmospheric limb glow
      ctx.strokeStyle = "rgba(56, 189, 248, 0.6)";
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.arc(cx1, cy1, r1, 0, Math.PI * 2);
      ctx.stroke();

      // Title & Annotation for Left side
      ctx.fillStyle = "#38bdf8";
      ctx.font = "bold 13px monospace";
      ctx.fillText("Exo-Earth at 30 pc", cx1 - 65, cy1 - r1 - 14);
      ctx.font = "11px sans-serif";
      ctx.fillStyle = "#94a3b8";
      ctx.fillText("Rotating surface + evolving clouds", cx1 - 90, cy1 + r1 + 20);

      // Section 2: Light Rays passing Sun (Middle connector)
      ctx.save();
      ctx.setLineDash([4, 4]);
      ctx.strokeStyle = "rgba(56, 189, 248, 0.3)";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(cx1 + r1, cy1 - r1 * 0.4);
      ctx.bezierCurveTo(w * 0.45, cy1 - 20, w * 0.48, cy1 - 10, w * 0.65, cy1 - 90);
      ctx.moveTo(cx1 + r1, cy1 + r1 * 0.4);
      ctx.bezierCurveTo(w * 0.45, cy1 + 20, w * 0.48, cy1 + 10, w * 0.65, cy1 + 90);
      ctx.stroke();
      ctx.restore();

      // Solar Gravity Lens label in middle
      ctx.fillStyle = "#f59e0b";
      ctx.font = "bold 11px sans-serif";
      ctx.fillText("☀️ Solar Gravity Lens", w * 0.42, cy1 - 8);
      ctx.fillStyle = "#94a3b8";
      ctx.font = "10px monospace";
      ctx.fillText("z ≥ 547.8 AU", w * 0.44, cy1 + 10);

      // Section 3: SGL 1.3-km Image Cylinder in the Focal Plane (Right side)
      const cx2 = w * 0.76;
      const cy2 = h * 0.5;
      const r2 = Math.min(w, h) * 0.32;

      // Outer cylinder bounding circle
      ctx.save();
      ctx.fillStyle = "#0c1322";
      ctx.strokeStyle = "rgba(56, 189, 248, 0.4)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(cx2, cy2, r2, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      // Grid of 64x64 or 16x16 scanning slots
      const nSlots = 8;
      const slotSize = (r2 * 1.6) / nSlots;
      const startX = cx2 - (r2 * 0.8);
      const startY = cy2 - (r2 * 0.8);

      ctx.strokeStyle = "rgba(255, 255, 255, 0.08)";
      ctx.lineWidth = 1;
      for (let i = 0; i <= nSlots; i++) {
        ctx.beginPath();
        ctx.moveTo(startX + i * slotSize, startY);
        ctx.lineTo(startX + i * slotSize, startY + nSlots * slotSize);
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(startX, startY + i * slotSize);
        ctx.lineTo(startX + nSlots * slotSize, startY + i * slotSize);
        ctx.stroke();
      }

      // Einstein ring glow inside cylinder
      const ringGrad = ctx.createRadialGradient(cx2, cy2, r2 * 0.6, cx2, cy2, r2);
      ringGrad.addColorStop(0, "rgba(56, 189, 248, 0.05)");
      ringGrad.addColorStop(0.7, "rgba(56, 189, 248, 0.25)");
      ringGrad.addColorStop(1, "rgba(56, 189, 248, 0.0)");
      ctx.fillStyle = ringGrad;
      ctx.beginPath();
      ctx.arc(cx2, cy2, r2, 0, Math.PI * 2);
      ctx.fill();

      // Spacecraft positioning
      if (mode === "single") {
        // Single spacecraft raster scan
        const totalSteps = nSlots * nSlots;
        const currentStep = Math.floor((time * 8) % totalSteps);
        const row = Math.floor(currentStep / nSlots);
        const col = row % 2 === 0 ? (currentStep % nSlots) : (nSlots - 1 - (currentStep % nSlots));
        const scX = startX + (col + 0.5) * slotSize;
        const scY = startY + (row + 0.5) * slotSize;

        // Trace of recent path
        ctx.fillStyle = "rgba(244, 63, 94, 0.25)";
        for (let s = 0; s < currentStep; s++) {
          const r_s = Math.floor(s / nSlots);
          const c_s = r_s % 2 === 0 ? (s % nSlots) : (nSlots - 1 - (s % nSlots));
          ctx.fillRect(startX + c_s * slotSize, startY + r_s * slotSize, slotSize, slotSize);
        }

        // Active craft dot
        ctx.fillStyle = "#f43f5e";
        ctx.beginPath();
        ctx.arc(scX, scY, 6, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 1.5;
        ctx.stroke();

        ctx.fillStyle = "#f43f5e";
        ctx.font = "bold 10px monospace";
        ctx.fillText("1 CRAFT (SLOW SCAN)", cx2 - 60, cy2 + r2 + 20);
        ctx.fillStyle = "#94a3b8";
        ctx.font = "10px sans-serif";
        ctx.fillText("Temporal aliasing: Clouds change mid-scan!", cx2 - 100, cy2 + r2 + 34);
      } else {
        // 16-Craft Fleet Concurrent Slots
        const nCrafts = 16;
        const pulse = Math.sin(time * 3) * 0.15 + 0.85;

        // Highlight concurrent slots
        for (let i = 0; i < nCrafts; i++) {
          const col = (i * 2 + Math.floor(time * 2)) % nSlots;
          const row = (Math.floor(i / 2) + Math.floor(time * 0.5)) % nSlots;
          const scX = startX + (col + 0.5) * slotSize;
          const scY = startY + (row + 0.5) * slotSize;

          ctx.fillStyle = "rgba(56, 189, 248, 0.2)";
          ctx.fillRect(startX + col * slotSize, startY + row * slotSize, slotSize, slotSize);

          // Craft aperture dot
          ctx.fillStyle = "#38bdf8";
          ctx.beginPath();
          ctx.arc(scX, scY, 5 * pulse, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "#ffffff";
          ctx.lineWidth = 1.5;
          ctx.stroke();
        }

        ctx.fillStyle = "#38bdf8";
        ctx.font = "bold 10px monospace";
        ctx.fillText("16-CRAFT FLEET CONCURRENT SLOTS", cx2 - 95, cy2 + r2 + 20);
        ctx.fillStyle = "#34d399";
        ctx.font = "10px sans-serif";
        ctx.fillText("Simultaneous-sample offsets profiled out!", cx2 - 118, cy2 + r2 + 34);
      }

      ctx.restore();

      // Focal Plane Header
      ctx.fillStyle = "#38bdf8";
      ctx.font = "bold 13px monospace";
      ctx.fillText("1.3 km Image Cylinder at 650 AU", cx2 - 95, cy2 - r2 - 14);

      animId = requestAnimationFrame(render);
    };

    animId = requestAnimationFrame(render);
    return () => cancelAnimationFrame(animId);
  }, [isPlaying, mode, rotSpeed, cloudSpeed]);

  return (
    <div className="card simulator-card">
      <div className="card-header flex justify-between items-center flex-wrap gap-2 border-b border-cyan-500/15">
        <div className="flex items-center gap-2">
          <div className="telemetry-badge badge-lens">
            <Zap size={12} />
            <span>Interactive Simulator</span>
          </div>
          <h3 className="text-base font-bold text-white tracking-tight">
            SGL Image Cylinder &amp; Spacecraft Scan Dynamics
          </h3>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setMode(mode === "fleet" ? "single" : "fleet")}
            className={`btn btn-sm text-xs font-bold transition-all ${
              mode === "fleet"
                ? "bg-cyan-500 text-space-950 font-extrabold shadow-[0_0_12px_rgba(56,189,248,0.4)]"
                : "bg-space-950/60 text-slate-300 border border-white/10 hover:border-cyan-500/30"
            }`}
          >
            {mode === "fleet" ? "16-Craft Fleet Active" : "Single Craft Active"}
          </button>
          <button
            onClick={() => setIsPlaying(!isPlaying)}
            className="btn btn-sm bg-space-900 border border-cyan-500/30 text-cyan-300 hover:bg-space-800 flex items-center gap-1.5 text-xs transition-all"
          >
            {isPlaying ? <Pause size={13} /> : <Play size={13} />}
            <span>{isPlaying ? "Pause" : "Play"}</span>
          </button>
        </div>
      </div>

      <div className="card-body space-y-4">
        <div className="canvas-container relative rounded-2xl border border-cyan-500/25 overflow-hidden bg-space-950 shadow-[0_0_30px_rgba(56,189,248,0.12)]">
          <canvas
            ref={canvasRef}
            width={840}
            height={360}
            className="w-full h-auto block"
          />
        </div>

        {/* Controls and Physical Legend */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-2 text-sm">
          <div className="bg-space-900/70 p-3.5 rounded-xl border border-cyan-500/15 space-y-2 flex flex-col justify-between backdrop-blur-sm">
            <div>
              <div className="flex justify-between items-center text-xs mb-1.5">
                <span className="font-semibold text-slate-200">Planet Rotation Speed:</span>
                <span className="font-mono font-bold text-cyan-300 bg-cyan-950/70 px-2 py-0.5 rounded border border-cyan-500/30">{rotSpeed.toFixed(1)}×</span>
              </div>
              <input
                type="range"
                min="0.2"
                max="3.0"
                step="0.1"
                value={rotSpeed}
                onChange={(e) => setRotSpeed(parseFloat(e.target.value))}
                className="w-full range-slider cursor-pointer"
              />
            </div>
            <span className="text-[10px] text-slate-400 font-mono">Earth-like: ~24 hr diurnal period</span>
          </div>

          <div className="bg-space-900/70 p-3.5 rounded-xl border border-cyan-500/15 space-y-2 flex flex-col justify-between backdrop-blur-sm">
            <div>
              <div className="flex justify-between items-center text-xs mb-1.5">
                <span className="font-semibold text-slate-200">Cloud Advection / Evolution:</span>
                <span className="font-mono font-bold text-cyan-300 bg-cyan-950/70 px-2 py-0.5 rounded border border-cyan-500/30">{cloudSpeed.toFixed(1)}×</span>
              </div>
              <input
                type="range"
                min="0.2"
                max="4.0"
                step="0.2"
                value={cloudSpeed}
                onChange={(e) => setCloudSpeed(parseFloat(e.target.value))}
                className="w-full range-slider cursor-pointer"
              />
            </div>
            <span className="text-[10px] text-slate-400 font-mono">Cloud field memory τ_c = 4 d; advection 6°/day</span>
          </div>

          <div className="bg-cyan-950/30 p-3.5 rounded-xl border border-cyan-500/20 text-xs backdrop-blur-sm space-y-1.5">
            <div className="font-semibold text-cyan-300 flex items-center gap-1.5">
              <Info size={14} className="text-cyan-400" />
              <span>Key Observation Principle</span>
            </div>
            <p className="text-slate-300 leading-relaxed text-[11px]">
              The focal image of an exo-Earth is compressed into a ~1.3 km cylinder at 650 AU.
              A single spacecraft takes months to raster scan it, during which clouds scramble the surface.
              Our 16-craft fleet samples the whole raster nearly simultaneously, so the per-slot offsets are profiled out of the linear model rather than scanned through.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
