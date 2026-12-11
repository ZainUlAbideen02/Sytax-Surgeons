import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        ink: "#102a43",
        teal: "#0f766e",
        sand: "#f8f6f1",
        sky: "#e7f5f3",
      },
      boxShadow: {
        soft: "0 20px 60px rgba(15, 118, 110, .12)",
      },
    },
  },
  plugins: [],
};

export default config;
