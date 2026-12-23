// Method notes of each block of the Meta Overview (#153, UX-02, #212): a ⓘ next to the heading with a link to the full text
// on method.html, and the key caveat visible in one line below the block (texts approved by the owner 2026-12-11).
import { InfoTip } from "../../../components/ui/InfoTip";
import { methodUrl, type MethodAnchor } from "../../links";

export type NoteId = Exclude<MethodAnchor, "data-sources">;

const NOTES: Record<NoteId, { tip: string; caveat?: string }> = {
  usage: {
    tip: "Usage is the share of teams that brought the form. “vs band” compares their win rate with the selected band's own baseline, not with 50%.",
    caveat: "Win rates describe teams that brought the form — correlation, not causation.",
  },
  partners: {
    tip: "Lift compares how often two Pokémon share a team with what chance alone would give: above 1 means more often.",
    caveat: "Lift is co-occurrence, not synergy.",
  },
  matchups: {
    tip: "Teams with the selected species against teams with the opponent. “Expected” is the log5 estimate from both teams' overall win rates.",
    caveat: "Matchups are team-level, not on-field.",
  },
  trend: {
    tip: "The month is when the replay was uploaded (UTC), not when the battle was played. Months with fewer than 100 teams are gaps, not zeros.",
  },
  tera: {
    tip: "Tera rate is Tera events divided by the team appearances where the species was sent out.",
    caveat: "Win rates with and without Tera are not comparable (survivorship).",
  },
  "smogon-usage": {
    tip: "Smogon's ladder statistics at rating cutoff 1500, for one month. A different population from Team usage, so the two percentages cannot be compared.",
  },
};

/** The ⓘ of a block; `title` is the block's heading. */
export const MethodTip = ({ id, title }: { id: NoteId; title: string }) =>
  <InfoTip label={title} href={methodUrl(id)}>{NOTES[id].tip}</InfoTip>;

/** The block's key caveat, always visible; nothing for a block without one. */
export function Caveat({ id }: { id: NoteId }) {
  const { caveat } = NOTES[id];
  return caveat ? (
    <p data-testid={`caveat-${id}`} className="mb-0 mt-3 max-w-[75ch] border-0 border-l-4 border-solid border-primary bg-primary-soft px-3 py-1.5 text-label text-text">{caveat}</p>
  ) : null;
}
