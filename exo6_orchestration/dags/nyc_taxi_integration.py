"""Ex 6, Airflow enchaîne la collecte (Ex 1) et l'ingestion (Ex 2).

Une exécution par mois, en trois tâches.

1. ``ex1_collecte`` envoie dans RustFS le dernier fichier publié par la TLC.
2. ``ex2_ingestion`` le valide, écrit le Parquet propre dans RustFS et
   charge les faits dans PostgreSQL.
3. ``bilan`` relit le chargement dans ``etl_load_log`` (Ex 3) et vérifie
   que toutes les courses valides ont été chargées. Il ne lit que les
   chargements faits depuis le lancement de l'Ex 2, donc relancé seul, il
   relit le même chargement.

Le paramètre ``mois`` (``AAAA-MM`` ou ``AAAA-MM:AAAA-MM``) force un mois ou
une plage. Vide, chaque job prend le mois le plus récent. Les deux jobs
Spark sont compilés dans l'image (``exo6_orchestration/Dockerfile``) et
tournent avec Java 17, Spark en ``local[*]`` dans le conteneur.
"""
import logging
import os
from datetime import datetime, timedelta

import pendulum
from airflow.providers.postgres.hooks.postgres import PostgresHook
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Connection, Param, task

log = logging.getLogger(__name__)


def dw_connection():
    """Connexion au Data Warehouse, lue dans les variables POSTGRES_*.

    docker-compose.yml fournit ces variables au conteneur, ce qui évite
    d'écrire le mot de passe dans une URL de connexion.

    Returns
    -------
    Connection
        La connexion ``nyc_dw`` vers PostgreSQL.
    """
    return Connection(
        conn_id="nyc_dw",
        conn_type="postgres",
        host=os.environ["POSTGRES_HOST"],
        port=int(os.environ["POSTGRES_PORT"]),
        schema=os.environ["POSTGRES_DB"],
        login=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )


# Un mois AAAA-MM, une plage AAAA-MM:AAAA-MM, ou rien. Le motif interdit tout
# autre caractère, car la valeur part dans une commande shell.
MONTHS_PATTERN = (r"^(\d{4}-(0[1-9]|1[0-2])"
                  r"(:\d{4}-(0[1-9]|1[0-2]))?)?$")

# Même lancement que sbt run, avec les options de build.sbt, le jar du job, les
# jars communs aux deux jobs et la classe principale.
JOB_COMMAND = ('java $JOB_JAVA_OPTS '
               '--add-exports=java.base/sun.nio.ch=ALL-UNNAMED '
               '-cp "/opt/jobs/{job}/*:/opt/jobs/common/*" '
               'fr.cytech.integration.Main $MOIS')

# L'Ex 2 écrit l'heure de son lancement en dernière ligne. Airflow la garde
# dans un XCom, que le bilan lit.
INGESTION_COMMAND = ('debut=$(date -u +%Y-%m-%dT%H:%M:%SZ) && '
                     + JOB_COMMAND.format(job="exo2")
                     + ' && echo "$debut"')

BILAN_SQL = """
SELECT to_char(source_month, 'YYYY-MM'), rows_read, rows_valid,
       rows_rejected, rows_loaded,
       round(extract(epoch FROM finished_at - started_at))::int
FROM etl_load_log
WHERE started_at >= %s
ORDER BY load_id
"""
BILAN_COLUMNS = ("mois", "lues", "valides", "rejetees", "chargees",
                 "secondes")


def load_window_start(pushed, fallback):
    """Donne l'instant à partir duquel le bilan lit etl_load_log.

    Parameters
    ----------
    pushed : str or None
        Le XCom de ``ex2_ingestion``, l'heure de lancement de sa dernière
        tentative au format ISO 8601.
    fallback : datetime
        L'instant à prendre si ce XCom manque ou n'est pas une date (une
        exécution antérieure à ce XCom, par exemple).

    Returns
    -------
    datetime
        L'heure de lancement de l'Ex 2, sinon ``fallback``.
    """
    try:
        return datetime.fromisoformat(pushed)
    except (TypeError, ValueError):
        return fallback


def summarize(rows):
    """Met en forme les chargements lus dans etl_load_log et les vérifie.

    Parameters
    ----------
    rows : list of tuple
        Les lignes de ``BILAN_SQL``, une par mois chargé.

    Returns
    -------
    list of dict
        Un bilan par mois, avec le taux de rejet en pourcentage.

    Raises
    ------
    RuntimeError
        Si aucun mois n'a été chargé, ou si un mois a moins de lignes
        chargées que de courses valides.
    """
    if not rows:
        raise RuntimeError("aucun chargement dans etl_load_log pendant "
                           "cette exécution")
    loads = []
    for row in rows:
        load = dict(zip(BILAN_COLUMNS, row))
        load["taux_rejet"] = round(100 * load["rejetees"] / load["lues"], 2)
        log.info("%(mois)s : %(lues)d lues, %(valides)d valides, "
                 "%(rejetees)d rejetées (%(taux_rejet).2f %%), "
                 "%(chargees)d chargées en %(secondes)d s", load)
        if load["chargees"] != load["valides"]:
            raise RuntimeError(f"{load['mois']} : {load['chargees']} lignes "
                               f"chargées pour {load['valides']} valides")
        loads.append(load)
    return loads


with DAG(
    dag_id="nyc_taxi_integration",
    description="Ex 1 puis Ex 2 : collecte, validation et chargement",
    doc_md=__doc__,
    schedule="@monthly",
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=True,
    params={"mois": Param(
        "", type="string", pattern=MONTHS_PATTERN,
        description="AAAA-MM ou AAAA-MM:AAAA-MM ; vide : le mois le "
                    "plus récent")},
    default_args={"retries": 2, "retry_delay": timedelta(minutes=10)},
    tags=["ex6", "nyc-taxi"],
) as dag:
    collecte = BashOperator(
        task_id="ex1_collecte",
        bash_command=JOB_COMMAND.format(job="exo1"),
        env={"MOIS": "{{ params.mois }}"},
        append_env=True,
        execution_timeout=timedelta(minutes=30),
    )
    ingestion = BashOperator(
        task_id="ex2_ingestion",
        bash_command=INGESTION_COMMAND,
        env={"MOIS": "{{ params.mois }}"},
        append_env=True,
        execution_timeout=timedelta(hours=2),
    )

    @task(retries=0)
    def bilan(ti=None, dag_run=None):
        """Lit les chargements faits depuis le lancement de l'Ex 2.

        La borne vient du XCom de ``ex2_ingestion``, et non du début de
        l'exécution, qu'Airflow remet à l'heure courante quand on relance
        une tâche seule.

        Parameters
        ----------
        ti : TaskInstance
            Cette tâche, fournie par Airflow (pour lire le XCom).
        dag_run : DagRun
            L'exécution en cours, fournie par Airflow.

        Returns
        -------
        list of dict
            Le bilan de chaque mois chargé, visible dans les XCom.
        """
        start = load_window_start(ti.xcom_pull(task_ids="ex2_ingestion"),
                                  dag_run.start_date)
        hook = PostgresHook(connection=dw_connection())
        rows = hook.get_records(BILAN_SQL, parameters=(start,))
        return summarize(rows)

    collecte >> ingestion >> bilan()
