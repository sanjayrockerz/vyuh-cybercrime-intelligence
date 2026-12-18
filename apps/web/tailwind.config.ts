import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        vyuh: {
          navy: "#102438",
          navyHover: "#18324C",
          bg: "#F6F8FA",
          teal: "#087F83",
          tealHover: "#06686B",
          tealPale: "#EEF7F7",
          tealBorder: "#48A19D",
          bluePale: "#EAF2FC",
          blueBorder: "#78A6DC",
          amberPale: "#FDF6E7",
          amberBorder: "#D29B37",
          amberText: "#9E6311",
        },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "ui-sans-serif", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};

export default config;
