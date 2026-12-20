// The v1.0 page (team) carries the shell mounts (#128, M4) and no hand-written nav or footer text any more; the React
// pages (duos #136, insights #138, meta #153, calc #163) mount the shell from their own entry.
import { describe, expect, it } from "vitest";
import calc from "../../../calc.html?raw";
import index from "../../../index.html?raw";
import insights from "../../../insights.html?raw";
import team from "../../../team.html?raw";
import duos from "../../../duos.html?raw";
import { THEME_BOOT_SCRIPT } from "./theme";

const PAGES = { "team.html": [team, "team"] };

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

describe("insights.html (#138)", () => {
  it("is a React page: header, root and footer mounts for \"insights\", its own entry, no v1.0 script or CSS", () => {
    expect(insights).toContain(`<div id="app-header" data-page="insights"></div>`);
    expect(insights).toContain(`<div id="app-root"></div>`);
    expect(insights).toContain(`<footer id="app-footer"></footer>`);
    expect(insights).toContain(`<script type="module" src="/src/app/pages/insights/main.tsx"></script>`);
    expect(insights.match(/<script type="module"/g)).toHaveLength(1);
    expect(insights).not.toContain("/src/app/shell/mount.tsx");
    expect(insights).not.toContain("insights-page");
    expect(insights).not.toContain("Non-commercial fan project");   // footer text lives in AppFooter
    expect(insights.slice(0, insights.indexOf("</head>"))).toContain(THEME_BOOT_SCRIPT);
  });
});

describe("index.html (#153)", () => {
  it("is a React page: header, root and footer mounts for \"meta\", its own entry, no v1.0 script or CSS", () => {
    expect(index).toContain(`<div id="app-header" data-page="meta"></div>`);
    expect(index).toContain(`<div id="app-root"></div>`);
    expect(index).toContain(`<footer id="app-footer"></footer>`);
    expect(index).toContain(`<script type="module" src="/src/app/pages/meta/main.tsx"></script>`);
    expect(index.match(/<script type="module"/g)).toHaveLength(1);
    expect(index).not.toContain("/src/app/shell/mount.tsx");
    expect(index).not.toContain("src/main.ts");
    expect(index).not.toContain("Non-commercial fan project");   // footer text lives in AppFooter
    expect(index.slice(0, index.indexOf("</head>"))).toContain(THEME_BOOT_SCRIPT);
  });
});

describe("calc.html (#163)", () => {
  it("is a React page: header, root and footer mounts for \"calc\", its own entry, no v1.0 script or CSS", () => {
    expect(calc).toContain(`<div id="app-header" data-page="calc"></div>`);
    expect(calc).toContain(`<div id="app-root"></div>`);
    expect(calc).toContain(`<footer id="app-footer"></footer>`);
    expect(calc).toContain(`<script type="module" src="/src/app/pages/calc/main.tsx"></script>`);
    expect(calc.match(/<script type="module"/g)).toHaveLength(1);
    expect(calc).not.toContain("/src/app/shell/mount.tsx");
    expect(calc).not.toContain("Non-commercial fan project");   // footer text lives in AppFooter
    expect(calc.slice(0, calc.indexOf("</head>"))).toContain(THEME_BOOT_SCRIPT);
  });
});
