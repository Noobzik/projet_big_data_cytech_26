# Airflow image of M7.1. It adds the JDK and the Spark distribution of the
# cluster image, so that a task runs spark-submit in client mode with the same
# Spark and Java as the workers. The base image already provides psql 18.
FROM apache/airflow:3.4.1-python3.14

COPY --from=apache/spark:4.2.0 /opt/java/openjdk /opt/java/openjdk
COPY --from=apache/spark:4.2.0 /opt/spark /opt/spark
COPY start_airflow.py /opt/exo6/start_airflow.py

ENV JAVA_HOME=/opt/java/openjdk \
    SPARK_HOME=/opt/spark \
    PATH=/opt/java/openjdk/bin:/opt/spark/bin:$PATH

# spark-defaults.conf resolves packages into /tmp/.ivy, where a named volume
# keeps them between runs. The directory created here makes the airflow user
# the owner of that volume.
RUN mkdir /tmp/.ivy

CMD ["python", "/opt/exo6/start_airflow.py"]
