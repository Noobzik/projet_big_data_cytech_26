#!/usr/bin/env bash
# Exécuter dans spark-master : docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo1 2024-01
set -euo pipefail

usage() {
  echo "Usage: $0 exo1|exo2 [AAAA-MM] [--direct (exo1)]" >&2
  exit 2
}
[[ $# -ge 1 ]] || usage
exo=$1
shift
case "$exo" in
  exo1) module=exo1_data_retrieval; artifact=ex01_data_retrieval ;;
  exo2) module=exo2_data_ingestion; artifact=exo2_data_ingestion ;;
  *) usage ;;
esac

# Les valeurs sont injectées dans le conteneur par env_file: .env.
: "${PROJECT_CONTAINER_ROOT:?}" "${SCALA_VERSION:?}" "${SPARK_VERSION:?}" "${APP_VERSION:?}"
scala_binary=${SCALA_VERSION%.*}
jar="$PROJECT_CONTAINER_ROOT/$module/target/scala-$scala_binary/${artifact}_${scala_binary}-${APP_VERSION}.jar"
if [[ ! -f "$jar" ]]; then
  echo "JAR absent : $jar. Lancer sbt package depuis $module." >&2
  exit 1
fi
packages="org.apache.spark:spark-hadoop-cloud_${scala_binary}:${SPARK_VERSION}"
if [[ "$exo" == exo2 ]]; then
  packages+=",org.postgresql:postgresql:${POSTGRES_JDBC_VERSION}"
fi

# Le driver est dans spark-master ; les executors tournent sur les workers.
# Un dossier temporaire accessible en écriture pour Ivy et les fichiers Spark.
cd /tmp
exec /opt/spark/bin/spark-submit \
  --class Main \
  --master "spark://${SPARK_MASTER_HOST}:${SPARK_MASTER_PORT}" \
  --deploy-mode client \
  --packages "$packages" \
  --conf "spark.jars.ivy=$SPARK_IVY_DIR" \
  --conf "spark.driver.host=$SPARK_MASTER_HOST" \
  --conf spark.driver.bindAddress=0.0.0.0 \
  --conf spark.driver.extraJavaOptions=--add-opens=java.base/sun.util.calendar=ALL-UNNAMED \
  --conf spark.executor.extraJavaOptions=--add-opens=java.base/sun.util.calendar=ALL-UNNAMED \
  --executor-memory "$SPARK_EXECUTOR_MEMORY" \
  --executor-cores "$SPARK_EXECUTOR_CORES" \
  --total-executor-cores "$SPARK_TOTAL_EXECUTOR_CORES" \
  "$jar" "$@"
