# Airflow + Java + Spark : les tâches du DAG lancent les jobs Scala des
# exercices 1 et 2 avec spark-submit, en mode local, dans ce conteneur.
FROM apache/spark:4.2.0 AS spark

FROM apache/airflow:2.10.5-python3.12
USER root
COPY --from=spark /opt/java/openjdk /opt/java/openjdk
COPY --from=spark /opt/spark /opt/spark
ENV JAVA_HOME=/opt/java/openjdk \
    SPARK_HOME=/opt/spark \
    PATH="/opt/java/openjdk/bin:/opt/spark/bin:${PATH}"
RUN mkdir -p /opt/airflow/state && chown -R airflow:root /opt/airflow/state
USER airflow
