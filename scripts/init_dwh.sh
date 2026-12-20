#!/usr/bin/env bash
# Crée le flocon et charge les tables de référence (exercice 3).
# À lancer après : docker compose up -d
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

docker exec -i postgres psql -U bigdata -d nyc_dwh < "$ROOT/spark_data_integration_exercice3/creation.sql"
docker exec -i postgres psql -U bigdata -d nyc_dwh < "$ROOT/spark_data_integration_exercice3/insertion.sql"
echo "Data Warehouse prêt (nyc_dwh)."
