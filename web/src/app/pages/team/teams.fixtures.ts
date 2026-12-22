// Teams of the engine parity tests (#169): built on calc-master.fixture.json, scored on the real Reg D recommendation file.
import type { Team, TeamMember } from "../../../team";

const evs = (spe = 0, atk = 0, spatk = 0) => ({ hp: 4, atk, def: 0, spatk, spdef: 0, spe });
const IVS = { hp: 31, atk: 31, def: 31, spatk: 31, spdef: 31, spe: 31 };
const m = (poke_id: number, ability: string, item: string, nature: string, moves: number[], spread = evs()): TeamMember =>
  ({ poke_id, ability, item, tera: "", nature, evs: spread, ivs: IVS, moves });

/** regulation and band of the recorded recommendation file (public/data/recommendation/gen9vgc2023regd__all.json). */
export const REC = { regulation: "gen9vgc2023regd", band: "all" };

export const TEAMS: Record<string, Team> = {
  pair: { name: "Pair", members: [m(987, "protosynthesis", "focus-sash", "timid", [585, 247], evs(252, 0, 252)),
    m(727, "intimidate", "sitrus-berry", "careful", [282])] },
  full: { name: "Full", members: [m(987, "protosynthesis", "choice-scarf", "timid", [585], evs(252, 0, 252)),
    m(727, "intimidate", "sitrus-berry", "adamant", [282]), m(1000, "good-as-gold", "life-orb", "modest", [874], evs(0, 0, 252)),
    m(10194, "as-one-spectrier", "", "timid", [247]), m(149, "multiscale", "leftovers", "adamant", [245], evs(0, 252)),
    m(901, "guts", "", "brave", [838], evs(0, 252))] },
  empty: { name: "", members: [] },
};
