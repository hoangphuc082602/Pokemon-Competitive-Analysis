# Pokémon Competitive Analytics (VGC)

[![CI](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/actions/workflows/CI.yml/badge.svg)](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/actions/workflows/CI.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)

**Live demo: <https://hoangphuc082602.github.io/Pokemon-Competitive-Analysis/>** — Meta Overview · Insights · Damage Calculator · Team Builder. No install, no account.

An end-to-end data project built around **Pokémon VGC** (Level 50 doubles battles). Instead of analysing a ready-made dataset, it covers the whole data lifecycle:

> collect → normalise → model → parse / ETL → store (Parquet + MySQL) → validate → aggregate → analyse → publish

It combines a **battle-log parsing pipeline** (3.6M Pokémon Showdown replays), a **data-quality layer** (name mapping, validation, safe loading), **metric definitions with explicit denominators**, a **rules-accurate calculation engine** (stats, type effectiveness, damage, KO chances) and a **static web app on GitHub Pages** that publishes the aggregates and runs the Python engine in the browser.

## The web app

The site reads a frozen replay-data snapshot (2026-12-27: 3,306,376 completed VGC battles, 11 regulations from Reg D 2023 to Champions Reg M-C 2026). Every figure shows its population, regulation, rating band and `n`; rows with `n < 100` are hidden.

