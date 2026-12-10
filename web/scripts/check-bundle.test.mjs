import { describe, expect, it } from "vitest";
import { checkPages, pageChunks } from "./check-bundle.mjs";

const reader = (files) => (f) => {
  if (!(f in files)) throw new Error(`no file ${f}`);
  return files[f];
};

describe("pageChunks", () => {
  it("follows script / modulepreload tags, static and dynamic imports and Vite's preload map, each chunk once", () => {
    const files = {
      "assets/page-1.js": 'import"./shared-2.js";import{a}from"./data-3.js";',
      "assets/shared-2.js": "",
      "assets/data-3.js": 'const e=()=>import("./engine-4.js");import"./shared-2.js";',
      "assets/engine-4.js": 'const __vite__mapDeps=(i,m=__vite__mapDeps,d=(m.f||(m.f=["assets/lazy-5.js"])))=>i.map(i=>d[i]);',
      "assets/lazy-5.js": "",
    };
    const html = '<script type="module" crossorigin src="./assets/page-1.js"></script>' +
      '<link rel="modulepreload" crossorigin href="./assets/shared-2.js"><link rel="stylesheet" href="./assets/style-5.css">';
    expect(pageChunks(html, reader(files)).sort()).toEqual(Object.keys(files).sort());
  });

  it("ignores stylesheets and external URLs", () => {
    const html = '<link rel="stylesheet" href="./assets/a.css"><script src="https://cdn.example/x.js"></script>';
    expect(pageChunks(html, () => "")).toEqual([]);
  });
});

describe("checkPages", () => {
  const page = (chunk) => `<script type="module" src="./assets/${chunk}"></script>`;
  const files = {
    "index.html": page("light.js"), "calc.html": page("engine.js"), "insights.html": page("python.js"),
    "extra.html": page("light.js"),
    "assets/light.js": "x", "assets/engine.js": 'fetch("https://cdn.jsdelivr.net/pyodide/v0.26.4/full/")',
    "assets/python.js": 'const src="def calculate_json(text):\\n    ..."',
  };
  const results = Object.fromEntries(
    checkPages(["index.html", "calc.html", "insights.html", "extra.html"], reader(files), () => 1000).map((r) => [r.page, r]));

  it("passes a light page without the engine and an engine page with it", () => {
    expect(results["index.html"].failure).toBeNull();
    expect(results["calc.html"]).toMatchObject({ engine: true, failure: null });
  });

  it("fails a light page reaching the engine's Python source even without the Pyodide URL", () => {
    expect(results["insights.html"]).toMatchObject({ engine: true, failure: "light page must not load the Python engine" });
  });

  it("fails a built page that has no budget", () => {
    expect(results["extra.html"].failure).toMatch(/no budget/);
  });

  it("fails a page over its budget", () => {
    const [r] = checkPages(["index.html"], reader(files), () => 91 * 1024);
    expect(r.failure).toMatch(/over budget/);
  });
});
