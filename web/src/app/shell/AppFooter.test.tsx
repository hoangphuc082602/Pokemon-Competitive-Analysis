// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { AppFooter } from "./AppFooter";
import type { FooterPageId } from "./AppFooter";
import calcV1 from "./v1-footers/calc.html.txt?raw";
import indexV1 from "./v1-footers/index.html.txt?raw";
import insightsV1 from "./v1-footers/insights.html.txt?raw";
import teamV1 from "./v1-footers/team.html.txt?raw";

afterEach(cleanup);

const squash = (s: string) => s.replace(/\s+/g, " ").trim();
/** The pages that had a v1.0 footer; the Pokémon explorer (#175), the Speed analyzer (#177), the Team comparison (#178)
 *  and the method page (#212) are new. */
type V1Page = Exclude<FooterPageId, "pokemon" | "speed" | "compare" | "method">;
const FILE: Record<V1Page, string> = { meta: "index.html", insights: "insights.html", calc: "calc.html", team: "team.html" };

/** The v1.0 footer paragraphs of each page (text of each <p>, extracted from the HTML before M4 moved it here). */
const V1: Record<V1Page, string> = { meta: indexV1, insights: insightsV1, calc: calcV1, team: teamV1 };
const v1Paragraphs = (page: V1Page) => V1[page].trim().split(/\r?\n/);

describe("AppFooter", () => {
  for (const page of Object.keys(FILE) as V1Page[]) {
    it(`keeps the v1.0 footer text of ${FILE[page]} word for word`, () => {
      const { container } = render(<AppFooter page={page} />);
      expect([...container.querySelectorAll("p")].map((p) => squash(p.textContent ?? ""))).toEqual(v1Paragraphs(page));
    });
  }

  it("keeps the links: sources, the PokéAPI licence (relative), Pyodide on the calc page only", () => {
    const hrefs = (page: FooterPageId) => {
      const { container } = render(<AppFooter page={page} />);
      const out = [...container.querySelectorAll("a")].map((a) => a.getAttribute("href"));
      cleanup();
      return out;
    };
    expect(hrefs("meta")).toEqual(["https://replay.pokemonshowdown.com/", "https://pokeapi.co/", "data/LICENSE-POKEAPI.txt"]);
    expect(hrefs("calc")).toContain("https://pyodide.org/");
    expect(hrefs("team")).not.toContain("https://pyodide.org/");
    expect(hrefs("compare")).toEqual(["https://pokeapi.co/", "data/LICENSE-POKEAPI.txt", "https://pyodide.org/"]);
    expect(hrefs("speed")).toEqual(["https://pokeapi.co/", "data/LICENSE-POKEAPI.txt", "https://pyodide.org/"]);
    expect(hrefs("pokemon")).toEqual(["https://pokeapi.co/", "data/LICENSE-POKEAPI.txt", "https://replay.pokemonshowdown.com/"]);
  });
});
