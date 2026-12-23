// Method & data (#212, #128 M9): how the figures of the site are computed, and where the data comes from. Text only: it
// reads no data file and never loads the engine. The ⓘ tips (InfoTip) link to its anchors (links.ts METHOD_ANCHORS).
import { useEffect, type ReactNode } from "react";
import { ScrollTable } from "../../../components/ui/ScrollTable";
import type { MethodAnchor } from "../../links";

const TEXT = "my-2 max-w-[75ch]";
const SHOWDOWN_REPO = "https://github.com/smogon/pokemon-showdown";

/** Showdown's format data each regulation's rules were read from: label, format, commit. A copy of `rules_source` in
 *  calc_master.json, so that the page need not load that file; MethodPage.test.tsx fails when they differ. */
const RULES: [regulation: string, format: string, commit: string][] = [
  ["Champions Reg M-A 2026", "[Gen 9 Champions] VGC 2026 Reg M-A", "81c39fb3facd"],
  ["Reg I 2026", "[Gen 9] VGC 2026 Reg I", "6765d8422d28"],
  ["Reg F 2026", "[Gen 9] VGC 2026 Reg F", "6765d8422d28"],
  ["Reg J 2025", "[Gen 9] VGC 2025 Reg J", "acdbd55ee5be"],
  ["Reg I 2025", "[Gen 9] VGC 2025 Reg I", "acdbd55ee5be"],
  ["Reg H 2025", "[Gen 9] VGC 2025 Reg H", "08bcb3991275"],
  ["Reg G 2024", "[Gen 9] VGC 2024 Reg G", "6e1ca1e3dcda"],
  ["Reg F 2024", "[Gen 9] VGC 2024 Reg F", "d99f4bc97815"],
  ["Reg D 2023", "[Gen 9] VGC 2023 Reg D", "81c39fb3facd"],
];

const B = ({ children }: { children: ReactNode }) => <strong className="text-text">{children}</strong>;
const PA = <>p<sub>A</sub></>;
const PB = <>p<sub>B</sub></>;

/** One anchor: the heading takes the focus when a link opens the page there. */
function Topic({ id, title, children }: { id: MethodAnchor; title: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="mt-6 scroll-mt-20">
      <h3 id={`${id}-title`} tabIndex={-1} className="mb-2 mt-0 text-sub font-bold">{title}</h3>
      {children}
    </section>
  );
}

const Source = ({ title, children }: { title: string; children: ReactNode }) => (
  <>
    <h3 className="mb-1 mt-5 text-sub font-bold">{title}</h3>
    {children}
  </>
);

function DataSources() {
  return (
    <section id={"data-sources" satisfies MethodAnchor} aria-labelledby="data-sources-title" className="mt-10 scroll-mt-20">
      <h2 id="data-sources-title" tabIndex={-1} className="mb-3 mt-0 text-section font-bold">Data sources</h2>
      <Source title="Battles: Pokémon Showdown replays">
        <p className={TEXT}>
          Team usage, partners, matchups, monthly usage, Tera and duo counters are computed from public{" "}
          <a href="https://replay.pokemonshowdown.com/">Pokémon Showdown</a> replays of completed VGC battles. Players who upload
          replays are a self-selected group. The data is a fixed snapshot, not a live feed. No usernames, replay ids or
          individual battles are published.
        </p>
      </Source>
      <Source title="Ladder statistics: Smogon">
        <p className={TEXT}>
          Smogon usage comes from the monthly <a href="https://www.smogon.com/stats/">Smogon usage statistics</a>, used with
          Smogon's permission. They are a different population from the replays above and are never merged with them.
        </p>
      </Source>
      <Source title="Rules: Pokémon Showdown's format data">
        <p className={TEXT}>
          The Pokémon, Mega forms and items a regulation allows are read from the{" "}
          <a href={SHOWDOWN_REPO}>Pokémon Showdown source code</a> at a fixed commit. A regulation missing here has no rule
          data, so its teams are not checked.
        </p>
        <ScrollTable label="Showdown rules table">
          <thead><tr><th scope="col">Regulation</th><th scope="col">Showdown format</th><th scope="col">Commit</th></tr></thead>
          <tbody>
            {RULES.map(([regulation, format, commit]) => (
              <tr key={regulation}>
                <td>{regulation}</td><td>{format}</td>
                <td><a href={`${SHOWDOWN_REPO}/commit/${commit}`}>{commit}</a></td>
              </tr>
            ))}
          </tbody>
        </ScrollTable>
      </Source>
      <Source title="Game data: PokéAPI">
        <p className={TEXT}>
          Stats, types, abilities, moves, items, natures and learnsets come from <a href="https://pokeapi.co/">PokéAPI</a>, © Paul Hallett
          and PokéAPI contributors, under the <a href="data/LICENSE-POKEAPI.txt">BSD-3-Clause licence</a>.
        </p>
      </Source>
    </section>
  );
}

