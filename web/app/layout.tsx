import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "BanglaTau v3.0 — Benchmark Leaderboard & Trajectory Inspector",
  description:
    "Executable Tool-Agent-User benchmark for Bangla and Banglish agents across C0–C8 conditions and Cross-Domain workflows.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link
          rel="preconnect"
          href="https://fonts.gstatic.com"
          crossOrigin="anonymous"
        />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600;700&family=Noto+Sans+Bengali:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap"
        />
      </head>
      <body className="min-h-screen bg-[#FFFFFF] font-sans text-[#0F172A] antialiased">
        {children}
      </body>
    </html>
  );
}
