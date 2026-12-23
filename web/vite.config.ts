import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

// Relative base: the site works at https://<user>.github.io/<repo>/ and locally without changes.
// Nine pages, all React (ADR-023; #128 M5): the Meta Overview (index.html, #153), Insights (insights.html, #138), the Damage calc
// (calc.html, #163), the Team builder (team.html, #170), Duo counters (duos.html, #136), the Pokémon explorer (pokemon.html, #175), the Speed analyzer (speed.html, #177),
// the Team comparison (compare.html, #178) and Method & data (method.html, #212); each mounts the shell and its page from
// src/app/pages/<page>/main.tsx. Tailwind has no preflight and scans only src/app and src/components (src/styles/shell.css).
// fs.allow: the calc page bundles the Python engine files from ../python as text (?raw) in the dev server too.
export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  build: {
    // Vite 5's "modules" target, kept explicit since Vite 7 (#140): its default is chrome107 / safari16 / firefox104.
    target: ["es2020", "edge88", "firefox78", "chrome87", "safari14"],
    rollupOptions: {
      input: { main: "index.html", insights: "insights.html", calc: "calc.html", team: "team.html", duos: "duos.html", pokemon: "pokemon.html", speed: "speed.html", compare: "compare.html", method: "method.html" },
    },
  },
  server: { fs: { allow: [".."] } },
  // Vitest empties CSS files by default; contrast.test.ts reads two of them as text (#141).
  test: { environment: "node", css: { include: [/\.css\?raw$/] } },
} as Parameters<typeof defineConfig>[0]);
