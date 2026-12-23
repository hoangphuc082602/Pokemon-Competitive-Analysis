// Shared site footer (#128, M4): each page's v1.0 footer text, verbatim (sources, licences, disclaimer), and the sprite credit (#215).
// Each page's entry (src/app/pages/<page>/main.tsx) renders it into <footer id="app-footer"> and styles it.
import type { ReactNode } from "react";
import type { PageId } from "./nav";

const pokeApi = <><a href="https://pokeapi.co/">PokéAPI</a> (<a href="data/LICENSE-POKEAPI.txt">BSD-3-Clause</a>, © Paul Hallett and
  PokéAPI contributors)</>;
const showdown = <a href="https://replay.pokemonshowdown.com/">Pokémon Showdown</a>;

/** The pages with a footer: the duo page (#136) has none, by the owner's choice (its method notes sit on the page). */
export type FooterPageId = Exclude<PageId, "duos">;

const SOURCES: Record<FooterPageId, ReactNode> = {
  meta: <>Data: aggregate statistics computed from public {showdown} replays (snapshot date above) and game data from{" "}
    {pokeApi}. No usernames, replay ids or individual battles are published.</>,
  insights: <>Population everywhere: completed VGC battles from public {showdown} replays; unit = player-battle (one team in one
    battle); Bo3 games are not independent; players who upload replays are a self-selected group. Game data from{" "}
    {pokeApi}. No usernames, replay ids or individual battles are published.</>,
  calc: <>Game data from {pokeApi}. Python runtime: <a href="https://pyodide.org/">Pyodide</a> (MPL-2.0), loaded from the
    jsDelivr CDN on this page only.</>,
  team: <>Game data from {pokeApi}.</>,
  speed: <>Game data from {pokeApi}. Python runtime: <a href="https://pyodide.org/">Pyodide</a> (MPL-2.0), loaded from the jsDelivr CDN
    when you ask for the comparison.</>,
  compare: <>Game data from {pokeApi}. Python runtime: <a href="https://pyodide.org/">Pyodide</a> (MPL-2.0), loaded from the jsDelivr CDN
    when you ask for the comparison. Teams are read from this browser or a link, never sent anywhere.</>,
  pokemon: <>Game data from {pokeApi}; observed figures from public {showdown} replays (snapshot date above). No usernames, replay ids or
    individual battles are published.</>,
  method: <>Sources and licences: <a href="#data-sources">Data sources</a>.</>,
};

/** The pages with the set editor show sprites (#215). */
const SPRITE_PAGES: readonly FooterPageId[] = ["calc", "team", "speed"];

export const DISCLAIMER = "Non-commercial fan project. Not affiliated with or endorsed by Pokémon Showdown, Smogon, PokéAPI, " +
  "Nintendo, Creatures Inc., GAME FREAK inc. or The Pokémon Company. Pokémon and Pokémon character names are trademarks of Nintendo.";

export function AppFooter({ page }: { page: FooterPageId }) {
  return (
    <>
      <p>{SOURCES[page]}</p>
      {SPRITE_PAGES.includes(page) && <p>Pokémon sprites: © The Pokémon Company, from <a href="https://github.com/PokeAPI/sprites">PokeAPI/sprites</a>,
        loaded from the jsDelivr CDN.</p>}
      <p>{DISCLAIMER}</p>
    </>
  );
}
