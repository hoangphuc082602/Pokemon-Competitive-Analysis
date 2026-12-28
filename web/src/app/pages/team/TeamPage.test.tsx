// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createTeamStore, decodeTeam, encodeTeam, TEAMS_KEY, type Team } from "../../../team";
import { manifestFixture } from "../../../services/manifest.fixtures";
import type { HashSource } from "../calc/CalcPage";
import raw from "../calc/calc-master.fixture.json";
import { TeamPage } from "./TeamPage";
import v1 from "./v1-team.json";
import { pickValue, valueOf } from "../../../components/ui/combobox.testing";

afterEach(cleanup);
const PAGE = "https://example.test/team.html";

function memoryStorage(start: Record<string, string> = {}) {
  const data = new Map(Object.entries(start));
  return { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => { data.set(k, v); },
    removeItem: (k: string) => { data.delete(k); }, data } as unknown as Storage & { data: Map<string, string> };
}

function fakeHash(start = "") {
  let hash = start;
  const listeners = new Set<() => void>();
  const source: HashSource = { read: () => hash, clear: () => { hash = ""; },
    subscribe: (f) => { listeners.add(f); return () => listeners.delete(f); } };
  return { source, current: () => hash, go: (h: string) => act(() => { hash = h; listeners.forEach((f) => f()); }) };
}

function page({ search = "", hash = "", storage = memoryStorage() as Storage | null, confirm = (_message: string): boolean => true, copy = (): Promise<void> | undefined => undefined,
  fetchJson = async (url: string): Promise<unknown> => structuredClone(url.endsWith("manifest.json") ? manifestFixture() : raw) } = {}) {
  const location = fakeHash(hash);
  const query = { current: search, read: () => query.current, clear: vi.fn(() => { query.current = ""; }) };
  const ask = vi.fn(confirm);
  render(<TeamPage fetchJson={fetchJson} base="data/" storage={() => storage} hash={location.source} pageUrl={() => PAGE}
    confirm={ask} copy={copy} calcUrl="./calc.html" query={query} loadEngine={() => Promise.reject(new Error("not in these tests"))} />);
  return { location, ask, storage, query };
}

const loaded = () => screen.findByRole("region", { name: "Team" });
const teamRegulation = () => within(screen.getByRole("region", { name: "Team" })).getByLabelText("Regulation");
const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const member = (n: number) => within(screen.getByRole("group", { name: `Pokémon ${n}` }));
function choose(el: HTMLElement, value: string) {
  pickValue(el, value);
  expect(valueOf(el)).toBe(value);
}
const status = () => screen.getByTestId("team-status").textContent;
const shareValue = () => (screen.getByLabelText("Share link") as HTMLInputElement).value;
const pasteValue = () => (screen.getByLabelText("Showdown paste") as HTMLTextAreaElement).value;

/** Flutter Mane with a Tera type, an item and two moves, Incineroar with Sitrus Berry. */
function buildTeam() {
  choose(teamRegulation(), "gen9vgc2025regi");
  click("Add Pokémon");
  choose(member(1).getByLabelText("Pokémon"), "987");
  choose(member(1).getByLabelText("Item"), "focus-sash");
  choose(member(1).getByLabelText("Tera type"), "fairy");
  choose(member(1).getByLabelText("Move 1"), "585");
  choose(member(1).getByLabelText("Move 2"), "247");
  choose(member(1).getByLabelText("Nature"), "timid");
  fireEvent.change(member(1).getByLabelText("EVs Spe"), { target: { value: "252" } });
  click("Add Pokémon");
  choose(member(2).getByLabelText("Pokémon"), "727");
  choose(member(2).getByLabelText("Item"), "sitrus-berry");
  fireEvent.change(screen.getByLabelText("Team name"), { target: { value: "  Sun core " } });
}

