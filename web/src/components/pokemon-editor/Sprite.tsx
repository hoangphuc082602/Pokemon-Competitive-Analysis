// A Pokémon form's sprite (#215), hotlinked: the images are © The Pokémon Company, so none is copied into this repository.
import { useState } from "react";

/** The PokeAPI/sprites repository through jsDelivr (cached for 7 days; raw.githubusercontent.com: 5 minutes). */
export const SPRITE_HOST = "https://cdn.jsdelivr.net/gh/PokeAPI/sprites@master/sprites/pokemon/";

/** Every form has its own file: PokéAPI `poke_id`, as in calc_master.json. */
export const spriteUrl = (pokeId: number) => `${SPRITE_HOST}${pokeId}.png`;

/** The box has its full size before the image arrives and when it fails. `alt` is "" next to the form's name. */
export function Sprite({ pokeId, size, alt }: { pokeId: number; size: 32 | 64; alt: string }) {
  const [failed, setFailed] = useState<number | null>(null);
  const box = `${size === 64 ? "size-16" : "size-8"} shrink-0`;
  if (failed === pokeId) {
    return <span {...(alt ? { role: "img", "aria-label": alt } : { "aria-hidden": true })}
      className={`${box} inline-flex items-center justify-center rounded-r2 border border-dashed border-border text-label text-muted`}>?</span>;
  }
  // keyed: the previous form's image never stays up while the next one loads
  return <img key={pokeId} src={spriteUrl(pokeId)} alt={alt} width={size} height={size} loading="lazy" decoding="async"
    className={`${box} overflow-hidden object-contain text-label`} onError={() => setFailed(pokeId)} />;
}
