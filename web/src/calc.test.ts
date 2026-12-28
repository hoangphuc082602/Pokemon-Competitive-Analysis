import { describe, expect, it } from "vitest";
import {
  buildRequest,
  calculableMaster,
  uncalculableNote,
  CalcDataError,
  defaultSide,
  displayName,
  hitsLabel,
  weatherDefenseLabel,
  stagesLabel,
  koLabel,
  learnsetNote,
  movesFor,
  moveLabel,
  parseCalcMaster,
  calcScope,
  rulesSource,
  withoutMegaForms,
  spreadError,
  type CalcMaster,
  type CalcResult,
} from "./calc";

const stats = (v: number) => ({ hp: v, atk: v, def: v, spatk: v, spdef: v, spe: v });
const MASTER: CalcMaster = {
  schema_version: 9,
  level: 50,
  learnset_sources: {},
  regulations: [
    { id: "gen9championsvgc2026regm-a", label: "Champions Reg M-A 2026", version_group: "champions", forms: [6], mega_forms: [10034],
      allowed_forms: [6], items: ["leftovers"], rules_source: "Pokémon Showdown format data" },
    { id: "gen9vgc2025regi", label: "Reg I 2025", version_group: "scarlet-violet", forms: [6, 10194], mega_forms: [], allowed_forms: null, items: null, rules_source: null },
  ],
  forms: [
    { poke_id: 6, species: "Charizard", form: "charizard", types: ["fire", "flying"], base_stats: stats(80),
      abilities: ["blaze", "solar-power"], abilities_from: null, mega: false,
      learnsets: { "scarlet-violet": { moves: [53], version_group: "scarlet-violet", poke_id: 6, field_moves: [], source: "pokeapi" },
        champions: { moves: [53, 394], version_group: "champions", poke_id: 6, field_moves: [], source: "pokeapi" } } },
    { poke_id: 10034, species: "Charizard", form: "charizard-mega-x", types: ["fire", "dragon"], base_stats: stats(100),
      abilities: ["tough-claws"], abilities_from: null, mega: true,
      learnsets: { "scarlet-violet": { moves: [53], version_group: "scarlet-violet", poke_id: 6, field_moves: [], source: "pokeapi" },
        champions: { moves: [394], version_group: "champions", poke_id: 10034, field_moves: [], source: "pokeapi" } } },
    { poke_id: 10194, species: "Calyrex", form: "calyrex-shadow", types: ["psychic", "ghost"], base_stats: stats(100),
      abilities: ["unnerve"], abilities_from: 898, mega: false,
      learnsets: { "scarlet-violet": { moves: [], version_group: null, poke_id: null, field_moves: [], source: null },
        champions: { moves: [247], version_group: "scarlet-violet", poke_id: 898, field_moves: [], source: "pokeapi" } } },
  ],
  skipped: [],
  moves: [
    { id: 247, name: "shadow-ball", type: "ghost", power: 80, damage_class: "special", fixed_damage: false },
    { id: 53, name: "flamethrower", type: "fire", power: 90, damage_class: "special", fixed_damage: false },
    { id: 394, name: "flare-blitz", type: "fire", power: 120, damage_class: "physical", fixed_damage: false },
  ],
  natures: [
    { name: "hardy", increased: null, decreased: null },
    { name: "modest", increased: "spatk", decreased: "atk" },
  ],
  type_chart: [["fire", "grass", 2]],
  items: [{ name: "leftovers", category: "held-items" }],
};

describe("parseCalcMaster", () => {
  it("accepts the exported shape", () => {
    expect(parseCalcMaster(JSON.parse(JSON.stringify(MASTER)))).toEqual(MASTER);
  });
  it("refuses another schema version or a missing list", () => {
    expect(() => parseCalcMaster({ ...MASTER, schema_version: 1 })).toThrow(CalcDataError);
    expect(() => parseCalcMaster({ ...MASTER, schema_version: 3 })).toThrow(CalcDataError);   // before #103
    expect(() => parseCalcMaster({ ...MASTER, schema_version: 4 })).toThrow(CalcDataError);   // before #97: no Mega
    expect(() => parseCalcMaster({ ...MASTER, schema_version: 8 })).toThrow(CalcDataError);   // before #231: no learnset source
    expect(() => parseCalcMaster({ ...MASTER, schema_version: 5 })).toThrow(CalcDataError);   // before #119: no field_moves
    expect(() => parseCalcMaster({ ...MASTER, items: undefined })).toThrow(CalcDataError);
    expect(() => parseCalcMaster({ ...MASTER, forms: undefined })).toThrow(CalcDataError);
    expect(() => parseCalcMaster({ ...MASTER, regulations: [] })).toThrow(/regulation/);
  });
});