describe("Team builder in React", () => {
  it("shows the loading and error states of the game data", async () => {
    page({ fetchJson: () => Promise.reject(new Error("HTTP 404")) });
    expect(screen.getByText("Loading the game data…")).toBeTruthy();
    expect((await screen.findByRole("alert")).textContent).toContain("Could not load the game data (HTTP 404)");
  });

  it("starts empty, adds members up to six and removes them", async () => {
    page();
    await loaded();
    expect(screen.getByText("No Pokémon yet: press “Add Pokémon”.")).toBeTruthy();
    choose(teamRegulation(), "gen9vgc2025regi");
    for (let i = 0; i < 6; i++) click("Add Pokémon");
    expect(screen.getAllByRole("group", { name: /^Pokémon \d$/ })).toHaveLength(6);
    expect((screen.getByRole("button", { name: "Add Pokémon" }) as HTMLButtonElement).disabled).toBe(true);
    choose(member(2).getByLabelText("Pokémon"), "987");
    click("Remove Pokémon 1");
    expect(screen.getAllByRole("group", { name: /^Pokémon \d$/ })).toHaveLength(5);
    expect(valueOf(member(1).getByLabelText("Pokémon"))).toBe("987");   // the next member moved up, kept
  });

  it("gives the same share link and Showdown paste as v1.0 for the same team", async () => {
    page();
    await loaded();
    buildTeam();
    click("Share link");
    const link = shareValue();
    click("Showdown paste");
    const paste = pasteValue();
    expect(status()).toBe("Copy the Showdown paste below.");
    expect(link.startsWith(`${PAGE}#team=`)).toBe(true);
    const team = decodeTeam(link.split("#team=")[1]);
    expect(team.name).toBe("Sun core");
    expect(team.members.map((m) => [m.poke_id, m.item, m.tera, m.moves, m.nature, m.evs.spe])).toEqual([
      [987, "focus-sash", "fairy", [585, 247], "timid", 252], [727, "sitrus-berry", "", [], "hardy", 0]]);

    // v1.0's panel gave this link and paste for the same team (v1-team.json, read before its code was removed, #170)
    expect(link.split("#team=")[1]).toBe(v1.shared.link);
    expect(paste).toBe(v1.shared.paste);
  });

  it("hides the link and paste shown as soon as the team changes", async () => {
    page();
    await loaded();
    buildTeam();
    click("Share link");
    expect(screen.getByLabelText("Share link")).toBeTruthy();
    choose(member(2).getByLabelText("Nature"), "timid");
    expect(screen.queryByLabelText("Share link")).toBeNull();
  });

  it("reports a copied link once the clipboard has it", async () => {
    const copy = vi.fn(() => Promise.resolve());
    page({ copy });
    await loaded();
    buildTeam();
    click("Share link");
    await waitFor(() => expect(status()).toBe("Share link copied. Anyone opening it sees this team; their saved teams are not changed."));
    expect(copy).toHaveBeenCalledWith(shareValue());
  });

  it("names the item clause at once and refuses to save or share such a team", async () => {
    const { storage } = page();
    await loaded();
    buildTeam();
    choose(member(2).getByLabelText("Item"), "focus-sash");
    expect(screen.getByRole("alert").textContent).toBe("Focus-Sash is held by more than one Pokémon (members 1 and 2); each item at most once per team.");
    click("Save");
    expect(status()).toMatch(/^Not saved: Focus-Sash is held/);
    click("Share link");
    expect(status()).toMatch(/^No link: Focus-Sash is held/);
    expect((storage as unknown as { data: Map<string, string> }).data.has(TEAMS_KEY)).toBe(false);
  });

  it("names what the picked regulation does not allow, and still saves the team", async () => {
    page();
    await loaded();
    choose(teamRegulation(), "gen9vgc2025regi");
    click("Add Pokémon");
    choose(member(1).getByLabelText("Pokémon"), "987");
    choose(member(1).getByLabelText("Item"), "life-orb");
    choose(teamRegulation(), "gen9championsvgc2026regm-a");
    expect(valueOf(member(1).getByLabelText("Pokémon"))).toBe("987");   // the team is not changed
    expect(screen.getByTestId("team-outside").textContent)
      .toBe("Flutter-Mane is not allowed in Champions Reg M-A 2026. Flutter-Mane: Life-Orb is not allowed in Champions Reg M-A 2026.");
    click("Save");
    expect(status()).toBe("Saved “Untitled team” in this browser.");
  });

  it("keeps every move when the regulation switches to another game and back (#147)", async () => {
    page();
    await loaded();
    choose(teamRegulation(), "gen9vgc2025regi");
    click("Add Pokémon");
    choose(member(1).getByLabelText("Pokémon"), "727");
    choose(member(1).getByLabelText("Move 1"), "282");     // Knock Off: Scarlet / Violet only in the fixture
    choose(teamRegulation(), "gen9championsvgc2026regm-a");
    expect(screen.getByTestId("team-outside").textContent).toContain("Incineroar: Knock-Off not in its learnset for Champions Reg M-A 2026.");
    choose(member(1).getByLabelText("Nature"), "timid");   // an edit keeps the move
    expect((member(1).getByLabelText("Move 1") as HTMLSelectElement).value).toBe("282");
    click("Share link");
    expect(decodeTeam(shareValue().split("#team=")[1]).members[0].moves).toEqual([282]);
    choose(teamRegulation(), "gen9vgc2025regi");
    expect(screen.getByTestId("team-outside").textContent).toBe("");
  });

  it("saves, opens, creates and deletes named teams with the confirmations", async () => {
    const confirm = vi.fn(() => false);
    const { storage } = page({ confirm });
    await loaded();
    buildTeam();
    click("Save");
    expect(status()).toBe("Saved “Sun core” in this browser.");
    const saved = createTeamStore(() => storage).list();
    expect(saved.map((t) => [t.name, t.members.length])).toEqual([["Sun core", 2]]);
    click("New team");   // saved, nothing to discard
    expect(confirm).not.toHaveBeenCalled();
    expect(status()).toBe("New team (not saved yet).");
    click("Add Pokémon");
    fireEvent.change(screen.getByLabelText("Saved teams"), { target: { value: saved[0].id } });
    expect((screen.getByLabelText("Saved teams") as HTMLSelectElement).value).toBe("");
    expect(confirm).toHaveBeenLastCalledWith("The current team has unsaved changes. Discard them?");
    expect(screen.getAllByRole("group", { name: /^Pokémon \d$/ })).toHaveLength(1);   // refused: still the new team
    confirm.mockReturnValue(true);
    choose(screen.getByLabelText("Saved teams"), saved[0].id);
    expect(status()).toBe("Opened “Sun core”.");
    click("Delete saved team");
    expect(confirm).toHaveBeenLastCalledWith("Delete the saved team “Sun core” from this browser?");
    expect(status()).toBe("Saved team deleted. It is still shown here: press Save to keep it again.");
    expect(createTeamStore(() => storage).list()).toEqual([]);
    expect((screen.getByRole("button", { name: "Delete saved team" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("gives the v1.0 message when the browser blocks storage", async () => {
    page({ storage: null });
    await loaded();
    click("Add Pokémon");
    click("Save");
    expect(status()).toBe("This browser did not let the page store data (site data blocked, private window or storage full): " +
      "the team is not saved. The share link still keeps it.");
  });

  it("opens the latest saved team, with the repair notes", async () => {
    const team = { id: "a", saved_at: "2026-01-01T00:00:00Z", name: "Old", members: [{ poke_id: 987, ability: "levitate", item: "",
      tera: "", nature: "timid", evs: { hp: 0, atk: 0, def: 0, spatk: 0, spdef: 0, spe: 0 }, ivs: { hp: 31, atk: 31, def: 31, spatk: 31, spdef: 31, spe: 31 },
      moves: [585] }] };
    page({ storage: memoryStorage({ [TEAMS_KEY]: JSON.stringify([team]) }) });
    await loaded();
    expect(status()).toBe("Flutter-Mane: ability levitate replaced by Protosynthesis.");
    expect((screen.getByLabelText("Team name") as HTMLInputElement).value).toBe("Old");
  });

  it("opens a share link as an unsaved team, and a later one after asking", async () => {
    const team: Team = { name: "Linked", members: [{ poke_id: 727, ability: "intimidate", item: "", tera: "fire", nature: "hardy",
      evs: { hp: 0, atk: 0, def: 0, spatk: 0, spdef: 0, spe: 0 }, ivs: { hp: 31, atk: 31, def: 31, spatk: 31, spdef: 31, spe: 31 }, moves: [282] }] };
    const confirm = vi.fn(() => true);
    const { location } = page({ hash: `#team=${encodeTeam(team)}`, confirm });
    await loaded();
    await waitFor(() => expect(location.current()).toBe(""));   // cleared in an effect, after the form shows; reloading does not re-open it
    expect(status()).toBe("Team opened from a share link. It is not saved: press Save to keep it in this browser. Your saved teams are unchanged.");
    expect((member(1).getByLabelText("Tera type") as HTMLSelectElement).value).toBe("fire");
    location.go("#team=2.5.abc");
    expect(status()).toBe("The team link could not be opened: This team link is incomplete (cut short when copied). Your saved teams are unchanged.");
    expect(confirm).not.toHaveBeenCalled();
    location.go(`#team=${encodeTeam({ ...team, name: "Second" })}`);
    expect(confirm).toHaveBeenCalledWith("The current team has unsaved changes. Discard them?");
    expect((screen.getByLabelText("Team name") as HTMLInputElement).value).toBe("Second");
  });

  it("links each member to the damage calc as attacker and as defender", async () => {
    page();
    await loaded();
    buildTeam();
    const links = screen.getAllByRole("link", { name: /in calc/ });
    expect(links.map((a) => a.textContent)).toEqual(["Attacker in calc ↗", "Defender in calc ↗", "Attacker in calc ↗", "Defender in calc ↗"]);
    const href = links[1].getAttribute("href")!;
    expect(href.startsWith("./calc.html#defender=")).toBe(true);
    expect(decodeTeam(href.slice(href.indexOf("=") + 1)).members[0].poke_id).toBe(987);
  });
});

describe("team.html?add=<poke_id> (#171)", () => {
  const saved = (members: number[]) => memoryStorage({ [TEAMS_KEY]: JSON.stringify([{ id: "a", saved_at: "2026-01-01T00:00:00Z", name: "Mine",
    members: members.map((poke_id) => ({ poke_id, ability: poke_id === 727 ? "intimidate" : "multiscale", item: "", tera: "", nature: "hardy",
      evs: { hp: 0, atk: 0, def: 0, spatk: 0, spdef: 0, spe: 0 }, ivs: { hp: 31, atk: 31, def: 31, spatk: 31, spdef: 31, spe: 31 }, moves: [] })) }]) });
  const forms = () => screen.getAllByRole("group", { name: /^Pokémon \d$/ }).map((g) => valueOf(within(g).getByLabelText("Pokémon")));

  it("adds the form to the team shown, keeps the team, and drops the parameter", async () => {
    const { query } = page({ search: "?add=987&x=1", storage: saved([727]) });
    await loaded();
    await waitFor(() => expect(forms()).toEqual(["727", "987"]));   // the form is added after the data loads (an effect)
    expect((screen.getByLabelText("Team name") as HTMLInputElement).value).toBe("Mine");
    expect(status()).toBe("Flutter-Mane added to the team. It is not saved yet: press Save to keep it.");
    await waitFor(() => expect(query.clear).toHaveBeenCalledWith(["add"]));   // in an effect too
    cleanup();
    page({ search: query.current, storage: saved([727]) });   // reloading: the parameter is gone, nothing is added twice
    await loaded();
    expect(forms()).toEqual(["727"]);
  });

  it("names a full team and an unknown form, and adds nothing", async () => {
    page({ search: "?add=987", storage: saved([727, 149, 727, 149, 727, 149]) });
    await loaded();
    expect(forms()).toHaveLength(6);
    expect(status()).toBe("Nothing added: the team already has 6 Pokémon. Remove one to add Flutter-Mane.");
    cleanup();
    page({ search: "?add=10034" });   // Mega Charizard X: a team holds the base form
    await loaded();
    expect(status()).toBe("Nothing added: Pokémon #10034 is not in the team builder's game data.");
    cleanup();
    page({ search: "?add=charizard" });
    await loaded();
    expect(status()).toBe("Nothing added: the link does not name a Pokémon.");
  });

  it("links each member to its species in the Meta Overview, with the regulation and band stated", async () => {
    const manifest = manifestFixture([{ id: "gen9championsvgc2026regm-a", label: "Reg M-A", bands: ["all", "1500_plus"] }]);
    page({ search: "?add=727", fetchJson: async (url: string) => structuredClone(url.endsWith("manifest.json") ? manifest : raw) });
    await loaded();
    const [link] = await screen.findAllByRole("link", { name: /^Meta Overview/ });
    expect(link.getAttribute("href")).toBe("./?reg=gen9championsvgc2026regm-a&band=all&sp=727#detail");
    expect(link.textContent).toBe("Meta Overview ↗ (Reg M-A, All players)");
  });

  it("links to the newest regulation of the Meta Overview when the team's one has no replays yet (#232)", async () => {
    const manifest = manifestFixture([["gen9vgc2023regd", "Reg D"], ["gen9vgc2025regi", "Reg I"]].map(([id, label]) => ({ id, label, bands: ["all"] })));
    page({ search: "?add=727", fetchJson: async (url: string) => structuredClone(url.endsWith("manifest.json") ? manifest : raw) });   // team: Reg M-A
    await loaded();
    const [link] = await screen.findAllByRole("link", { name: /^Meta Overview/ });
    expect(link.textContent).toBe("Meta Overview ↗ (Reg I, All players)");
  });
});
