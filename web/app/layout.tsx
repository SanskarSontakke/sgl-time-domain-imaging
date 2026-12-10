import type { Metadata, Viewport } from "next";
import { Plus_Jakarta_Sans, Newsreader, JetBrains_Mono } from "next/font/google";
import "katex/dist/katex.min.css";
import "./globals.css";

const sans = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const serif = Newsreader({
  subsets: ["latin"],
  variable: "--font-serif",
  style: ["normal", "italic"],
  display: "swap",
});

const mono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL || "https://sgl-time-domain-imaging.vercel.app"),
  title: "Solar Gravitational Lens (SGL) • Time-Domain Imaging of Exo-Earths",
  description:
    "Direct surface recovery of rotating, cloudy exo-Earths using the Solar Gravitational Lens. Open inversion framework, cloud-limited fidelity ceiling, and 16-craft fleet mission cadence requirements.",
  authors: [{ name: "Sanskar Sontakke" }],
  keywords: [
    "Solar Gravitational Lens",
    "SGL",
    "Exoplanet Direct Imaging",
    "Time-Domain Inversion",
    "Astrophysics",
    "Einstein Ring",
    "V1 Preprint",
  ],
  icons: {
    icon: [
      { url: "/favicon.svg", type: "image/svg+xml" },
      { url: "/favicon.ico", sizes: "any" },
    ],
  },
  openGraph: {
    title: "Solar Gravitational Lens • Time-Domain Imaging",
    description:
      "Resolving continents on exo-Earths across 900 trillion km through stochastic cloud atmospheres with the Solar Gravitational Lens.",
    images: [
      {
        url: "/figures/fig_model.png",
        width: 1200,
        height: 630,
        alt: "SGL Forward Model and Surface Reconstruction",
      },
    ],
  },
};

export const viewport: Viewport = {
  themeColor: "#070b14",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      className={`${sans.variable} ${serif.variable} ${mono.variable} dark`}
    >
      <body className="min-h-screen flex flex-col bg-[#090d16] text-slate-200 font-sans antialiased selection:bg-blue-600/30 selection:text-blue-100">
        {children}
      </body>
    </html>
  );
}
