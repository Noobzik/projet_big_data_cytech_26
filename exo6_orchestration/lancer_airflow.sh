#!/usr/bin/env bash
# Lance Airflow en mode "standalone" (base, planificateur et interface web en une commande).
set -euo pipefail
cd "$(dirname "$0")"

# Les fichiers internes d'Airflow (base SQLite, logs) vont HORS du dépôt et hors d'iCloud
export AIRFLOW_HOME="$HOME/airflow-taxis"
# Airflow lit nos DAG dans le dossier dags/ du projet
export AIRFLOW__CORE__DAGS_FOLDER="$(pwd)/dags"
# Pas les dizaines de DAG d'exemple
export AIRFLOW__CORE__LOAD_EXAMPLES=False
# Port 8085 : le 8080 est réservé au spark-master du docker-compose
export AIRFLOW__API__PORT=8085
# Détecter les nouveaux DAG toutes les 30 secondes (au lieu de 5 minutes par défaut)
export AIRFLOW__DAG_PROCESSOR__REFRESH_INTERVAL=30

uv run airflow standalone