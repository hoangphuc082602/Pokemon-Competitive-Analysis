import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

// Relative base: the site works at https://<user>.github.io/<repo>/ and locally without changes.
// Five pages: the Meta Overview (index.html), Insights (insights.html, #15), the Damage calc (calc.html, #16) and the Team builder (team.html, #17).
// The fifth, Duo counters (duos.html, #136), Insights (#138), the Meta Overview (#153) and the Damage calc (#163) are React pages: shell and page roots, no v1.0 style.css.
// The v1.0 page (team.html) also loads the shared header / footer island (src/app/shell/mount.tsx, #128 M4): Tailwind there has no
// preflight and scans only src/app and src/components (src/styles/shell.css); its content keeps src/style.css.
// fs.allow: the calc page bundles the Python engine files from ../python as text (?raw) in the dev server too.
export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  build: {
    // Vite 5's "modules" target, kept explicit since Vite 7 (#140): its default is chrome107 / safari16 / firefox104.
    target: ["es2020", "edge88", "firefox78", "chrome87", "safari14"],
    rollupOptions: {
      input: { main: "index.html", insights: "insights.html", calc: "calc.html", team: "team.html", duos: "duos.html" },
    },
  },
  server: { fs: { allow: [".."] } },
  // Vitest empties CSS files by default; contrast.test.ts reads two of them as text (#141).
  test: { environment: "node", css: { include: [/\.css\?raw$/] } },
} as Parameters<typeof defineConfig>[0]);
