"""Exercice 6 : orchestration de l'intégration des données NYC Taxi.

Chaque mois, le DAG enchaîne les traitements des exercices 1 et 2 :

1. ``verifier_source`` : le fichier parquet du mois est publié par NYC TLC ;
2. ``collecte_rustfs`` : exercice 1, mode ``direct`` (site NYC TLC vers
   ``nyc_raw/`` dans RustFS) ;
3. ``ingestion_spark`` : exercice 2, contrat de données puis branche 1
   (``nyc_clean/``) et branche 2 (``fact_trip`` dans PostgreSQL) ;
4. ``controle_dwh`` : le mois est bien chargé dans le Data Warehouse.

Les jobs Scala sont lancés avec ``spark-submit`` en mode local dans le
conteneur Airflow (voir ``airflow/Dockerfile``). Leurs journaux (lignes lues,
valides, rejetées) et la durée de chaque tâche sont consultables dans
l'interface d'Airflow.
"""
from datetime import datetime, timedelta

from airflow import DAG
from airflow.models.param import Param
from airflow.operators.bash import BashOperator
from airflow.providers.common.sql.operators.sql import SQLCheckOperator

JARS = "/opt/airflow/jars"

# Mois passé en paramètre, sinon M-2 (délai de publication NYC TLC).
MONTH_EXPR = (
    "(params.mois if params.mois else "
    "(data_interval_end - macros.dateutil.relativedelta.relativedelta("
    "months=2)).strftime('%Y-%m'))"
)
MONTH = "{{ " + MONTH_EXPR + " }}"
MONTH_INT = "{{ " + MONTH_EXPR + ".replace('-', '') }}"

SPARK_SUBMIT = (
    "spark-submit --master 'local[*]' --driver-memory 3g "
    "--conf spark.driver.extraJavaOptions=-Duser.timezone=UTC "
    "--conf spark.ui.enabled=false "
    f"--jars $(ls {JARS}/deps/*.jar | paste -sd, -) "
    "--class fr.cytech.integration.Main "
)

# Accès aux services du docker-compose depuis le conteneur Airflow.
JOB_ENV = {
    "S3_ENDPOINT": "http://rustfs:9000",
    "S3_ACCESS_KEY": "rustfsadmin",
    "S3_SECRET_KEY": "rustfsadmin",
    "S3_BUCKET": "datalake",
    # sans reWriteBatchedInserts : l'insertion bloquait entre conteneurs
    "JDBC_URL": "jdbc:postgresql://postgres:5432/nyc_dwh",
    "JDBC_USER": "dwh",
    "JDBC_PASSWORD": "dwh",
}

default_args = {
    "owner": "data-engineering",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="nyc_taxi_integration",
    description="Collecte (exo 1) puis nettoyage et ingestion (exo 2) "
    "d'un mois de courses NYC Yellow Taxi",
    schedule="0 6 5 * *",
    start_date=datetime(2025, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    params={
        "mois": Param(
            "",
            type="string",
            description="Mois à traiter (AAAA-MM). Vide : deux mois avant "
            "la date d'exécution.",
        )
    },
    tags=["exercice-6", "spark", "nyc-taxi"],
    doc_md=__doc__,
) as dag:
    verifier_source = BashOperator(
        task_id="verifier_source",
        bash_command=(
            f'url="https://d37ci6vzurychx.cloudfront.net/trip-data/'
            f'yellow_tripdata_{MONTH}.parquet"; '
            'echo "Source : $url"; '
            'curl -sfI "$url" | grep -i "content-length"'
        ),
        retries=6,
        retry_delay=timedelta(hours=12),
    )

    collecte_rustfs = BashOperator(
        task_id="collecte_rustfs",
        bash_command=f"{SPARK_SUBMIT} {JARS}/exo1.jar direct {MONTH}",
        env=JOB_ENV,
        append_env=True,
        execution_timeout=timedelta(minutes=30),
    )

    ingestion_spark = BashOperator(
        task_id="ingestion_spark",
        bash_command=f"{SPARK_SUBMIT} {JARS}/exo2.jar {MONTH}",
        env=JOB_ENV,
        append_env=True,
        execution_timeout=timedelta(hours=1),
    )

    controle_dwh = SQLCheckOperator(
        task_id="controle_dwh",
        conn_id="nyc_dwh",
        sql=(
            "SELECT COUNT(*) > 0, "
            f"BOOL_AND(pickup_date_id / 100 = {MONTH_INT}) "
            "FROM fact_trip "
            f"WHERE source_file = 'yellow_tripdata_{MONTH}.parquet'"
        ),
        retries=0,
    )

    verifier_source >> collecte_rustfs >> ingestion_spark >> controle_dwh
