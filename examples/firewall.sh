#!/usr/bin/env bash
# Firewall rules export -> 2 csv (zones, rules) -> one xlsx with a tab per csv.
# Same result as examples/firewall.yaml, but with CLI pipes.
#   ./examples/firewall.sh rules.csv rules.xlsx
set -euo pipefail

IN="${1:-rules.csv}"
OUT="${2:-rules.xlsx}"
ZONES="Зоны.csv"                     # file name = tab name
ROUTES="Маршруты (Правила).csv"

# 1) zones: keep 4 columns, unique rows, sort by rule
pycc -t filter -f "Rule Name" -i "$IN" \
  | pycc -t cut -c "Destination Ports,Destination Zones,Rule Name,Source Zones" \
  | pycc -t uniq \
  | pycc -t sort -s "Rule Name" -o "$ZONES"

# 2) rules: keep 5 columns, sort by rule (several stages in one command)
pycc -t filter,cut,sort -i "$IN" -o "$ROUTES" \
  -f "Rule Name" \
  -c "Rule Name,Enabled,Source Networks,Destination Networks,Destination Ports" \
  -s "Rule Name"

# 3) both csv -> tabs of one xlsx; --del removes the intermediate csv
pycc -t convert -i "$ZONES" -i "$ROUTES" -o "$OUT" --del
