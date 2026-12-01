-- Parser v2.2 (#67): held-item events. New table only; no existing table or column changes.
-- One row per item event of a Pokemon (owner = username, form = species; pokemon_name is the nickname):
--   REVEALED  item seen still held (announced, Frisk, '[from] item:' / 'item:' effect, Mega Stone); once per
--             Pokemon, item and battle
--   CONSUMED  used up by the holder (-enditem: berry [eat], Focus Sash, Booster Energy, Air Balloon popped...)
--   REMOVED   taken away (-enditem [from] move: Knock Off / Thief / Fling..., [from] stealeat, [from] ability: Pickpocket)
--   GAINED    received during the battle (-item [from] move: Trick / Switcheroo..., ability: Harvest / Pickup...)
-- source = the [from] text of the log line ('' when none). Column list = parser/runner.py TABLE_COLUMNS["battle_item"].
-- Not captured: Open Team Sheet items (|showteam|, follow-up); Symbiosis passes; the loser of a Trick / Magician /
-- Sticky Barb transfer (Showdown logs no -enditem for it).
--
-- Dependants: nothing reads battle_item yet (no aggregate, no web export). The other 15 tables are unchanged.
--
-- Re-parse plan (heavy: run it alone, not next to an aggregate run or a MySQL import):
--   1. python -m parser.runner --data-dir <replays> --out-dir <new_out> [--workers N]
--      interrupted? re-run the SAME command with --resume (finished files are skipped). Use a NEW out dir: parts
--      written before #67 have no battle_item.
--   2. compare the row counts of the 15 old tables in <new_out> with the current output (battle_id is the replay id,
--      so they must match), then keep the old tables in MySQL as they are.
--   3. run this file, then load the new table only:
--      python -m python.database.to_sql --output-dir <new_out> --tables battle_item --dry-run --allow-non-empty
--      python -m python.database.to_sql --output-dir <new_out> --tables battle_item       (--resume if interrupted)
-- Rollback: DROP TABLE battle_item;
CREATE TABLE battle_item (
    id           BIGINT AUTO_INCREMENT PRIMARY KEY,
    battle_id    VARCHAR(100) NOT NULL,
    turn_no      INTEGER      NULL,
    username     VARCHAR(100) NULL,
    pokemon_name VARCHAR(100) NULL,
    species      VARCHAR(100) NULL,
    item_name    VARCHAR(100) NULL,
    event_type   VARCHAR(10)  NULL,
    source       VARCHAR(100) NULL
);

-- OPTIONAL, after the load (see 004_raw_table_indexes.sql):
-- CREATE INDEX idx_battle_item_battle_id ON battle_item (battle_id);