describe("Mega forms (#97)", () => {
  it("the calculator lists a regulation's forms and its Mega forms", () => {
    expect(calcScope(MASTER.regulations[0])).toEqual([6, 10034]);
    expect(calcScope(MASTER.regulations[1])).toEqual([6, 10194]);
  });
  it("the team builder never sees a Mega form (battle-only: a team holds the base form and its Mega Stone)", () => {
    expect(withoutMegaForms(MASTER).forms.map((f) => f.poke_id)).toEqual([6, 10194]);
    const withMegaInUsage = { ...MASTER, regulations: [{ ...MASTER.regulations[0], forms: [6, 10034], allowed_forms: [6, 10034] }] };
    expect(withoutMegaForms(withMegaInUsage).regulations).toEqual([{ ...MASTER.regulations[0], forms: [6], allowed_forms: [6], mega_forms: [] }]);
  });
});

describe("rules of a regulation (#131, #147)", () => {
  const unchecked = { ...MASTER.regulations[0], allowed_forms: null, items: null, rules_source: null };
  it("lists every form it allows, or those seen in its team usage without rule data", () => {
    const reg = { ...MASTER.regulations[0], forms: [6], allowed_forms: [6, 10194] };
    expect(calcScope(reg)).toEqual([6, 10194, 10034]);
    expect(calcScope({ ...reg, allowed_forms: null })).toEqual([6, 10034]);
  });
  it("names the source of the rules", () => {
    expect(rulesSource(MASTER.regulations[0])).toBe("Rules: Pokémon Showdown");
  });
  it("says nothing is checked without rule data", () => {
    expect(rulesSource(unchecked)).toBe("Not checked: no rule data for this regulation");
  });
});

describe("displayName", () => {
  it("title-cases a PokéAPI slug", () => {
    expect(displayName("calyrex-shadow")).toBe("Calyrex-Shadow");
    expect(displayName("flamethrower")).toBe("Flamethrower");
  });
});

const [charizard, megaX, shadow] = MASTER.forms;
const names = (r: { moves: { name: string }[] }) => r.moves.map((m) => m.name);

describe("movesFor", () => {
  it("lists the learnset of the selected regulation's game, by name", () => {
    expect(names(movesFor(MASTER, charizard, "champions"))).toEqual(["flamethrower", "flare-blitz"]);
    expect(names(movesFor(MASTER, charizard, "scarlet-violet"))).toEqual(["flamethrower"]);
    expect(movesFor(MASTER, charizard, "champions").fromLearnset).toBe(true);
  });
  it("falls back to every exported move, flagged, when no game has a learnset for the form", () => {
    const r = movesFor(MASTER, shadow, "scarlet-violet");
    expect(r.fromLearnset).toBe(false);
    expect(names(r)).toEqual(["flamethrower", "flare-blitz", "shadow-ball"]);
  });
  it("treats a game missing from the form's learnsets as no learnset", () => {
    expect(movesFor(MASTER, charizard, "sword-shield").fromLearnset).toBe(false);
  });
});

