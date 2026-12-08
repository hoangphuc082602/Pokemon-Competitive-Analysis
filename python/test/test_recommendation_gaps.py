"""Hybrid component 4 (#54): role gap and type-weakness cover, regulation learnsets, through recommend()."""
import pytest

from python.recommendation.scorer import ComponentTables, recommend

SV, CHAMPIONS = "gen9vgc2024regg", "gen9championsvgc2026regm-a"
W = {"usage": 1.0, "lift": 0.0, "matchup": 0.0, "gaps": 1.0}
CHART = [["fire", "grass", 2.0], ["fire", "water", 0.5], ["water", "fire", 2.0], ["water", "grass", 0.5],
         ["grass", "water", 2.0], ["grass", "fire", 0.5], ["electric", "water", 2.0], ["electric", "grass", 0.5]]
FLAT = {"hp": 80, "atk": 80, "def": 80, "spatk": 80, "spdef": 80, "spe": 80}     # level 50: no role threshold reached
MOVES = [{"id": 1, "name": "tackle", "type": "normal", "power": 40, "damage_class": "physical"},
         {"id": 2, "name": "water-gun", "type": "water", "power": 40, "damage_class": "special"},
         {"id": 3, "name": "surf", "type": "water", "power": 90, "damage_class": "special"}]


def _form(pid, types, stats=FLAT, sv=(1,), champions=(1,), champions_from="champions", abilities=()):
    return {"poke_id": pid, "species": f"S{pid}", "form": f"s{pid}", "types": list(types), "base_stats": dict(stats),
            "abilities": list(abilities), "abilities_from": None,
            "learnsets": {"scarlet-violet": {"moves": list(sv), "version_group": "scarlet-violet", "poke_id": pid},
                          "champions": {"moves": list(champions), "version_group": champions_from, "poke_id": pid}}}


MASTER = {"forms": [_form(1, ["grass"]),                                           # team member: weak to fire
                    _form(2, ["water"]),                                           # resists fire
                    _form(3, ["normal"]),                                          # covers nothing, no role
                    _form(4, ["normal"], {**FLAT, "atk": 130, "spe": 110}),        # physical sweeper at level 50
                    _form(5, ["normal"], sv=(1, 2, 3), champions=(1,)),            # water moves in Scarlet / Violet only
                    _form(6, ["normal"], sv=(1, 2, 3), champions=(1, 2, 3), champions_from="scarlet-violet"),
                    _form(7, ["fire"], abilities=["flash-fire"]),
                    _form(8, ["normal"], {**FLAT, "atk": 130, "spe": 110}),       # a second physical sweeper
                    _form(10, ["normal"], {**FLAT, "spdef": 100}),                # wall: 252 HP / 252 SpD gives SpD 152
                    _form(11, ["normal"], {**FLAT, "spdef": 97})],                # SpD 149 at most: no role
          "moves": MOVES, "type_chart": CHART,
          "regulations": [{"id": SV, "version_group": "scarlet-violet"}, {"id": CHAMPIONS, "version_group": "champions"}]}


def _tables(reg, *members, mechanics=MASTER):
    """Every member with the same usage (300 of 1000), so only the gaps component orders them."""
    rows = [(reg, "all", s, s, 300, 1000) for s in members]
    names = ["regulation", "rating_band", "species_id", "poke_id", "appearances", "player_battles"]
    empty = {k: [] for k in ["regulation", "rating_band", "species_a_id", "species_b_id", "battles"]}
    return ComponentTables(usage={n: [r[i] for r in rows] for i, n in enumerate(names)},
                           lift={**empty, "teams_both": [], "lift": []},
                           matchup={**empty, "win_rate_vs_expected": []}, mechanics=mechanics)


def _ranked(reg, team, *members, **kw):
    cands = recommend(team, reg, "all", k=None, tables=_tables(reg, *members, **kw), weights=W)
    return [c.species_id for c in cands], {c.species_id: c for c in cands}


def test_a_candidate_that_resists_the_teams_uncovered_weakness_ranks_higher():
    order, c = _ranked(SV, [(1, 1)], 2, 3)
    assert order == [2, 3]                                       # same usage; S3 would win the species-id tie
    assert c[2].gaps.weaknesses == ["fire"]                  # grass member weak to fire, nobody resists it
    assert [(x.type, x.by) for x in c[2].gaps.covered] == [("fire", "resist")]
    assert c[3].gaps.covered == [] and c[3].gaps.value == pytest.approx(0.0)
    assert c[2].contributions["gaps"] == pytest.approx(0.5)   # half role, half type: 1 of 1 weakness resisted
    assert c[2].score == pytest.approx(sum(c[2].contributions.values()))


