import type { Metadata } from "next";
import {
  JetBrains_Mono,
  Noto_Sans_Bengali,
  Plus_Jakarta_Sans,
} from "next/font/google";
import "./globals.css";

const jakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-jakarta",
  display: "swap",
});

const notoBengali = Noto_Sans_Bengali({
  subsets: ["bengali"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-bengali",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "BanglaTau — Clinical Precision Benchmark Lab",
  description:
    "The first fully localized, executable Tool-Agent-User benchmark for Bangla and Banglish customer-service agents. Real results only — nothing fabricated.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html
      lang="en"
      className={`${jakarta.variable} ${notoBengali.variable} ${jetbrainsMono.variable}`}
    >
      <body className="min-h-screen bg-white font-sans text-[#475569] antialiased">
        {children}
      </body>
    </html>
  );
}
