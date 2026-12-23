// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import masterJson from "../../../../public/data/calc_master.json?raw";
import { METHOD_ANCHORS } from "../../links";
import v1Json from "../meta/v1-meta.json";
import { MethodPage } from "./MethodPage";

interface Piece { text: string; strong: string[]; sub: string[] }
const v1Notes = (v1Json as unknown as { notes: Record<string, Piece> }).notes;
/** An instruction for the Meta Overview's table, left out here by the owner's choice (#212). */
const META_ONLY = " Click a Pokémon to see its partners, matchups, monthly usage and Tera.";
const master = JSON.parse(masterJson) as { regulations: { label: string; rules_source: string | null }[] };

const scrolled: string[] = [];
beforeEach(() => {
  scrolled.length = 0;
  Element.prototype.scrollIntoView = function (this: Element) { scrolled.push(this.id); };   // jsdom has none
});
afterEach(cleanup);

const squash = (s: string | null) => (s ?? "").replace(/\s+/g, " ").trim();
const piece = (p: Element): Piece => ({ text: squash(p.textContent), strong: [...p.querySelectorAll("strong")].map((x) => squash(x.textContent)),
  sub: [...p.querySelectorAll("sub")].map((x) => squash(x.textContent)) });

describe("MethodPage (#212)", () => {
  it.each(Object.entries(v1Notes))("%s: the Meta Overview's v1.0 note, verbatim but for the click instruction, under its anchor", (id, note) => {
    render(<MethodPage />);
    expect(piece(document.querySelector(`#${id} p`)!)).toEqual({ ...note, text: note.text.replace(META_ONLY, "") });
  });

  it.each([...METHOD_ANCHORS])("#%s is one section with a heading", (anchor) => {
    render(<MethodPage />);
    expect(document.querySelectorAll(`#${anchor}`)).toHaveLength(1);
    expect(document.querySelector(`#${anchor}`)!.querySelector("h2, h3")).not.toBeNull();
  });

  it("opens at the section the link names, focus on its heading", () => {
    render(<MethodPage hash="#tera" />);
    expect(scrolled.at(-1)).toBe("tera");
    expect(document.activeElement?.textContent).toBe("Tera");
  });

  it("stays at the top without a fragment or with an unknown one", () => {
    render(<MethodPage hash="#no such" />);
    expect(scrolled).toEqual([]);
    expect(document.activeElement).toBe(document.body);
  });

  it("names the sources: Showdown replays, Smogon usage, Showdown rules, PokéAPI with its licence", () => {
    render(<MethodPage />);
    const hrefs = within(screen.getByRole("region", { name: "Data sources" })).getAllByRole("link").map((a) => a.getAttribute("href"));
    for (const href of ["https://replay.pokemonshowdown.com/", "https://www.smogon.com/stats/", "https://github.com/smogon/pokemon-showdown",
      "https://pokeapi.co/", "data/LICENSE-POKEAPI.txt"]) expect(hrefs).toContain(href);
  });

  it("lists the rules commit of every regulation, as exported in calc_master.json", () => {
    render(<MethodPage />);
    const rows = within(screen.getByRole("region", { name: "Showdown rules table" })).getAllByRole("row").slice(1);
    const shown = rows.map((r) => [...r.children].map((c) => c.textContent));
    const exported = master.regulations.filter((r) => r.rules_source).map((r) => {
      const [, format, commit] = /format data, (.+) @ (\w+)$/.exec(r.rules_source!)!;
      return [r.label, format, commit];
    });
    expect(exported.length).toBeGreaterThan(0);
    expect(shown).toEqual(exported);
  });
});
