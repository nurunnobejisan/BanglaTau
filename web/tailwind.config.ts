import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#070b12",
          900: "#0b1120",
          800: "#111a2e",
          700: "#1a2740",
          600: "#26355a",
        },
        bangla: {
          green: "#006a4e",
          red: "#f42a41",
        },
      },
      fontFamily: {
        sans: [
          "var(--font-inter)",
          "var(--font-bengali)",
          "ui-sans-serif",
          "system-ui",
          "sans-serif",
        ],
        mono: [
          "var(--font-mono)",
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "monospace",
        ],
      },
    },
  },
  plugins: [],
};
export default config;
