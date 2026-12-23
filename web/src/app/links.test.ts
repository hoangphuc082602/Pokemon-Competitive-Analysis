import { describe, expect, it } from "vitest";
import { calcFormUrl, metaDetailUrl, readFormParam, speciesIdOf, teamAddUrl, withoutParams } from "./links";

describe("URL contracts between the pages (#171)", () => {
  it("writes the team, calc and Meta Overview links", () => {
    expect(teamAddUrl(987)).toBe("./team.html?add=987");
    expect(calcFormUrl("defender", 10191)).toBe("./calc.html?defender=10191");
    expect(metaDetailUrl("gen9vgc2025regi", "all", 892)).toBe("./?reg=gen9vgc2025regi&band=all&sp=892#detail");
  });

  it("reads a form id, and names a value that is not one", () => {
    expect(readFormParam("?add=987&x=1", "add")).toBe(987);
    expect(readFormParam("?x=1", "add")).toBeNull();
    for (const bad of ["?add=", "?add=abc", "?add=-3", "?add=1.5", "?add=0"]) expect(readFormParam(bad, "add")).toBe("invalid");
  });

  it("drops parameters and keeps the others", () => {
    expect(withoutParams("?add=987&x=1", ["add"])).toBe("?x=1");
    expect(withoutParams("?add=987", ["add"])).toBe("");
    expect(withoutParams("?attacker=6&defender=7", ["attacker", "defender"])).toBe("");
  });

  it("finds the species id of a form: its own id below 10000, else its species' default form", () => {
    const forms = [{ poke_id: 892, species: "Urshifu" }, { poke_id: 10191, species: "Urshifu" }, { poke_id: 10250, species: "Lonely" }];
    expect([speciesIdOf(forms, 892), speciesIdOf(forms, 10191), speciesIdOf(forms, 10250), speciesIdOf(forms, 99999)]).toEqual([892, 892, null, null]);
  });
});
