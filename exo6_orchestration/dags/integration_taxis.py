"""Exercice 6 — Orchestration de l’intégration des taxis jaunes.

Le premier de chaque mois à minuit, heure de Paris, traiter le mois situé
deux mois avant la date planifiée. En lancement manuel, utiliser le paramètre
mois, dont la valeur proposée pour les tests est 2026-09.

Chaque tâche dispose de deux reprises espacées de cinq minutes. Un échec
définitif produit une alerte dans les journaux Airflow. Les comptages du
chargement et du contrôle PostgreSQL sont disponibles dans les XCom.
Le bilan final vérifie leur concordance. Les durées sont visibles dans
l’interface Airflow. Le DAG est créé en pause, puis activé depuis l’interface.
La planification commence le 3 décembre 2026 pour réserver les essais à
septembre. Avec le calendrier mensuel Airflow 3.4 par défaut, le premier
passage automatique sera le 1er janvier 2027 pour les données de novembre.
"""

import logging
import re
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import Param, dag, get_current_context, task


PROJET = Path(__file__).resolve().parents[2]
OPTIONS_SPARK = 'set Compile / run / javaOptions ++= Seq("-Xmx3g", "-XX:ActiveProcessorCount=4")'
FORMAT_MOIS = r"[0-9]{4}-(?:0[1-9]|1[0-2])"
MOIS_ENV = {"MOIS": "{{ ti.xcom_pull(task_ids='determiner_mois') }}"}
LOGGER = logging.getLogger("airflow.task")


def choisir_mois(type_execution, fin_intervalle, mois_manuel):
    """Utiliser la date planifiée pour rendre les reprises reproductibles."""
    if type_execution == "manual":
        mois = mois_manuel
    else:
        if fin_intervalle is None:
            raise ValueError("La date planifiée est nécessaire pour calculer le mois.")
        mois = (
            pendulum.instance(fin_intervalle)
            .in_timezone("Europe/Paris")
            .subtract(months=2)
            .format("YYYY-MM")
        )
    if not isinstance(mois, str) or re.fullmatch(FORMAT_MOIS, mois) is None:
        raise ValueError(f"Mois invalide {mois!r}, format attendu AAAA-MM.")
    return mois


def alerter_echec(context):
    """Signaler la tâche et l’exécution après épuisement des reprises."""
    instance = context["task_instance"]
    LOGGER.error(
        "[ECHEC_INTEGRATION] dag=%s tache=%s execution=%s tentative=%s erreur=%s",
        instance.dag_id,
        instance.task_id,
        context["run_id"],
        instance.try_number,
        context.get("exception"),
    )


def commande_avec_metrique(commande, marqueur):
    """Afficher les logs et terminer sur la ligne de résultat destinée au XCom."""
    return f"""set -euo pipefail
journal=$(mktemp)
trap 'rm -f "$journal"' EXIT
{commande} 2>&1 | tee "$journal"
grep -F '{marqueur}' "$journal" | tail -n 1
"""


def extraire_metrique(sortie):
    """Convertir le résultat Scala en un mois et un nombre de courses entier."""
    resultat = re.search(
        rf"\[(?:POSTGRES_OK|CONTROLE_POSTGRES_OK)\] "
        rf"mois=(?P<mois>{FORMAT_MOIS}) courses=(?P<courses>[0-9]+)(?:\s|$)",
        sortie,
    )
    if resultat is None:
        raise ValueError(f"Résultat Scala absent ou incomplet {sortie!r}.")
    return {"mois": resultat.group("mois"), "courses": int(resultat.group("courses"))}


def comparer_comptages(mois, chargement, controle):
    """Vérifier que le contrôle porte sur le mois et le volume chargés."""
    if chargement["mois"] != mois or controle["mois"] != mois:
        raise ValueError("Le mois chargé et le mois contrôlé doivent correspondre au mois demandé.")
    ecart = chargement["courses"] - controle["courses"]
    if ecart != 0:
        raise ValueError(f"Écart de {ecart} courses entre chargement et contrôle.")
    return {
        "mois": mois,
        "courses_chargees": chargement["courses"],
        "courses_controlees": controle["courses"],
        "ecart": ecart,
    }


