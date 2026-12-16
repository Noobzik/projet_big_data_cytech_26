# Image Airflow capable de lancer les jobs Spark/Scala des exercices 1 et 2.
# On part de l'image officielle et on ajoute Java 17 (Spark 3.5 ne supporte
# pas Java 21) et sbt, comme sur nos PC.
# Debian 13 (base d'Airflow 3.4) ne fournit plus OpenJDK 17 : on reprend le
# JDK 17 de l'image officielle Eclipse Temurin.
FROM eclipse-temurin:17-jdk AS jdk

FROM apache/airflow:3.4.1-python3.12

USER root
COPY --from=jdk /opt/java/openjdk /opt/java/openjdk

ARG SBT_VERSION=1.10.7
# L'image de base n'a pas gzip : on décompresse avec le module tarfile de Python.
RUN curl -fsSL -o /tmp/sbt.tgz \
        "https://github.com/sbt/sbt/releases/download/v${SBT_VERSION}/sbt-${SBT_VERSION}.tgz" \
    && python3 -m tarfile -e /tmp/sbt.tgz /opt \
    && rm /tmp/sbt.tgz \
    && chmod +x /opt/sbt/bin/sbt \
    && ln -s /opt/sbt/bin/sbt /usr/local/bin/sbt

ENV JAVA_HOME=/opt/java/openjdk
ENV PATH="/opt/java/openjdk/bin:${PATH}"

# Caches sbt/Coursier : montés en volumes pour ne télécharger Spark qu'une fois.
# Le conteneur tourne avec l'UID de l'hôte et le groupe 0 : on ouvre les droits.
RUN mkdir -p /home/airflow/.sbt /home/airflow/.ivy2 /home/airflow/.cache/coursier \
    && chown -R airflow:0 /home/airflow/.sbt /home/airflow/.ivy2 /home/airflow/.cache \
    && chmod -R 775 /home/airflow/.sbt /home/airflow/.ivy2 /home/airflow/.cache

USER airflow
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -r /tmp/requirements.txt