| Meta Overview | Insights |
|---|---|
| [![Meta Overview: team usage per form with win rate against the band baseline, then a species' partners and matchups](documents/img/web/species.png)](https://hoangphuc082602.github.io/Pokemon-Competitive-Analysis/?reg=gen9vgc2024regf&band=all&sp=727) | [![Insights: four findings with population, band, n and baseline](documents/img/web/insights.png)](https://hoangphuc082602.github.io/Pokemon-Competitive-Analysis/insights.html) |
| Team usage per regulation × rating band (win rate vs the band's own baseline, 95% Wilson interval, lead rate); per species: partners with lift, team-level matchups against the log5 expectation, monthly trend, Tera. | Four findings on Reg F 2026, each separating fact, calculation and interpretation, with a link to the Overview view that reproduces it. |
| **Damage Calculator** | **Team Builder** |
| [![Damage Calculator: level-50 damage range and KO estimate from the Python engine in the browser](documents/img/web/calc.png)](https://hoangphuc082602.github.io/Pokemon-Competitive-Analysis/calc.html) | [![Team Builder: six Pokémon with ability, item, nature, EVs and moves, opened from a share link](documents/img/web/team.png)](https://hoangphuc082602.github.io/Pokemon-Competitive-Analysis/team.html) |
| The project's Python damage engine running in the browser via Pyodide (≈ 5.6 MB on first use); swap attacker and defender; one caveat line, the method notes on `method.html` behind an ⓘ. | Teams saved in the browser and shared as a link; one "Analyse and suggest" engine load (speed tiers, roles, weakness table, suggestions), meta duos and Showdown paste export. |
| **Pokémon Explorer** | **Speed Analyzer** |
| [![Pokémon Explorer: one form's typing, base stats, abilities and moves, then its observed usage in a regulation](documents/img/web/pokemon.png)](https://hoangphuc082602.github.io/Pokemon-Competitive-Analysis/pokemon.html?form=727&reg=gen9vgc2025regi) | [![Speed Analyzer: a set's level-50 Speed against every Pokémon of a regulation](documents/img/web/speed.png)](https://hoangphuc082602.github.io/Pokemon-Competitive-Analysis/speed.html) |
| Searchable by name; mechanics from PokéAPI kept apart from what was observed (usage, win rate vs band, n), with links to the calc and the team builder. | What a set outspeeds, ties with and is outsped by under named spreads, computed by the project's Python speed code. |
| **Duo counters** | **Team Comparison** |
| [![Duo counters: the most frequent opposing duos and the Pokémon that did best against them](documents/img/web/duos.png)](https://hoangphuc082602.github.io/Pokemon-Competitive-Analysis/duos.html) | Two saved or shared teams side by side: speed tiers, roles, type weaknesses and synergy score ([open](https://hoangphuc082602.github.io/Pokemon-Competitive-Analysis/compare.html)). |

[Method & data](https://hoangphuc082602.github.io/Pokemon-Competitive-Analysis/method.html) explains how the Meta Overview's figures are computed, lists what the damage calculator does and does not model, explains the team builder's analysis, suggestions and duo ranking, and names the data sources, with the PokéAPI licence and the Smogon credit; the ⓘ next to a heading links to its section.

Screenshots were taken from a local build of release v2.0 on 2026-12-22 (1280×800, light theme; a dark theme follows the system or the header toggle).

## Highlights

- **Real-scale data.** 4.41M parsed replays (3.32M of them VGC, Regulation D 2023 → Champions Reg M-C 2026) and 98M move events, parsed in under an hour and resumable after a crash.
- **Hand-written state-machine parser.** Turns raw Showdown logs into 15 relational tables, streaming to Parquet in batches so memory stays flat. Uses the replay id as `battle_id`, records the real species / form of every event (not the player's nickname) and resolves the forms Showdown hides at team preview.
- **Data quality as a first-class concern.** Findings that changed the design are documented below, e.g. hashing the log head as an id silently dropped 2.4% of battles; reading the avatar id as a rating corrupted 163k ratings.
- **Metrics with denominators.** [`Metrics.md`](Metrics.md) defines scope, population and formulas; every aggregate row carries its sample size and a Wilson interval. Aggregates cover usage, win rate, rating bands, Tera, teammate lift and monthly trends.
- **Calculation engine with ability interactions.** Level 50 stats (IV / EV / Nature), STAB (including ability-converted move types), type chart with ability immunities, Thick Fat / Heatproof / Purifying Salt halving the attack stat (a resist berry still acts), damage rolls and OHKO / 2HKO probabilities. The damage chain uses the game's integer rounding in game-rule order (stat stages −6..+6 on the attack / defence stat → snow / sand ×1.5 on an Ice-type defender's Def / a Rock-type defender's SpD → base power with chained item / ability modifiers: Technician, Fairy Aura, -ate ×1.2, type-boosting items ×1.2 → base damage → spread move ×0.75 → sun / rain ×1.5 / ×0.5 on Fire / Water moves → critical hit ×1.5 → random roll → STAB, with the attacker's Tera type and Adaptability (×1.5 / ×2 / ×2.25) → type → burn ×0.5 on physical moves, with Guts / Facade → final modifiers: Reflect / Light Screen / Aurora Veil ×0.67 in doubles (×0.5 in singles, ignored by a critical hit), Multiscale, resist berries ×0.5), and its 16 rolls are checked in pytest against @smogon/calc 0.10.0. A defender's Focus Sash turns an OHKO into survival at 1 HP (full HP assumed; the rolls are unchanged; rule from Pokémon Showdown's item code). Multi-hit moves pick their number of hits (PokéAPI move data) and compute every hit, with Triple Axel's rising power and Multiscale / resist berries on the first hit only, also checked against @smogon/calc.
- **One engine, two runtimes.** The browser calls the same Python modules through a small standard-library façade (Pyodide), so the calculator logic exists only once and is tested in pytest.
- **Business rules at export time.** A Python export turns the aggregates into small JSON files with an allow-list of columns; usernames, replay ids and player-level fields make it fail. The browser only displays.
- **Tested.** The suite runs without a database: parser regression logs, the Parquet → MySQL loader (against SQLite), name mapping, aggregation, the web export and the calculation core; the web app has Vitest tests and CI builds and deploys it.

## Scale

The figures below come from the author's local MySQL instance. **The datasets are not stored in this repository** (only the small exported web snapshot in `web/public/data/` is); they are rebuilt with the pipeline described in [How to reproduce](#how-to-reproduce).

| Battle data (Showdown replays) | Rows | Master data (PokéAPI) | Rows |
|---|---:|---|---:|
| `battle` | 4,407,011 | `pokemon_species` | 1,025 |
| `battle_team_slot` | 52,712,083 | `moves` | 919 |
| `battle_move` | 97,933,754 | `ability` | 311 |
| `battle_damage` | 87,230,457 | `item` | 2,120 |
| `battle_field_state` | 33,491,998 | `pokemon_moves` (learnsets) | 45,969 |
| `battle_switch` | 28,210,066 | `type_effectiveness` | 120 |
| `battle_faint` | 23,788,908 | `pokemon_stats` | 1,350 |

About 25% of the crawled replays are not VGC (Doubles OU, National Dex Doubles, 2v2 Doubles). They stay in the database but are excluded from every VGC statistic through the `vgc_battles` scope table.

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        A["PokéAPI"]
        B["Pokémon Showdown replays"]
    end

    A --> C["python/crawl_data/data_*.py"]
    C --> D[("MySQL<br/>master data")]

    B --> E["data_vgc.py<br/>replay scraper"]
    E --> F["Parquet logs"]
    F --> G["parser/runner.py<br/>state-machine parser"]
    G --> H["15 battle tables<br/>Parquet"]
    H --> P["to_sql.py<br/>safe batch loader"] --> I[("MySQL<br/>battle_* tables")]
    H --> Q["data_quality/<br/>name mapping · validation"]
    Q --> I

    H --> R["analytics/<br/>usage · Tera · partners · trend"]
    D --> R
    R --> M[("Aggregate + dim tables<br/>MySQL / Parquet / CSV")]

    M --> S["export_web.py · calc_master.py<br/>allow-listed JSON snapshot"]
    D --> S
    S --> T["Static web app (Vite + TS)<br/>GitHub Pages via Actions"]
    D --> J["Calculation engine<br/>stats · types · damage · KO"]
    J -->|"calc_facade via Pyodide"| T
    J --> K["Streamlit app<br/>(legacy prototype)"]
    H --> L["Word2Vec prototype<br/>teammate similarity"]

    M --> N["Power BI dashboard<br/>(model + pages designed)"]:::planned
    M -.-> O["Hybrid recommender"]:::planned

    classDef planned stroke-dasharray: 5 5,color:#888;
```

Dashed boxes are planned, not built yet. The site never queries MySQL: it reads the exported snapshot, and the calculator loads the engine's Python files into Pyodide. Game mechanics (PokéAPI, deterministic rules) and competitive statistics (Showdown, empirical observations) are kept separate on purpose: a Pokémon being popular does not mean it is mechanically stronger.

## Project status

| Area | Status | Notes |
|---|---|---|
| PokéAPI crawlers → MySQL master data | Done | 16 scripts, each writes a CSV and loads one table |
| Showdown replay scraper | Done | 20 VGC formats; requires `poke-env` |
| Battle-log parser (17 tables, Parquet) | Done | v2: replay-id `battle_id`, species per event, observed forms, one row per player; held-item events (`battle_item`, #67); Open Team Sheet sets, declared not observed (`battle_team_sheet`, #98) |
| Parquet → MySQL loader (`to_sql`) | Done | Row-group transactions, refuses non-empty tables, `--resume` after an interruption |
| Showdown → PokéAPI name mapping | Done | 97.5% exact form, 2.5% species-only (masked or missing from the master data) |
| Metric definitions and VGC scope | Done | [`Metrics.md`](Metrics.md), `migrations/002_vgc_battles.sql` |
| Aggregates: usage, win rate, leads, rating bands | Done | `pokemon_usage`; 95% Wilson intervals, band baselines |
| Aggregates: Tera, partners / lift, monthly trend, common set | Done | `tera_stats`, `partner_stats`, `usage_trend`, `set_stats`; tail months flagged |
| Dimension tables for BI | Done | `dim_tables`: regulation, rating band, month, species |
| Calculation engine | Core done | See [limitations](#known-limitations) |
| Matchup aggregate | Done | `matchup_stats`: team level, log5 expectation |
| EDA report | Done | `eda_report` generates `documents/EDA_FINDINGS.md` and charts |
| Web export | Done | `export_web`, `calc_master`: allow-listed JSON, `n ≥ 100`, one file per regulation × band |
| Web app on GitHub Pages | v2.0 (owner tags after merge) | React redesign (#128): Meta Overview, Insights, Duo counters, Damage Calculator (Pyodide), Team Builder, Pokémon Explorer, Speed Analyzer, Team Comparison; e2e, accessibility and performance checks ([`web/RELEASE.md`](web/RELEASE.md)) |
| Streamlit app | Legacy prototype | Kept, not extended (ADR-013); needs MySQL |
| Unit tests | Passing in CI | pytest (no database) + Vitest; production build on every PR |
| Power BI dashboard | Designed | [`documents/powerbi_plan.md`](documents/powerbi_plan.md): data model, pages, measures |
| Recommendation | In progress (v2.0) | Hybrid scorer (usage + lift + meta matchup + role / type-weakness gaps), weights tuned on the validation split and frozen, scored once on the test split against popularity, lift and Word2Vec baselines ([evaluation report](documents/recommendation_evaluation.md)); suggestions panel on the team page |

## Tech stack

Python · pandas · NumPy · PyArrow / Parquet · SQLAlchemy + PyMySQL · MySQL · Gensim (Word2Vec) · pytest · TypeScript · Vite · ECharts · Pyodide · Vitest · GitHub Actions · GitHub Pages · Streamlit (legacy prototype). Power BI is planned for the dashboard layer.

## Repository layout

```text
.
├── python/
│   ├── pipeline.py        # the local replay pipeline as one resumable command
│   ├── crawl_data/        # PokéAPI crawlers (data_*.py) and the replay scraper (data_vgc.py)
│   ├── calculations/      # stats, nature, type chart, damage, KO %, speed, roles, team validation
│   ├── database/          # db_connection.py (reads .env), table loaders, to_sql.py (Parquet -> MySQL)
│   ├── data_quality/      # name mapping, masked-form diagnostics, id and output validators
│   ├── analytics/         # aggregates (usage, Tera, partners, trend), dimension tables, MySQL writer
│   ├── models/            # build_pokemon(): final stats from species + nature + EV / IV
│   ├── services/          # team persistence (save / load teams)
│   ├── recommendation/    # rule-based role recommender (early prototype); Word2Vec baseline training (train_word2vec); recommender component tables (components: usage per regulation × band, #50); evaluator (evaluation: temporal split, team dedup, leave-one-out Hit@10 / MRR of the popularity, lift and Word2Vec baselines and the hybrid, #51-#53); hybrid scorer v1 (scorer: pure `recommend()` with per-component scores and `n`, #53; team_gaps: rule-based role gap and type-weakness cover from the mechanics and the regulation's learnsets, #54); JSON façade for the web team page (recommend_facade, run through Pyodide, #56); member swap (scorer.suggest_swaps, #57)
│   ├── ml/                # team feature helpers
│   ├── untils/            # shared constants
│   └── test/              # pytest suite
├── parser/                # battle-log state machine and the batch runner
├── migrations/            # SQL run by hand: species / username columns, VGC scope table, optional raw-table indexes
├── web/                   # static web app (Vite + TypeScript); web/public/data/ = exported snapshot
├── documents/             # EDA findings and insights, Power BI plan, research notes, screenshots
├── src/                   # Word2Vec prototype (team generator, training, similarity query)
├── streamlit_app/         # legacy Streamlit prototype: app.py and pages/
├── models/                # trained Word2Vec model
├── Schema.py              # prints row counts and columns of every table (used to produce schema.sql)
├── schema.sql             # table / column overview of the MySQL schema (metadata, not executable DDL)
├── Metrics.md             # scope, populations and metric definitions
├── requirements.txt       # runtime dependencies
└── requirements-dev.txt   # + pytest
```

## How to reproduce

There are two levels:

- **The site only (5 minutes, no Python data, no database).** The exported snapshot is committed in `web/public/data/`, so the site runs locally from a clone:

  ```bash
  git clone https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis.git
  cd Pokemon-Competitive-Analysis/web
  npm ci
  npm test          # Vitest
  npm run lint      # ESLint
  npm run dev       # http://localhost:5173
  npm run build     # typecheck + production build -> web/dist (what GitHub Pages serves)
  npm run check:bundle   # after build: gzip JS budget per page, no Python engine on light pages
  npx playwright install chromium   # once
  npm run e2e       # after build: Playwright journeys on the built site under /Pokemon-Competitive-Analysis/
  ```

  CI uses Node 22. The calculator and the team analysis download Pyodide from jsDelivr, so they need network access.

- **The data (needs MySQL and disk space).** Steps 1–9 below rebuild everything from the sources: PokéAPI master data → replay crawl → parser → Parquet → aggregates → web export (step 9 writes `web/public/data/`). A full parse takes under an hour on the author's machine; the replay crawl takes longer. Public replays change over time (new uploads, replays made private), so a new crawl will not give exactly the snapshot's numbers.

### 1. Install and run the tests (no database needed)

```bash
git clone https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis.git
cd Pokemon-Competitive-Analysis

python -m venv venv
# Windows: venv\Scripts\activate      macOS / Linux: source venv/bin/activate
pip install -r requirements-dev.txt

pytest
```

### 2. Configure the database

Create an empty MySQL database (default name `pokemon_analytics`), then copy the example environment file and edit it:

```bash
cp .env.example .env
```

| Variable | Default | Meaning |
|---|---|---|
| `DB_HOST` | `localhost` | MySQL host |
| `DB_PORT` | `3306` | MySQL port |
| `DB_USER` | `root` | MySQL user |
| `DB_PASSWORD` | – | MySQL password |
| `DB_NAME` | `pokemon_analytics` | Database name |

`.env` is git-ignored. No credentials live in the code.

### 3. Build the master data

Each script downloads one PokéAPI entity, writes `data/raw/<name>.csv` and loads the matching MySQL table. Run them from the repository root:

```bash
python -m python.crawl_data.data_type
python -m python.crawl_data.data_pokemon
# ... one script per entity in python/crawl_data/
```

`data_pokemon` crawls the typing of every `/pokemon` entry, alternate forms included (PokéAPI ids ≥ 10001, e.g. `urshifu-rapid-strike` = 10191), into `data/raw/pokemon_type_raw.csv`. It is resumable (ids already in the CSV are skipped), rate-limited (`--delay`), retries rate limits, server errors and timeouts with backoff (`--retries`), writes failures to `data/raw/pokemon_type_failures.csv` and crawled ids to `data/raw/pokemon_type_raw_progress.csv` and prints base / alternate form counts; `--ids 892 10191` crawls a small range; `--to-mysql` rebuilds the MySQL table `pokemon_types` from the CSV (it then holds alternate forms too).


`data_poke_move` (learnsets of one PokéAPI version group per run: `scarlet-violet` into `data/raw/pokemon_moves.csv`, `--version-group champions` into `data/raw/pokemon_moves_champions.csv`) and `data_poke_abi` (abilities, into `data/raw/pokemon_ability.csv`) crawl every `/pokemon` entry the same way, alternate forms included. Importing them does nothing; they write MySQL (`pokemon_moves` / `pokemon_moves_champions`, `pokemon_abilities`) only with `--to-mysql`. Rate limits, server errors and timeouts are retried with exponential backoff (`--retries`); other failures go to `<out>_failures.csv`. `<out>_progress.csv` records every crawled id with its row count, so a rerun skips it even when it has no rows (Mega forms have no Scarlet / Violet learnset; a few new Mega forms have no ability in PokéAPI yet).

The regulations are listed once, in `python/analytics/regulations.json` (the regulation registry: id, game, label, replay formats to crawl, rules format, Smogon spread sources, Smogon usage format); the crawlers and exports read it, so a new regulation needs an entry there and no code change. Each regulation takes its learnsets from one game, set in the same file: `gen9vgc*` → `scarlet-violet`, `gen9championsvgc*` → `champions`. What each regulation allows is read from `python/analytics/regulation_rules/<regulation>.json`, written by `data_regulation_rules` (below). A regulation of a new family makes `calc_master` fail until it is mapped there and its version group is crawled. Abilities are the same for every regulation (PokéAPI does not split them per game; its `past_abilities` are those of earlier generations).

`data_ability` crawls every id listed by `/ability` (name and English short effect) into `data/raw/ability_raw.csv` with the same retries, `<out>_failures.csv`, `<out>_progress.csv` and resume; ids already in an older `ability_raw.csv` count as crawled. Importing it does nothing; it rebuilds the MySQL table `ability` only with `--to-mysql`. `calc_master` needs every `abi_id` of `pokemon_ability.csv` in `ability_raw.csv`, so rerun `data_ability` after a new `data_poke_abi` crawl. `data_item` crawls `/item` into `data/raw/item_raw.csv` the same way (MySQL table `item` only with `--to-mysql`).

`data_regulation_rules` reads the Pokémon, items, Mega forms and Mega Stones a regulation allows from Pokémon Showdown's format data at a pinned commit and writes one rule file with its source (#147). Run it once per new regulation, then `calc_master`:

```bash
python -m python.crawl_data.data_regulation_rules --regulation gen9championsvgc2026regm-a --commit 81c39fb3facd0c82bc6753295b2b079190fa3e6f
```

A regulation needs no replays to be on the site (#232): once it is `"active": true` in `regulations.json` and has a rule file, `calc_master` lists it in the calculator, the team builder and the other pages that read `calc_master.json`; Meta, Insights and Duo counters list it when its replays are exported. For Champions, every Pokémon the rules allow is exported, seen in the replays or not; for Scarlet / Violet only those seen (its rules allow about 250 more, mostly unevolved).

It caches the source files in `data/showdown/<commit>/`, executes nothing it downloads, prints counts and the difference from the previous file, and writes nothing when it meets a rule, ban or name it does not know (crawl newer PokéAPI data, or add the name to `python/data_quality/regulation_rule_overrides.csv`). Showdown drops a format when its regulation ends: pin the parent of the commit that removed it (`git log -S'name: "[Gen 9 Champions] VGC 2026 Reg M-A"' -- config/formats.ts`).

`data_showdown_learnsets` fills the Champions learnsets PokéAPI lacks (#231). PokéAPI stays the primary source: only a form with no PokéAPI learnset in that game, its own or its default form's, takes the one of Pokémon Showdown, and the two are never merged for one form. Run it after `data_regulation_rules` and a new PokéAPI crawl, then `calc_master`:

```bash
python -m python.crawl_data.data_showdown_learnsets
```

It writes `python/analytics/showdown_learnsets/champions.json` (63 forms of Reg M-D, 32 of them also in Reg M-C, at the commit of the newest active regulation's rule file) and prints the forms whose damaging moves differ between the two sources. It fails, and writes nothing, on an unknown form or move, on a form neither source has, or when a form's learnset differs between active regulations.

### 4. Run the app

```bash
streamlit run streamlit_app/app.py
```

The prototype reads the master data from MySQL, so step 3 must be done first. It is kept as it is; new UI work goes into the web app (ADR-013).

### 5. Battle-log pipeline (optional)

**The whole pipeline in one command** (#206), from the replay crawl to the web export (steps 5, 6, 8 and 9 below, and the name map of 7):

```bash
python -m python.pipeline --output-dir data/output --dry-run   # list the steps, their state and why each would run; runs nothing
python -m python.pipeline --output-dir data/output             # first run
python -m python.pipeline --output-dir data/output --resume    # after a crash, or when there is something new: skips finished steps
```

Steps run one at a time, each in its own process; the first failure stops the run. Finished steps leave a marker (`data/pipeline/<step>/_DONE`; the parser has its own, below). A step runs again when its arguments or a file it reads or wrote have changed, and so does every step after it that reads its output. After a change of code, delete the step's marker folder. A run without `--resume` refuses to start over earlier results.

- The replay formats come from the active regulations of `python/analytics/regulations.json`. A format is crawled only if no file in `data/vgc_data/` holds its replays; `--formats F…` limits the crawl to some formats, `--formats` alone turns it off. A crawl fetches about 7 replays per second (measured 2026-12-25), so a format with hundreds of thousands of replays takes many hours; stopped, it continues from its last batch of 4,000. To fetch newer replays of a format crawled this way, delete its `data/vgc_data/<format>.parquet` and use `--resume`.
- `--skip-mysql` leaves out the event-table load (step 6, always with `--resume`, never truncating) and the aggregate tables in MySQL. The name map still reads the Pokémon master data from MySQL.
- `--workers` (default 3) and `--chunk-rows` (default 10,000) go to the parser.
- Not included: PokéAPI crawls, rule files, Smogon data (`python.analytics.refresh`), `eda_report` and the recommender evaluations.

The same steps by hand:

```bash
python -m python.crawl_data.data_vgc --all-replays --logs data/battle_logs --out data/vgc_data --num_workers 4   # replay logs of every active format -> data/battle_logs/<format>/*.parquet (one file per 4,000 replays) -> data/vgc_data/<format>.parquet
# without --all-replays: only open-team-sheet battles without Zoroark (VGC-Bench's selection; needs `pip install poke-env`); use another --logs and --out for it, the two selections must not mix

# parse: the replay id becomes battle_id
python parser/runner.py --data-dir data/vgc_data --out-dir data/output --workers 4 --id-col id
python parser/runner.py --data-dir data/vgc_data --out-dir data/output --workers 4 --id-col id --resume   # continue after a crash
python parser/runner.py --help                        # all options (--chunk-rows, --batch, --limit-rows, --dry-run ...)
```

Memory stays flat: logs are read in chunks (`--chunk-rows`) and only a few tasks are in flight. Each source file is written to `data/output/parts/<file>/` and marked `_DONE`, so a crash only loses the file being processed; when all files are done the parts are merged into one `<table>.parquet` per table (the `parts/` folder can then be deleted, but the pipeline command and `--resume` need it to skip finished files). A full run (3.6M battles) takes under an hour on the author's machine.

### 6. Load Parquet into MySQL

The target tables must exist (`schema.sql` lists their columns). Run `migrations/001_add_species_columns.sql` and `003_add_username_to_event_tables.sql` once on the empty tables, then:

```bash
python -m python.database.to_sql --output-dir data/output --dry-run   # plan only
python -m python.database.to_sql --output-dir data/output             # load every table found
python -m python.database.to_sql --output-dir data/output --tables battle_team_slot --resume   # continue after an interruption
```

The loader checks that Parquet and table columns match, refuses to load into a non-empty table (so a repeated run cannot duplicate rows) and commits one row group at a time. `--resume` continues from the first row group not yet loaded and refuses when the table is not a clean prefix. Other options: `--tables`, `--batch-size`, `--truncate`, `--allow-non-empty`.

### 7. Data-quality tools

Showdown names differ from PokéAPI names (`Indeedee-F`, `Tornadus`, ...). The mapper links them using exact matches and an explicit override file; forms it cannot place are never merged into another form.

```bash
python -m python.data_quality.pokemon_name_mapping --team-slot data/output/battle_team_slot.parquet \
       --species-dir data/output --to-mysql               # report in data/mapping/, writes showdown_pokemon_map
python -m python.data_quality.validate_v2_output --out-dir data/output
python -m python.data_quality.check_battle_ids            # replay ids vs log hashes in the raw crawl
python -m python.data_quality.count_showteam             # replays with |showteam| (declared team sheets) by tier (#98)
```

Fix unmatched names by adding rows (`showdown_name,pokemon`) to `python/data_quality/showdown_overrides.csv`. Fan-made (CAP) Pokémon are listed in `showdown_non_canonical.csv` and ignored.

How forms are treated (`form_status` in `showdown_pokemon_map`):

| Status | Meaning |
|---|---|
| `known` | exact form found in the master data |
| `masked` | Showdown hides the form at team preview (`Urshifu-*`): species only; the real form is read from the battle when the Pokémon entered the field |
| `unlisted` | form missing from the master data (`Arceus-Fire`, `Ogerpon-Wellspring-Tera`): species only |

### 8. Aggregates

Run `migrations/002_vgc_battles.sql` for the scope table, then (each command reads the parser output and writes Parquet + CSV to `data/aggregates/`; add `--to-mysql` to also write indexed MySQL tables):

```bash
python -m python.analytics.pokemon_usage --output-dir data/output --show gen9vgc2025regi    # usage, win rate, sent-out, leads, rating bands
python -m python.analytics.tera_stats --output-dir data/output                              # Tera rate, Tera types, win rate with / without Tera
python -m python.analytics.set_stats --output-dir data/output                               # common set (#58): abilities and moves revealed per species, n and share of sent-out appearances
python -m python.analytics.partner_stats --output-dir data/output --partners Incineroar      # teammate co-occurrence and lift
python -m python.analytics.usage_trend --output-dir data/output --species Incineroar         # monthly usage per regulation
python -m python.analytics.matchup_stats --output-dir data/output --species Incineroar       # team-level matchups (A's team vs B's team)
python -m python.analytics.duo_stats --output-dir data/output                               # on-field duos (#69): player-battles per pair and turns together; duos with n >= 100 per minimum turns T
python -m python.analytics.duo_stats --output-dir data/output --matchups                    # candidate x opposing on-field duo (T = 2): win rate vs log5 expectation, n >= 100 -> duo_matchup_stats.parquet
python -m python.recommendation.duo_evaluation --output-dir data/output --split validation --tune   # duo counter (#69): tune w_type / shrink_n on validation -> duo_weights.json
python -m python.recommendation.duo_evaluation --output-dir data/output --split test              # duo counter vs type-only, popularity, hybrid: Hit@5 / MRR per regulation x band
python -m python.analytics.eda_report --agg data/aggregates --out documents                      # EDA findings and charts -> documents/EDA_FINDINGS.md
python -m python.analytics.dim_tables --output-dir data/output                               # regulation / rating band / month / species dimensions
```

Recommender usage component (#50; writes `recommendation_usage_component.parquet` and prints rows and `n` per regulation × rating band):

```bash
python -m python.recommendation.components --output-dir data/output --out data/aggregates
```

Recommender evaluation, baselines and hybrid (#51-#53): temporal split by week within each regulation (train 70% / validation / test 15% of the battles), identical teams of one player counted once, leave-one-out Hit@10 and MRR per regulation × rating band with the test size; cells under 100 test teams are listed as skipped. Three baselines, each trained on the train weeks only, are scored on the same queries and shown side by side: popularity (usage in the regulation and band), lift (sum of the species-level co-occurrence lift with the chosen members; pairs on fewer than 100 teams never contribute; lift is not synergy) and Word2Vec (similarity to the chosen members, one model per regulation trained on the kept train teams with `train_word2vec`; a baseline, not a validated recommender). The hybrid v1 (#53, `python.recommendation.scorer`) is scored next to them with the same code as `recommend(team, regulation, band, k)`: usage + lift with the chosen members (pairs on fewer than 100 teams ignored) + meta matchup (usage-weighted win rate against the log5 expectation versus the 20 most-used species, pairs on fewer than 100 battles left out and listed as missing, never counted as 0; low coverage flagged) + gaps (#54: rule-based role gap and type-weakness cover in [0, 1] from `calc_master.json`, `--calc-master`, default `web/public/data/calc_master.json`; moves from the learnset of the regulation's version group only; see [`Metrics.md`](Metrics.md)), with weights chosen by grid search on the validation split (#55, `python.recommendation.tuning`: w_usage = 1, 150 sets of lift / matchup / gaps weights, objective = MRR of the band-`all` validation queries pooled over regulations, at most 3,000 validation teams per regulation) and frozen in `python/recommendation/hybrid_weights.json` (versioned by a content hash); a test run refuses the hybrid without that file, or with one tuned on other split fractions, unless `--placeholder-weights` is passed. The report leads with Champions Reg M-A, names the regulations the weights were not tuned on (no validation team) and states per regulation whether the hybrid beats popularity on Hit@10 and MRR and adds a secondary, correlational table: win rate of the test player-battles whose hidden member the hybrid ranks in its top 10, against the band baseline. Cached hybrid ranks are recomputed when the weights or the calc_master content change. Each step is cached in `--work` and reused on the next run (`--fresh` starts again; a work dir from before #52 asks for it); `--scorers` picks a subset. Writes `evaluation_baselines.md` and `.csv` (one row per scorer × regulation × band) there:

```bash
python -m python.recommendation.evaluation --output-dir data/output --work data/aggregates/evaluation --split validation --tune   # writes python/recommendation/hybrid_weights.json
python -m python.recommendation.evaluation --output-dir data/output --work data/aggregates/evaluation --report documents/recommendation_evaluation.md   # the single test run
```

Final report: [`documents/recommendation_evaluation.md`](documents/recommendation_evaluation.md) (generated; population, regulation, band and `n` in every table).

`pokemon_usage` must run before `tera_stats` and `set_stats` (they read its output for the denominators). Each script prints sanity checks before the results (average team size close to 6, win rate over all slots close to 50%, at most 4 Pokémon sent out per team, pairs per team close to 15) and the figures are cross-checked between modules.

| Table | Grain |
|---|---|
| `pokemon_usage_stats`, `regulation_totals` | regulation × rating band × species × form |
| `pokemon_tera_summary`, `pokemon_tera_types` | regulation × rating band × species (× Tera type) |
| `pokemon_set_stats` | regulation × rating band × species × kind (ability / move) × name |
| `pokemon_partner_stats` | regulation × rating band × species pair |
| `pokemon_usage_monthly`, `regulation_monthly_totals` | regulation × month × rating band × species |
| `pokemon_matchup_stats` | regulation × rating band × ordered species pair |
| `dim_regulation`, `dim_rating_band`, `dim_month`, `dim_species` | labels and sort orders for the BI layer |

Rating bands are per player (`below_1200`, `1200_1399`, `1400_1499`, `1500_plus`, `unknown`, plus `all`). Months far below the busiest month of a regulation are flagged `tail` (the format is ending, a different population) and excluded from charts. [`Metrics.md`](Metrics.md) has the exact definitions.

Example (author's data, Regulation I 2025, 991,234 player-battles; usage = share of teams containing the species):

| Species | Teams | Usage | Win rate |
|---|---:|---:|---:|
| Calyrex | 484,021 | 48.8% | 51.3% |
| Incineroar | 355,342 | 35.8% | 50.1% |
| Miraidon | 311,631 | 31.4% | 51.0% |
| Urshifu | 287,064 | 29.0% | 51.0% |

Win rates this close to 50% are expected for a large ladder population; always read them with the sample size and interval stored in the table, and within a rating band compare with the band's own baseline (`win_rate_delta`), because the opponents of a high-rated player are on average lower rated.

### 9. Web app (static site on GitHub Pages)

The browser UI (ADR-013) is a static Vite + TypeScript app in `web/`. It never queries MySQL: a Python export turns the aggregates into small JSON files, and the browser only displays them.

```bash
python -m python.analytics.export_web --agg data/aggregates --out web/public/data   # needs pokemon_usage (and partner_stats / matchup_stats for the species view and the recommendation dataset) first
python -m python.crawl_data.data_poke_move --version-group champions                          # once per game (and scarlet-violet, the default)
python -m python.analytics.calc_master --master data/raw --data web/public/data --out web/public/data/calc_master.json   # damage calc game data
python -m python.analytics.export_duo_counters --agg data/aggregates --out web/public/data   # duo counters (#69): top-20 on-field duos per regulation x band and their ranked counters (needs duo_stats --matchups, calc_master, duo_weights.json)
python -m python.analytics.smogon_spreads   # common spreads (#101): Smogon usage stats, cutoff 1760, top 5 per species; Champions Reg M-C (2026-10) + every Reg G month added up
python -m python.analytics.refresh          # Smogon usage (#204, #208): every month of every regulation, cutoff 1500; only months not there yet are downloaded, into web/public/data/smogon_usage/ and the manifest; run after export_web
cd web
npm ci
npm test          # Vitest: loader and selectors
npm run lint      # ESLint
npm run dev       # local preview at http://localhost:5173
npm run build     # typecheck + production build -> web/dist
npm run check:bundle   # gzip JS budget per page (light pages 90 KB, calc / speed / compare 130 KB, team 135 KB), no Python engine on light pages
npm run e2e       # Playwright (#180): every page under the Pages base path, no console error, light pages without Pyodide, main journeys
npm run perf      # performance baseline and targets (#182, web/PERFORMANCE.md); not part of CI
npm run smoke:live  # smoke test of the deployed site (#184); runs after each Pages deployment; LIVE_URL=… for another site
```

The export applies the metric rules so the browser cannot break them: rows are per form (forms of a species are never summed; forms hidden at team preview and never sent out, or missing from the master data, get their own labelled row, see [`METRICS.md`](METRICS.md)), forms with `n < 100` player-battles are dropped, win rates are given against the selected band's own baseline (`win_rate_delta`) with a 95% Wilson interval, each rating band (and `all`) is a separate file that is never summed, and only allow-listed columns are written. Usernames, replay / battle ids and player-level columns make the export fail. For a selected species, `partners/` and `matchups/` files (one per regulation × band, species level) hold its most frequent team partners with co-occurrence lift (lift is co-occurrence, not synergy) and its team-level matchups furthest below / above the log5 expectation (`win_rate_vs_expected`; teams, not the Pokémon on the field); pairs with `n < 100` are dropped and the page links a species view as `?reg=&band=&sp=<species_id>`. The same view charts the species' monthly team usage from `trend/` (month = replay upload month; points with `n < 100` teams are gaps; months below 5% of the regulation's busiest month are flagged `tail` in the file, left out of the chart and named under it) and shows its Tera rate and Tera type split from `tera/` (win rates with and without Tera are shown with a note that they are not comparable: survivorship). Monthly and Tera win rates are given against the band baseline (`win_rate_delta`; per month for the trend). On a rating band the page notes the share of player-battles without a rating, which no rating band contains (`unrated_share` in the manifest). The team usage table shows 15 rows per page; the page is kept in the URL (`p=`). Regulations are shown by their `dim_regulation` label (written into the manifest by the export; run `dim_tables` first, otherwise the export applies the same mapping). It also writes `species_forms.json`: one row per exported form with its PokéAPI `poke_id`, typing (`type_1`, `type_2`) and six base stats, joined on `poke_id` from the master CSVs in `--master` (default `data/raw`: `stats_raw.csv`, `pokemon_type_raw.csv`, `data_type.csv`); rows without a form (`unobserved`, `species_only`) get no typing or stats, and the table shows them as unknown (“—”). The team usage table shows each form's typing and base stat total (hover for the six stats). The export also prints the regulations, bands, row counts per `form_basis` and file sizes (`manifest.json` records them too). A second page, `insights.html`, shows four findings on Reg F 2026 (rating-band shift, lift vs win rate, Tera, popularity vs win rate). A fifth section (#69) lists, for any regulation and rating band, the 20 most frequent opposing on-field duos with their five best-scoring counters from `duo_counters/` (`export_duo_counters`): win rate against the log5 expectation with n and the band the row comes from (a high band falls back to 1400+ pooled, then all players; never summed), forms without Showdown data filling the top by type matchup only (base typing) and flagged, with the type matchup when the form Terastallizes into its most used Tera type shown beside it (#104; species level, all players, with its n ≥ 100, or the only Tera type the game allows for Ogerpon's masks and Terapagos; never ranked); the team builder's “Against the meta duos” panel counts, per saved member (exact form), the duos where it would rank in that top five among the other species' candidates. Both state that on held-out weeks this ranking did worse than popularity, so it is shown as information. Its figures and charts are computed in the browser from the same exported files (`web/src/insights.ts`), except species-level figures the export cannot reproduce (rank correlations, the Tera range and median, the Urshifu shift), which are quoted from [`documents/EDA_FINDINGS.md`](documents/EDA_FINDINGS.md) and marked “EDA”; each finding states its population, band, n and baseline and links to the Meta Overview view that reproduces it. The same duo counter view has its own light page, `duos.html` (Tools → Duo counters, #136): regulation and rating-band pickers (changing the regulation resets the band to `all`), the same files, ranking helpers and method notes, no Python engine. The view is kept in the URL, `duos.html?reg=<regulation id>&band=<rating band id>` (`band` defaults to `all`; without parameters the page opens the default view): each pick adds a browser history entry, so Back returns to the previous view, and a link naming a regulation the data does not have opens the default view, one naming a band the regulation does not have opens that regulation's band `all` (as the Meta Overview), each with a notice naming the ignored value. A third page, `calc.html`, is a level-50 damage calculator (ADR-014): it runs the project's Python engine in the browser with Pyodide 0.26.4, loaded from jsDelivr on that page only (first visit ≈ 5.6 MB transferred, ≈ 13.8 MB uncompressed: `pyodide.asm.wasm`, `python_stdlib.zip`, `pyodide.asm.js`, lock file; cached afterwards). The page bundles the engine files from `python/calculations/` as text and calls one façade, `calc_facade.calculate_json` (JSON in / out, standard library only, no pandas); pytest checks the façade against the existing engine and that the bundled file list matches its imports. Its game data, `calc_master.json`, is written by `python.analytics.calc_master` from the PokéAPI CSVs, limited to the forms of `species_forms.json` and to the damaging moves of their learnsets (schema 4, #103: moves without a base power, such as Low Kick, Heavy Slam, Seismic Toss or Super Fang, are kept with `power: null` and `fixed_damage` for the type-only consumers, team gaps, duo type matchup and the team builder's move lists; the calculator does not list them and its engine refuses them). Schema 5 (#97) adds the Mega forms: team preview names the base form, so no Mega is in the team usage; for a regulation of a game with Mega Evolution (Champions) the export adds PokéAPI's Mega forms of the species it lists (`mega_forms`, forms with `mega: true`: own typing, base stats, abilities such as Mega Floette's Fairy Aura, and Champions learnset). The calculator lists them; the team builder, its analysis and suggestions never do (a team holds the base form and its Mega Stone). Schema 7 (#131): for a regulation whose allowed Megas the project lists (`regulation_sources.MEGA_RULES`; Champions Reg M-A: the 59 Megas of Pokémon Showdown's format data for that format, so not Mega Raichu X / Y or the Mega-Z forms PokéAPI lists), only those are exported, and `mega_forms_source` names the source; another Mega Evolution regulation lists every Mega of its species with `mega_forms_source: null`, and the calculator says the Megas are not checked. Mega Stones are items: the item lists are not filtered per regulation, so a Stone of a Mega the regulation does not allow (e.g. Blazikenite in Reg M-A) can still be picked. Schema 6 (#119) names in each learnset the status moves that set a weather or a terrain (`field_moves`), for the duo type matchup's setter check; the pages do not use them. A form without ability rows or without learnset rows (e.g. a Mega form has no Scarlet / Violet learnset) uses that part of its species' default form (`borrowed_from`, shown on the page), and a form without any learnset lists every exported move. A one-line caveat and the rules source with the data month are always visible; what the engine does and does not model is listed on `method.html#damage-calc`, reached through an ⓘ (#214). “⇄ Swap attacker and defender” (#173) moves each Pokémon with its set and its own conditions (stat stages, burn, Tera type, screens); the new attacker uses the move it last attacked with, else its first damaging move; weather and the other conditions stay, and swapping twice returns to the starting state. A fourth page, `team.html`, is a team builder (#17), separate from the calculator: building and saving teams loads only `calc_master.json`; Pyodide is downloaded only when the visitor presses “Analyse and suggest”, once for the team analysis (#19) and the suggestions (#169); the page is React since #170. A team has up to six Pokémon (form, ability, held item, Tera type, nature, EVs / IVs, up to four damaging moves; the Tera type is stored and exported, the damage engine does not model it); the item clause applies (no two Pokémon hold the same item: such a team cannot be saved or shared, any number may hold none). Items are PokéAPI's holdable battle items (`items` in `calc_master.json`, schema 2: held-item, choice, type-boost, plate, mega-stone and species categories plus berries); which items a regulation allows is not checked. Named teams are saved in the browser's `localStorage` (no account, no server; the page keeps working when storage is blocked) and a team can be shared as a link: a versioned, compact encoding in the URL fragment (`#team=<version>.<length>.<base64url>`), so it is never sent to a server. Links of format 1 (made before Tera types were stored) are refused with a message asking for a new link; teams saved before then (`vgc-teams-v1`) are still listed, without a Tera type, and the next save writes `vgc-teams-v2`. Other pages link with two query contracts (#171, `web/src/app/links.ts`, tested): `team.html?add=<poke_id>` adds that form (PokéAPI `poke_id`, as in `calc_master.json` and the usage rows) to the team shown, once (the parameter leaves the address bar, so a reload adds nothing; a full team or an unknown form gets a message), and `calc.html?attacker=<poke_id>` / `?defender=<poke_id>` opens that form with the default set, switching to a regulation that lists it. The Meta Overview detail links an opened row of a known form to both (a form-unknown row gets no guessed form); each team member and suggestion links to its species in the Meta Overview detail (`./?reg=&band=&sp=<species_id>#detail`), naming the regulation and band. Opening a link shows the team as unsaved and never changes the saved teams until Save is pressed; truncated, damaged or other-version links are refused with a message, and Pokémon, moves, abilities or natures missing from the current game data are dropped or reset with a note. Each member links to the calculator as attacker or defender (`calc.html#attacker=…`), and each calculator side can be filled from a saved team (`web/src/team.ts`, tested with Vitest). “Showdown paste” copies the team as Pokémon Showdown teambuilder text (export only, `web/src/showdown.ts`): form names come from the parser's `python/data_quality/showdown_overrides.csv`, so each name maps back to the same form; item, ability and move names are title-cased slugs plus a table of Showdown spellings (`SPELLED`; any other spelling should still import, since Showdown matches names by id: inferred, not tried); a chosen Tera type is written as `Tera Type:`. The share link and paste shown are hidden as soon as the team is edited. The team analysis calls the same façade (`calc_facade.team_summary_json`) and follows every edit: speed tiers (level-50 Speed with Choice Scarf ×1.5 / Iron Ball ×0.5; no Tailwind, Trick Room or speed abilities), a stat-based role per member (`role_label` thresholds on level-50 stats, not observed usage), a weakness / resistance table for every attacking type (type chart plus the member's defensive ability; no Tera or weather) and a synergy score = (resisted + immune) − weak counted over that table, a simple tally rather than a validated measure. Threats are not shown (they need meta data). “Suggestions for the next slot” (#56) ranks 10 candidates for the team shown with the hybrid scorer (`python/recommendation/scorer.py`, the code the evaluator scores) through `recommend_facade.recommend_json` in the same Pyodide engine (the one “Analyse and suggest” load), then re-ranked on every edit. Regulation and rating band pickers default to the newest regulation and `all`; each candidate shows its usage, lift with the chosen members and meta matchup contributions with `n`, missing matchup pairs named and low coverage flagged; candidates and pairs with `n < 100` are hidden; the snapshot date and population are stated; “Add to team” adds the form in one click (a form-unknown candidate adds its species' default form, flagged). With a full team (#57), the panel also asks `recommend_facade.suggest_swaps_json` for member swaps: each member is dropped in turn, the other members are completed with the same scorer (so the species clause holds against them), and a swap is shown only when the best other candidate scores more than the threshold above the member (`SWAP_THRESHOLD` = 0.05, a placeholder, not tuned), with the component table of both the member out and the candidate in; otherwise “No swap suggested”. Members with no score in the regulation and band (`n < 100` appearances, not seen, or a repeated species) are never swapped out and are named. No separate metric: the completion is the one the leave-one-out evaluation already measures. Each suggestion (and a swap's candidate in) has a collapsible “Common set: observed usage, not a recommendation” (#58): its Tera types (share of its Tera events), abilities and top 8 moves (share of its sent-out appearances), each with `n`, items with `n < 100` hidden, species level (all forms together); only what was revealed in battle counts (a move never used is not seen; the parser keeps no `[from]` tag, so an ability copied by Trace or a move called by another move counts for the Pokémon that showed it; a disguised Zoroark's moves count for Zoroark once its Illusion breaks). The panel states that held items are not part of this set (the parser records the items revealed in replays, #67, but the recommendation export does not include them) and that EV / IV spreads cannot be seen in replays (#139). The data is `recommendation/<regulation>__<band>.json` from `export_web` (manifest schema 8; `sets` from `pokemon_set_stats` and `pokemon_tera_types`, empty when neither was built): members with `n ≥ 100`, the top-20 species totals (hidden forms counted, and kept even below 100 appearances as an opponent weight, never shown as a metric, so the export ranks, scores and reports coverage exactly like the scorer on the full tables, which pytest checks), lift pairs and meta matchups with `n ≥ 100`, and the frozen weights with their `weights_version` (`export_web --weights`, default `python/recommendation/hybrid_weights.json`; `placeholder` without it; the page names the version and does not apply the gaps weight); the export fails when a regulation has no learnset version group or no row in `pokemon_partner_stats` / `pokemon_matchup_stats`. Performance spike (#56): the scorer adds about 11 KB of Python source to the bundle of the pages that load the engine (team and calc); in Node with Pyodide 0.26.4, importing it takes about 60 ms, indexing a 325 KiB synthetic dataset (300 candidates, 15k lift pairs) about 55 ms and each ranking about 3 ms, so the scorer stays in Python (no TypeScript port, no parity test). A sixth page, `pokemon.html` (Tools → Pokémon explorer, #175), is a light page (no Python engine): search one form and read its typing, base stats, abilities and the damaging moves of the picked regulation's game, from `calc_master.json` (PokéAPI mechanics, labelled as such); forms are never merged (a Mega is its own entry, with no team link). The view is in the URL, `pokemon.html?form=<poke_id>&reg=<regulation>&band=<band>`; an unknown form gets a message; it links the form to the calc and the team builder (`?attacker=` / `?add=`). Under the mechanics, “Observed in battles” (#176) shows the form's own team usage row of the regulation and one rating band (population, player-battles, band baseline, n, usage, win rate with its 95% CI and gap to the band baseline, lead rate), the same figures as the Meta Overview table; rows of other forms of the species are listed apart, never added; a form under n = 100 gets a message naming the threshold; teammates, matchups, Tera and the trend stay a link to the Meta Overview detail. A seventh page, `speed.html` (Tools → Speed analyzer, #177, ADR-025), compares one set's level-50 Speed (nature, Speed EVs / IVs, Choice Scarf ×1.5, Iron Ball ×0.5) with every Pokémon the calc lists for a regulation, under four named spreads (max, 252 neutral, no Speed EVs, min for Trick Room; no item for the others): what it outspeeds, ties and is outsped by. Every Speed comes from `python/calculations/speed_facade.py` (speed_calc) through Pyodide, downloaded only when the visitor clicks “Compare Speed”; Tailwind, Trick Room, paralysis, stat stages and Speed abilities are named as not modelled. An eighth page, `compare.html` (Tools → Team comparison, #178), puts two teams side by side (a team saved in this browser or a share link, opened as the team builder opens it; saved teams are only read): a row per calculated property (size, fastest / slowest level-50 Speed, roles, types 3+ members are weak to, synergy score), then each team's full analysis, the same component and engine request as the team builder. No predicted winner or win probability; the engine is downloaded only on “Compare teams”. Commit `web/public/data/` to publish a new snapshot: GitHub Actions runs the tests and the build on every pull request and deploys `web/` to GitHub Pages on `main` (repository setting: Pages → Source → GitHub Actions).


#### Data update job

`.github/workflows/data-update.yml` (#205) runs `python.analytics.refresh` on the 5th of each month, or by hand (Actions → Data update → Run workflow). New Smogon usage months, changed rules and proposed regulations go into a pull request from the branch `data-update`, with the change report as its text; nothing new opens nothing. It never pushes to `main`. While that pull request is open, a later run updates it, and stops if somebody else has committed to the branch.

Rules and new regulations (#210) are read from Pokémon Showdown's current format data:

- **Changed rules** update `regulation_rules/<regulation>.json` and the `regulations[]` of `calc_master.json`, rebuilt from the forms and items already in that file; the report lists what was added and removed. The Method page's table of rule commits (`web/src/app/pages/method/regulation-rules.json`) follows. A regulation Showdown has removed keeps its rule file.
- **"needs local PokéAPI refresh"**: the rules newly allow a Pokémon, Mega or item that `calc_master.json` lacks, so nothing of that regulation is written. The flag is kept in `python/analytics/regulation_flags.json`. To resolve it, crawl PokéAPI if the name is new there (the crawls skip ids already in `<out>_progress.csv`, even those that had no rows then: crawl into another `--out` to read them again), then run `data_regulation_rules --regulation <id> --commit <sha>` and `calc_master` locally (after a crawl also `python -m python.analytics.smogon_usage --write-names`); the next run removes the flag.
- **A new VGC format** is added to `regulations.json` with `"active": false`: its replays are not crawled. Check its game, label and Smogon format before merging. To put it on the site, set it active, then run `data_regulation_rules`, `data_showdown_learnsets` (Champions) and `calc_master --rules-table web/src/app/pages/method/regulation-rules.json`.

It needs one repository secret, `DATA_BOT_TOKEN`: a fine-grained personal access token limited to this repository, with **Contents** and **Pull requests** set to read and write (GitHub → Settings → Developer settings → Fine-grained tokens; then repository Settings → Secrets and variables → Actions). A pull request made with the built-in `GITHUB_TOKEN` would not start CI. Renew the token before it expires. GitHub turns off scheduled workflows of a public repository after 60 days without activity.

## Testing

```bash
pytest
```

The suite needs neither MySQL nor network access:

- stat and Nature formulas against reference Level 50 values
- type chart and ability interactions (immunities, resistances, Scrappy, Mold Breaker, `-ate` and Normalize)
- damage, STAB and KO probability, with the damage roll fixed so tests are repeatable
- team defensive / offensive coverage, role labelling and team validation (duplicate Pokémon / items, illegal moves)
- the battle-log parser on synthetic logs (nicknames, hidden forms, Mega Evolution, repeated `|player|` lines, turn-0 replacements) and the batch runner (serial vs parallel, replay ids, source metadata)
- the Parquet → MySQL loader (against SQLite, including `--resume`), the name mapper, every aggregate (usage, Tera, partners, trend, dimensions) and the indexed table writer
- the web export (rows with `n < 100` dropped, bands never summed, forbidden columns fail the export) and the calculator façade (same results as the engine, JSON in / out, no pandas on the browser path)

The web app has its own tests (`cd web && npm test`: data loader and selectors, team codec and storage, insights, Showdown paste, team analysis). CI runs pytest, ESLint, Vitest, the production build, the bundle budget and the Playwright journeys on every pull request and deploys `web/` to GitHub Pages on `main`. The header (navigation, Tools menu, light / dark button kept in `localStorage` key `vgc-theme`) and the footer of every page are one React component (`web/src/app/shell/`, UI redesign #128). Every page is a React page (`web/src/app/pages/`): Meta Overview, Insights, Duo counters, the Damage Calculator, the Team Builder, the Pokémon explorer, the Speed analyzer, the Team comparison and Method & data (#212). The method page lists the Showdown commit each regulation's rules were read from; a unit test fails when that list differs from `calc_master.json`, so update `RULES` in `web/src/app/pages/method/MethodPage.tsx` after a rules refresh.

## Known limitations

These are tracked openly rather than hidden:

- **Damage calculator** does not model terrain, statuses other than burn, or item and ability damage modifiers beyond a first batch yet. That batch (#66) is the most used damage items and abilities of Champions Reg M-A in Smogon's usage stats (2026-05, all ratings): seven type-boosting items, seven resist berries (all seventeen and Chilan Berry, on any Normal move, since #120), Technician, Fairy Aura, -ate abilities / Normalize and Multiscale, next to Guts and Adaptability. Multiscale assumes the defender is at full HP and a berry is assumed uneaten; Fairy Aura counts the attacker's and the defender's ability only (no allies, no Aura Break); Mega Floette has it (#97). Focus Sash (#94) is read from the defender's item: at full HP (assumed) a hit that would KO leaves 1 HP, so the OHKO chance is 0 and the page names the share of rolls it stops; the rolls match @smogon/calc 0.10.0, whose KO text ignores the sash, and the rule follows Pokémon Showdown's item code (Mold Breaker does not break an item). A multi-hit move breaks it (the first hit leaves 1 HP, the next KOs); Klutz / Magic Room / Embargo and a sash already used are not modelled. Multi-hit moves (#94) take their hit range from PokéAPI's move_meta (min / max hits), with the four Gen 9 moves PokéAPI lacks (Population Bomb, Tachyon Cutter, Triple Dive, Twin Beam) from @smogon/calc's move data; the visitor picks the hits (Auto: the fixed count, 3 for 2–5 hits, 5 with Skill Link, the most for Triple Axel / Triple Kick / Population Bomb). The damage range adds up the same roll on every hit, as @smogon/calc does, while the KO chances count every combination of the hits' own rolls. Loaded Dice, Parental Bond, Beat Up, Dragon Darts hitting two targets, Scale Shot's stat changes and misses are not modelled. Tough Claws (×1.3 on contact moves), Mega Launcher and Sharpness (×1.5 on pulse / slicing moves) (#95) read the move's flags from a list taken from @smogon/calc 0.10.0's Gen 9 move data (PokéAPI has no move flags), matched to PokéAPI move names; Alluring Voice is left out of contact moves, as in Pokémon Showdown's move data (@smogon/calc marks it). Protective Pads, Punching Glove and Long Reach removing contact, Strong Jaw, Iron Fist and Punk Rock are not modelled. Mold Breaker beyond Multiscale and a defender's Unaware (#91) is not modelled (nor Ability Shield / Full Metal Body stopping it); Teravolt / Turboblaze count as Mold Breaker everywhere it is modelled (#97, as @smogon/calc). Tera changes the attacker's STAB only: the defender's Tera type, Tera Blast, Stellar, the 60-power floor for weak Tera-type moves and Protean / Libero STAB are not modelled. Wind Rider's immunity to wind moves is not modelled either (it needs a list of wind moves). A defender's Air Balloon makes it immune to Ground moves and an Iron Ball lets Ground moves hit a Flying or Levitate holder (#119, `type_calc`, as @smogon/calc; an item, so Mold Breaker does not change it; the balloon is assumed unpopped); a defender's Ring Target makes its type immunities neutral (×1; Levitate and other ability immunities stay, #120). The spread-move reduction (×0.75) is a box the visitor ticks; the page does not check the move's targets or how many Pokémon are in range. A critical hit (×1.5) is also a box: the crit chance is not computed, Battle Armor / Shell Armor do not block it. Screens on the defender's side (Reflect, Light Screen, Aurora Veil) are boxes, with a Singles box (×0.5 instead of ×0.67); a critical hit ignores them and Aurora Veil does not stack with Reflect / Light Screen, but Infiltrator, screen-breaking moves (Brick Break, Psychic Fangs) and the turns left are not modelled. Weather is a picker (none / sun / rain / snow / sand): sun / rain change Fire and Water moves, snow / sand give an Ice-type defender Def ×1.5 / a Rock-type defender SpD ×1.5 after its stage; Snow Warning / Sand Stream, like Drought / Drizzle, are not read (pick the weather). Cloud Nine / Air Lock, Utility Umbrella, Hydro Steam, Weather Ball, weather abilities (Chlorophyll, Protosynthesis, Sand Force...), weather chip damage, the defender's Tera type and primal weather are not modelled. Stat stages are pickers (attacker Atk / SpA / Def, defender Def / SpD / Atk), the final stage; a critical hit ignores the attacking stat's drops and the defender's boosts. #91: Foul Play uses the defender's Atk and Atk stage, Body Press the attacker's Def and Def stage; a defender's Unaware ignores the attacking stat's stage (Foul Play's too, as @smogon/calc 0.10.0; Mold Breaker ignores it), an attacker's Unaware the defender's defence stage; the result line names each stage a critical hit or Unaware ignored. Intimidate, Simple, Contrary and other stage-changing effects are not applied (the visitor sets the final stage); Sacred Sword / Darkest Lariat ignoring the defence stage, Psyshock / Psystrike (special against Def), Shell Side Arm, Photon Geyser and Hustle are not modelled. Burn is a box for the attacker: Guts and Facade react to it (Atk ×1.5 / power ×2, not halved) but not to paralysis or poison, which are not modelled.
- **Replay data is a frozen snapshot** (2026-12-27): a new one means re-running the export and committing `web/public/data/`. Only Smogon usage and the legality rules have a monthly job, and its pull request is reviewed by hand (see Data update job).
- **Calculator / team game data.** The calculator lists the Pokémon of the selected regulation with its game's learnsets (Scarlet / Violet or Champions). Where PokéAPI has no learnset for a form in that game, the page shows the default form's, then (Champions) Pokémon Showdown's (#231), then one from the other game, and says which. PokéAPI's Champions learnsets match Reg M-A: for about 40 Pokémon in Reg M-C, Showdown lists moves they lack (mostly Slash and Play Rough), and those are not shown. Both pages list only the Pokémon, Mega forms and items the selected regulation allows (`python/analytics/regulation_rules/`, from Pokémon Showdown's format data, #147); a regulation without a rule file is not checked, and the page says so. Champions Reg M-D (#232) has rules but no replay or Smogon data yet: its item and move lists are in the usual order and no page shows usage for it. The rules are Showdown's, not the official documents; limits per team (one or two restricted Pokémon) are not checked. A team member the selected regulation does not allow stays in the team and is named. Abilities are not split per game. Team analysis has no Tera, weather, Tailwind or Trick Room, and its synergy score is a simple tally, not a validated measure.
- **Share links** carry the whole team in the URL fragment: a link from another link version is refused, not converted.
- **Player table.** `players` has one row per player-battle; a deduplicated players table does not exist yet, so per-player statistics are not available.
- **Forms.** Nine species are masked at team preview; their form is known only for Pokémon that entered the field, and the rest stay `unobserved`. Form-level statistics for them use the sent-out population. See [`Metrics.md`](Metrics.md).
- **Ratings.** `rating_before` is `NULL` for part of the data; rating-filtered metrics must report the excluded share.
- **Attribution.** Attacker attribution for damage / KO events is heuristic.
- **Sample.** Public Showdown replays are a self-selected sample of ladder games, not tournament play, and games of a best-of-three set are not independent.
- **Aggregates.** Matchups are team-level (the species' team against the opposing team), not on-field. Win rates with and without Tera are not comparable (a Pokémon must be alive to Terastallize), lift is co-occurrence not synergy, and the month is the upload month of the replay.
- **Illusion.** The log shows Zoroark's disguise until it breaks. When it breaks, the parser re-attributes the whole disguised stint (sent out, lead, moves, damage, Tera...) to Zoroark; a disguise that never breaks stays recorded as the impersonated Pokémon.
- **Recommendation.** The hybrid's weights are tuned on one validation split of one snapshot (re-tune after a data refresh); its role / type-weakness gaps component is a rule-based heuristic (stat-threshold roles, no spreads, Tera or weather) and is not in the web panel yet (the panel's dataset carries no mechanics); its suggestions follow usage, co-occurrence (lift is not synergy) and team-level matchups (correlational). Word2Vec (128 dimensions, skip-gram, `min_count=100`) is a baseline, not a validated recommender.

## Roadmap

**v1.0 (released):** static web app on GitHub Pages ([#9](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/9)): Meta Overview, Insights, Damage Calculator running the Python engine in the browser via Pyodide ([#16](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/16)), Team Builder with team save, share link, team analysis and Showdown paste.

**v2.0 (redesign, [#128](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/128)):** the web app in React + Tailwind with a shared header, light / dark theme and four new pages (Duo counters, Pokémon Explorer, Speed Analyzer, Team Comparison); release notes, live smoke test and rollback in [`web/RELEASE.md`](web/RELEASE.md), v1.0 parity in [`web/PARITY.md`](web/PARITY.md).

**v1.1**

1. Crawl hardening: retried, resumable PokéAPI crawls with failure files ([#44](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/44), done).
2. Team Builder follow-ups: Showdown paste and share-link limitations ([#41](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/41)).
3. Learnsets per regulation, Champions included, for the calculator (regulation picker) and the team builder ([#37](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/37)).

**v2.0:** recommendation (team completion and member swap) on the web app, **evaluated on hold-out battles** against popularity, lift and Word2Vec baselines before any claim is made ([#46](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/46)).

**Stretch:** damage-calculator mechanics in game-rule order, one per change with tests: spread moves, critical hits, weather, burn, Tera STAB, stat stages, top items and abilities, stage-related abilities and moves ([#59](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/59), done; each checked against @smogon/calc 0.10.0, limits under Known limitations). Duo type matchup factors, each opt-in with tests: Tera, variable-type moves, weather / terrain from the duo's setters, held items of the saved team ([#104](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/104), done; used by no export or ranking, the pages state the scope).

**Later:** common spreads in the calculator and team builder (source chosen in [#68](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/68), data extracted in [#101](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/101); no page shows them yet), held items in the team builder's common set (item usage is parsed since [#67](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/67) but not in the recommendation export). Done: held-item table from the battle logs ([#67](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/67)), counters to the most common on-field duos ([#69](https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/issues/69)).

## Data sources and acknowledgements

- [Pokémon Showdown](https://pokemonshowdown.com/) (created by Guangcong Luo and contributors, sponsored by Smogon University) – public battle replays, fetched through the documented replay API. The web app publishes only species-level aggregates with n ≥ 100: no usernames, replay ids or per-battle data.
- [Smogon usage statistics](https://www.smogon.com/stats/) – common spreads (nature + EVs, or stat points in Champions) per species, used with Smogon's permission: top 5 per species at rating cutoff 1760 (Champions Reg M-C: 2026-10; Reg G: all 15 monthly files of Smogon's two Reg G ladders, 2024-04 to 2026-10, added up as counts), species with a Smogon Raw count (ladder appearances, not player-battles) < 100 left out (`python.analytics.smogon_spreads`, `web/public/data/spreads/`). These are spreads common on the Showdown ladder, not tournament or optimal sets; IVs are not in the source. Also Smogon usage: Pokémon, items and moves per regulation and month at cutoff 1500 (every month Smogon publishes for a regulation's ladder format, not Bo3; the extra folders 2023-09-DLC1 and 2023-12-DLC2 are not read; `python.analytics.refresh`, `web/public/data/smogon_usage/`), shown in its own table on the Meta page and used to order the item and move lists of the damage calculator and the team builder, with the share next to each entry (#209). It is a separate population from this project's replay-based team usage: never merged with it, months never combined.
- [PokéAPI](https://pokeapi.co/) – canonical Pokémon / move / ability / item data, cached locally per the PokéAPI fair use policy. PokéAPI data is BSD-3-Clause, Copyright (c) 2013–2023 Paul Hallett and PokéAPI contributors; the notice ships with the web data (`web/public/data/LICENSE-POKEAPI.txt`). The Pokémon sprites of the set editor are © The Pokémon Company; the site hotlinks them from [PokeAPI/sprites](https://github.com/PokeAPI/sprites) through jsDelivr and ships none.
- The replay scraper follows the log-scraping approach of [VGC-Bench](https://github.com/cameronangliss/vgc-bench) (MIT) and uses [poke-env](https://github.com/hsahovic/poke-env).
- Word2Vec via [Gensim](https://radimrehurek.com/gensim/).

Pokémon and Pokémon character names are trademarks of Nintendo, Creatures Inc. and GAME FREAK inc. This is a non-commercial educational project and is not affiliated with or endorsed by them, by Pokémon Showdown / Smogon, or by PokéAPI.

## Author

**Hoàng Phúc** – [github.com/hoangphuc082602](https://github.com/hoangphuc082602)