describe("moves without a base power (#103)", () => {
  const lowKick = { id: 67, name: "low-kick", type: "fighting", power: null, damage_class: "physical", fixed_damage: false } as const;
  const nightShade = { id: 101, name: "night-shade", type: "ghost", power: null, damage_class: "special", fixed_damage: true } as const;
  const withThem: CalcMaster = {
    ...MASTER, moves: [...MASTER.moves, lowKick, nightShade],
    forms: MASTER.forms.map((f) => f.poke_id !== 6 ? f : {
      ...f, learnsets: { ...f.learnsets, "scarlet-violet": { ...f.learnsets["scarlet-violet"], moves: [53, 67, 101] } } }),
  };
  it("are listed for the team builder with their type", () => {
    expect(names(movesFor(withThem, withThem.forms[0], "scarlet-violet"))).toEqual(["flamethrower", "low-kick", "night-shade"]);
    expect(moveLabel(lowKick)).toBe("Low-Kick (Fighting, variable power, physical)");
    expect(moveLabel(MASTER.moves[1])).toBe("Flamethrower (Fire, 90, special)");
  });
  it("are left out of the calculator's moves and learnsets, which the engine cannot compute", () => {
    const calc = calculableMaster(withThem);
    expect(calc.moves.map((m) => m.name)).toEqual(["shadow-ball", "flamethrower", "flare-blitz"]);
    expect(calc.forms[0].learnsets["scarlet-violet"].moves).toEqual([53]);
    expect(calc.forms[0].learnsets.champions).toEqual(withThem.forms[0].learnsets.champions);
    expect(withThem.forms[0].learnsets["scarlet-violet"].moves).toEqual([53, 67, 101]);   // input unchanged
  });
  it("are named when a team member brought to the calculator holds them", () => {
    expect(uncalculableNote(withThem, [53, 67, 101])).toBe(
      "Low-Kick, Night-Shade: no fixed base power, not computed by the calculator: left out.");
    expect(uncalculableNote(withThem, [53, 999])).toBe("");
  });
});

describe("learnsetNote", () => {
  it("says nothing when the form has its own learnset in the regulation's game", () => {
    expect(learnsetNote(MASTER, charizard, "champions")).toBe("");
    expect(learnsetNote(MASTER, megaX, "champions")).toBe("");
  });
  it("names the default form whose learnset of the same game is used", () => {
    expect(learnsetNote(MASTER, megaX, "scarlet-violet"))
      .toBe("Moves: Charizard's Scarlet / Violet learnset (the game data has none for this form).");
  });
  it("names the other game a fallback learnset comes from", () => {
    expect(learnsetNote(MASTER, shadow, "champions"))
      .toBe("Moves: Calyrex's Scarlet / Violet learnset (the Champions data has none for this form).");
  });
  it("names the form's own learnset of the other game", () => {
    const own = { ...megaX, learnsets: { champions: { moves: [394], version_group: "scarlet-violet", poke_id: 10034, field_moves: [], source: "pokeapi" as const } } };
    expect(learnsetNote(MASTER, own, "champions"))
      .toBe("Moves: Its Scarlet / Violet learnset (the Champions data has none for this form).");
  });
  it("names Pokémon Showdown for a learnset PokéAPI lacks, the form's own or its base form's (#231)", () => {
    const from = (poke_id: number) => ({ ...megaX, learnsets: { champions: { moves: [394], version_group: "champions", poke_id, field_moves: [], source: "showdown" as const } } });
    expect(learnsetNote(MASTER, from(10034), "champions"))
      .toBe("Moves: Its Champions learnset from Pokémon Showdown (PokéAPI has none for this form).");
    expect(learnsetNote(MASTER, from(6), "champions"))
      .toBe("Moves: Charizard's Champions learnset from Pokémon Showdown (PokéAPI has none for this form).");
  });
  it("tells a learnset without a damaging move apart from no learnset", () => {
    const statusOnly = { ...megaX, learnsets: { champions: { moves: [], version_group: "champions", poke_id: 10034, field_moves: [], source: "pokeapi" as const } } };
    expect(learnsetNote(MASTER, statusOnly, "champions"))
      .toBe("This form's learnset has no damaging move: every exported move is listed.");
  });
  it("says every move is listed when there is no learnset", () => {
    expect(learnsetNote(MASTER, shadow, "scarlet-violet")).toBe("No learnset in the game data for this form: every exported move is listed.");
  });
});

