-- Parser v2.3 (#98): Open Team Sheet sets. New table only; no existing table or column changes.
-- One row per team member DECLARED by a |showteam| line (Bo3 / Open Team Sheet replays), whether or not it was
-- brought or revealed. DECLARED, not observed: never union it with battle_item / battle_move / battle_ability /
-- battle_tera without saying so (AGENTS.md section 4).
--   username   owner (side of the |showteam| line -> |player| name)
--   slot_no    order in the team sheet, 1-6 (not the team-preview order of battle_team_slot)
--   species    species with its form as declared ("Urshifu-Rapid-Strike"); Open Team Sheets carry no nickname. A
--              nicknamed member (none in the full crawl) would keep the packed id of its form ("UrshifuRapidStrike")
--   item, ability, move_1..move_4
--              Showdown ids: lowercase alphanumerics ("choicescarf", "uturn"); '' = none. battle_item.item_name is a
--              display name ("Choice Scarf"): compare through the same id (parser/showteam.py to_id)
--   tera_type  as written ("Ghost"); '' = not declared
-- Join with observed tables on (battle_id, username) and the Showdown id; battle_item.species can be masked
-- ("Urshifu-*") where the sheet names the form, so never join on species text alone.
-- One sheet per side (a repeated line replaces it). Skipped, with a log warning (not parse_errors.csv: the battle
-- itself parses): a |showteam| line that is not a packed team, one with no member, one whose side has no |player|.
-- Column list = parser/runner.py TABLE_COLUMNS["battle_team_sheet"].
-- Coverage (USER-REPORTED, python -m python.data_quality.count_showteam on the full crawl): 699,099 / 3,642,499
-- replays, 8,378,683 members; ~100% of VGC Bo3 since Reg H, ~0.1-0.2% of Reg G / Reg F 2024 Bo3, 3-8% of VGC Bo1.
-- A metric on this table is a Bo3-heavy population, not all of VGC: state it, and Bo3 games are not independent.
--
-- Dependants: nothing reads battle_team_sheet yet (no aggregate, no web export). The other 16 tables are unchanged.
--
-- Re-parse plan (heavy: run it alone, not next to an aggregate run or a MySQL import):
--   1. python -m parser.runner --data-dir data/vgc_data --out-dir <new_out> --id-col id --workers 3 --chunk-rows 10000
--      interrupted? re-run the SAME command with --resume (finished files are skipped). Use a NEW out dir: parts
--      written before #98 have no battle_team_sheet.
--   2. compare the row counts of the 16 old tables in <new_out> with the latest parse of each (battle_id is the
--      replay id, so they must match); python -m python.data_quality.validate_v2_output --out-dir <new_out>
--      prints the battle_team_sheet checks (rule breaks expected 0: no_username, slot_out_of_range,
--      players_over_6, battles_not_in_battle) next to rows / battles / players. Known exception (data/output_24,
--      USER-REPORTED): gen9vgc2024regg-2164915541 has |teamsize| 7 and 7 declared members on both sides, so
--      slot_out_of_range = players_over_6 = 2; kept as declared (the replay itself has 7, not a parser error)
--   3. run this file, then load the new table only:
--      python -m python.database.to_sql --output-dir <new_out> --tables battle_team_sheet --dry-run --allow-non-empty
--      python -m python.database.to_sql --output-dir <new_out> --tables battle_team_sheet     (--resume if interrupted)
-- Rollback: DROP TABLE battle_team_sheet;
CREATE TABLE battle_team_sheet (
    id         BIGINT AUTO_INCREMENT PRIMARY KEY,
    battle_id  VARCHAR(100) NOT NULL,
    username   VARCHAR(100) NULL,
    slot_no    TINYINT      NULL,
    species    VARCHAR(100) NULL,
    item       VARCHAR(100) NULL,
    ability    VARCHAR(100) NULL,
    move_1     VARCHAR(100) NULL,
    move_2     VARCHAR(100) NULL,
    move_3     VARCHAR(100) NULL,
    move_4     VARCHAR(100) NULL,
    tera_type  VARCHAR(20)  NULL
);

-- OPTIONAL, after the load (see 004_raw_table_indexes.sql):
-- CREATE INDEX idx_battle_team_sheet_battle_id ON battle_team_sheet (battle_id);
