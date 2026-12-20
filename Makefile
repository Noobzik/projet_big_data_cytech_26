# Raccourcis du projet. « make » seul affiche l'aide.
# Les variables du .env sont chargées : copier d'abord .env.example en .env.
#
# Exemples :
#   make up                                  # démarre toute la stack Docker
#   make ingest MONTH=2025-01                # exo 1 + exo 2 sur le cluster Spark pour un mois
#   make ingest FROM=2024-10 TO=2025-03      # même chose sur une plage de mois (backfill)
#   make train                               # exo 5 : entraînement du modèle
#   make test                                # tous les tests, comme la CI

-include .env
export

SHELL := /bin/bash

MONTH ?= 2025-01
FROM ?= $(MONTH)
TO ?= $(MONTH)

# Ressources du job sur le cluster : 2 workers de 2 cœurs et 2 Go (docker-compose.yml).
DRIVER_MEMORY ?= 2g
EXECUTOR_MEMORY ?= 1536m

EXO1_JAR := jobs/exo1_data_retrieval.jar
EXO2_JAR := jobs/exo2_data_ingestion.jar

# spark-submit lancé dans le conteneur spark-master (mode client : le driver y tourne).
# Depuis le réseau Docker, RustFS et Postgres s'appellent rustfs et postgres (et non localhost).
SPARK_SUBMIT := docker compose exec -T \
	-e S3_ENDPOINT=http://rustfs:9000 -e S3_ACCESS_KEY -e S3_SECRET_KEY -e S3_BUCKET \
	-e POSTGRES_HOST=postgres -e POSTGRES_PORT=5432 -e POSTGRES_DB -e POSTGRES_USER -e POSTGRES_PASSWORD \
	spark-master /opt/spark/bin/spark-submit \
	--master spark://spark-master:7077 --deploy-mode client \
	--driver-memory $(DRIVER_MEMORY) --executor-memory $(EXECUTOR_MEMORY) \
	--class fr.cytech.integration.Main

# Mois de FROM à TO inclus, au format AAAA-MM (sans dépendre de la commande date, différente sous macOS et Linux).
MONTHS = $(shell awk -v f="$(FROM)" -v t="$(TO)" 'BEGIN { split(f, a, "-"); split(t, b, "-"); \
	y = a[1] + 0; m = a[2] + 0; while (y * 12 + m <= b[1] * 12 + b[2]) { printf "%d-%02d ", y, m; \
	if (++m > 12) { m = 1; y++ } } }')

.DEFAULT_GOAL := help
.PHONY: help check-env up down ps jars ingest ingest-local train dashboard api test test-scala test-python

help: ## Affiche cette aide
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN { FS = ":.*## " } { printf "  make %-14s %s\n", $$1, $$2 }'

check-env:
	@test -f .env || { echo "Fichier .env absent : cp .env.example .env, puis remplacer les mots de passe"; exit 2; }

up: check-env ## Démarre la stack (RustFS, Postgres, cluster Spark, MLflow, dashboard)
	docker compose up -d --build
	@echo "Spark : http://localhost:8080   RustFS : http://localhost:9001   Dashboard : http://localhost:8501"

down: ## Arrête la stack (les données restent dans les volumes)
	docker compose down

ps: ## État des conteneurs
	docker compose ps

$(EXO1_JAR): exo1_data_retrieval/build.sbt $(shell find exo1_data_retrieval/src/main -type f)
	cd exo1_data_retrieval && sbt -batch assembly
	cp exo1_data_retrieval/target/scala-2.13/exo1_data_retrieval.jar $@

$(EXO2_JAR): exo2_data_ingestion/build.sbt $(shell find exo2_data_ingestion/src/main -type f)
	cd exo2_data_ingestion && sbt -batch assembly
	cp exo2_data_ingestion/target/scala-2.13/exo2_data_ingestion.jar $@

jars: $(EXO1_JAR) $(EXO2_JAR) ## Construit les jars des exos 1 et 2 (sbt assembly) dans jobs/

ingest: check-env jars ## Exos 1 et 2 sur le cluster : MONTH=AAAA-MM, ou FROM=AAAA-MM TO=AAAA-MM
	@test -n "$(MONTHS)" || { echo "Plage vide : FROM=$(FROM) TO=$(TO)"; exit 2; }
	$(SPARK_SUBMIT) /opt/jobs/exo1_data_retrieval.jar direct --from $(FROM) --to $(TO)
	@for m in $(MONTHS); do \
		echo "=== Exo 2 : $$m"; \
		$(SPARK_SUBMIT) /opt/jobs/exo2_data_ingestion.jar $$m || { echo "Échec de l'exo 2 sur $$m"; exit 1; }; \
	done

ingest-local: check-env ## Même chose sans le cluster (sbt run sur la machine) : MONTH ou FROM/TO
	cd exo1_data_retrieval && sbt -batch "run direct --from $(FROM) --to $(TO)"
	@for m in $(MONTHS); do \
		echo "=== Exo 2 : $$m"; \
		(cd exo2_data_ingestion && sbt -batch "run $$m") || { echo "Échec de l'exo 2 sur $$m"; exit 1; }; \
	done

train: check-env ## Exo 5 : entraîne le modèle (options : make train ARGS="--model ridge")
	cd exo5_ml_prediction_service && uv run python train.py $(ARGS)

dashboard: check-env ## Exo 4 : (re)construit et démarre le dashboard
	docker compose up -d --build dashboard
	@echo "Dashboard : http://localhost:8501"

api: check-env ## Exo 5 : API de prédiction sur http://localhost:8000
	cd exo5_ml_prediction_service && uv run uvicorn taxi_fare.api:app --host 0.0.0.0 --port 8000

test: test-scala test-python ## Tous les tests, comme la CI

test-scala: ## sbt test des exos 1 et 2
	cd exo1_data_retrieval && sbt -batch test
	cd exo2_data_ingestion && sbt -batch test

test-python: ## flake8 et pytest des exos 4 et 5
	@for p in exo4_dashboard exo5_ml_prediction_service; do \
		echo "=== $$p"; \
		(cd $$p && uv sync --locked && uv run --with flake8 flake8 --extend-exclude .venv . \
			&& { uv run --with pytest pytest -q; code=$$?; [ $$code -eq 0 ] || [ $$code -eq 5 ]; }) || exit 1; \
	done
