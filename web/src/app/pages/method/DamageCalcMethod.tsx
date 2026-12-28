// What the damage engine does and does not model (#163), moved from the calc page (#214). MethodPage.test.tsx lists every
// limit and mechanic of the v1.0 page it must still name.
import { Part, Source, TEXT } from "./sections";

const NOT_MODELLED: string[] = [
  "Terrain. Weather effects other than those below: chip damage, Weather Ball, Cloud Nine, Air Lock, Utility Umbrella…",
  "Statuses other than burn.",
  "The defender's Tera type, Tera Blast (stays Normal), Stellar, the Tera 60-power floor.",
  "Stage changes by Intimidate, Simple, Contrary, Clear Body, Defiant…: set the final stage yourself.",
  "Variable-power moves use their listed power. Moves without one are not listed: Low Kick, Grass Knot, Heavy Slam, Heat Crash, Seismic Toss, Night Shade, Super Fang, Endeavor…",
  "Loaded Dice, Parental Bond, Infiltrator, screen-breaking moves, Protective Pads, Punching Glove, Long Reach, Klutz, Magic Room.",
  "A move's targets and the chance of a critical hit.",
  "Other items and abilities than those below.",
];

const MODELLED: string[] = [
  "Level 50, the game's rounding and order, the 16 rolls (85–100%); checked against the Smogon damage calculator.",
  "Stages −6 to +6. A critical hit (×1.5) ignores the attacker's drops and the defender's boosts; Unaware ignores the other side's stage (a defender's not against Mold Breaker). Foul Play uses the defender's Atk, Body Press the attacker's Def.",
  "Spread moves ×0.75; sun / rain on Fire and Water moves (×1.5 / ×0.5); snow: Ice types' Def ×1.5; sand: Rock types' SpD ×1.5. Pick the weather yourself for Drought, Drizzle, Snow Warning or Sand Stream.",
  "Reflect (physical), Light Screen (special), Aurora Veil (both, no stacking): ×0.67 in doubles, ×0.5 in singles; a critical hit ignores them.",
  "STAB with Tera and Adaptability: ×1.5, ×2, ×2.25. A burn halves physical damage, except with Guts (Atk ×1.5) or Facade (power ×2).",
  "Multi-hit moves: each hit has its own roll. Auto hits: the fixed count, 3 for 2–5 (5 with Skill Link), the most for moves that check accuracy each hit. Triple Axel / Triple Kick gain power, Surging Strikes always crits, Multiscale and resist berries act on the first hit only.",
  "Items: Fairy Feather, Mystic Water, Black Glasses, Charcoal, Dragon Fang, Spell Tag, Silk Scarf (×1.2 on their type). Resist berries ×0.5 on a super-effective hit (Chilan: any Normal hit), not against Unnerve. Focus Sash at full HP leaves 1 HP: no OHKO, same rolls (a multi-hit move breaks it), Air Balloon (immune to Ground), Iron Ball (Ground hits Flying and Levitate), Ring Target (no type immunity).",
  "Attacker abilities: Technician, Tough Claws (contact ×1.3), Mega Launcher (pulse ×1.5), Sharpness (slicing ×1.5), -ate abilities and Normalize (type change, ×1.2), Scrappy, Mold Breaker (also Teravolt, Turboblaze).",
  "Defender abilities: Multiscale (full HP assumed), type immunities (Levitate, Flash Fire…), Thick Fat, Heatproof and Purifying Salt (attack stat ×0.5). Mold Breaker ignores them.",
  "Fairy Aura on either side. Mega forms, with their own types, stats and abilities.",
];

const DATA: string[] = [
  "Stats, types, abilities and natures: PokéAPI, one set for all games, for the Pokémon in the Meta Overview. Learnsets: PokéAPI, of the selected regulation's game; in Champions, Pokémon Showdown's where PokéAPI has none (named under the move, the two are never mixed for one Pokémon). A borrowed learnset is named under the move; a Pokémon without one lists every move.",
  "Pokémon, Mega forms and items allowed: Pokémon Showdown's format data. A regulation with no rule data is not checked: it lists the Pokémon seen in its team usage, every Mega of them and every item.",
  "Items and abilities modelled: the most used in Champions Reg M-A (Smogon usage stats, 2026-05).",
  "For a multi-hit move the range adds the same roll on every hit; the KO chances count every combination of rolls.",
  "KO chances count one use of the move; “2HKO” = it takes at least half the HP, not the sum of two uses.",
];

const Lines = ({ title, lines }: { title: string; lines: string[] }) => (
  <Source title={title}>
    <ul aria-label={title} className="my-0 max-w-[75ch] pl-5">{lines.map((line) => <li key={line} className="my-1">{line}</li>)}</ul>
  </Source>
);

export function DamageCalcMethod() {
  return (
    <Part id="damage-calc" title="Damage Calculator">
      <p className={TEXT}>Calculated from game mechanics, not observed battle data. Some effects are not modelled.</p>
      <Lines title="Not modelled" lines={NOT_MODELLED} />
      <Lines title="Modelled" lines={MODELLED} />
      <Lines title="Data" lines={DATA} />
    </Part>
  );
}
