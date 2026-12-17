// Method & caveats of each block of the Meta Overview (#153, UX-02): the key caveat stays visible in one line (texts
// approved by the owner 2026-12-11), the v1.0 note sits below it in a disclosure, verbatim (v1-meta.json checks it).
import type { ReactNode } from "react";
import { Disclosure } from "../../../components/ui/Disclosure";

export type NoteId = "usage" | "partners" | "matchups" | "trend" | "tera";

const B = ({ children }: { children: ReactNode }) => <strong className="text-text">{children}</strong>;
const PA = <>p<sub>A</sub></>;
const PB = <>p<sub>B</sub></>;

const NOTES: Record<NoteId, { caveat?: string; note: ReactNode }> = {
  usage: {
    caveat: "Win rates describe teams that brought the form — correlation, not causation.",
    note: <>
      Unit: player-battle (one team in one completed battle); Bo3 games are not independent. One row per form:
      forms of a species are never summed. Forms hidden at team preview (e.g. Urshifu) are labelled “(seen in battle)”
      (n counts only teams where that form was sent out; a separate row from teams that named it at team preview) or “never sent out” (form unknown, not guessed); forms
      missing from the master data (e.g. Arceus type forms) are tagged “species level”. “vs band” compares with the selected band's
      own baseline, not with 50%. Win rates describe teams that brought the form — correlation, not causation.
      Click a Pokémon to see its partners, matchups, monthly usage and Tera.
    </>,
  },
  partners: {
    caveat: "Lift is co-occurrence, not synergy.",
    note: <>
      <B>Lift is co-occurrence, not synergy.</B> Lift = P(both on a team) ÷ (P(A) × P(B)): above 1 means
      players bring the two together more often than chance. It says nothing about whether the pair works well;
      the win rate of teams with both is shown separately, against the band baseline.
    </>,
  },
  matchups: {
    caveat: "Matchups are team-level, not on-field.",
    note: <>
      <B>Matchups are team-level, not on-field.</B> A row compares teams that brought the selected species
      with teams that brought the opponent; the other five Pokémon, leads and the choice of four are mixed in, so a
      low win rate is not proof of a counter. <B>Expected</B> is the log5 estimate from both teams' overall
      win rates ({PA}(1−{PB}) ÷ [{PA}(1−{PB}) + {PB}(1−{PA})]),
      ({PA}: the selected species' teams in this band; {PB}: the opponent's teams over the whole
      regulation), so weak or strong opponents do not show up as matchups by themselves. Listed: the matchups
      furthest below and above that expectation (by z), sorted by win rate, highest first. <B>z is nominal</B>: games of a
      best-of-three and one player's battles are not independent and many opponents are compared at once, so
      |z| &lt; 4 is treated as noise and left uncoloured. In a rating band, the band is the selected species' player's.
    </>,
  },
  trend: {
    note: <>
      Month = the UTC month the replay was <B>uploaded</B>, not the day the battle was played. Usage = teams
      with the species ÷ player-battles of that month, in this rating band only. Months where the species has fewer
      than 100 teams are gaps, not zeros. “vs band” compares the win rate with the baseline of the same band in the
      same month (all its teams), not with 50%.
    </>,
  },
  tera: {
    caveat: "Win rates with and without Tera are not comparable (survivorship).",
    note: <>
      Tera rate = Tera events ÷ team appearances where the species was sent out. <B>Win rates with and without
      Tera are not comparable</B>: a Pokémon must still be on the field to Terastallize, so the “without Tera”
      games include those where it fainted early (survivorship bias), and players choose when to Tera. The gap is
      not the effect of Terastallizing. Each is shown against the band baseline (the win rate of all teams in this
      regulation and band), which says how those games went, not why.
    </>,
  },
};

export function MethodNote({ id }: { id: NoteId }) {
  const { caveat, note } = NOTES[id];
  return (
    <div data-testid={`method-${id}`} className="max-w-[75ch]">
      {caveat && <p className="mb-0 mt-3 border-0 border-l-4 border-solid border-primary bg-primary-soft px-3 py-1.5 text-label text-text">{caveat}</p>}
      <Disclosure summary="Method & caveats"><p className="my-1">{note}</p></Disclosure>
    </div>
  );
}
