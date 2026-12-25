import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";

import { Providers } from "@/providers/app-providers";
import { APPEARANCE_INIT_SCRIPT } from "@/lib/appearance";
import { ACCENT_INIT_SCRIPT } from "@/lib/accent";
import "./globals.css";

// Fontes no próprio repositório (subconjunto latino, licença OFL em ./fonts): o build não depende do Google Fonts.
const merriweather = localFont({
  src: "./fonts/merriweather-latin-wght-normal.woff2",
  weight: "300 700",
  variable: "--font-merriweather",
  display: "swap",
  adjustFontFallback: "Times New Roman",
});

const newsreader = localFont({
  src: [
    { path: "./fonts/newsreader-latin-wght-normal.woff2", weight: "400 600", style: "normal" },
    { path: "./fonts/newsreader-latin-wght-italic.woff2", weight: "400 600", style: "italic" },
  ],
  variable: "--font-newsreader",
  display: "swap",
  adjustFontFallback: "Times New Roman",
});

const inter = localFont({
  src: "./fonts/inter-latin-wght-normal.woff2",
  weight: "400 700",
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000"),
  title: {
    default: "Donc | Portugues e Redacao",
    template: "%s | Donc",
  },
  description: "Plataforma para estudar Portugues e Redacao ENEM com IA, praticas curtas, rotina e progresso real.",
  applicationName: "Donc",
  appleWebApp: { capable: true, title: "Donc", statusBarStyle: "default" },
  openGraph: {
    title: "Donc",
    description: "Estudo de Portugues e Redacao ENEM com IA, rotina e progresso mensuravel.",
    type: "website",
  },
};

export const viewport: Viewport = {
  themeColor: "#2b823b",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="pt-BR" suppressHydrationWarning className={`${inter.variable} ${merriweather.variable} ${newsreader.variable}`}>
      <head>
        {/* Aplica preferências de letra e accent color antes da pintura para evitar flash. */}
        <script dangerouslySetInnerHTML={{ __html: APPEARANCE_INIT_SCRIPT }} />
        <script dangerouslySetInnerHTML={{ __html: ACCENT_INIT_SCRIPT }} />
      </head>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