@dag(
    dag_id="integration_taxis_jaunes",
    schedule="@monthly",
    start_date=pendulum.datetime(2026, 12, 3, tz="Europe/Paris"),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=True,
    params={
        "mois": Param(
            "2026-09",
            type="string",
            pattern=rf"^{FORMAT_MOIS}$",
            description="Mois du lancement manuel, au format AAAA-MM. Pour les tests, 2026-09.",
        ),
    },
    default_args={
        "execution_timeout": timedelta(minutes=30),
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "on_failure_callback": alerter_echec,
    },
    tags=["exo6", "taxis"],
    doc_md=__doc__,
)
def integration_taxis_jaunes():
    @task
    def determiner_mois():
        contexte = get_current_context()
        mois = choisir_mois(
            contexte["dag_run"].run_type,
            contexte.get("data_interval_end"),
            contexte["params"]["mois"],
        )
        LOGGER.info("[MOIS_INTEGRATION] mois=%s execution=%s", mois, contexte["run_id"])
        return mois

    mois = determiner_mois()

    verifier_postgres = BashOperator(
        task_id="verifier_postgres",
        bash_command="docker compose exec -T postgres pg_isready -U taxi -d taxi_dw",
        cwd=str(PROJET),
        do_xcom_push=False,
        skip_on_exit_code=None,
    )

    verifier_rustfs = BashOperator(
        task_id="verifier_rustfs",
        bash_command=(
            "set -euo pipefail\n"
            'code=$(curl --connect-timeout 5 --max-time 15 -sS -o /dev/null '
            '-w "%{http_code}" http://localhost:9000/)\n'
            'echo "RustFS a répondu HTTP $code"\n'
            '[ "$code" = "403" ] || [ "$code" = "200" ]'
        ),
        do_xcom_push=False,
        skip_on_exit_code=None,
    )

    collecter_vers_rustfs = BashOperator(
        task_id="collecter_vers_rustfs",
        bash_command='set -euo pipefail\nsbt "run direct $MOIS"',
        cwd=str(PROJET / "exo1_data_retrieval"),
        env=MOIS_ENV,
        append_env=True,
        do_xcom_push=False,
        skip_on_exit_code=None,
    )

    nettoyer_et_charger = BashOperator(
        task_id="nettoyer_et_charger",
        bash_command=commande_avec_metrique(
            f"sbt '{OPTIONS_SPARK}' \"runMain NettoyerTaxisJaunes $MOIS --postgres\"",
            "[POSTGRES_OK]",
        ),
        cwd=str(PROJET / "exo2_data_ingestion"),
        env=MOIS_ENV,
        append_env=True,
        do_xcom_push=True,
        multiple_outputs=True,
        output_processor=extraire_metrique,
        skip_on_exit_code=None,
    )

    controler_postgres = BashOperator(
        task_id="controler_postgres",
        bash_command=commande_avec_metrique(
            'sbt "runMain VerifierTaxisPostgres $MOIS"',
            "[CONTROLE_POSTGRES_OK]",
        ),
        cwd=str(PROJET / "exo2_data_ingestion"),
        env=MOIS_ENV,
        append_env=True,
        do_xcom_push=True,
        multiple_outputs=True,
        output_processor=extraire_metrique,
        skip_on_exit_code=None,
    )

    @task(multiple_outputs=True)
    def bilan(mois, chargement, controle):
        resultat = comparer_comptages(mois, chargement, controle)
        LOGGER.info("[BILAN_OK] %s", resultat)
        return resultat

    mois >> [verifier_postgres, verifier_rustfs]
    [verifier_postgres, verifier_rustfs] >> collecter_vers_rustfs
    collecter_vers_rustfs >> nettoyer_et_charger >> controler_postgres
    bilan(mois, nettoyer_et_charger.output, controler_postgres.output)


integration_taxis_jaunes()
