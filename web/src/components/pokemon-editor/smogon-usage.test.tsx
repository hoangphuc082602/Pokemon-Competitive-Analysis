// @vitest-environment jsdom
import { act, cleanup, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { SmogonMon, SmogonUsage } from "../../data";
import { manifestFixture } from "../../services/manifest.fixtures";
import { MASTER } from "./editor.fixtures";
import { initialSet, itemChoices, moveChoices, pickForm } from "./editor-state";
import { PokemonEditor } from "./PokemonEditor";
import { usageOfForm, useSmogonUsage, type UsageFile } from "./smogon-usage";

afterEach(cleanup);

const ALL = { versionGroup: "champions", formIds: null, itemNames: null };
const CALC = { moveSlots: 1, preferred: "charizard" };
const mon = (name: string, items: [string | null, number][] = [], moves: [string | null, number][] = []): SmogonMon => ({ name, raw_count: 1200, usage: 0.1,
  items: items.map(([n, share]) => ({ id: n ?? "nothing", name: n, share })), moves: moves.map(([n, share]) => ({ id: n ?? "?", name: n, share })) });
const file = (rows: SmogonMon[], regulation = "a", month = "2026-11"): SmogonUsage =>
  ({ regulation, label: "Reg", month, cutoff: 1500, battles: 5000, min_raw_count: 100, rows });
const CHARIZARD = file([mon("Charizard", [["leftovers", 0.6], [null, 0.3], ["blazikenite", 0.05]], [["protect", 0.9], ["flare-blitz", 0.7]])]);
const labels = (el: HTMLElement) => [...(el as HTMLSelectElement).options].map((o) => o.textContent);

describe("usageOfForm: the row of exactly this form", () => {
  const rows = ["Landorus", "Landorus-Therian", "Indeedee", "Indeedee-F", "Ogerpon-Wellspring", "Farfetch’d", "Flabébé", "Oinkologne-F", "Arceus-Fairy", "Meowstic-F-Mega"]
    .map((n, i) => mon(n, [["leftovers", (i + 1) / 10]]));
  const share = (poke_id: number, species: string, form: string) => usageOfForm(file(rows), { poke_id, species, form })?.items.get("leftovers");
  it("matches the exact name, the default form by its species, and Smogon's own spellings", () => {
    expect(share(645, "Landorus", "landorus-incarnate")).toBe(0.1);
    expect(share(10021, "Landorus", "landorus-therian")).toBe(0.2);
    expect(share(876, "Indeedee", "indeedee-male")).toBe(0.3);
    expect(share(10186, "Indeedee", "indeedee-female")).toBe(0.4);
    expect(share(10273, "Ogerpon", "ogerpon-wellspring-mask")).toBe(0.5);
    expect(share(83, "Farfetch'd", "farfetchd")).toBe(0.6);
    expect(share(669, "Flabebe", "flabebe")).toBe(0.7);
    expect(share(10254, "Oinkologne", "oinkologne-female")).toBe(0.8);
  });
  it("takes nothing from a sibling form", () => {
    expect(share(10274, "Ogerpon", "ogerpon-hearthflame-mask")).toBeUndefined();
    expect(share(10999, "Landorus", "landorus-other")).toBeUndefined();
    expect(share(493, "Arceus", "arceus")).toBeUndefined();
    expect(share(10314, "Meowstic", "meowstic-mega")).toBeUndefined();
  });
});

describe("choices by Smogon usage", () => {
  const usage = usageOfForm(CHARIZARD, MASTER.forms[0])!;
  const set = initialSet(MASTER, ALL, CALC);
  it("lists the used items first, highest share first, then the others in their groups", () => {
    expect(itemChoices(MASTER, ALL, CALC, set, usage.items)).toEqual([{ label: "Smogon usage", options: [
      { value: "leftovers", label: "Leftovers · 60.0%" }, { value: "blazikenite", label: "Blazikenite · 5.0%" }] }]);
    expect(itemChoices(MASTER, ALL, CALC, set, new Map([["blazikenite", 0.05]]))).toEqual([
      { label: "Smogon usage", options: [{ value: "blazikenite", label: "Blazikenite · 5.0%" }] },
      { label: "Held-Items", options: [{ value: "leftovers", label: "Leftovers" }] }]);
  });
  it("never shows a share as 0.0%", () => {
    expect(itemChoices(MASTER, ALL, CALC, set, new Map([["leftovers", 0.0004]]))[0].options[0].label).toBe("Leftovers · <0.1%");
  });
  it("filters by the regulation first: a used item it bans is not listed", () => {
    expect(itemChoices(MASTER, { ...ALL, itemNames: ["leftovers"] }, CALC, set, usage.items))
      .toEqual([{ label: "Smogon usage", options: [{ value: "leftovers", label: "Leftovers · 60.0%" }] }]);
  });
  it("lists the used moves first and keeps the default move", () => {
    expect(moveChoices(MASTER, ALL, CALC, set, 0, usage.moves).map((c) => c.label))
      .toEqual(["Flare-Blitz (Fire, 120, physical) · 70.0%", "Flamethrower (Fire, 90, special)"]);
    expect(set.moves).toEqual([53]);
  });
});

describe("PokemonEditor with Smogon usage", () => {
  const show = (smogon?: UsageFile, formId = 6) => render(<PokemonEditor legend="Attacker" master={MASTER} scope={ALL} rules={CALC} smogon={smogon}
    set={pickForm(MASTER, ALL, CALC, initialSet(MASTER, ALL, CALC), formId)} onChange={() => {}} />);
  const box = () => within(screen.getByRole("group", { name: "Attacker" }));
  it("orders the lists, names the source and keeps the selected values", () => {
    show({ file: CHARIZARD, failed: false });
    expect(labels(box().getByLabelText("Item"))).toEqual(["— no item —", "Leftovers · 60.0%", "Blazikenite · 5.0%"]);
    expect((box().getByLabelText("Move") as HTMLSelectElement).value).toBe("53");
    expect(screen.getByTestId("smogon-source").textContent).toBe("Smogon usage ≥1500 · 2026-11 · n=1,200 (all ratings)");
  });
  it("shows the usual order and no source for a form without data", () => {
    show({ file: CHARIZARD, failed: false }, 257);
    expect(labels(box().getByLabelText("Item"))).toEqual(["— no item —", "Leftovers", "Blazikenite"]);
    expect(screen.queryByTestId("smogon-source")).toBeNull();
  });
  it("says when the file could not be loaded", () => {
    show({ file: null, failed: true });
    expect(screen.getByTestId("smogon-source").textContent).toBe("Smogon usage could not be loaded: usual order.");
    expect(labels(box().getByLabelText("Item"))).toEqual(["— no item —", "Leftovers", "Blazikenite"]);
  });
});

describe("useSmogonUsage", () => {
  const entry = (regulation: string, month: string) => ({ regulation, label: "Reg", month, path: `${regulation}-${month}.json`, rows: 1, bytes: 1 });
  const manifest = () => { const m = manifestFixture(); m.datasets.smogon_usage = [entry("a", "2026-10"), entry("a", "2026-11"), entry("b", "2026-09")] as never[]; return m; };
  const hook = (fetcher: (url: string) => Promise<unknown>, regulation = "a") =>
    renderHook(({ reg }) => useSmogonUsage(fetcher, "data/", reg), { initialProps: { reg: regulation } });
  it("loads the regulation's latest month only", async () => {
    const urls: string[] = [];
    const { result } = hook(async (url) => { urls.push(url); return url.endsWith("manifest.json") ? manifest() : CHARIZARD; });
    await waitFor(() => expect(result.current.file?.month).toBe("2026-11"));
    expect(urls).toEqual(["data/manifest.json", "data/a-2026-11.json"]);
  });
  it("is empty, not failed, for a regulation without a file", async () => {
    const { result } = hook(async () => manifest(), "c");
    await waitFor(() => expect(result.current).toMatchObject({ regulation: "c", file: null, failed: false }));
  });
  it("fails on a damaged file", async () => {
    const { result } = hook(async (url) => (url.endsWith("manifest.json") ? manifest() : { ...CHARIZARD, month: "2026-10" }));
    await waitFor(() => expect(result.current.failed).toBe(true));
  });
  it("drops a late answer for the regulation shown before", async () => {
    let late: (v: unknown) => void = () => {};
    const { result, rerender } = hook(async (url) => url.endsWith("manifest.json") ? manifest()
      : url.includes("/a-") ? new Promise((r) => { late = r; }) : file([], "b", "2026-09"));
    await waitFor(() => expect(String(late)).not.toBe("() => {}"));
    rerender({ reg: "b" });
    expect(result.current.file).toBeNull();
    await waitFor(() => expect(result.current.file?.regulation).toBe("b"));
    await act(async () => { late(CHARIZARD); await new Promise((r) => setTimeout(r, 20)); });
    expect(result.current.file?.regulation).toBe("b");
  });
});
