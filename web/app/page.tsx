"use client";

import React, { useState } from "react";
import Header from "../components/Header";
import JudgePresentation from "../components/JudgePresentation";
import TechnicalDocumentation from "../components/TechnicalDocumentation";
import { 
  Sparkles, Presentation, BookOpen, Download, Compass, 
  Layers, CheckCircle2, ArrowRight, Atom, Image as ImageIcon, Video, FileText, ExternalLink
} from "lucide-react";

export default function HomePage() {
  const [activeMode, setActiveMode] = useState<"presentation" | "documentation">("presentation");
  const [selectedChapter, setSelectedChapter] = useState<string>("overview");

  const handleSelectChapter = (chapterId: string) => {
    setActiveMode("documentation");
    setSelectedChapter(chapterId);
    const element = document.getElementById(chapterId);
    if (element) {
      element.scrollIntoView({ behavior: "smooth" });
    }
  };

  return (
    <div className="flex flex-col min-h-screen bg-space-950 text-slate-100 font-sans selection:bg-blue-600/30 selection:text-blue-100">
      {/* Top Academic Masthead */}
      <Header 
        activeMode={activeMode} 
        setActiveMode={setActiveMode} 
        onSelectChapter={handleSelectChapter} 
      />

      {/* Hero Monograph Masthead & Abstract Overview */}
      <section className="relative border-b border-white/10 bg-gradient-to-b from-space-900/60 to-space-950 pt-8 sm:pt-12 pb-8 sm:pb-10 px-4 sm:px-6 lg:px-8">
        <div className="relative w-full max-w-7xl mx-auto space-y-8">
          {/* Header Metadata Ribbon */}
          <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-white/5 text-xs text-slate-400">
            <div className="flex items-center gap-3 flex-wrap">
              <span className="telemetry-badge">
                Original Research Monograph
              </span>
              <span className="text-slate-500">•</span>
              <span className="font-mono text-slate-300">
                V1 Preprint • Target Venue: The Open Journal of Astrophysics
              </span>
              <span className="text-slate-500 hidden sm:inline">•</span>
              <span className="font-mono text-slate-400 hidden sm:inline">
                Context: published NASA NIAC SGL studies
              </span>
            </div>

            <div className="flex items-center gap-2">
              <span className="text-slate-400 text-xs">Author:</span>
              <span className="font-medium text-slate-200">Sanskar Sontakke</span>
              <span className="text-slate-500">(Independent Researcher)</span>
            </div>
          </div>

          {/* Paper Title & Executive Scientific Thesis */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
            <div className="lg:col-span-8 space-y-4">
              <h1 className="font-serif text-3xl sm:text-4xl md:text-5xl font-medium tracking-tight text-white leading-[1.18]">
                Time-Domain Imaging of Rotating, Cloud-Covered Exo-Earths with the Solar Gravitational Lens
              </h1>

              <p className="font-serif italic text-base sm:text-lg text-slate-300 leading-relaxed max-w-3xl">
                A rigorous end-to-end framework solving the dynamic time-aliasing problem at 650 AU, reconstructing surface continent albedos through moving cloud atmospheres.
              </p>

              {/* Monograph Narrative Digest */}
              <div className="pt-2 text-xs sm:text-sm text-slate-300/90 leading-relaxed space-y-3 font-sans">
                <p>
                  To photograph a habitable world at 30 pc with a conventional telescope would demand an impossible 100-kilometer filled aperture. The Sun's natural gravitational lens magnifies distant exoplanetary light by <span className="font-mono text-blue-400 font-semibold">10¹¹</span>, focusing light into a <span className="font-mono text-white font-semibold">1.34 km</span> focal cylinder at 650 AU. However, because a spacecraft takes weeks to raster-scan this cylinder while the planet spins and clouds advect, measurements suffer severe temporal aliasing.
                </p>
                <p>
                  This work introduces <strong className="text-white font-semibold">Time-Domain Inversion (TDI)</strong>: an exact generalized least-squares forward model incorporating diurnal spin, orbital illumination geometry, and stochastic cloud nuisance profiling, delivering validated continent recovery (<span className="font-mono text-blue-300">r = 0.342 ± 0.008</span> under 55% cloud cover).
                </p>
              </div>
            </div>

            {/* Mode Switcher & Paper Quick Actions Card */}
            <div className="lg:col-span-4 flex flex-col gap-4">
              <div className="card p-5 space-y-4">
                <div className="flex items-center justify-between border-b border-white/10 pb-3">
                  <span className="text-xs font-mono font-semibold text-slate-400 uppercase tracking-wider">
                    Viewing Mode
                  </span>
                  <span className="text-[11px] font-mono text-blue-400 bg-blue-950/60 border border-blue-800/40 px-2 py-0.5 rounded">
                    Interactive Suite
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <button
                    onClick={() => setActiveMode("presentation")}
                    className={`flex flex-col items-center justify-center gap-1.5 p-3 rounded-lg text-xs font-medium transition-all ${
                      activeMode === "presentation"
                        ? "bg-blue-600 text-white shadow-paper border border-blue-500 font-semibold"
                        : "bg-space-900 text-slate-300 hover:text-white hover:bg-space-850 border border-white/5"
                    }`}
                  >
                    <Presentation size={18} className={activeMode === "presentation" ? "text-white" : "text-slate-400"} />
                    <span>Presentation Deck</span>
                    <span className="text-[10px] opacity-75">10-Slide Keynote</span>
                  </button>

                  <button
                    onClick={() => setActiveMode("documentation")}
                    className={`flex flex-col items-center justify-center gap-1.5 p-3 rounded-lg text-xs font-medium transition-all ${
                      activeMode === "documentation"
                        ? "bg-blue-600 text-white shadow-paper border border-blue-500 font-semibold"
                        : "bg-space-900 text-slate-300 hover:text-white hover:bg-space-850 border border-white/5"
                    }`}
                  >
                    <BookOpen size={18} className={activeMode === "documentation" ? "text-white" : "text-slate-400"} />
                    <span>Full Monograph</span>
                    <span className="text-[10px] opacity-75">12 Tech Sections</span>
                  </button>
                </div>

                <div className="pt-2 border-t border-white/5">
                  <a
                    href="/docs/sgl_time_domain_imaging.pdf"
                    download
                    className="w-full btn btn-sm btn-secondary flex items-center justify-between text-xs py-2"
                  >
                    <span className="flex items-center gap-2">
                      <FileText size={14} className="text-blue-400" />
                      <span>Download Manuscript (PDF)</span>
                    </span>
                    <Download size={13} className="text-slate-400" />
                  </a>
                </div>
              </div>
            </div>
          </div>

          {/* Key Benchmark Metrics Strip (Single Academic Slate/Cobalt Theme) */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 pt-2">
            <div className="card p-3.5 space-y-1">
              <div className="text-[10px] uppercase font-mono font-medium text-slate-400 tracking-wider">
                Gravitational Gain
              </div>
              <div className="text-lg font-mono font-semibold text-blue-400">
                μ ~ 10¹¹
              </div>
              <div className="text-[11px] text-slate-400">
                Natural Sun lens at 1 μm
              </div>
            </div>

            <div className="card p-3.5 space-y-1">
              <div className="text-[10px] uppercase font-mono font-medium text-slate-400 tracking-wider">
                Mission Distance
              </div>
              <div className="text-lg font-mono font-semibold text-white">
                650 AU
              </div>
              <div className="text-[11px] text-slate-400">
                1.34 km image cylinder
              </div>
            </div>

            <div className="card p-3.5 space-y-1">
              <div className="text-[10px] uppercase font-mono font-medium text-slate-400 tracking-wider">
                Fleet Architecture
              </div>
              <div className="text-lg font-mono font-semibold text-white">
                16 Craft
              </div>
              <div className="text-[11px] text-slate-400">
                Concurrent raster slots
              </div>
            </div>

            <div className="card p-3.5 space-y-1">
              <div className="text-[10px] uppercase font-mono font-medium text-slate-400 tracking-wider">
                Profiling Gain
              </div>
              <div className="text-lg font-mono font-semibold text-blue-300">
                +0.054 Δr
              </div>
              <div className="text-[11px] text-slate-400">
                ±0.006 (10 paired seeds)
              </div>
            </div>

            <div className="card p-3.5 space-y-1">
              <div className="text-[10px] uppercase font-mono font-medium text-slate-400 tracking-wider">
                Surface Fidelity
              </div>
              <div className="text-lg font-mono font-semibold text-white">
                r = 0.342
              </div>
              <div className="text-[11px] text-slate-400">
                ±0.008 at 55% cloud cover
              </div>
            </div>

            <div className="card p-3.5 space-y-1">
              <div className="text-[10px] uppercase font-mono font-medium text-slate-400 tracking-wider">
                Catalog Targets
              </div>
              <div className="text-lg font-mono font-semibold text-blue-400">
                5+1 Worlds
              </div>
              <div className="text-[11px] text-slate-400">
                Proxima b, Ross 128 b, ...
              </div>
            </div>
          </div>

          {/* Quick Chapter Navigation Strip */}
          <div className="flex items-center gap-2 pt-1 flex-wrap text-xs">
            <span className="text-[11px] font-mono text-slate-400 font-medium uppercase tracking-wider">
              Explore Suite:
            </span>
            <button
              onClick={() => handleSelectChapter("interactive")}
              className="px-3 py-1 rounded-md bg-space-900 text-slate-300 hover:text-white border border-white/10 hover:border-blue-500/40 transition-colors flex items-center gap-1.5"
            >
              <Atom size={13} className="text-blue-400" />
              <span>Interactive Simulators (7)</span>
            </button>
            <button
              onClick={() => handleSelectChapter("figures")}
              className="px-3 py-1 rounded-md bg-space-900 text-slate-300 hover:text-white border border-white/10 hover:border-blue-500/40 transition-colors flex items-center gap-1.5"
            >
              <ImageIcon size={13} className="text-blue-400" />
              <span>Publication Figures (Figs 1–9)</span>
            </button>
            <button
              onClick={() => handleSelectChapter("media")}
              className="px-3 py-1 rounded-md bg-space-900 text-slate-300 hover:text-white border border-white/10 hover:border-blue-500/40 transition-colors flex items-center gap-1.5"
            >
              <Video size={13} className="text-blue-400" />
              <span>Simulation Videos (4 HD)</span>
            </button>
            <button
              onClick={() => handleSelectChapter("targets")}
              className="px-3 py-1 rounded-md bg-space-900 text-slate-300 hover:text-white border border-white/10 hover:border-blue-500/40 transition-colors flex items-center gap-1.5"
            >
              <Compass size={13} className="text-blue-400" />
              <span>Exoplanet Catalog</span>
            </button>
          </div>
        </div>
      </section>

      {/* Main Content Area */}
      <main className="flex-1 w-full max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 sm:py-10">
        {activeMode === "presentation" ? (
          <div className="space-y-6">
            <div className="flex items-center justify-between flex-wrap gap-3 pb-3 border-b border-white/10">
              <div className="flex items-center gap-2.5">
                <Presentation size={18} className="text-blue-400" />
                <h2 className="font-serif text-xl sm:text-2xl font-normal text-white">
                  Presentation Keynote
                </h2>
                <span className="text-xs text-slate-400 font-mono hidden sm:inline">• Guided walkthrough of claims, evidence and limits</span>
              </div>
              <div className="text-xs text-slate-400 font-mono">
                Navigate with keyboard (<kbd className="px-1.5 py-0.5 rounded bg-space-900 border border-white/10 text-[10px] text-slate-300">←</kbd> / <kbd className="px-1.5 py-0.5 rounded bg-space-900 border border-white/10 text-[10px] text-slate-300">→</kbd>) or click Next.
              </div>
            </div>
            <JudgePresentation />
          </div>
        ) : (
          <TechnicalDocumentation defaultSection={selectedChapter} />
        )}
      </main>

      {/* Scientific Publication Footer */}
      <footer className="bg-space-950 border-t border-white/10 py-10 px-4 sm:px-6 lg:px-8 text-xs text-slate-400 mt-auto">
        <div className="w-full max-w-7xl mx-auto space-y-6">
          <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-6 pb-6 border-b border-white/5">
            <div className="space-y-1.5 max-w-2xl">
              <div className="font-serif text-base text-white">
                Solar Gravitational Lens (SGL) Time-Domain Imaging Research
              </div>
              <p className="text-[12px] text-slate-400 leading-relaxed">
                Authored by Sanskar Sontakke. V1 preprint targeting <em>The Open Journal of Astrophysics</em>, with a complete open-source reproduction suite, analytical proofs, and numerical simulation pipeline.
              </p>
            </div>

            <div className="flex items-center gap-3 sm:gap-4 flex-wrap font-medium">
              <a
                href="/docs/sgl_time_domain_imaging.pdf"
                download
                className="btn btn-sm btn-primary flex items-center gap-1.5 text-xs py-1.5 px-3"
              >
                <Download size={13} />
                <span>Paper PDF (36 pages)</span>
              </a>
              <a
                href="/data/project_data.json"
                download
                className="btn btn-sm btn-secondary flex items-center gap-1.5 text-xs py-1.5 px-3"
              >
                <span>Project Data (JSON)</span>
              </a>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row items-center justify-between gap-4 text-[11px] text-slate-400 font-mono">
            <div>
              DOI: 10.5281/zenodo.sgl-time-domain • arXiv:2604.xxxxx [astro-ph.IM]
            </div>
            <div>
              Open Access under MIT License & Creative Commons Attribution 4.0
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
