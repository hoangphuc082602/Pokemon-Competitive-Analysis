// How the team builder's figures are computed, and what they leave out: moved from the team page (#213). Values that come
// with a data file (the weights and their version) stay on the team page, in the ⓘ. MethodPage.test.tsx compares the texts.
import { TYPE_MATCHUP_SCOPE } from "../../../duo-counters";
import { B, TEXT, Topic } from "./sections";

export function TeamMethod() {
  return (
    <section aria-labelledby="team-title" className="mt-10">
      <h2 id="team-title" className="mb-3 mt-0 text-section font-bold">Team Builder</h2>
      <p className={TEXT}>
        Teams are saved in the browser (no account, no server); a share link holds the whole team. Item clause: no two Pokémon
        may hold the same item. The lists show only the Pokémon and the items the regulation allows; a regulation with no rule
        data is not checked: listed are the Pokémon seen in its team usage and every item.
      </p>
      <Topic id="team-analysis" title="Team analysis">
        <p className={TEXT}>
          <B>Speed tiers.</B> Level-50 Speed, fastest first, with Choice Scarf (×1.5) and Iron
          Ball (×0.5). Not included: Tailwind, Trick Room, paralysis, stat stages, speed abilities.
        </p>
        <p className={TEXT}>
          <B>Roles.</B> Engine rule on level-50 stats: Atk or SpA ≥ 170 with Spe ≥ 150 = sweeper;
          otherwise Def or SpD ≥ 150 = wall; else balanced. A stat-based label, not how the Pokémon is used in battles.
        </p>
        <p className={TEXT}>
          <B>Type weaknesses and resistances.</B> Damage multiplier of each attacking type on
          each member (type chart from PokéAPI plus the member's defensive ability, e.g. Levitate, Flash Fire); blank = neutral.
          Tera, weather and attacker abilities are not included.
        </p>
        <p className={TEXT}>
          <B>Synergy score.</B> Count over the type table: (resisted + immune) − weak, one per
          member and attacking type. A simple defensive tally, not a validated measure of team strength.
        </p>
      </Topic>
      <Topic id="suggestions" title="Suggestions for the next slot">
        <p className={TEXT}>
          Computed from completed VGC battles, for one regulation and rating band; unit = player-battle. Candidates and pairs
          with n &lt; 100 are hidden. Score = usage + weighted lift + weighted meta matchup; the role / type-gap component of the
          evaluated hybrid is not applied here. Lift is co-occurrence, not synergy; the matchup is team-level win rate against
          the log5 expectation, correlational, not proof of a counter.
        </p>
        <p className={TEXT}>
          <B>Common set.</B> What players of the species (all forms together) revealed in the
          regulation and band, counted once per player-battle; items with n &lt; 100 are hidden. A move never used or an ability
          that never activated is not seen. Held items revealed in replays are not part of this exported common set; EV / IV
          spreads cannot be seen in replays.
        </p>
      </Topic>
      <Topic id="team-duos" title="Against the meta duos">
        <p className={TEXT}>
          A member counts for a duo when it would rank in the top 5 of that duo's counters among the forms used in ≥ 100 teams of
          other species (score: win rate vs its log5 expectation × n, shrunk for small n, + a weighted type matchup).{" "}
          {TYPE_MATCHUP_SCOPE} Forms are matched exactly. No Showdown data against a duo (n &lt; 100) means not observed, not a bad
          matchup. Associations from observed battles, not proof of a counter; on held-out weeks this ranking did worse than
          ranking by popularity, so read it as information.
        </p>
      </Topic>
    </section>
  );
}
