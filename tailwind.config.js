/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "-apple-system",
          "BlinkMacSystemFont",
          "'SF Pro Text'",
          "'SF Pro Display'",
          "'Inter'",
          "system-ui",
          "sans-serif"
        ],
      },
      colors: {
        mac: {
          bg: "#F5F5F7",
          panel: "rgba(255, 255, 255, 0.82)",
          card: "#FFFFFF",
          border: "rgba(0, 0, 0, 0.08)",
          subtle: "#8E8E93",
          primary: "#0071E3",
          dark: "#1D1D1F",
          accent: "#2C2C2E",
          warm: "#FAF8F5"
        }
      },
      boxShadow: {
        'mac-sm': '0 2px 8px -1px rgba(0, 0, 0, 0.05), 0 1px 3px -1px rgba(0, 0, 0, 0.03)',
        'mac-card': '0 10px 30px -4px rgba(0, 0, 0, 0.04), 0 4px 12px -2px rgba(0, 0, 0, 0.02)',
        'mac-pop': '0 20px 40px -8px rgba(0, 0, 0, 0.12), 0 8px 16px -4px rgba(0, 0, 0, 0.06)',
      }
    },
  },
  plugins: [],
}
