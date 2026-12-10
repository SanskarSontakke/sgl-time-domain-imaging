"use client";

import React, { useState } from "react";
import { 
  Download, Presentation, BookOpen, Atom, Image as ImageIcon, 
  Video, Menu, X, ExternalLink, ShieldCheck, FileText 
} from "lucide-react";

interface HeaderProps {
  activeMode?: "presentation" | "documentation";
  setActiveMode?: (mode: "presentation" | "documentation") => void;
  onSelectChapter?: (chapterId: string) => void;
}

export default function Header({ activeMode, setActiveMode, onSelectChapter }: HeaderProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const handleNavClick = (mode: "presentation" | "documentation", chapterId?: string) => {
    if (setActiveMode) {
      setActiveMode(mode);
    }
    if (chapterId && onSelectChapter) {
      setTimeout(() => onSelectChapter(chapterId), 50);
    }
    setMobileMenuOpen(false);
  };

  return (
    <header className="sticky top-0 z-50 bg-[#090d16]/95 backdrop-blur-md border-b border-white/10 shadow-sm">
      <div className="w-full max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
        {/* Project Branding */}
        <div className="flex items-center gap-3 shrink-0">
          <div className="w-9 h-9 rounded-lg bg-[#141b2d] border border-white/10 flex items-center justify-center text-amber-400 select-none text-base">
            ☉
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-serif font-semibold text-white text-base sm:text-lg tracking-tight">
                SGL Time-Domain Imaging
              </span>
              <span className="hidden md:inline-flex items-center px-2 py-0.5 rounded text-[10px] font-mono text-slate-400 bg-slate-900 border border-slate-800">
                V1 Preprint • OJA Target
              </span>
            </div>
            <p className="text-[11px] text-slate-400 hidden sm:block font-sans">
              Exo-Earth Surface Recovery Across 650 AU • Single-Author Study
            </p>
          </div>
        </div>

        {/* Desktop Mode Switcher */}
        {setActiveMode && (
          <nav className="hidden lg:flex items-center bg-[#0f1422] p-1 rounded-lg border border-white/10">
            <button
              onClick={() => handleNavClick("presentation")}
              className={`flex items-center gap-2 px-3.5 py-1.5 rounded-md text-xs font-medium transition-all ${
                activeMode === "presentation"
                  ? "bg-blue-600 text-white shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <Presentation size={14} />
              <span>Presentation Deck</span>
            </button>
            <button
              onClick={() => handleNavClick("documentation")}
              className={`flex items-center gap-2 px-3.5 py-1.5 rounded-md text-xs font-medium transition-all ${
                activeMode === "documentation"
                  ? "bg-blue-600 text-white shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <BookOpen size={14} />
              <span>Full Monograph</span>
            </button>
          </nav>
        )}

        {/* Action Buttons */}
        <div className="flex items-center gap-2 sm:gap-3 shrink-0">
          <a
            href="/docs/sgl_time_domain_imaging.pdf"
            download
            className="btn btn-sm bg-[#162035] hover:bg-[#1d2b47] text-slate-200 border border-white/10 hover:border-white/20 text-xs flex items-center gap-1.5 px-3.5 py-1.5 font-medium transition-colors"
            title="Download Complete Manuscript PDF (36 pages)"
          >
            <Download size={13} className="shrink-0 text-blue-400" />
            <span>Paper PDF</span>
            <span className="hidden sm:inline-block text-[10px] text-slate-400 font-mono">(702 KB)</span>
          </a>

          {/* Mobile Menu Toggle */}
          <button
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            className="lg:hidden p-2 rounded-lg bg-[#0f1422] text-slate-300 border border-white/10 hover:text-white"
            aria-label="Toggle navigation menu"
          >
            {mobileMenuOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>
      </div>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="lg:hidden bg-[#090d16] border-b border-white/10 px-4 py-4 space-y-3 animate-fadeIn">
          <div className="text-[11px] uppercase font-mono font-medium tracking-wider text-slate-400 px-1">
            Display Mode:
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button
              onClick={() => handleNavClick("presentation")}
              className={`flex items-center justify-center gap-2 p-2.5 rounded-lg text-xs font-medium border ${
                activeMode === "presentation"
                  ? "bg-blue-600 text-white border-blue-500"
                  : "bg-[#0f1422] text-slate-400 border-white/10"
              }`}
            >
              <Presentation size={15} />
              <span>Presentation Deck</span>
            </button>
            <button
              onClick={() => handleNavClick("documentation")}
              className={`flex items-center justify-center gap-2 p-2.5 rounded-lg text-xs font-medium border ${
                activeMode === "documentation"
                  ? "bg-blue-600 text-white border-blue-500"
                  : "bg-[#0f1422] text-slate-400 border-white/10"
              }`}
            >
              <BookOpen size={15} />
              <span>Full Monograph</span>
            </button>
          </div>

          <div className="pt-2 border-t border-white/10 space-y-1">
            <div className="text-[11px] uppercase font-mono font-medium tracking-wider text-slate-400 px-1">
              Quick Jumps:
            </div>
            <button
              onClick={() => handleNavClick("documentation", "interactive")}
              className="w-full text-left px-3 py-2 rounded-lg text-xs font-medium text-slate-300 hover:bg-[#0f1422] flex items-center justify-between"
            >
              <span className="flex items-center gap-2">
                <Atom size={14} className="text-blue-400" />
                <span>Interactive Simulators</span>
              </span>
              <span className="text-[10px] font-mono text-slate-500">7 Engines</span>
            </button>
            <button
              onClick={() => handleNavClick("documentation", "figures")}
              className="w-full text-left px-3 py-2 rounded-lg text-xs font-medium text-slate-300 hover:bg-[#0f1422] flex items-center justify-between"
            >
              <span className="flex items-center gap-2">
                <ImageIcon size={14} className="text-blue-400" />
                <span>Publication Figures</span>
              </span>
              <span className="text-[10px] font-mono text-slate-500">Figs 1–9</span>
            </button>
            <button
              onClick={() => handleNavClick("documentation", "media")}
              className="w-full text-left px-3 py-2 rounded-lg text-xs font-medium text-slate-300 hover:bg-[#0f1422] flex items-center justify-between"
            >
              <span className="flex items-center gap-2">
                <Video size={14} className="text-blue-400" />
                <span>Simulation Media Center</span>
              </span>
              <span className="text-[10px] font-mono text-slate-500">4 HD Videos</span>
            </button>
            <button
              onClick={() => handleNavClick("documentation", "targets")}
              className="w-full text-left px-3 py-2 rounded-lg text-xs font-medium text-slate-300 hover:bg-[#0f1422] flex items-center justify-between"
            >
              <span className="flex items-center gap-2">
                <ShieldCheck size={14} className="text-blue-400" />
                <span>Exoplanet Target Catalog</span>
              </span>
              <span className="text-[10px] font-mono text-slate-500">6 Targets</span>
            </button>
          </div>
        </div>
      )}
    </header>
  );
}
