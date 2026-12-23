// Every page is a React page since #170: it mounts the shell from its own entry (duos #136, insights #138, meta #153,
// calc #163, team #170); no v1.0 script, stylesheet or shell island is left.
import { describe, expect, it } from "vitest";
import calc from "../../../calc.html?raw";
import index from "../../../index.html?raw";
import insights from "../../../insights.html?raw";
import team from "../../../team.html?raw";
import duos from "../../../duos.html?raw";
import pokemon from "../../../pokemon.html?raw";
import speed from "../../../speed.html?raw";
import compare from "../../../compare.html?raw";
import method from "../../../method.html?raw";
import { THEME_BOOT_SCRIPT } from "./theme";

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

describe("team.html (#170)", () => {
  it("is a React page: header, root and footer mounts for \"team\", its own entry, no v1.0 script or CSS", () => {
    expect(team).toContain(`<div id="app-header" data-page="team"></div>`);
    expect(team).toContain(`<div id="app-root"></div>`);
    expect(team).toContain(`<footer id="app-footer"></footer>`);
    expect(team).toContain(`<script type="module" src="/src/app/pages/team/main.tsx"></script>`);
    expect(team.match(/<script type="module"/g)).toHaveLength(1);
    expect(team).not.toContain("/src/app/shell/mount.tsx");
    expect(team).not.toContain("team-page.ts");
    expect(team).not.toContain("Non-commercial fan project");   // footer text lives in AppFooter
    expect(team.slice(0, team.indexOf("</head>"))).toContain(THEME_BOOT_SCRIPT);
  });
});

describe("pokemon.html (#175)", () => {
  it("is a React page: header, root and footer mounts for \"pokemon\", its own entry", () => {
    expect(pokemon).toContain(`<div id="app-header" data-page="pokemon"></div>`);
    expect(pokemon).toContain(`<div id="app-root"></div>`);
    expect(pokemon).toContain(`<footer id="app-footer"></footer>`);
    expect(pokemon).toContain(`<script type="module" src="/src/app/pages/pokemon/main.tsx"></script>`);
    expect(pokemon.match(/<script type="module"/g)).toHaveLength(1);
    expect(pokemon.slice(0, pokemon.indexOf("</head>"))).toContain(THEME_BOOT_SCRIPT);
  });
});

describe("speed.html (#177)", () => {
  it("is a React page: header, root and footer mounts for \"speed\", its own entry", () => {
    expect(speed).toContain(`<div id="app-header" data-page="speed"></div>`);
    expect(speed).toContain(`<footer id="app-footer"></footer>`);
    expect(speed).toContain(`<script type="module" src="/src/app/pages/speed/main.tsx"></script>`);
    expect(speed.match(/<script type="module"/g)).toHaveLength(1);
    expect(speed.slice(0, speed.indexOf("</head>"))).toContain(THEME_BOOT_SCRIPT);
  });
});

describe("compare.html (#178)", () => {
  it("is a React page: header, root and footer mounts for \"compare\", its own entry", () => {
    expect(compare).toContain(`<div id="app-header" data-page="compare"></div>`);
    expect(compare).toContain(`<footer id="app-footer"></footer>`);
    expect(compare).toContain(`<script type="module" src="/src/app/pages/compare/main.tsx"></script>`);
    expect(compare.match(/<script type="module"/g)).toHaveLength(1);
    expect(compare.slice(0, compare.indexOf("</head>"))).toContain(THEME_BOOT_SCRIPT);
  });
});

describe("method.html (#212)", () => {
  it("is a React page: header, root and footer mounts for \"method\", its own entry", () => {
    expect(method).toContain(`<div id="app-header" data-page="method"></div>`);
    expect(method).toContain(`<div id="app-root"></div>`);
    expect(method).toContain(`<footer id="app-footer"></footer>`);
    expect(method).toContain(`<script type="module" src="/src/app/pages/method/main.tsx"></script>`);
    expect(method.match(/<script type="module"/g)).toHaveLength(1);
    expect(method.slice(0, method.indexOf("</head>"))).toContain(THEME_BOOT_SCRIPT);
  });
});