describe("spreadError", () => {
  it("accepts a legal spread", () => {
    expect(spreadError({ ...stats(0), hp: 252, spatk: 252, spe: 4 }, stats(31))).toBeNull();
  });
  it("refuses more than 508 EVs, an EV above 252 or an IV above 31", () => {
    expect(spreadError({ ...stats(0), hp: 252, spatk: 252, spe: 8 }, stats(31))).toMatch(/508/);
    expect(spreadError({ ...stats(0), atk: 253 }, stats(31))).toMatch(/252/);
    expect(spreadError(stats(0), { ...stats(31), spe: 32 })).toMatch(/31/);
  });
});

const NO_STAGES = { attacker_stages: { atk: 0, spatk: 0, def: 0 }, defender_stages: { def: 0, spdef: 0, atk: 0 } };
const NO_SCREENS = { defender_screens: [], doubles: true };

describe("buildRequest", () => {
  it("sends the façade the picked forms, nature, spread, move and the type chart", () => {
    const attacker = { ...defaultSide(charizard), nature: "modest", evs: { ...stats(0), spatk: 252 } };
    const req = buildRequest(MASTER, attacker, defaultSide(shadow), MASTER.moves[1]);
    expect(req).toEqual({
      attacker: { types: ["fire", "flying"], ability: "blaze", base_stats: stats(80),
        nature: { increased: "spatk", decreased: "atk" }, evs: { ...stats(0), spatk: 252 }, ivs: stats(31), burned: false,
        tera_type: null, boosts: { atk: 0, spatk: 0, def: 0 }, item: "" },
      defender: { types: ["psychic", "ghost"], ability: "unnerve", base_stats: stats(100),
        nature: { increased: null, decreased: null }, evs: stats(0), ivs: stats(31), boosts: { def: 0, spdef: 0, atk: 0 }, item: "" },
      move: { name: "flamethrower", type: "fire", power: 90, damage_class: "special", critical_hit: false },
      type_chart: [["fire", "grass", 2]],
      field: { multiple_targets: false, weather: null, defender_screens: [], doubles: true },
    });
  });

  it("tells the façade when the move hits more than one target (spread move, #60)", () => {
    const req = buildRequest(MASTER, defaultSide(charizard), defaultSide(shadow), MASTER.moves[1],
      { multiple_targets: true, critical_hit: false, weather: null, attacker_burned: false, attacker_tera: null, ...NO_STAGES, ...NO_SCREENS });
    expect(req.field).toEqual({ multiple_targets: true, weather: null, defender_screens: [], doubles: true });
  });

  it("marks the move as a critical hit when asked (#61)", () => {
    const req = buildRequest(MASTER, defaultSide(charizard), defaultSide(shadow), MASTER.moves[1],
      { multiple_targets: false, critical_hit: true, weather: null, attacker_burned: false, attacker_tera: null, ...NO_STAGES, ...NO_SCREENS });
    expect(req.move.critical_hit).toBe(true);
    expect(req.field).toEqual({ multiple_targets: false, weather: null, defender_screens: [], doubles: true });
  });

  it("sends the weather picked (#62, #96)", () => {
    for (const weather of ["sun", "rain", "snow", "sand"] as const) {
      const req = buildRequest(MASTER, defaultSide(charizard), defaultSide(shadow), MASTER.moves[1],
        { multiple_targets: false, critical_hit: false, weather, attacker_burned: false, attacker_tera: null, ...NO_STAGES, ...NO_SCREENS });
      expect(req.field).toEqual({ multiple_targets: false, weather, defender_screens: [], doubles: true });
    }
  });

  it("marks the attacker as burned when asked, never the defender (#63)", () => {
    const req = buildRequest(MASTER, defaultSide(charizard), defaultSide(shadow), MASTER.moves[2],
      { multiple_targets: false, critical_hit: false, weather: null, attacker_burned: true, attacker_tera: null, ...NO_STAGES, ...NO_SCREENS });
    expect(req.attacker.burned).toBe(true);
    expect(req.defender).not.toHaveProperty("burned");
    expect(req.move.name).toBe("flare-blitz");   // the engine reads the name for Facade
  });

  it("sends the attacker's Tera type, never the defender's (#64)", () => {
    const req = buildRequest(MASTER, defaultSide(charizard), defaultSide(shadow), MASTER.moves[1],
      { multiple_targets: false, critical_hit: false, weather: null, attacker_burned: false, attacker_tera: "fire", ...NO_STAGES, ...NO_SCREENS });
    expect(req.attacker.tera_type).toBe("fire");
    expect(req.attacker.types).toEqual(["fire", "flying"]);   // original types stay: STAB counts both
    expect(req.defender).not.toHaveProperty("tera_type");
  });

  it("sends the attacker's Atk / SpA / Def and the defender's Def / SpD / Atk stages (#65, #91: Body Press, Foul Play)", () => {
    const req = buildRequest(MASTER, defaultSide(charizard), defaultSide(shadow), MASTER.moves[1],
      { multiple_targets: false, critical_hit: false, weather: null, attacker_burned: false, attacker_tera: null,
        attacker_stages: { atk: -1, spatk: 2, def: 3 }, defender_stages: { def: 6, spdef: -6, atk: -2 }, ...NO_SCREENS });
    expect(req.attacker.boosts).toEqual({ atk: -1, spatk: 2, def: 3 });
    expect(req.defender.boosts).toEqual({ def: 6, spdef: -6, atk: -2 });
  });

  it("sends the screens on the defender's side and the battle format (#86)", () => {
    const req = buildRequest(MASTER, defaultSide(charizard), defaultSide(shadow), MASTER.moves[1],
      { multiple_targets: false, critical_hit: false, weather: null, attacker_burned: false, attacker_tera: null, ...NO_STAGES,
        defender_screens: ["reflect", "aurora-veil"], doubles: false });
    expect(req.field).toEqual({ multiple_targets: false, weather: null, defender_screens: ["reflect", "aurora-veil"],
      doubles: false });
  });

  it("sends each side's held item to that side (#66: type-boosting items for the attacker, resist berries for the defender)", () => {
    const req = buildRequest(MASTER, defaultSide(charizard), defaultSide(shadow), MASTER.moves[1], undefined,
      { attacker: "charcoal", defender: "occa-berry" });
    expect(req.attacker.item).toBe("charcoal");
    expect(req.defender.item).toBe("occa-berry");
  });

  it("sends the hits picked for a multi-hit move, none when Auto (#94)", () => {
    const base = { multiple_targets: false, critical_hit: false, weather: null, attacker_burned: false, attacker_tera: null,
      ...NO_STAGES, ...NO_SCREENS };
    expect(buildRequest(MASTER, defaultSide(charizard), defaultSide(shadow), MASTER.moves[1], { ...base, hits: 4 }).move.hits)
      .toBe(4);
    for (const field of [base, { ...base, hits: null }]) {
      expect(buildRequest(MASTER, defaultSide(charizard), defaultSide(shadow), MASTER.moves[1], field).move)
        .not.toHaveProperty("hits");
    }
  });
});

