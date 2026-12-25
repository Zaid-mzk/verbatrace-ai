/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#10172a",
        canvas: "#f4f6fb",
        accent: "#6658e8",
      },
      boxShadow: {
        panel: "0 24px 70px -38px rgba(16, 23, 42, 0.32)",
      },
    },
  },
  plugins: [],
};
