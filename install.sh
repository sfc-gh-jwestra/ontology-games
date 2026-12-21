#!/usr/bin/env bash
# Install the ontology-games demo end to end: database, Parquet data, semantic views and agents,
# Business Ontology, and the compare web app.
#
# Each step is a numbered file in install/ (or a command) and runs in order:
#   00 generate the SQL files from their sources    05 Cortex Sense context (built with CoCo; see below)
#   01 database, schemas, stage, file format        06 agents (baseline, BON, router demo) and CoWork profile
#   02 load data (tables, COPY INTO, views, DTs)    07 web app role and grants
#   03 semantic views                               08 start the web app (foreground; Ctrl-C stops it)
#   04 Business Ontology (build or refresh)
# Step 05 fills the ontology domain id into sense/games_ontology_ctx.scope.yaml, then checks that
# ONTOLOGY_DEMO.CONTEXTS.games_ontology_ctx exists. The context is built with CoCo (/sense, see README);
# it is not plain SQL and its build is paid. If it is missing, the install stops at 05: build it,
# then run --from 05. Steps 06 and 07 need the context to exist, not its build to have finished.
#
# Usage: ./install.sh [--from NN] [--only NN] [--list] [--rebuild-ontology]
#   --from NN   resume at step NN        --list   show steps and what has completed
#   --only NN   run just step NN
#   --rebuild-ontology  step 04 first runs install/04-drop-ontology.sql (deletes this demo's ontology
#                       domains, terms, edges and representations; other domains are untouched), then
#                       the full install/04-build-ontology.sql
# Connection: SNOWFLAKE_CONNECTION_NAME (default ONTOLOGY_DEMO_CONN in ~/.snowflake/connections.toml).
# Progress is kept in .install_state; delete it to start over.
# Data: 43 tables load from data/*.parquet; 4 code lookup tables are populated by the INSERT in their DDL.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
CONN="${SNOWFLAKE_CONNECTION_NAME:-ONTOLOGY_DEMO_CONN}"
STATE="$ROOT/.install_state"

STEPS=(00 01 02 03 04 05 06 07 08)
SCOPE_FILE="sense/games_ontology_ctx.scope.yaml"
SENSE_CTX='ONTOLOGY_DEMO.CONTEXTS."games_ontology_ctx"'
title() {  # bash 3.2 (macOS default) has no associative arrays
  case "$1" in
    00) echo "Generate install SQL from sources" ;;  01) echo "Database, schemas, stage" ;;
    02) echo "Load data from Parquet" ;;             03) echo "Semantic views" ;;
    04) echo "Business Ontology" ;;                  05) echo "Cortex Sense context (built with CoCo)" ;;
    06) echo "Agents and CoWork profile" ;;          07) echo "Web app role" ;;
    08) echo "Start web app" ;;
  esac
}

FROM=00; ONLY=""; REBUILD_ONTOLOGY=0
while (($#)); do
  case "$1" in
    --from) FROM="$2"; shift 2 ;;
    --only) ONLY="$2"; shift 2 ;;
    --rebuild-ontology) REBUILD_ONTOLOGY=1; shift ;;
    --list)
      for s in "${STEPS[@]}"; do
        mark=" "; grep -qx "DONE_$s=1" "$STATE" 2>/dev/null && mark="x"
        printf "[%s] %s  %s\n" "$mark" "$s" "$(title "$s")"
      done
      exit 0 ;;
    *) echo "Unknown option: $1 (see the header of install.sh)" >&2; exit 1 ;;
  esac
done

state_set() {  # state_set KEY VALUE
  touch "$STATE"
  grep -v "^$1=" "$STATE" > "$STATE.tmp" || true
  echo "$1=$2" >> "$STATE.tmp"
  mv "$STATE.tmp" "$STATE"
}

sql_file() {  # sql_file install/NN-name.sql
  snow sql -c "$CONN" --enable-templating NONE -f "$1"
}

# Reads the last result set of a `snow sql --format json` call and prints one column.
json_col() {
  python3 -c '
import json, sys
data = json.load(sys.stdin)
rows = data[-1] if data and isinstance(data[0], list) else data
print(rows[0].get(sys.argv[1], "") if rows else "")' "$1"
}

