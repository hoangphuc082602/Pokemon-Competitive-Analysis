"""Move flags for the damage engine (#95): contact / pulse / slicing, PokéAPI move slugs."""
from python.calculations.move_flags import CONTACT_MOVES, PULSE_MOVES, SLICING_MOVES, has_flag


def test_the_lists_hold_pokeapi_slugs():
    for moves in (CONTACT_MOVES, PULSE_MOVES, SLICING_MOVES):
        assert moves and all(m == m.lower().strip() and " " not in m for m in moves)


def test_known_moves_carry_their_flags():
    assert {"dragon-claw", "u-turn", "vice-grip", "leaf-blade", "fake-out"} <= CONTACT_MOVES
    assert PULSE_MOVES == {"water-pulse", "aura-sphere", "dragon-pulse", "dark-pulse", "origin-pulse", "terrain-pulse",
                           "order-up"}
    assert {"leaf-blade", "sacred-sword", "tachyon-cutter", "bitter-blade", "kowtow-cleave"} <= SLICING_MOVES
    # alluring-voice: contact in @smogon/calc 0.10.0 data, not in Pokemon Showdown data/moves.ts (the game)
    assert not {"earthquake", "hyper-voice", "heal-pulse", "alluring-voice"} & (CONTACT_MOVES | PULSE_MOVES | SLICING_MOVES)


def test_has_flag_reads_a_slug_or_a_display_name():
    assert has_flag({"name": "Dragon Claw"}, "contact") and has_flag({"name": "dragon-claw"}, "contact")
    assert not has_flag({"name": "earthquake"}, "contact") and not has_flag({}, "slicing")
