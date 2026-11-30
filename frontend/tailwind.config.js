/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "-apple-system", "BlinkMacSystemFont", "Segoe UI", "Roboto", "sans-serif"],
        heading: ["Plus Jakarta Sans", "Inter", "sans-serif"],
      },
      colors: {
        brand: {
          50: "#f0fdfa",
          100: "#ccfbf1",
          500: "#14b8a6",
          600: "#0d9488",
          700: "#0f766e",
          900: "#134e4a",
        },
        primary: {
          50: "#eff6ff",
          100: "#dbeafe",
          500: "#3b82f6",
          600: "#2563eb",
          700: "#1d4ed8",
          800: "#1e40af",
        },
        risk: {
          low: "#16a34a",
          lowBg: "#f0fdf4",
          lowBorder: "#bbf7d0",
          medium: "#d97706",
          mediumBg: "#fffbeb",
          mediumBorder: "#fde68a",
          high: "#dc2626",
          highBg: "#fef2f2",
          highBorder: "#fecaca",
        },
        site: {
          site1: "#2563eb",
          site1bg: "#eff6ff",
          site2: "#7c3aed",
          site2bg: "#f5f3ff",
          site3: "#059669",
          site3bg: "#ecfdf5",
        },
      },
    },
  },
  plugins: [],
};