export function MethodPage({ hash = "" }: { /** The location's fragment: the section to open at. */ hash?: string }) {
  useEffect(() => {
    // the browser looked for the fragment before React rendered the sections, so the page goes there itself
    const section = hash.length > 1 ? document.getElementById(hash.slice(1)) : null;
    if (!section) return;
    section.scrollIntoView();
    section.querySelector<HTMLElement>("[tabindex='-1']")?.focus({ preventScroll: true });
  }, [hash]);
  return (
    <main className="mx-auto max-w-content px-4 pb-6 pt-8 [&_a]:text-primary">
      <h1 className="mb-3 mt-0 text-title-sm font-bold md:text-title">Method &amp; data</h1>
      <p className={TEXT}>
        How the figures on this site are computed, what they do not show, and where the data comes from:{" "}
        <a href="#data-sources">Data sources</a>.
      </p>
      <section aria-labelledby="meta-title" className="mt-8">
        <h2 id="meta-title" className="mb-3 mt-0 text-section font-bold">Meta Overview</h2>
        <Topic id="usage" title="Team usage">
          <p className={TEXT}>
            Unit: player-battle (one team in one completed battle); Bo3 games are not independent. One row per form:
            forms of a species are never summed. Forms hidden at team preview (e.g. Urshifu) are labelled “(seen in battle)”
            (n counts only teams where that form was sent out; a separate row from teams that named it at team preview) or “never sent out” (form unknown, not guessed); forms
            missing from the master data (e.g. Arceus type forms) are tagged “species level”. “vs band” compares with the selected band's
            own baseline, not with 50%. Win rates describe teams that brought the form — correlation, not causation.
          </p>
        </Topic>
        <Topic id="partners" title="Most frequent partners">
          <p className={TEXT}>
            <B>Lift is co-occurrence, not synergy.</B> Lift = P(both on a team) ÷ (P(A) × P(B)): above 1 means
            players bring the two together more often than chance. It says nothing about whether the pair works well;
            the win rate of teams with both is shown separately, against the band baseline.
          </p>
        </Topic>
        <Topic id="matchups" title="Team-level matchups">
          <p className={TEXT}>
            <B>Matchups are team-level, not on-field.</B> A row compares teams that brought the selected species
            with teams that brought the opponent; the other five Pokémon, leads and the choice of four are mixed in, so a
            low win rate is not proof of a counter. <B>Expected</B> is the log5 estimate from both teams' overall
            win rates ({PA}(1−{PB}) ÷ [{PA}(1−{PB}) + {PB}(1−{PA})]),
            ({PA}: the selected species' teams in this band; {PB}: the opponent's teams over the whole
            regulation), so weak or strong opponents do not show up as matchups by themselves. Listed: the matchups
            furthest below and above that expectation (by z), sorted by win rate, highest first. <B>z is nominal</B>: games of a
            best-of-three and one player's battles are not independent and many opponents are compared at once, so
            |z| &lt; 4 is treated as noise and left uncoloured. In a rating band, the band is the selected species' player's.
          </p>
        </Topic>
        <Topic id="trend" title="Monthly usage">
          <p className={TEXT}>
            Month = the UTC month the replay was <B>uploaded</B>, not the day the battle was played. Usage = teams
            with the species ÷ player-battles of that month, in this rating band only. Months where the species has fewer
            than 100 teams are gaps, not zeros. “vs band” compares the win rate with the baseline of the same band in the
            same month (all its teams), not with 50%.
          </p>
        </Topic>
        <Topic id="tera" title="Tera">
          <p className={TEXT}>
            Tera rate = Tera events ÷ team appearances where the species was sent out. <B>Win rates with and without
            Tera are not comparable</B>: a Pokémon must still be on the field to Terastallize, so the “without Tera”
            games include those where it fainted early (survivorship bias), and players choose when to Tera. The gap is
            not the effect of Terastallizing. Each is shown against the band baseline (the win rate of all teams in this
            regulation and band), which says how those games went, not why.
          </p>
        </Topic>
        <Topic id="smogon-usage" title="Smogon usage">
          <p className={TEXT}>
            Smogon's monthly statistics of the Showdown ladder at rating cutoff 1500, for the latest month exported of each
            regulation; months are never combined, and best-of-three ladders are not included. <B>Usage</B> is the share of teams
            with the Pokémon, weighted by Smogon for the cutoff; a Mega is its own row. Item and move shares are
            weighted shares of that Pokémon's appearances. <B>n</B> is Smogon's raw count, at any rating; Pokémon under 100 are
            hidden. <B>This is not Team usage</B>: the battles, the weighting and the cutoff differ, so the two percentages
            cannot be compared.
          </p>
        </Topic>
      </section>
      <DataSources />
    </main>
  );
}
