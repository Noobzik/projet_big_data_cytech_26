# Image de l'Ex 6, avec Airflow 3, Java 17 et les deux jobs Spark des Ex 1 et 2, compilés ici.
# docker compose la construit (profil airflow) avec la racine du dépôt comme contexte
#   docker compose --profile airflow up -d --build
# Dockerfile.dockerignore limite ce contexte aux sources des Ex 1 et 2.

# --- Étape 1, compiler les jobs avec sbt et rassembler leurs dépendances (environ 1 Go de jars)
FROM eclipse-temurin:17-jdk AS build
ARG SBT_VERSION=1.12.11
RUN curl -fsSL "https://github.com/sbt/sbt/releases/download/v${SBT_VERSION}/sbt-${SBT_VERSION}.tgz" \
    | tar -xz -C /opt
ENV PATH="/opt/sbt/bin:${PATH}"
WORKDIR /src
COPY exo1_data_retrieval/ exo1_data_retrieval/
COPY exo2_data_ingestion/ exo2_data_ingestion/
# Pour chaque job, son jar et la liste de ses dépendances (classpath exporté par sbt). Les jars communs aux deux jobs
# vont dans common/, les autres dans le dossier du job. Les caches de sbt et de Coursier sont gardés d'une construction
# à l'autre, seule la première télécharge les dépendances.
RUN --mount=type=cache,target=/root/.cache/coursier --mount=type=cache,target=/root/.sbt \
    set -eu; \
    for job in exo1_data_retrieval exo2_data_ingestion; do \
      (cd "$job" && sbt -batch -error "export Runtime/fullClasspathAsJars") | tail -n 1 | tr ':' '\n' \
        | sort > "/tmp/$job.cp"; \
    done; \
    mkdir -p /jobs/common /jobs/exo1 /jobs/exo2; \
    comm -12 /tmp/exo1_data_retrieval.cp /tmp/exo2_data_ingestion.cp | xargs -r cp -t /jobs/common; \
    comm -23 /tmp/exo1_data_retrieval.cp /tmp/exo2_data_ingestion.cp | xargs -r cp -t /jobs/exo1; \
    comm -13 /tmp/exo1_data_retrieval.cp /tmp/exo2_data_ingestion.cp | xargs -r cp -t /jobs/exo2; \
    ls /jobs/exo1 /jobs/exo2; du -sh /jobs

# --- Étape 2, Airflow (image slim), le provider PostgreSQL pour le bilan et pytest pour les tests du DAG
FROM apache/airflow:slim-3.4.1-python3.12
ARG AIRFLOW_VERSION=3.4.1
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" apache-airflow-providers-postgres \
    pytest==9.2.0 \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-3.12.txt"
# Java 17 Temurin, repris de l'image officielle, pour lancer les jobs
COPY --from=eclipse-temurin:17-jre /opt/java/openjdk /opt/java/openjdk
ENV JAVA_HOME=/opt/java/openjdk
ENV PATH="${JAVA_HOME}/bin:${PATH}"
COPY --from=build /jobs /opt/jobs
# Dossier de l'état d'Airflow (base SQLite, journaux des tâches), monté sur un volume par docker compose
RUN mkdir -p /opt/airflow/state
