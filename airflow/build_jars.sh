#!/usr/bin/env bash
# Compile les jobs des exos 1 et 2 et copie leurs dépendances dans airflow/jars/
# Usage : bash airflow/build_jars.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/airflow/jars"
mkdir -p "$OUT/deps"

# Jars absents de l'image Spark
DEPS='hadoop-aws-|bundle-[0-9]|wildfly-openssl-|analyticsaccelerator-s3-|postgresql-|spark-hadoop-cloud_'

for exo in exo1_data_retrieval exo2_data_ingestion; do
  echo "==> $exo"
  cp_line=$(cd "$ROOT/$exo" && sbt -batch -error package "export Runtime / fullClasspath" | tail -1)
  jar=$(ls "$ROOT/$exo"/target/scala-2.13/*.jar | head -1)
  cp "$jar" "$OUT/${exo%%_*}.jar"
  # Le classpath est séparé par ';' sous Windows et ':' ailleurs.
  echo "$cp_line" | tr ';' '\n' | { [[ "$cp_line" == *";"* ]] && cat || tr ':' '\n'; } \
    | grep -E "$DEPS" | grep -v -- '-sources' | while read -r dep; do
        dep="${dep//\\//}"
        [[ "$dep" =~ ^[A-Za-z]:/ ]] && command -v cygpath >/dev/null && dep="$(cygpath -u "$dep")"
        cp -u "$dep" "$OUT/deps/"
      done
done

ls -lh "$OUT" "$OUT/deps"
