import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "BanglaTau — Clinical Precision Benchmark Lab",
  description:
    "The first fully localized, executable Tool-Agent-User benchmark for Bangla and Banglish customer-service agents. Real results only — nothing fabricated.",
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
      <body className="min-h-screen bg-white font-sans text-[#475569] antialiased">
        {children}
      </body>
    </html>
  );
}
