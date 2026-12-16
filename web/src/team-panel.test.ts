// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import type { CalcMaster } from "./calc";
import { createTeamStore, decodeTeam } from "./team";
import { mountTeamPanel } from "./team-panel";

const stats = (v: number) => ({ hp: v, atk: v, def: v, spatk: v, spdef: v, spe: v });
const MASTER: CalcMaster = {
  schema_version: 8, level: 50, regulations: [{ id: "gen9vgc2025regi", label: "Reg I 2025", version_group: "scarlet-violet", forms: [], mega_forms: [], allowed_forms: null, items: null, rules_source: null }], skipped: [], type_chart: [],
  items: [{ name: "focus-sash", category: "held-items" }],
  forms: [{ poke_id: 987, species: "Flutter Mane", form: "flutter-mane", types: ["ghost", "fairy"], base_stats: stats(100),
    abilities: ["protosynthesis"], abilities_from: null, mega: false, learnsets: { "scarlet-violet": { moves: [585], version_group: "scarlet-violet", poke_id: 987, field_moves: [] } } }],
  moves: [{ id: 585, name: "moonblast", type: "fairy", power: 95, damage_class: "special", fixed_damage: false }],
  natures: [{ name: "hardy", increased: null, decreased: null }, { name: "timid", increased: "spe", decreased: "atk" }],
};

function mount(master = MASTER) {
  const root = document.createElement("div");
  document.body.replaceChildren(root);
  mountTeamPanel(root, master, createTeamStore(() => null), "calc.html");
  const button = (text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent === text)!;
  const select = (label: string) => [...root.querySelectorAll("label")]
    .find((l) => l.firstChild?.textContent === label)!.querySelector("select")!;
  const pick = (label: string, value: string) => {
    const s = select(label);
    s.value = value;
    s.dispatchEvent(new Event("change", { bubbles: true }));
  };
  return {
    root, button, pick, select,
    share: root.querySelector<HTMLInputElement>("input[readonly]")!,
    paste: root.querySelector<HTMLTextAreaElement>("textarea")!,
    status: () => root.querySelector("[role=status]")!.textContent,
  };
}

describe("team panel", () => {
  it("hides a shown share link or paste as soon as the team changes", () => {
    const p = mount();
    p.button("Add Pokémon").click();
    const shown = () => {
      p.button("Share link").click();
      p.button("Showdown paste").click();
      expect([p.share.hidden, p.paste.hidden]).toEqual([false, false]);
    };
    shown();
    p.pick("Nature", "timid");                  // a member edited
    expect([p.share.hidden, p.paste.hidden]).toEqual([true, true]);
    shown();
    const name = p.root.querySelector<HTMLInputElement>("input[type=text]:not([readonly])")!;
    name.value = "Renamed";
    name.dispatchEvent(new Event("input"));     // the team renamed
    expect([p.share.hidden, p.paste.hidden]).toEqual([true, true]);
    shown();
    p.button("Add Pokémon").click();            // a member added
    expect([p.share.hidden, p.paste.hidden]).toEqual([true, true]);
    shown();
    p.button("Remove").click();                 // a member removed
    expect([p.share.hidden, p.paste.hidden]).toEqual([true, true]);
  });

  it("keeps the picked Tera type in the share link and the Showdown paste", () => {
    const p = mount();
    p.button("Add Pokémon").click();
    p.pick("Tera type", "fairy");
    p.button("Showdown paste").click();
    expect(p.paste.value).toMatch(/^Tera Type: Fairy$/m);
    p.button("Share link").click();
    expect(decodeTeam(p.share.value.split("#team=")[1]).members[0].tera).toBe("fairy");
  });

  it("asks to copy by hand when the clipboard is unavailable", () => {
    const p = mount();
    p.button("Add Pokémon").click();
    p.button("Share link").click();
    expect(p.status()).toBe("Copy the share link below.");
    p.button("Showdown paste").click();
    expect(p.status()).toBe("Copy the Showdown paste below.");
  });

  it("lists only the Pokémon and items of the picked regulation, and keeps and names what it bans (#147)", () => {
    const tusk = { ...MASTER.forms[0], poke_id: 984, species: "Great Tusk", form: "great-tusk" };
    const rules = { version_group: "scarlet-violet", mega_forms: [], rules_source: "x" };
    const p = mount({ ...MASTER, forms: [...MASTER.forms, tusk], items: [...MASTER.items, { name: "leftovers", category: "held-items" }],
      regulations: [{ ...rules, id: "new", label: "Reg New", forms: [], allowed_forms: [987], items: ["focus-sash"] },
        { ...rules, id: "old", label: "Reg Old", forms: [], allowed_forms: [984], items: ["leftovers"] }] });
    const options = (label: string) => [...p.select(label).options].map((o) => o.value).filter(Boolean);
    p.button("Add Pokémon").click();
    expect([options("Pokémon"), options("Item")]).toEqual([["987"], ["focus-sash"]]);
    p.pick("Item", "focus-sash");
    expect(p.root.textContent).not.toContain("is not allowed");
    p.pick("Regulation", "old");
    expect(p.select("Pokémon").value).toBe("987");          // the team is not changed
    expect(p.select("Item").value).toBe("focus-sash");
    expect(p.root.textContent).toContain("Flutter-Mane is not allowed in Reg Old. Flutter-Mane: Focus-Sash is not allowed in Reg Old.");
    p.button("Remove").click();
    p.button("Add Pokémon").click();
    expect([p.select("Pokémon").value, options("Item")]).toEqual(["984", ["leftovers"]]);
  });

  it("keeps every move when the regulation switches to another game and back (#147)", () => {
    const forms = [{ ...MASTER.forms[0], learnsets: { ...MASTER.forms[0].learnsets,
      champions: { moves: [247], version_group: "champions", poke_id: 987, field_moves: [] } } }];
    const reg = { forms: [987], allowed_forms: [987], mega_forms: [], items: null, rules_source: "x" };
    const p = mount({ ...MASTER, forms, moves: [...MASTER.moves, { ...MASTER.moves[0], id: 247, name: "shadow-ball" }],
      regulations: [{ ...reg, id: "sv", label: "Reg SV", version_group: "scarlet-violet" }, { ...reg, id: "ch", label: "Reg CH", version_group: "champions" }] });
    const shared = () => {
      p.button("Share link").click();
      return decodeTeam(p.share.value.split("#team=")[1]).members[0].moves;
    };
    p.button("Add Pokémon").click();
    p.pick("Move 1", "585");
    p.pick("Regulation", "ch");
    expect(p.root.textContent).toContain("Flutter-Mane: Moonblast not in its learnset for Reg CH.");
    p.pick("Nature", "timid");                  // an edit reads the whole member back from its controls
    expect([p.select("Move 1").value, shared()]).toEqual(["585", [585]]);
    p.pick("Regulation", "sv");
    expect(shared()).toEqual([585]);
    expect(p.root.textContent).not.toContain("not in its learnset");
  });
});