describe("hitsLabel", () => {
  const r = (hits: number, hit_range: [number, number], hit_powers: number[]) => ({ hits, hit_range, hit_powers });
  it("names the hits of a multi-hit move, and each power when they differ (#94)", () => {
    expect(hitsLabel(r(1, [1, 1], [100]))).toBe("");
    expect(hitsLabel(r(3, [2, 5], [25, 25, 25]))).toBe("3 hits (2–5)");
    expect(hitsLabel(r(2, [2, 2], [40, 40]))).toBe("2 hits");
    expect(hitsLabel(r(3, [1, 3], [20, 40, 60]))).toBe("3 hits (1–3), power 20 / 40 / 60");
    expect(hitsLabel(r(1, [1, 3], [20]))).toBe("1 hit (1–3)");
  });
});

describe("weatherDefenseLabel", () => {
  it("names the defence stat the weather boosted, nothing when it did not act (#96)", () => {
    expect(weatherDefenseLabel({ weather_defense_modifier: 1.5, category: "physical" })).toBe(" · weather: defender Def ×1.5");
    expect(weatherDefenseLabel({ weather_defense_modifier: 1.5, category: "special" })).toBe(" · weather: defender SpD ×1.5");
    expect(weatherDefenseLabel({ weather_defense_modifier: 1, category: "physical" })).toBe("");
    expect(weatherDefenseLabel({ weather_defense_modifier: 1, category: "special" })).toBe("");
  });
});

