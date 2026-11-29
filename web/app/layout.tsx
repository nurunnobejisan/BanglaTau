import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "BanglaTau — Interactive Web Arena",
  description:
    "The first fully localized, executable Tool-Agent-User benchmark for Bangla and Banglish customer-service agents. Real results only — nothing fabricated.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className="min-h-screen font-sans antialiased">{children}</body>
    </html>
  );
}
