import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { ThemeProvider } from "next-themes";
import { Header } from "@/components/header";
import { ReceiptSync } from "@/components/receipt-sync";
import { ServiceWorker } from "@/components/service-worker";
import { Toaster } from "@/components/toaster";
import "./globals.css";

const sans = Geist({ subsets: ["latin"], variable: "--font-geist-sans" });
const mono = Geist_Mono({ subsets: ["latin"], variable: "--font-geist-mono" });

export const metadata: Metadata = { title: "Lista de compras", manifest: "/manifest.webmanifest", icons: { icon: [{ url: "/favicon.ico" }, { url: "/icon-192.png", sizes: "192x192", type: "image/png" }] } };
export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#16a34a" }; // browser chrome colour cannot use CSS variables

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-BR" suppressHydrationWarning className={`${sans.variable} ${mono.variable}`}>
      <body className="font-sans antialiased">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-background focus:p-3">
          Ir para o conteúdo
        </a>
        <ThemeProvider attribute="class" defaultTheme="system" enableSystem>
          <Header />
          <main id="main" className="mx-auto max-w-2xl px-4 pb-28 pt-4">
            {children}
          </main>
          <Toaster />
          <ReceiptSync />
          <ServiceWorker />
        </ThemeProvider>
      </body>
    </html>
  );
}
