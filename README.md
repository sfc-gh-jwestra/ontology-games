# ontology-games

> **Disclaimer.** This demo uses game data publicly sourced from the web, so it may contain inaccuracies when compared with real data. All revenue and sales data is fictional and synthetically generated, based on how games have historically earned revenue. Sony was chosen because of the popularity of its platform. Microsoft (Xbox), Nintendo, or a completely fictional game and console provider would serve the demonstration equally well.

This is a Snowflake Business Ontology demo on two deliberately complex game-business systems, a game catalog and a sales system. It compares two Cortex Agents on the same 13 eval questions (11 that show the ontology's uplift, plus 2 controls): a baseline agent that only has a semantic view, and an agent that retrieves from a Cortex Sense context built over the semantic views and bound to the Business Ontology. The ontology resolves the complexity: different names for the same thing, imperfect keys, a code crosswalk, divergent codes, overloaded columns and genre roll-ups.

> **Plan for build time: Cortex Sense and Business Ontology.** After the ontology is built (step 04), two background jobs each take **a few hours**: the Cortex Sense context build (step 05, started with CoCo) and Business Ontology search indexing. Until both finish, the ontology agent can't find its definitions, so it answers like the baseline, and evals and Live comparisons understate the uplift. Recorded mode works right away. If you install with CoCo, you can stop and later say "resume the ontology-games install" to pick up where it left off and re-check both. See [Install, step by step](#install-step-by-step).

- **Data:** 47 tables. 43 load from the Parquet files in `data/`. 4 small code lookup tables are created and populated by `INSERT ... VALUES` in their DDL (`sql/<SCHEMA>/tables/`): `GAME_CATALOG.POINT_OF_VIEW`, `GAME_SALES.ACCOUNT_STATUS`, `GAME_SALES.SALES_REGION` and `GAME_SALES.SIE_REGION`. Views and dynamic tables derive from those tables.
- **Cortex Sense context:** `ONTOLOGY_DEMO.CONTEXTS.games_ontology_ctx` (scope in `sense/games_ontology_ctx.scope.yaml`): the four semantic views, bound to the `PlayStation Games` ontology domain. `GAMING_BON_AGENT` retrieves from it.
- **Database:** `ONTOLOGY_DEMO`. Data and semantic views live in `GAME_CATALOG` and `GAME_SALES`; the agents live in `AGENTS`; the Cortex Sense context lives in `CONTEXTS`.
- **Semantic views:** one per system, split by ontology domain, plus one composed view that both demo agents use:

  | Semantic view | Covers |
  |---|---|
  | `GAME_CATALOG.SV_GAME_CATALOG` | Game Catalog domain: 20 catalog tables and views |
  | `GAME_CATALOG.SV_GENRE_TAXONOMY` | Genre Taxonomy domain: 18 tables and views (imports `SV_GAME_CATALOG` for games) |
  | `GAME_SALES.SV_GAME_COMMERCE` | Game Commerce domain: 18 sales tables and views |
  | `GAME_CATALOG.SV_GAMING_CROSS_DOMAIN` | Imports the three above (all 56 tables and views) and adds the one strong-key join, `TITLES.CATALOG_GAME_ID` to `GAMES` |
- **Questions and expected answers:** [documentation/ontology/ontology_eval_set.md](documentation/ontology/ontology_eval_set.md).

## Prerequisites

- A Snowflake account with Business Ontology, Cortex Sense and Cortex Agents enabled, and the `ACCOUNTADMIN` role. The Cortex Sense build also needs a role with the `SNOWFLAKE.CORTEX_SENSE_BUILDER` database role (only `ACCOUNTADMIN` can grant it).
- [Snowflake CLI](https://docs.snowflake.com/en/developer-guide/snowflake-cli/index) (`snow`) with a connection in `~/.snowflake/connections.toml`:

  ```toml
  [ONTOLOGY_DEMO_CONN]
  account = "<orgname>-<accountname>"
  user = "<your_user>"
  authenticator = "externalbrowser"
  role = "ACCOUNTADMIN"
  warehouse = "COMPUTE_WH"
  database = "ONTOLOGY_DEMO"
  ```

  To use a connection with a different name, set `SNOWFLAKE_CONNECTION_NAME=<name>` before running the install. The web app's Live mode reads the same variable.
- A `COMPUTE_WH` warehouse. The dynamic tables, agents, semantic views and the Cortex Sense build use it.
- [Cortex Code](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code) to build the Cortex Sense context (step 05). It isn't plain SQL, so `install.sh` doesn't run it, and the build uses credits.
- Python 3 with `pyyaml` (`pip install pyyaml`).
- For the web app only: Node.js. `app/dev.sh` installs the backend packages into `app/.venv`.

## Layout

| Path | Contents |
|---|---|
| `agents/` | `GAMING_BASELINE_AGENT.yaml`, `GAMING_BON_AGENT.yaml` |
| `agents/cowork_profiles/` | Optional router demo: `GAMING_PROFILE` (CoWork profile) plus catalog, genre and sales agents |
| `app/` | Local web app comparing the two agents (Recorded and Live, graded LLM judge) |
| `data/<SCHEMA>/*.parquet` | Table data for `GAME_CATALOG` and `GAME_SALES` |
| `documentation/` | Design docs, ontology phases, eval set |
| `evaluations/results/` | Batch eval runs (`<run_id>.json`/`.md`; `latest.json` feeds Recorded mode) |
| `install.sh` | Install runner (steps 00-08) |
| `install/` | Install SQL: `01-setup-db.sql` is hand-written; the rest is generated by step 00 |
| `scripts/agent_routing_check.sql` | Routing check for the optional router demo |
| `scripts/batch_eval.py` | Graded eval of both agents over all questions (writes `evaluations/results/`) |
| `scripts/build_ontology.py` | Business Ontology content: domains, terms, relationships, representations |
| `scripts/generate_install_sql.py` | Writes `install/02`, `03`, `04-*` and `06` from the sources below |
| `semantic_views/` | `SV_GAME_CATALOG`, `SV_GENRE_TAXONOMY`, `SV_GAME_COMMERCE`, `SV_GAMING_CROSS_DOMAIN` (`.yaml`; line 1 names the target schema) |
| `sense/` | Cortex Sense context scope, `games_ontology_ctx.scope.yaml` (used in step 05) |
| `sql/<SCHEMA>/<type>/*.sql` | Object DDL: tables (lookup tables include their values), views, functions, procedures, dynamic tables |

Edit the sources (`sql/`, `semantic_views/`, `agents/`, `scripts/build_ontology.py`), not the generated files under `install/`. Step 00 regenerates them. Lookup values live in the `INSERT` of each lookup table's DDL in `sql/<SCHEMA>/tables/`.

## Install, Easy button with CoCo

Open this folder in [Cortex Code](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code) and paste:

```
Install the ontology-games demo in this repo into my Snowflake account, using the
connection ONTOLOGY_DEMO_CONN.

First, create a plan; don't run anything yet. Read README.md, install.sh, install/ and
sense/, check that the connection works and uses a role that can do this install
(ACCOUNTADMIN, with SNOWFLAKE.CORTEX_SENSE_BUILDER for the Sense build), then plan each
install step (00 to 08) with what it will create. Stop and let me review
the plan.

When I build the plan, run the install with install.sh one step at a time, and tell me
after each step what was created. Record progress in project memory. Step 05 fills the
"PlayStation Games" domain id into sense/games_ontology_ctx.scope.yaml and stops if the
Cortex Sense context doesn't exist yet. If it stops, build the context
ONTOLOGY_DEMO.CONTEXTS.games_ontology_ctx (exact lowercase name) from that scope file and
start its build. Don't wait for it: run install.sh --from 05 once the context
object exists. Check whether Business Ontology search returns "Game Revenue" and report
the Sense build status; if either isn't ready, tell me. Run step 08 in a background
terminal and finish with the compare app open at http://localhost:5173.
```

CoCo creates the plan first, so you can see every object it will create before anything runs. Clicking **Build** on the plan starts the install. Because CoCo records progress in its project memory, you can stop at any point and say "resume the ontology-games install" later.

The Cortex Sense build and Business Ontology indexing after step 04 each take **a few hours**. If CoCo reports that either isn't ready, let it finish the remaining steps, then come back later and ask CoCo to resume. It re-checks the Sense build and the ontology index and tells you when the ontology agent is ready for evals and Live comparisons.

## Install, step by step

From the repo root:

```bash
bash install.sh            # all steps, in order
bash install.sh --list     # show steps and which have completed
bash install.sh --from 03  # resume at a step
bash install.sh --only 04  # run one step
```

| Step | What | File |
|---|---|---|
| 00 | Generate install SQL | `scripts/generate_install_sql.py` |
| 01 | Database and schemas | `install/01-setup-db.sql` |
| 02 | Load data and lookup tables | `install/02-load-data.sql` |
| 03 | Semantic views | `install/03-deploy-semantic-views.sql` |
| 04 | Business Ontology | `install/04-build-ontology.sql`, `04-refresh-ontology.sql`, `04-drop-ontology.sql` |
| 05 | Cortex Sense context: fills in the domain id, then stops until the context exists | `install.sh` + CoCo `/sense` |
| 06 | Agents and CoWork profile | `install/06-deploy-agents.sql` |
| 07 | App role and grants | `app/sql/01_app_role.sql` |
| 08 | Web app | `app/dev.sh` |

On a fresh account, `bash install.sh` stops at step 05: it writes your `PlayStation Games` domain id into the scope file, then tells you to build the Cortex Sense context in CoCo. Build it, then run `bash install.sh --from 05`. Agents (06) come after the context because `GAMING_BON_AGENT` retrieves from it. Later runs pass 05 once the context exists.

**Building the Cortex Sense context (step 05).** In CoCo, open `/sense`, start a new Cortex Sense object in `ONTOLOGY_DEMO.CONTEXTS` named `games_ontology_ctx` (exact lowercase name) from `sense/games_ontology_ctx.scope.yaml`, and confirm the build. It runs in the background for **a few hours** and uses credits; later steps need only the context to exist. See [Scope and build a Cortex Sense object](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-sense/scope-and-build).

**Notes**
- Progress is saved in `.install_state`; delete it to start over.
- Step 02 replaces every table with `CREATE OR REPLACE`, so re-running it resets the data to the Parquet snapshot and the lookup values in the DDL.
- **Plan for a few hours after step 05.** The Cortex Sense build and Business Ontology search indexing both run in the background. Steps 06-08 don't wait for them, so the install can finish, and Recorded mode works right away. Before running the batch eval or comparing agents Live, wait until the Sense build shows complete (`/sense`, Overview) and `cortex search object "Game Revenue" --types=business-ontology` returns results. If you're installing with CoCo, you can stop here and later ask it to "resume the ontology-games install" to re-check both.
- To re-run the graded eval, see [Re-run the batch eval](#re-run-the-batch-eval) below.

## Re-run the batch eval

The install does **not** run the eval. The web app's Recorded mode and Analysis tab show the run committed in `evaluations/results/latest.json`. That run was recorded on another account, so re-run the eval to score the agents in yours.

**Before you run it:** finish the install, through step 07 at least. Also wait for the Cortex Sense build to complete and Business Ontology search to index the new terms (see the notes above). Otherwise the ontology agent scores low because its retrieval returns nothing.

```bash
# From the repo root. Runs all 13 questions through both agents, then grades each pair.
SNOWFLAKE_CONNECTION_NAME=<connection> python3 scripts/batch_eval.py

# Options
python3 scripts/batch_eval.py --only 3,5,6          # a subset of question ids
python3 scripts/batch_eval.py --workers 2           # fewer parallel runs (default 4)
python3 scripts/batch_eval.py --role <role> --warehouse <wh>   # defaults: ONTOLOGY_APP_ROLE, COMPUTE_WH
python3 scripts/batch_eval.py --summarize evaluations/results/latest.json   # rebuild the .md only, no Snowflake
python3 scripts/batch_eval.py --rejudge evaluations/results/latest.json     # grade the recorded answers again (13 judge calls, no agent runs)
```

**What a run does:**
- Calls `SNOWFLAKE.CORTEX.DATA_AGENT_RUN` for `GAMING_BASELINE_AGENT` and `GAMING_BON_AGENT` on every question in [documentation/ontology/ontology_eval_set.md](documentation/ontology/ontology_eval_set.md), as `ONTOLOGY_APP_ROLE` with no secondary roles.
- Records each answer's text, every tool call in order, the SQL it ran, row counts, tokens and elapsed time.
- Grades both answers in one `AI_COMPLETE` call (claude-sonnet-4-5, temperature 0). It uses the same judge as the app's Live mode (`app/backend/judge.py`):

  | Score | Meaning |
  |---|---|
  | 1.0 | Amounts within 1% of expected, and counts and names exact |
  | 0.67 | Amounts within 3% of expected |
  | 0.33 | The right answer appears only as an alternative |
  | 0 | Anything else |

  A score of 0.67 or more counts as correct. The judge also names the ontology nodes the ontology agent applied and how; `app/backend/ontology_trace.py` adds expected-node coverage and the relationships between those nodes.
- Takes several minutes and uses credits: 26 agent runs plus 13 judge calls.

**What it updates** (all under `evaluations/results/`):

| File | Contents | In git? |
|---|---|---|
| `<run_id>.json` | The full run, with `run_id` = `YYYYMMDD_HHMM` | No (ignored) |
| `<run_id>.md` | A readable summary: scores by challenge C1-C7, then "Why answers failed" with the judge's reasons, then "How the ontology helped" (applied nodes, expected coverage, relationships) | No (ignored) |
| `latest.json` | A copy of the newest run's JSON | **Yes** |

`--only` runs also overwrite `latest.json`, so the app then shows only that subset.

**How it changes the UI:** the app backend reads `latest.json` on every request, so the new run appears when you reload the page. You don't need to restart the app.
- **Compare tab, Recorded mode:** each question shows the new answers, scores, judge reasons, tool calls and SQL. The scorecard by challenge and the batch run id under the picker both update.
- **Analysis tab:** the stat cards (including expected ontology nodes applied) and every question card (behaviour table with the ontology nodes applied, answers, reasons, and the "How the Business Ontology helped" box) show the new run.
- **Live mode** doesn't use `latest.json`. It runs the agents again and grades them with the same judge. You need to be authenticated to Snowflake to run in Live mode.

To keep a run as the demo's default, commit the new `latest.json`. To go back to the committed one, run `git checkout evaluations/results/latest.json`.

## Multi-agent router demo (CoWork profile)

An optional CoWork profile, `SNOWFLAKE_INTELLIGENCE.PROFILES.GAMING_PROFILE` ("PlayStation Games Analytics"), uses the Preview CoWork Profiles `agent_router` tool to send each question to the domain agent that owns it. You can test it in CoWork from the profile picker. It isn't part of the with/without-ontology comparison, and none of these agents search the Business Ontology. Details: [documentation/how-to-demo-optional-cowork_profiles.md](documentation/how-to-demo-optional-cowork_profiles.md).

| Agent (`ONTOLOGY_DEMO.AGENTS`) | Semantic view | Answers |
|---|---|---|
| `GAMING_CATALOG_AGENT` | `GAME_CATALOG.SV_GAME_CATALOG` | games, developers, publishers, franchises, release dates, lifecycle status |
| `GAMING_GENRE_AGENT` | `GAME_CATALOG.SV_GENRE_TAXONOMY` | genre membership, counts by genre, parent genres and subgenres |
| `GAMING_SALES_AGENT` | `GAME_SALES.SV_GAME_COMMERCE` | digital, hardware and subscription revenue, customers, regions, products |
| `GAMING_BASELINE_AGENT` | `GAME_CATALOG.SV_GAMING_CROSS_DOMAIN` | cross-domain questions, such as revenue by developer or genre |
| `GAMING_PROFILE` (in `SNOWFLAKE_INTELLIGENCE.PROFILES`) | none | CoWork profile: routes to one specialist, or several in parallel, and combines the answers |

**Deploy.** Install step 06 creates the specialists and the profile from `agents/cowork_profiles/*.yaml` and `agents/GAMING_BASELINE_AGENT.yaml`, and attaches them to CoWork. Step 07 grants `GAMING_PROFILE_USER`, the role the check runs as. Step 06 re-creates the agents, which drops their grants, so to redeploy only the agents, run 07 again afterwards:

```bash
bash install.sh --only 00 && bash install.sh --only 06 && bash install.sh --only 07
```

**Test with CoCo.** Paste:

```
Run scripts/agent_routing_check.sql against my Snowflake account using the connection
ONTOLOGY_DEMO_CONN, one statement at a time. For each question, show me a table with
the expected specialist, the subagent the profile actually called (subagent_name), and
the answer. Flag any question that went to the wrong agent, and confirm that the catalog
agent declined the sales question without running SQL.
```

Or run it yourself: `snow sql -c ONTOLOGY_DEMO_CONN -f scripts/agent_routing_check.sql`. Each statement takes 30-120 seconds.

| # | Question | Expected route |
|---|---|---|
| 1 | How many games has Santa Monica Studio developed? | Catalog agent |
| 2 | How many RPG games are there? | Genre agent |
| 3 | What was hardware revenue in North America? | Sales agent |
| 4 | Which developer earned the most revenue? | Baseline agent (cross-domain). This gives the strong-key answer, not the governed one. |
| 5 | How many Horror games are there, and what was total subscription revenue? | Genre and Sales agents in parallel |
| 6 | Catalog agent asked directly: What was hardware revenue in North America? | Declines, no tool call |



## Documentation

- [ontology-overview.md](documentation/ontology/ontology-overview.md): the ontology analysis and diagrams
- [business_ontology_phases.md](documentation/ontology/business_ontology_phases.md): the phased build guide and decision log (D1-D17)
- [ontology_eval_set.md](documentation/ontology/ontology_eval_set.md): questions, expected answers and reference SQL
- [README_ontology_games_challenges.md](documentation/ontology/README_ontology_games_challenges.md): the 7 data challenges in GAME_CATALOG and GAME_SALES
- [how-genre-is-designed.md](documentation/ontology/how-genre-is-designed.md): the genre hierarchy, the four genre traps the baseline falls into, and what the ontology adds
- [how-to-demo-optional-cowork_profiles.md](documentation/how-to-demo-optional-cowork_profiles.md): the optional router agent and its domain agents
- [how-database-is-designed.md](documentation/how-database-is-designed.md): the `ONTOLOGY_DEMO` schemas and the objects in each
- [app/README.md](app/README.md): the compare web app (Recorded and Live modes, graded judge)