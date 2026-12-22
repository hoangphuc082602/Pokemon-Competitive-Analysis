// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { MethodNote } from "./MethodNote";

afterEach(cleanup);

// Every limit and mechanic the v1.0 calc page named (notice, control hints, result note), from calc.html + calc-page.ts
// before #163 removed them. The note is shorter than v1.0's (owner, 2026-12-17) but drops none.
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
const DATA = ["PokéAPI, one set for all games", "Pokémon in the Meta Overview", "Learnsets: PokéAPI, of the selected regulation's game", "Pokémon Showdown", "no rule data", "Champions Reg M-A", "2026-05", "every combination"];

it("keeps the caveat visible without opening the note", () => {
  render(<MethodNote />);
  const caveat = screen.getByText("Calculated from game mechanics, not observed battle data. Some effects are not modelled.");
  expect(caveat.closest("details")).toBeNull();
});

it.each([["Not modelled", NOT_MODELLED], ["Modelled", MODELLED], ["Data", DATA]])("%s: names everything the v1.0 page named", (heading, terms) => {
  render(<MethodNote />);
  const section = screen.getByRole("heading", { name: heading, hidden: true }).parentElement!;
  const text = section.textContent!.toLowerCase();
  expect(terms.filter((t) => !text.includes(t.toLowerCase()))).toEqual([]);
});
