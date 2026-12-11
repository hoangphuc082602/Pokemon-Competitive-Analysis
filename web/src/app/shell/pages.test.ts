// The four v1.0 pages carry the shell mounts (#128, M4) and no hand-written nav or footer text any more.
import { describe, expect, it } from "vitest";
import calc from "../../../calc.html?raw";
import index from "../../../index.html?raw";
import insights from "../../../insights.html?raw";
import team from "../../../team.html?raw";
import duos from "../../../duos.html?raw";
import { THEME_BOOT_SCRIPT } from "./theme";

const PAGES = { "index.html": [index, "meta"], "insights.html": [insights, "insights"], "calc.html": [calc, "calc"], "team.html": [team, "team"] };

describe("v1.0 pages host the shell", () => {
  for (const [file, [html, page]] of Object.entries(PAGES)) {
    it(`${file}: header / footer mounts for "${page}", shell script before the page script, theme set before paint`, () => {
      expect(html).toContain(`<div id="app-header" data-page="${page}"></div>`);
      expect(html).toContain(`<footer class="wrap" id="app-footer"></footer>`);
      expect(html).not.toContain("site-nav");
      expect(html).not.toContain("Non-commercial fan project");   // footer text now lives in AppFooter
      expect(html.indexOf("/src/app/shell/mount.tsx")).toBeGreaterThan(0);
      expect(html.indexOf("/src/app/shell/mount.tsx")).toBeLessThan(html.lastIndexOf('<script type="module"'));
      const head = html.slice(0, html.indexOf("</head>"));
      expect(head).toContain(THEME_BOOT_SCRIPT);
    });
  }
});

describe("duos.html (#136)", () => {
  it("is a React page: header mount for \"duos\", its own root and entry, no footer, theme set before paint", () => {
    expect(duos).toContain(`<div id="app-header" data-page="duos"></div>`);
    expect(duos).toContain(`<div id="app-root"></div>`);
    expect(duos).not.toContain("app-footer");
    expect(duos).toContain(`<script type="module" src="/src/app/pages/duos/main.tsx"></script>`);
    expect(duos).not.toContain("/src/app/shell/mount.tsx");
    expect(duos).not.toContain("style.css");
    expect(duos.slice(0, duos.indexOf("</head>"))).toContain(THEME_BOOT_SCRIPT);
  });
});
