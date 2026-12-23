// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { MASTER } from "./editor.fixtures";
import { initialSet, setSide, type EditorRules, type PokemonSet } from "./editor-state";
import { PokemonEditor } from "./PokemonEditor";
import { pickValue } from "../ui/combobox.testing";

afterEach(cleanup);

const SCOPE = { versionGroup: "champions", formIds: null, itemNames: null };

function editor(rules: EditorRules, teraTypes?: readonly string[]) {
  let current!: PokemonSet;
  function Host() {
    const [set, onChange] = useState(() => initialSet(MASTER, SCOPE, rules));
    current = set;
    return <PokemonEditor legend="Attacker" master={MASTER} scope={SCOPE} rules={rules} set={set} onChange={onChange} teraTypes={teraTypes} />;
  }
  render(<Host />);
  return () => current;
}
const pick = (label: string, value: string) => pickValue(screen.getByLabelText(label), value);
const shown = (label: string) => {
  const el = screen.getByLabelText(label);
  return el.getAttribute("role") === "combobox" ? (el as HTMLInputElement).value : (el as HTMLSelectElement).selectedOptions[0].textContent;
};

describe("PokemonEditor", () => {
  it("shows the set under its legend: Pokémon, types, ability, nature, item, move, EVs and IVs", () => {
    editor({ moveSlots: 1, preferred: "charizard" });
    const box = within(screen.getByRole("group", { name: "Attacker" }));
    expect(["Pokémon", "Ability", "Nature", "Item", "Move"].map(shown))
      .toEqual(["Charizard", "Blaze", "Hardy (neutral)", "— no item —", "Flamethrower (Fire, 90, special)"]);
    expect(box.getAllByTestId("type-badge").map((b) => b.textContent)).toEqual(["Fire", "Flying"]);
    expect((box.getByLabelText("EVs SpA") as HTMLInputElement).value).toBe("0");
    expect((box.getByLabelText("IVs Spe") as HTMLInputElement).value).toBe("31");
    expect(box.queryByLabelText("Tera type")).toBeNull();
  });

  it("shows the picked form's sprite, named, and one per picker row without repeating the name (#215)", () => {
    editor({ moveSlots: 1, preferred: "charizard" });
    expect(screen.getByRole("img", { name: "Charizard" }).getAttribute("src")).toMatch(/\/6\.png$/);
    pick("Pokémon", "727");
    expect(screen.getByRole("img", { name: "Incineroar" }).getAttribute("src")).toMatch(/\/727\.png$/);
    fireEvent.click(screen.getByLabelText("Pokémon"));
    const row = screen.getByRole("option", { name: "Incineroar" });
    expect(row.querySelector("img")!.getAttribute("src")).toMatch(/\/727\.png$/);
  });

  it("edits every field of the set", () => {
    const set = editor({ moveSlots: 1, preferred: "charizard" }, ["fire", "stellar"]);
    pick("Ability", "solar-power");
    pick("Nature", "modest");
    pick("Item", "leftovers");
    pick("Tera type", "stellar");
    pick("Move", "394");
    pick("EVs SpA", "252");
    pick("IVs Atk", "0");
    const side = setSide(MASTER, set());
    expect([side.ability, side.nature, side.evs.spatk, side.ivs.atk]).toEqual(["solar-power", "modest", 252, 0]);
    expect([set().item, set().tera, set().moves]).toEqual(["leftovers", "stellar", [394]]);
    expect(shown("Nature")).toBe("Modest (+SpA −Atk)");
  });

  it("another Pokémon lists its own abilities and moves, and says whose abilities they are", () => {
    editor({ moveSlots: 1, preferred: "charizard" });
    pick("Pokémon", "727");
    expect([shown("Ability"), shown("Move")]).toEqual(["Intimidate", "Fire-Punch (Fire, 75, physical)"]);
    expect(screen.getByText("Abilities from Blaziken: this form has none in the data.")).toBeTruthy();
  });

  it("has no move for a defender, and four optional ones for a team member", () => {
    editor({ moveSlots: 0 });
    expect(screen.queryByLabelText("Move")).toBeNull();
    cleanup();
    const set = editor({ moveSlots: 4 });
    expect([1, 2, 3, 4].map((i) => shown(`Move ${i}`))).toEqual(["—", "—", "—", "—"]);
    pick("Move 2", "394");
    expect(set().moves).toEqual([null, 394, null, null]);
    pick("Move 2", "");
    expect(set().moves).toEqual([null, null, null, null]);
  });
});
