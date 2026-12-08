"""Move flags the damage engine reads (#95): contact (Tough Claws), pulse (Mega Launcher), slicing (Sharpness).

PokéAPI has no move flags, so the damaging moves carrying each flag are listed here by PokéAPI move slug (move_raw.csv
move_name), taken from the move data of @smogon/calc 0.10.0, Gen 9 (Pokémon Showdown's data/moves.ts flags), the
damage reference of python/test/test_damage_reference.py; status moves are left out (Heal Pulse). Matched to PokéAPI by
name, letters and digits only; Showdown's 'Vise Grip' is PokéAPI's 'vice-grip'; 'Shadow Strike' (not in PokéAPI) is
left out. Alluring Voice is not contact: @smogon/calc 0.10.0 marks it (makesContact), Pokémon Showdown's
data/moves.ts does not (flags: protect, mirror, sound, bypasssub, metronome). Mechanics only: nothing observed in
battles. A move missing here simply gets no flag boost.
"""

CONTACT_MOVES = frozenset({
    "accelerock", "acrobatics", "aerial-ace", "anchor-shot", "aqua-jet", "aqua-step", "aqua-tail", "arm-thrust",
    "assurance", "astonish", "avalanche", "axe-kick", "behemoth-bash", "behemoth-blade", "bide", "bind", "bite",
    "bitter-blade", "blaze-kick", "body-press", "body-slam", "bolt-beak", "bolt-strike", "bounce", "branch-poke",
    "brave-bird", "breaking-swipe", "brick-break", "brutal-swing", "bug-bite", "bullet-punch", "ceaseless-edge",
    "chip-away", "circle-throw", "clamp", "close-combat", "collision-course", "comet-punch", "comeuppance",
    "constrict", "counter", "covet", "crabhammer", "cross-chop", "cross-poison", "crunch", "crush-claw", "crush-grip",
    "cut", "darkest-lariat", "dig", "dire-claw", "dive", "dizzy-punch", "double-edge", "double-hit",
    "double-iron-bash", "double-kick", "double-shock", "double-slap", "dragon-ascent", "dragon-claw", "dragon-hammer",
    "dragon-rush", "dragon-tail", "drain-punch", "draining-kiss", "drill-peck", "drill-run", "dual-chop",
    "dual-wingbeat", "dynamic-punch", "electro-drift", "endeavor", "extreme-speed", "facade", "fake-out",
    "false-surrender", "false-swipe", "feint-attack", "fell-stinger", "fire-fang", "fire-lash", "fire-punch",
    "first-impression", "fishious-rend", "flail", "flame-charge", "flame-wheel", "flare-blitz", "flip-turn", "fly",
    "flying-press", "focus-punch", "force-palm", "foul-play", "frustration", "fury-attack", "fury-cutter",
    "fury-swipes", "gear-grind", "giga-impact", "glaive-rush", "grass-knot", "grassy-glide", "guillotine",
    "gyro-ball", "hammer-arm", "hard-press", "head-charge", "head-smash", "headbutt", "headlong-rush", "heart-stamp",
    "heat-crash", "heavy-slam", "high-horsepower", "high-jump-kick", "hold-back", "horn-attack", "horn-drill",
    "horn-leech", "hyper-drill", "hyper-fang", "ice-ball", "ice-fang", "ice-hammer", "ice-punch", "ice-spinner",
    "infestation", "iron-head", "iron-tail", "jaw-lock", "jet-punch", "jump-kick", "karate-chop", "knock-off",
    "kowtow-cleave", "lash-out", "last-resort", "leaf-blade", "leech-life", "lick", "liquidation", "low-kick",
    "low-sweep", "lunge", "mach-punch", "mega-kick", "mega-punch", "megahorn", "metal-claw", "meteor-mash",
    "mighty-cleave", "mortal-spin", "multi-attack", "needle-arm", "night-slash", "nuzzle", "outrage", "payback",
    "peck", "petal-dance", "phantom-force", "plasma-fists", "play-rough", "pluck", "poison-fang", "poison-jab",
    "poison-tail", "population-bomb", "pounce", "pound", "power-trip", "power-up-punch", "power-whip", "psyblade",
    "psychic-fangs", "psyshield-bash", "punishment", "pursuit", "quick-attack", "rage", "rage-fist", "raging-bull",
    "rapid-spin", "razor-shell", "retaliate", "return", "revenge", "reversal", "rock-climb", "rock-smash",
    "rolling-kick", "rollout", "sacred-sword", "scratch", "seismic-toss", "shadow-claw", "shadow-force",
    "shadow-punch", "shadow-sneak", "skitter-smack", "skull-bash", "sky-drop", "sky-uppercut", "slam", "slash",
    "smart-strike", "smelling-salts", "snap-trap", "solar-blade", "spark", "spectral-thief", "spin-out",
    "spirit-break", "steamroller", "steel-roller", "steel-wing", "stomp", "stomping-tantrum", "stone-axe",
    "storm-throw", "strength", "struggle", "submission", "sucker-punch", "sunsteel-strike", "super-fang",
    "supercell-slam", "superpower", "surging-strikes", "tackle", "tail-slap", "take-down", "temper-flare", "thief",
    "thrash", "throat-chop", "thunder-fang", "thunder-punch", "thunderous-kick", "trailblaze", "triple-axel",
    "triple-dive", "triple-kick", "trop-kick", "trump-card", "u-turn", "upper-hand", "v-create", "vice-grip",
    "vine-whip", "vital-throw", "volt-tackle", "wake-up-slap", "waterfall", "wave-crash", "wicked-blow",
    "wild-charge", "wing-attack", "wood-hammer", "wrap", "wring-out", "x-scissor", "zen-headbutt", "zing-zap"})
PULSE_MOVES = frozenset({
    "aura-sphere", "dark-pulse", "dragon-pulse", "order-up", "origin-pulse", "terrain-pulse", "water-pulse"})
SLICING_MOVES = frozenset({
    "aerial-ace", "air-cutter", "air-slash", "aqua-cutter", "behemoth-blade", "bitter-blade", "ceaseless-edge",
    "cross-poison", "cut", "fury-cutter", "kowtow-cleave", "leaf-blade", "mighty-cleave", "night-slash",
    "population-bomb", "psyblade", "psycho-cut", "razor-leaf", "razor-shell", "sacred-sword", "secret-sword", "slash",
    "solar-blade", "stone-axe", "tachyon-cutter", "x-scissor"})

FLAGS = {"contact": CONTACT_MOVES, "pulse": PULSE_MOVES, "slicing": SLICING_MOVES}


def move_slug(move):
    """The move's PokéAPI slug from move["name"] ('Dragon Claw' or 'dragon-claw' -> 'dragon-claw'); '' without a name."""
    return str(move.get("name") or "").strip().lower().replace(" ", "-")


def has_flag(move, flag):
    """True when the move (by move["name"]) carries `flag`: "contact", "pulse" or "slicing"."""
    return move_slug(move) in FLAGS[flag]
