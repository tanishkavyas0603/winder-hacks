/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        cream: {
          50: "#FDFBF7",
          100: "#FAF6EE",
          200: "#F2E9DA",
          300: "#E4D6C1",
        },
        espresso: {
          900: "#221814",
          700: "#4A3931",
          500: "#786257",
        },
        terracotta: {
          500: "#C85A32",
          600: "#A84724",
          100: "#FAEAE3",
        },
        saffron: {
          400: "#E8A435",
          500: "#D4881E",
          100: "#FDF3DF",
        },
        cardamom: {
          600: "#3B6B4C",
          100: "#E6F2EA",
        },
      },
      fontFamily: {
        serif: ['"Fraunces"', "Georgia", "serif"],
        sans: ['"Plus Jakarta Sans"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "monospace"],
      },
      boxShadow: {
        editorial: "0 12px 32px -12px rgba(34, 24, 20, 0.10)",
      },
    },
  },
  plugins: [],
};
