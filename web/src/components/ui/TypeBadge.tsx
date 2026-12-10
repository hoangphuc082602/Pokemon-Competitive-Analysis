import { textOn, typeColor } from "../../insights";

/** Pokémon type badge: the semantic type colours of insights.ts (M2 §2), text colour by WCAG contrast. */
export function TypeBadge({ type }: { type: string }) {
  const bg = typeColor(type);
  // not calc.ts displayName: calc.ts sits in the engine's shared chunk, which a light page must not load
  const label = type.charAt(0).toUpperCase() + type.slice(1).toLowerCase();
  if (!bg) return <span className="text-muted">{label}</span>;
  return (
    <span data-testid="type-badge" className="mr-1 inline-block rounded-full px-2 py-0.5 text-badge font-bold"
      style={{ backgroundColor: bg, color: textOn(bg) }}>
      {label}
    </span>
  );
}
