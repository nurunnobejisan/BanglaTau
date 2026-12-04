import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        lab: {
          canvas: "#FFFFFF",
          surface: "#F8FAFC",
          divider: "#F1F5F9",
          border: "#E2E8F0",
          obsidian: "#09090B",
          slate: "#475569",
          steel: "#94A3B8",
          cobalt: "#2563EB",
          emerald: "#10B981",
          amber: "#F59E0B",
        },
        bangla: {
          green: "#006A4E",
          red: "#F42A41",
        },
      },
      fontFamily: {
        sans: [
          '"Plus Jakarta Sans"',
          '"Noto Sans Bengali"',
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "sans-serif",
        ],
        mono: [
          '"JetBrains Mono"',
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "monospace",
        ],
      },
      boxShadow: {
        ambient:
          "0 1px 2px rgba(0, 0, 0, 0.04), 0 8px 24px -4px rgba(15, 23, 42, 0.06)",
        "ambient-sm":
          "0 1px 2px rgba(0, 0, 0, 0.03), 0 4px 12px -2px rgba(15, 23, 42, 0.04)",
      },
    },
  },
  plugins: [],
};
export default config;