def test_a_weakness_the_team_already_resists_needs_no_cover():
    _, c = _ranked(SV, [(1, 1), (2, 2)], 3, 7)                   # the water member resists fire
    assert c[7].gaps.weaknesses == ["grass"]                     # fire is no longer listed; water weak to grass
    assert [(x.type, x.by) for x in c[7].gaps.covered] == [("grass", "resist")]    # S7 (fire) resists grass


def test_a_team_without_a_role_ranks_a_candidate_with_that_role_higher():
    order, c = _ranked(SV, [(3, 3)], 4, 5)
    assert order[0] == 4
    assert c[4].gaps.role == "physical_sweeper" and c[4].gaps.role_filled == "physical_sweeper"
    assert c[5].gaps.role_filled is None
    _, c = _ranked(SV, [(4, 4)], 8)                              # the team has a physical sweeper already
    assert "physical_sweeper" not in c[8].gaps.roles_missing
    assert c[8].gaps.role == "physical_sweeper" and c[8].gaps.role_filled is None and c[8].gaps.value == 0


def test_the_learnset_is_the_regulations_not_scarlet_violet_for_a_champions_regulation():
    # S5 learns water moves (super effective on fire types) in Scarlet / Violet, not in Champions.
    order, c = _ranked(SV, [(1, 1)], 3, 5)
    assert order == [5, 3]
    assert [(x.type, x.by, x.move) for x in c[5].gaps.covered] == [("fire", "move", "surf")]   # strongest move
    assert c[5].gaps.learnset == "scarlet-violet"
    order, c = _ranked(CHAMPIONS, [(1, 1)], 3, 5)
    assert order == [3, 5] and c[5].gaps.covered == []
    assert c[5].gaps.learnset == "champions"


def test_a_learnset_borrowed_from_another_game_is_not_used():
    _, c = _ranked(CHAMPIONS, [(1, 1)], 6)
    assert c[6].gaps.covered == [] and c[6].gaps.learnset is None


def test_an_ability_immunity_counts_only_when_it_is_the_forms_only_ability():
    _, c = _ranked(SV, [(1, 1)], 7)                              # fire type with flash-fire as its only ability
    assert [(x.type, x.by) for x in c[7].gaps.covered] == [("fire", "immune")]



def test_moves_without_a_base_power_cover_by_type_unless_their_damage_is_fixed():
    """#103: a weight-based move (power null) can cover a weakness, after every move with a power; a fixed-damage move
    (Seismic Toss, Night Shade...) is never super effective."""
    moves = MOVES + [{"id": 4, "name": "fixed-water", "type": "water", "power": None, "damage_class": "special",
                      "fixed_damage": True},
                     {"id": 5, "name": "heavy-water", "type": "water", "power": None, "damage_class": "physical",
                      "fixed_damage": False}]
    forms = MASTER["forms"] + [_form(12, ["normal"], sv=(4,)), _form(13, ["normal"], sv=(4, 5)),
                               _form(14, ["normal"], sv=(5, 2))]
    _, c = _ranked(SV, [(1, 1)], 12, 13, 14, mechanics={**MASTER, "moves": moves, "forms": forms})
    assert c[12].gaps.covered == []
    assert [(x.type, x.by, x.move) for x in c[13].gaps.covered] == [("fire", "move", "heavy-water")]
    assert [(x.type, x.by, x.move) for x in c[14].gaps.covered] == [("fire", "move", "water-gun")]

def test_a_candidate_without_mechanics_has_no_value_and_no_mechanics_means_no_component():
    _, c = _ranked(SV, [(1, 1)], 2, 9)                           # S9 is not in the master data
    assert c[9].gaps.value is None and c[9].contributions["gaps"] == 0.0
    _, c = _ranked(SV, [(1, 1)], 2, mechanics=None)
    assert c[2].gaps is None and c[2].contributions["gaps"] == 0.0


def test_an_unknown_form_uses_its_species_default_form():
    _, c = _ranked(SV, [(1, None)], 2)
    assert c[2].gaps.weaknesses == ["fire"]


def test_a_regulation_the_master_data_does_not_list_raises_instead_of_borrowing_a_learnset():
    with pytest.raises(ValueError, match="not in the calculator master data"):
        _ranked("gen9vgc2027regz", [(1, 1)], 2)


def test_a_role_is_the_one_a_legal_spread_reaches():
    _, c = _ranked(SV, [(3, 3)], 10, 11)
    assert c[10].gaps.role == "wall" and c[10].gaps.role_filled == "wall"
    assert c[11].gaps.role == "balanced" and c[11].gaps.role_filled is None
