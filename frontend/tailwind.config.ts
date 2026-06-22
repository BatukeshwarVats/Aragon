import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0a0e16",
        surface: "#121826",
        "surface-2": "#1a2233",
        border: "#222c3f",
        ink: "#e8edf6",
        muted: "#8b97ad",
        accent: "#6d7cff",
        "accent-soft": "#a3acff",
        positive: "#34d399",
        warning: "#fbbf24",
        danger: "#fb7185",
      },
      fontFamily: {
        sans: ["ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        card: "0 1px 0 0 rgba(255,255,255,0.03) inset, 0 8px 24px -12px rgba(0,0,0,0.6)",
      },
    },
  },
  plugins: [],
};
export default config;
