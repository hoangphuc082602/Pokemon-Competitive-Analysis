import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

// Relative base: the site works at https://<user>.github.io/<repo>/ and locally without changes.
// Four pages: the Meta Overview (index.html), Insights (insights.html, #15), the Damage calc (calc.html, #16) and the Team builder (team.html, #17).
// Each page also loads the shared header / footer island (src/app/shell/mount.tsx, #128 M4): Tailwind there has no
// preflight and scans only src/app and src/components (src/styles/shell.css); the page content keeps src/style.css.
// fs.allow: the calc page bundles the Python engine files from ../python as text (?raw) in the dev server too.
export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  build: {
    rollupOptions: {
      input: { main: "index.html", insights: "insights.html", calc: "calc.html", team: "team.html" },
    },
  },
  server: { fs: { allow: [".."] } },
  test: { environment: "node" },
} as Parameters<typeof defineConfig>[0]);
