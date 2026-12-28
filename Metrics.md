# Metric definitions

Every number reported by this project states its **population, regulation, rating filter and sample size**.
A metric without them is incomplete. Definitions below are the contract for the aggregate tables and dashboards.

## 1. Scope

| Item | Definition |
|---|---|
| Source | Public Pokémon Showdown replays (battle behaviour only; game mechanics come from PokéAPI) |
| In scope | `battle.format_id` starting with `gen9vgc` or `gen9championsvgc`: **3,318,839 battles (75.3%)** of the 4,407,011 crawled |
| Out of scope | `gen9doublesou`, `gen9nationaldexdoubles`, `gen92v2doubles` (about 1.09M battles, kept in the database but excluded from VGC statistics) |
| Regulation | `format_id` with the `(bo3)` / `bo3` suffix removed, e.g. `gen9vgc2024regg`; a registered id written without its dash counts under that regulation (`gen9championsvgc2026regmc` = `gen9championsvgc2026regm-c`) |
| Bo3 | `is_bo3 = 1` when the format id contains `bo3`. Games of one set share players and teams, so they are **not independent** |
| Completed battle | `turn_count >= 1` and exactly one `WIN` and one `LOSS` in `battle_players.result` (222 rows are NULL) |
| Unit | one **player-battle** = one row of `battle_players` (a player's side in one battle) |

The scope is materialised as table `vgc_battles` (`migrations/002_vgc_battles.sql`); every VGC metric joins it.

## 2. Species identity

- Form-level identity comes from `showdown_pokemon_map` (`form_status = 'known'`).
- Nine families are masked at team preview (`Urshifu-*`, `Zacian-*`, ...): they map to a species only
  (`form_status = 'masked'`, `poke_id` NULL). `battle_team_slot.species_observed` holds the real form when the
  Pokémon entered the field (`form_status = 'observed'`); otherwise it is `unobserved`.
- Rule: report these families **at species level**, or state the share of `unobserved` slots next to any form-level number.
- Forms differ mechanically (Urshifu: type and moves; Ogerpon: type and ability; Zygarde: stats; Zacian / Zamazenta Crowned).
  They are **never merged silently**: a form missing from the master data maps to species only (`form_status = 'unlisted'`,
  e.g. `Ogerpon-Wellspring-Tera`, `Arceus-Fire`). Form-level statistics for masked families use the **sent-out population** only.
- **Web export (decision of 2026-11-23, issue #24, option B):** the team-usage files of the web app have one row per form
  (`poke_id` x `form_basis` of `pokemon_usage_stats`), never a species sum. `n < 100` applies to each form row; the band
  baseline is all rows of the regulation x band. Rows without a form are kept and never guessed: `unobserved`
  (`Urshifu (form unknown)`) and `species_only` (form not in the master data, e.g. `Arceus-Fire`, at species level).
  `observed` rows count only the teams where that form was revealed; they are labelled `<Form> (seen in battle)` and stay
  separate from the `listed` row of the same form (e.g. `Zacian-Crowned` named at team preview), two populations never summed. `species_forms.json` (columns `species`, `form`,
  one row per exported form) is the join key for later form-level tables. Manifest `schema_version` 2.
- **Recommendation dataset (#56, schema v7):** `recommendation/<regulation>__<band>.json` holds the hybrid scorer's inputs for one regulation × band: candidates (species/form, form_basis rows added up) with `n ≥ 100` appearances, the top-20 species totals as meta opponents (kept even below 100: an opponent weight, never shown as a metric, so coverage matches the evaluator), lift pairs (`n ≥ 100` teams) touching a candidate, matchups (`n ≥ 100` battles) of a candidate against a meta species, and the frozen weights with their `weights_version` (#55; `placeholder` without the weights file; also
`recommendation_weights` in the manifest; the gaps weight is not applied on the page). Definitions of the components: the hybrid scorer section. Population: completed VGC battles, unit = player-battle; never summed across bands.
- **Form typing and base stats (#25, schema v6):** `species_forms.json` adds `poke_id`, `type_1`, `type_2`, `hp`, `atk`,
  `def`, `spatk`, `spdef`, `spe` per form, from PokéAPI (mechanics, BR-16) joined on `poke_id` (never `species_id`: forms
  of one species differ, e.g. Urshifu Single / Rapid Strike). `unobserved` / `species_only` rows have no `poke_id` and get
  no typing or stats (BR-05, shown as unknown); a form missing from the master CSVs keeps nulls, nothing is borrowed from
  another form. Fact (master data), not a metric: no `n`.
- Plain `Zygarde` is the 50% form; Aura Break and Power Construct versions differ only by ability (see `battle_ability`).

## 3. Metrics

| Metric | Numerator | Denominator |
|---|---|---|
| Team usage | player-battles whose team contains the species | completed player-battles in the regulation |
| Sent-out rate | team appearances with `was_sent_out = 1` | team appearances of the species |
| Lead rate | team appearances with `is_lead = 1` | team appearances of the species |
| Win rate (team) | wins among player-battles whose team contains the species | completed player-battles whose team contains it |
| Win rate (sent out) | wins among player-battles where it was sent out | player-battles where it was sent out |
| Tera usage | `battle_tera` events for the species | team appearances where it was sent out |
| Common set: ability / move share (#58) | player-battles where the species revealed the ability / used the move (`battle_ability` / `battle_move` by `species`, owner's own rating band, once per player-battle; Struggle left out; a disguised Zoroark's moves count for Zoroark once its Illusion breaks, #84) | team appearances where it was sent out |
| Common set: item share (#119) | player-battles where the species showed the held item (`battle_item` revealed / consumed / removed, not one gained in battle by Trick or Bestow; once per player-battle). Seen only when it shows, so Utility Umbrella or Choice items are undercounted; used by the duo type matchup only, not exported to the web | team appearances where it was sent out |
| Common set: Tera type share (#58) | Tera events of the species with that type | Tera events of the species |
| Partner frequency | player-battles with both species on the team | player-battles with the first species |
| Partner lift | P(A and B) / (P(A) x P(B)) | player-battles in the regulation |
| Monthly usage | teams containing the species, in the UTC month of `upload_time` | completed player-battles of that regulation, month and rating band |
| Matchup win rate | battles won by teams containing A | battles where a team with A faces a team with B (A != B) |
| Hit@k (recommender) | leave-one-out queries whose hidden member is ranked in the top k | leave-one-out queries of the evaluated split |
| MRR (recommender) | sum of 1 / rank of the hidden member (0 when not ranked) | leave-one-out queries of the evaluated split |
| Lift with the chosen members (hybrid) | sum over the chosen members' species M of (lift(candidate, M) − 1), partner lift of the train weeks, pairs on ≥ 100 teams (a missing pair adds 0) | — (a sum, not a rate) |
| Tuning objective (hybrid weights, #55) | sum of 1 / rank over the validation queries in band `all` (0 when not ranked), at most 3,000 validation teams per regulation | validation queries in band `all`, pooled over the regulations |
| Suggested-completion win rate (secondary, correlational) | test player-battles won among those with a query whose hidden member the hybrid ranks ≤ 10 | those player-battles (compared with the win rate of every scored test team of the regulation × band; kept teams only, each at its earliest battle, so Bo3 follow-up games and reused teams are left out) |
| Meta matchup (hybrid) | sum over the 20 most-used species O of the cell (O ≠ candidate, pair `n` ≥ 100 battles) of usage share(O) x `win_rate_vs_expected`(candidate, O) | sum of usage share(O) over those same pairs (missing pairs excluded, never counted as 0) |

Hybrid recommender v1 (#53, `python/recommendation/scorer.py`): score = w_usage x usage share + w_lift x Σ over the chosen
members of (lift − 1) (pairs on ≥ 100 teams; a missing pair adds 0) + w_matchup x meta matchup (0 when no pair is present)
+ w_gaps x gaps (#54).
Weights (#55, ADR-019): chosen by grid search on the validation split (w_usage = 1; the objective row above), frozen in
`python/recommendation/hybrid_weights.json` with a content-hash `version`, then the test split is scored once with them;
`scorer.WEIGHTS` are the placeholders used only without that file (`--placeholder-weights`, labelled in the report). Each weighted component is returned and they add up to the
score. Meta-matchup coverage = usage weight of the pairs present / usage weight of every top-20 opponent; coverage < 0.5 is
flagged. Candidates are the forms of the regulation x band usage component with ≥ 100 appearances, minus the species
already on the team. Lift and matchup are species level, usage is form level; all three are correlational.
Gaps (#54, `python/recommendation/team_gaps.py`) is rule-based, from the PokéAPI mechanics (`calc_master.json`), not a
Showdown statistic (no `n`): 0.5 x role part + 0.5 x type part, in [0, 1]. Role part = 1 when the candidate's
`role_label` role (level-50 stats, 31 IVs, neutral nature, the legal 252 / 252 spread of each role: Atk + Spe, SpA +
Spe, HP + Def or SpD; the role a form can be built for; `balanced` is not a role) is one no
team member has. Type part = (1 per uncovered team weakness the candidate resists or is immune to + 0.5 per one it
hits super effectively with a damaging move of its learnset; a move without a base power counts by its type, except
fixed-damage ones such as Seismic Toss, never super effective, #103) / uncovered weaknesses (0 with none); an uncovered
weakness is an attacking type a member is weak to and no member resists (`type_calc`; the ability counts only when
it is the form's only one). The learnset is the regulation's version group's own (one borrowed from another game is not
used; a Champions one from Pokémon Showdown, where PokéAPI has none, is: #231). A
heuristic, not a measured effect; the web panel's dataset carries no mechanics yet, so there its contribution is 0.
Member swap (#57, `scorer.suggest_swaps`): for each member m, the other members are completed with the same scorer
(species clause against them) and gain = score of the best candidate other than m − score of m in that ranking, same
regulation x band and weights (another form of m's own species is a candidate: a form swap counts as a swap); a swap is reported only when gain > threshold (`SWAP_THRESHOLD` = 0.05 score units, a
placeholder, not tuned). A member that is not a candidate of the cell (< 100 appearances, unknown, or its species twice on
the team) has no score and is never swapped out. No separate metric: the completion it reuses is the one the
leave-one-out Hit@k / MRR already evaluates; the gain is a score difference, not a win-rate effect.
Hit@k and MRR are per regulation × rating band (the player's own; `all` scored on its own), never summed or averaged
across cells; the suggested-completion win rate hides groups under 100 player-battles and is not a causal effect.

Notes:
- `was_sent_out` means "entered the field at least once". A Pokémon brought but never sent out counts as not sent out,
  so sent-out rates are a lower bound of the real bring rate.
- Win-rate and usage figures are reported with `n` and a 95% Wilson interval; hide rows with `n < 100` player-battles.
- Correlation is not causation: a high win rate for a species with a strong partner is not evidence the species is strong.
- Win rates with and without Tera are **not comparable**: a Pokémon must still be on the field to Terastallize, so the
  "no Tera" group contains the games where it fainted early (survivorship bias). Choosing when to Tera is also a decision.
- Lift says two species are seen together more or less often than chance; it is not evidence that they work well together.
- Months below 5% of the busiest month of their regulation are flagged `tail`: kept in the tables, excluded from charts, because
  the population there is different (the format is ending; e.g. Incineroar 35% -> 17% -> 7% in the last two months of Reg F 2026).
- The month is the upload month of the replay, not the day the battle was played.
- Monthly win rates are compared with the baseline of the same regulation, month and rating band (all species rows of that
  month, before the n filter, as for the regulation baseline). Tera win rates with and without Tera are each compared with the
  regulation x band baseline of team usage; this places each against the band, it does not make them comparable to each other.
- Matchups are about **teams** containing the species, not the species on the field: the other Pokémon, the leads and the choice of
  four are mixed in. The table is antisymmetric in band `all`; per rating band the band is that of A's player.
- `expected_win_rate` is the log5 combination of the two teams' overall win rates and `win_rate_vs_expected` the remainder: teams with
  rare species are often weaker, so a raw win rate against them overstates the matchup. The matchup `z` is nominal (battles of one
  player and the games of a best-of-three are not independent, and many opponents are compared at once): treat |z| < 4 as noise.
  At team level the largest deviations from expectation are a few percentage points.
- An **on-field duo** (#69) is two Pokémon of one side on the field at the same time, read from the turn-start snapshots of
  `battle_field_state` (nicknames mapped to forms through the same player's leads and switches; a Pokémon that fainted on turn t
  is not on the field after it). Unit: the player-battle, in the player's own rating band: a duo counts once per player-battle,
  with `turns_together` = the number of turn starts the pair shared (capped at 20). **Form level** (forms have their own types
  and stats, never merged): a Pokémon's battle form is the last form with a `poke_id` it showed in leads / switches, so an
  in-battle form change keeps the form it fought in (Palafin-Hero, Terapagos-Terastal); a name without a form (masked
  `Urshifu-*`, unlisted `Ogerpon-*-Tera`) counts only when no form was seen, and then as the species only (`poke_id` NULL). The games of a best-of-three are not independent. Turns are never a unit of count: a minimum
  number of turns together T only filters incidental pairs, and T is chosen from the observed distribution. Known gaps:
  an Illusion that never breaks shows the disguise (a broken one is re-attributed, #84), and a Pokémon revived by Revival Blessing stays off the field after its first faint.
- **Duo matchup** (#69, `duo_stats --matchups`, T = 2, K = 20 set from the observed distribution): a candidate c (a form) *faces*
  an opposing duo (a, b) in a player-battle when c is on the field at at least T turn starts at which (a, b) is on the field
  together. Counted once per player-battle, in c's player's band; `win_rate` = c's side won. c may be one of the duo's own
  forms (mirror rows are kept). `expected_win_rate` is the log5 of `species_win_rate` (player-battles with c on the field at
  at least T turn starts, same regulation and band: the same survival condition as the observation) and `duo_win_rate`
  (player-battles with (a, b) as a duo, same regulation, every band), as for the team matchup; rows with n < 100 are dropped.
  The K duos of a regulation x band are the most frequent duos **fielded by that band's players** (`duo_battles`, n >= 100);
  fewer when fewer pass. The duo matchup also has a pooled band **`1400_plus`** = `1400_1499` + `1500_plus` (two disjoint bands,
  each player-battle once; never added to `all`, which already holds them): the high-level population when each high band alone
  has too few rows with n >= 100.
  This is about Pokémon on the field, not about who did what: the partners on both sides and the players' choices are mixed in,
  so a positive `win_rate_vs_expected` is an association, not proof of a counter.
- **Duo type matchup** (#69, `python.recommendation.duo_type`): rule-based, from the mechanics only (calc_master, `type_calc`),
  no `n`, per form. Moves: a saved team member's own; any other form its species' common set (#58, damaging moves only, most
  revealed ability), kept only where the form has it (its abilities; its own learnset of the regulation's version group), else
  its types as STAB (flagged). With s(m) = clip(log2 m, -2, 2) / 2: offense = mean over the duo of s(c's best move on the
  member), defense = mean over the duo of -s(the member's best move on c), value = 0.5 x offense + 0.5 x defense in [-1, 1].
  A move without a base power (#103) counts by its type (Low Kick, Heavy Slam...), except fixed-damage moves (calc_master
  `fixed_damage`: Seismic Toss, Night Shade, Super Fang...), which score x1, or x0 against an immunity.
  Tera (#104, opt-in, shown not ranked): the same value with the candidate Terastallized into its most used Tera type
  (the common set's `tera_types`, band `all` whatever the band shown, species level: the most used type of the species is
  applied to each of its forms; Tera type n >= 100 events of a species with >= 100 Tera events, shown with its n), except
  the forms the game locks to one Tera type (Ogerpon's masks: their mask's type; Terapagos: Stellar; no n): it defends with that type alone (Stellar keeps its
  types), its ability still applies, its moves' type multipliers are unchanged (Tera STAB raises damage, not a type
  multiplier; with variable-type moves, Tera Blast and Revelation Dance take its Tera type); the duo never Terastallizes.
  The ranking and the #69 evaluation keep the base typing.
  Variable-type moves (#118, opt-in `move_types=True`, used by no export, ranking or evaluation yet; by default the listed
  type): Tera Blast takes the candidate's Tera type when it is Terastallized (Stellar: x1 on every type), else Normal;
  Ivy Cudgel the type of Ogerpon's mask, Raging Bull the type of Tauros-Paldea's breed (another form: listed type);
  Revelation Dance the user's first type (the Tera type when Terastallized, Stellar excepted). Normalize / -ate do not
  change Tera Blast of a Terastallized user, nor Showdown's `noModifyType` moves. Judgment, Multi-Attack, Techno Blast,
  Natural Gift (held item unknown) keep their listed type; Weather Ball and Terrain Pulse too, unless field=True.
  Weather and terrain (#119, opt-in `field=True`, used by no export, ranking or evaluation yet): the weather and the terrain
  the duo sets, read from its members' ability (Drought / Orichalcum Pulse, Drizzle, Sand Stream, Snow Warning; Electric /
  Hadron Engine, Grassy, Psychic, Misty Surge) or revealed status move (Sunny Day, Rain Dance, Sandstorm, Snowscape, the
  four terrain moves; saved moves, or common-set moves revealed in >= 20% of the species' appearances and, once the
  learnset lists status setters, learnable by the form). Only the duo's setters count (it is on the field; the candidate's own
  setter is ignored); an ability setter beats a move setter, then the first member (a simplification: in game the slower
  of two setters switched in together keeps its weather / terrain). Cloud Nine / Air Lock on any of the
  three cancels the weather. Applied to the type multiplier, on the move type after -ate / Normalize: sun Fire x1.5,
  Water x0.5; rain Water x1.5, Fire x0.5; Electric / Grassy / Psychic Terrain x1.3 on the matching move of a grounded user
  (Iron Ball grounds; else not Flying, incl. a Flying Tera type, not Levitate, no Air Balloon); Misty Terrain x0.5 on
  Dragon moves against a grounded target. Weather Ball takes Fire / Water / Rock / Ice in sun / rain / sand / snow,
  Terrain Pulse of a grounded user Electric / Grass / Psychic / Fairy (neither changed by -ate), each with its base power
  doubled counted as x2 (relative to its own listed power; no other move's power is scored). Fixed-damage moves are
  unaffected. Held items (#120, opt-in `items=True`, used by no export, ranking or evaluation yet; without it no item
  applies): a saved member's item, else its common set's most used item (n >= 100). Utility Umbrella (sun / rain change
  neither its holder's Weather Ball nor the hits it takes), Air Balloon (Ground immunity, not grounded), Iron Ball (grounded,
  Ground hits a Flying or Levitate holder), Ring Target (the holder's type immunities become x1; ability immunities stay)
  (all three in `type_calc`, so the calc page too); a resist berry halves the holder's best hit taken when it is
  super-effective and of the berry's type, Chilan Berry any Normal hit (the type effectiveness before the holder's Thick
  Fat / Heatproof / Purifying Salt, #126; x0.5 on the multiplier, the berry assumed uneaten;
  not with an Unnerve / As One attacker; not on fixed-damage moves; `damage_calc_v2.resist_berry_acts`). Not modelled:
  other items, primal weather,
  Gravity / Magnet Rise, Hydro Steam, Grassy Terrain's halved Earthquake, Psychic Terrain's priority block,
  weather-boosted abilities, sand / snow defence boosts (stats, not type). A heuristic, not a measured effect.
  The exported type matchup (web pages, duo counter score) uses only the Tera opt-in, for the value shown beside a
  type-only form; not variable-type moves, weather / terrain or held items, and the insights and team pages say so
  (rule-based, no `n`; #104, #124). Turning one on for the ranked value changes the ranking, so the #69 evaluation is re-run first.
- **Duo counter score** (#69, `python.recommendation.duo_scorer`): candidates = the forms of the usage component of the
  regulation x band (n >= 100) plus the saved team's members. Showdown term = the duo matchup row of the first band with one in
  the chain chosen band -> `1400_plus` (high bands only) -> `all` (never summed), its `win_rate_vs_expected` shrunk towards 0 as
  dev x n / (n + shrink_n), labelled with the band used and n. Two groups: candidates with a Showdown term first, by shrunk
  deviation + w_type x type value; then the others by type value alone, flagged "no Showdown data" (never shown as 0). w_type and
  shrink_n are tuned on the validation split (`python.recommendation.duo_evaluation`, frozen in `duo_weights.json`): w_type = 0,
  shrink_n = 10000, the edge of the grid where MRR has levelled off (+0.0008 from 5000), so the Showdown group ranks almost by
  the excess wins over the expectation (dev x n). On the test split it loses to popularity and the #46 hybrid in every
  regulation (Hit@5 0.15-0.23 vs 0.22-0.33 and 0.31-0.39; `documents/duo_counter_evaluation.md`): shown as information, not a
  validated recommendation. An association plus a heuristic, not proof of a counter.
- **Smogon usage** (#204, #208, ADR-026, `python.analytics.refresh`, `smogon_usage/<regulation>__<YYYY-MM>.json`, manifest schema 9):
  population = the Pokémon Showdown ladder of one format and month as counted by Smogon, cutoff 1500. A **different population**
  from Team usage (public replays): never merged or compared with it, months never combined, and the cutoff is a rating weight,
  not our `1500_plus` band. `usage` = weighted share of teams with the Pokémon (about 6 in total); item / move share = weighted
  share of that Pokémon's own appearances (items at most 1, "no item" included; moves at most 4). A Mega is its own row, as
  Smogon lists it. `n` = Smogon's `Raw count`, unweighted ladder appearances **at any rating**, so it overstates the ≥ 1500
  sample; Pokémon with Raw count < 100 are hidden. Smogon publishes no count per item or move, so their shares carry the
  Pokémon's `n`. `battles` = the month's ladder battles at any rating. The calc and the team builder order their item and
  move lists by these shares (#209): latest month of the picked regulation, the form's own row only, else the usual order.
  Ladder format only, not Bo3. Smogon's extra folders `2023-09-DLC1` and `2023-12-DLC2` are not read: their battle counts
  suggest they are part of 2023-09 and 2023-12 (inferred, Smogon does not say), so adding them would count battles twice.

## 4. Rating filter

- `battle_players.rating_before` is the player's ladder rating before the battle. It is NULL for part of the data;
  rating-filtered metrics exclude NULL and must report the excluded share (`usage_trend` prints it; the web manifest
  carries `unrated_share` per regulation and the page shows it as a notice on every rating band).
- `battle.rating` is a battle-level value copied from the crawl when the log has none; its exact meaning is not yet confirmed.
- Rating bands are per **player** (each side uses its own `rating_before`): `below_1200`, `1200_1399`, `1400_1499`, `1500_plus`
  and `unknown` (NULL rating, 8.5% of VGC player-battles). `all` includes `unknown`. Band edges follow the observed
  distribution (46% / 36% / 10% / 8% of rated player-battles) and are absolute, not per regulation.

## 5. Known limitations

- Public replays are a self-selected sample of ladder games, not tournament play.
- Arceus type forms and battle-only forms such as `Ogerpon-*-Tera` are not in the master data and are species-only (`unlisted`).
- Per-player statistics need a deduplicated players table, which does not exist yet (`players` has one row per player-battle).
- Damage and KO attribution (`battle_damage`, `battle_ko`) is heuristic; species columns identify forms but not the attacker with certainty.
- Illusion (Zoroark, #84): the log shows the disguise until `|replace|`. When `|replace|` comes, the parser counts the revealed
  Pokémon as sent out (and as the lead, if it led) instead of the disguise, and re-attributes every event of that stint to it
  (lead / switch row, moves and their target, damage and KO on both sides, faint, status, ability, Tera, weather source, field
  state). Pre-reveal events belong to the Pokémon that acted, not to the one it looked like. A disguise that never breaks
  (Zoroark leaves the field or the battle ends first) stays recorded as the impersonated Pokémon. Parquet parsed before #84
  undercounts Zoroark sent out: rebuild the aggregates from a re-parse.