step_file() { ls install/"$1"-*.sql 2>/dev/null | head -1; }

run_step() {
  local s="$1"
  echo; echo "==> $s $(title "$s")"
  case "$s" in
    00) python3 scripts/generate_install_sql.py ;;
    04)
      # The domain calls are not idempotent: build when the PlayStation Games root is missing, otherwise
      # refresh in place. Other projects' domains in the account are ignored.
      if ((REBUILD_ONTOLOGY)); then
        echo "  --rebuild-ontology: deleting this demo's ontology (install/04-drop-ontology.sql)"
        sql_file install/04-drop-ontology.sql
      fi
      local domains
      domains="$(snow sql -c "$CONN" --enable-templating NONE --format json \
        -q "SELECT COUNT(*) AS N FROM TABLE(FLATTEN(PARSE_JSON(SYSTEM\$GET_ONTOLOGY_SUMMARY()):domains)) d
            WHERE d.value:fqn::STRING = 'PlayStation Games'" | json_col N)"
      if [[ -z "$domains" || "$domains" == "0" ]]; then
        echo "  no PlayStation Games domain yet; building"
        sql_file install/04-build-ontology.sql
      else
        echo "  PlayStation Games domain exists; refreshing descriptions and formulas in place"
        sql_file install/04-refresh-ontology.sql
      fi ;;
    05)
      # Fill the account's PlayStation Games domain id into the scope file (once).
      if grep -q '{{PLAYSTATION_GAMES_DOMAIN_ID}}' "$SCOPE_FILE"; then
        local domain_id
        domain_id="$(snow sql -c "$CONN" --enable-templating NONE --format json \
          -q "SELECT COALESCE(d.value:id, d.value:domainId, d.value:domain_id)::STRING AS ID
              FROM TABLE(FLATTEN(PARSE_JSON(SYSTEM\$GET_ONTOLOGY_SUMMARY()):domains)) d
              WHERE d.value:fqn::STRING = 'PlayStation Games'" | json_col ID)"
        if [[ -z "$domain_id" || "$domain_id" == "None" ]]; then
          echo "  Couldn't read the PlayStation Games domain id. Set managing_domain_id in $SCOPE_FILE by hand." >&2
          exit 1
        fi
        python3 -c 'import sys,pathlib; p=pathlib.Path(sys.argv[1]); p.write_text(p.read_text().replace("{{PLAYSTATION_GAMES_DOMAIN_ID}}", sys.argv[2]))' \
          "$SCOPE_FILE" "$domain_id"
        echo "  managing_domain_id = $domain_id written to $SCOPE_FILE"
      fi
      # GAMING_BON_AGENT (06) and the app role grants (07) need the context to exist (its build may still be running).
      if ! snow sql -c "$CONN" --enable-templating NONE -q "SHOW GRANTS ON CORTEX SENSE $SENSE_CTX" > /dev/null 2>&1; then
        echo "  Cortex Sense context $SENSE_CTX doesn't exist yet."
        echo "  In CoCo, open /sense and create it in ONTOLOGY_DEMO.CONTEXTS, named games_ontology_ctx,"
        echo "  from $SCOPE_FILE (README step 05). Then run: bash install.sh --from 05"
        exit 0
      fi
      echo "  $SENSE_CTX exists" ;;
    07)
      sql_file app/sql/01_app_role.sql ;;
    08)
      bash app/dev.sh ;;  # creates app/.venv and installs the backend requirements
    *) sql_file "$(step_file "$s")" ;;
  esac
  state_set "DONE_$s" 1
}

echo "Connection: $CONN"
snow connection test -c "$CONN" > /dev/null || {
  echo "Connection '$CONN' failed. Add it to ~/.snowflake/connections.toml (see README) or set SNOWFLAKE_CONNECTION_NAME." >&2
  exit 1; }

for s in "${STEPS[@]}"; do
  if [[ -n "$ONLY" ]]; then [[ "$s" == "$ONLY" ]] && run_step "$s"; continue; fi
  [[ "$s" < "$FROM" ]] && continue
  run_step "$s"
done
echo; echo "Done."
