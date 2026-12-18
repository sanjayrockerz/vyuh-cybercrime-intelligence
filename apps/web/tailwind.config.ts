import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        vyuh: {
          navy: "#102438",
          deepNavy: "#0B1B2B",
          navyHover: "#18324C",
          bg: "#F3F6F9",
          surface: "#FFFFFF",
          text: "#14283F",
          muted: "#516579",
          teal: "#087F83",
          tealHover: "#06686B",
          tealPale: "#EEF7F7",
          tealBorder: "#48A19D",
          blue: "#2563A6",
          bluePale: "#EAF2FC",
          blueBorder: "#78A6DC",
          amber: "#A66A12",
          amberPale: "#FDF6E7",
          amberBorder: "#D29B37",
          amberText: "#A66A12",
          success: "#147A58",
          rejected: "#B94444",
          border: "#DCE4EC",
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
