// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import masterJson from "../../../../public/data/calc_master.json?raw";
import duoJson from "../../../../public/data/duo_counters/gen9championsvgc2026regm-a__all.json?raw";
import manifestJson from "../../../../public/data/manifest.json?raw";
import { METHOD_ANCHORS } from "../../links";
import { MODELLED_FROM } from "../calc/calc-state";
import v1Json from "../meta/v1-meta.json";
import v1Team from "../team/v1-team.json";
import { LEARNSETS_FROM, MethodPage } from "./MethodPage";
import rules from "./regulation-rules.json";

interface Piece { text: string; strong: string[]; sub: string[] }
const v1Notes = (v1Json as unknown as { notes: Record<string, Piece> }).notes;
/** An instruction for the Meta Overview's table, left out here by the owner's choice (#212). */
const META_ONLY = " Click a Pokémon to see its partners, matchups, monthly usage and Tera.";
const master = JSON.parse(masterJson) as { regulations: { label: string; rules_source: string | null }[] };

// Every limit and mechanic the v1.0 calc page named (notice, control hints, result note), from calc.html + calc-page.ts
// before #163 shortened them (owner, 2026-12-17); moved here with the text (#214).
const NOT_MODELLED = ["terrain", "chip damage", "Cloud Nine", "Air Lock", "Utility Umbrella", "other than burn", "Defender's Tera", "Tera Blast",
  "Stellar", "60-power floor", "Intimidate", "Simple", "Contrary", "Clear Body", "Defiant", "Low Kick", "Grass Knot", "Heavy Slam", "Heat Crash",
  "Seismic Toss", "Night Shade", "Super Fang", "Endeavor", "Variable-power", "Loaded Dice", "Parental Bond", "Infiltrator", "screen-breaking",
  "Protective Pads", "Punching Glove", "Long Reach", "Klutz", "Magic Room", "targets", "chance of a critical hit", "Other items and abilities", "Weather effects other than those below"];
const MODELLED = ["Smogon damage calculator", "−6 to +6", "Unaware", "Mold Breaker", "Teravolt", "Turboblaze", "Foul Play", "Body Press", "Spread", "×0.75",
  "sun", "rain", "snow", "sand", "Ice", "Rock", "Critical hit", "16 rolls", "85–100%", "Drought", "Drizzle", "Snow Warning", "Sand Stream", "Reflect", "Light Screen", "Aurora Veil", "×0.67", "STAB", "Adaptability",
  "×2.25", "burn", "Guts", "Facade", "Fairy Feather", "Mystic Water", "Black Glasses", "Charcoal", "Dragon Fang", "Spell Tag", "Silk Scarf",
  "Resist berries", "Chilan", "Unnerve", "Technician", "Tough Claws", "Mega Launcher", "Sharpness", "Fairy Aura", "-ate", "Normalize", "Multiscale", "full HP",
  "Focus Sash", "Skill Link", "accuracy", "Triple Axel", "Triple Kick", "first hit only", "Surging Strikes", "Levitate", "Flash Fire", "Thick Fat", "Heatproof", "Purifying Salt",
  "Air Balloon", "Iron Ball", "Ring Target", "Scrappy", "Mega",
  // a short form must keep the meaning, not just the name
  "not against Mold Breaker", "Reflect (physical)", "Light Screen (special)", "Aurora Veil (both", "on their type", "contact ×1.3", "pulse ×1.5", "slicing ×1.5",
  "Fairy Aura on either side", "immune to Ground", "no type immunity", "Ground hits Flying and Levitate", "leaves 1 HP: no OHKO",
  "a critical hit ignores them"];
const DATA = ["PokéAPI, one set for all games", "Pokémon in the Meta Overview", "Learnsets: PokéAPI, of the selected regulation's game", "Pokémon Showdown", "no rule data", "every Mega of them and every item", MODELLED_FROM.regulation, MODELLED_FROM.month, "every combination", "one use of the move", "not the sum of two uses"];

// The team page's v1.0 notes, moved here (#213): every rule, limit and caveat they named.
const TEAM_ANALYSIS = ["Level-50 Speed, fastest first", "Choice Scarf (×1.5)", "Iron Ball (×0.5)", "Tailwind, Trick Room, paralysis, stat stages, speed abilities",
  "Atk or SpA ≥ 170 with Spe ≥ 150 = sweeper", "otherwise Def or SpD ≥ 150 = wall", "else balanced", "not how the Pokémon is used in battles",
  "type chart from PokéAPI", "Levitate, Flash Fire", "blank = neutral", "Tera, weather and attacker abilities are not included",
  "(resisted + immune) − weak, one per member and attacking type", "not a validated measure of team strength"];
const SUGGESTIONS = ["completed VGC battles", "unit = player-battle", "Candidates and pairs with n < 100 are hidden",
  "Score = usage + weighted lift + weighted meta matchup", "role / type-gap component of the evaluated hybrid is not applied here",
  "Lift is co-occurrence, not synergy", "team-level win rate against the log5 expectation, correlational, not proof of a counter",
  "all forms together", "counted once per player-battle", "items with n < 100 are hidden", "A move never used or an ability that never activated is not seen",
  "Held items revealed in replays are not part of this exported common set; EV / IV spreads cannot be seen in replays."];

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

  it.each([["Not modelled", NOT_MODELLED], ["Modelled", MODELLED], ["Data", DATA]])("damage calc, %s: names everything the v1.0 calc page named", (title, terms) => {
    render(<MethodPage />);
    const list = within(screen.getByRole("region", { name: "Damage Calculator" })).getByRole("list", { name: title });
    const text = list.textContent!.toLowerCase();
    expect(terms.filter((t) => !text.includes(t.toLowerCase()))).toEqual([]);
  });

  it.each([["team-analysis", TEAM_ANALYSIS], ["suggestions", SUGGESTIONS]])("#%s: names everything the v1.0 team page named", (id, terms) => {
    render(<MethodPage />);
    const text = squash(document.querySelector(`#${id}`)!.textContent);
    expect(terms.filter((t) => !text.includes(t))).toEqual([]);
  });

  it("#team-duos: the v1.0 scope note, verbatim but for the weights that come with the data file", () => {
    render(<MethodPage />);
    const v1 = v1Team.duos.notes[1].replace(/\+ 0 × type matchup; weights \w+\)/, "+ a weighted type matchup)");
    expect(squash(document.querySelector("#team-duos p")!.textContent)).toBe(v1);
  });

  it("the thresholds the team notes state are those of the exported data", () => {
    expect((JSON.parse(manifestJson) as { min_n: number }).min_n).toBe(100);
    expect(JSON.parse(duoJson)).toMatchObject({ top_k: 5, min_n: 100 });
  });

  it("names the regulation at whose commit the Showdown learnsets were read, that of the exported data (#231)", () => {
    const { learnset_sources } = JSON.parse(masterJson) as { learnset_sources: Record<string, string> };
    const commit = rules.find(([label]) => label === LEARNSETS_FROM)?.[2];
    expect(learnset_sources).toEqual({ champions: `Pokémon Showdown learnsets, champions @ ${commit}` });
    render(<MethodPage />);
    expect(squash(document.querySelector("#data-sources")!.textContent)).toContain(`the commit of ${LEARNSETS_FROM} above`);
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