describe("stagesLabel", () => {
  const r = (over: Partial<Parameters<typeof stagesLabel>[0]> = {}): Parameters<typeof stagesLabel>[0] => ({
    attack_stage: 0, defense_stage: 0, ignored_stages: [], attack_stat_used: { side: "attacker", stat: "atk" },
    category: "physical", ...over });
  it("names the stages applied with the stat of the move's category (#65)", () => {
    expect(stagesLabel(r())).toBe("");
    expect(stagesLabel(r({ attack_stage: 2, defense_stage: -1 }))).toBe(" · attacker Atk +2 · defender Def -1");
    expect(stagesLabel(r({ category: "special", attack_stage: -1, defense_stage: 1,
      attack_stat_used: { side: "attacker", stat: "spatk" } }))).toBe(" · attacker SpA -1 · defender SpD +1");
  });
  it("says which stat Foul Play / Body Press use and whose stage it is (#91)", () => {
    expect(stagesLabel(r({ attack_stat_used: { side: "defender", stat: "atk" }, attack_stage: 2 })))
      .toBe(" · uses the defender's Atk · defender Atk +2");
    expect(stagesLabel(r({ attack_stat_used: { side: "attacker", stat: "def" } }))).toBe(" · uses the attacker's Def");
  });
  it("names a stage a critical hit or Unaware ignored, never hides it (#91)", () => {
    expect(stagesLabel(r({ ignored_stages: [{ side: "attacker", stat: "atk", stage: -1, ignored_by: "critical-hit" }] })))
      .toBe(" · attacker Atk -1 ignored (critical hit)");
    expect(stagesLabel(r({ defense_stage: -1, ignored_stages: [{ side: "attacker", stat: "atk", stage: 2, ignored_by: "unaware" }] })))
      .toBe(" · defender Def -1 · attacker Atk +2 ignored (Unaware)");
  });
});

describe("koLabel", () => {
  const r = (ohko: number, two: number, max = 100, sash = 0): CalcResult => ({
    hits: 1, hit_range: [1, 1], hit_rolls: [], hit_powers: [90],
    attacker_stats: stats(1), defender_stats: stats(1), min_damage: 85, max_damage: max, rolls: [], min_percent: 0,
    max_percent: 0, ohko_chance: ohko, two_hko_chance: two, focus_sash_chance: sash, spread_modifier: 1, crit_modifier: 1, weather_modifier: 1, weather_defense_modifier: 1, burn_modifier: 1, guts_modifier: 1, attack_modifiers: [], attack_stage: 0, defense_stage: 0, ignored_stages: [], attack_stat_used: { side: "attacker", stat: "spatk" }, power: 90, power_modifiers: [], final_modifiers: [], type_modifier: 1, stab: 1, category: "special",
  });
  it("names the best KO the 16 rolls reach", () => {
    expect(koLabel(r(100, 100))).toBe("Guaranteed OHKO");
    expect(koLabel(r(37.5, 100))).toBe("37.5% chance to OHKO");
    expect(koLabel(r(0, 100))).toBe("Every roll does at least half the HP (2HKO estimate)");
    expect(koLabel(r(0, 12.5))).toBe("12.5% of rolls do at least half the HP (2HKO estimate)");
    expect(koLabel(r(0, 0))).toBe("No roll does half the HP");
    expect(koLabel(r(0, 0, 0))).toBe("No damage");
  });
  it("says when the defender's Focus Sash stops the OHKO (#94)", () => {
    expect(koLabel(r(0, 100, 248, 87.5))).toBe("Focus Sash holds at 1 HP (87.5% of rolls would OHKO without it) · Every roll does at least half the HP (2HKO estimate)");
    expect(koLabel(r(0, 100, 424, 100))).toBe("Focus Sash holds at 1 HP (every roll would OHKO without it) · Every roll does at least half the HP (2HKO estimate)");
    expect(koLabel(r(0, 100, 248, 0))).toBe("Every roll does at least half the HP (2HKO estimate)");
  });
});
