/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        frost: "#B4DDF2",
        ice: "#F4FAFF",
        navy: "#0F2038",
        glacier: "#2468A2",
        amber: "#E9A65A",
        mist: "#DFEDF7",
        pine: "#347B69",
        slate: "#536B82",
      },
      fontFamily: {
        display: ['"Space Grotesk"', "system-ui", "sans-serif"],
        sans: ['"Inter"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "monospace"],
        pixel: ['"Pixelify Sans"', "monospace"],
      },
      boxShadow: {
        frosted: "0 14px 36px -14px rgba(15, 32, 56, 0.14)",
        card: "0 6px 20px -8px rgba(36, 104, 162, 0.12)",
      },
    },
  },
  plugins: [],
};
