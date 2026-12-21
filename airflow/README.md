# Exercice 6 (option) — Orchestration avec Airflow

Le DAG `nyc_taxi_integration` automatise l'intégration des données : chaque mois, il collecte le fichier NYC TLC dans RustFS (exercice 1), puis lance le job Spark de nettoyage et d'ingestion (exercice 2) et vérifie le résultat dans le Data Warehouse.

```
verifier_source → collecte_rustfs → ingestion_spark → controle_dwh
```

| Tâche | Ce qu'elle fait |
|---|---|
| `verifier_source` | Vérifie que le parquet du mois est publié par NYC TLC (requête HTTP `HEAD`, nouvelles tentatives toutes les 12 h). |
| `collecte_rustfs` | `spark-submit exo1.jar direct <mois>` : NYC TLC vers `nyc_raw/`. |
| `ingestion_spark` | `spark-submit exo2.jar <mois>` : contrat de données, branche 1 (`nyc_clean/`) et branche 2 (`fact_trip`). |
| `controle_dwh` | Contrôle SQL : le mois est chargé et toutes ses courses ont une date dans ce mois. |

- **Planification** : le 5 de chaque mois à 6 h, pour le mois M−2 (délai de publication de NYC TLC). En déclenchement manuel, le paramètre `mois` (`AAAA-MM`) choisit le mois.
- **Reprise sur erreur** : 2 nouvelles tentatives par tâche. Le job d'ingestion est idempotent, donc une relance ne crée pas de doublons.
- **Supervision** : état, durée (vues Grid et Gantt) et journaux de chaque tâche dans l'interface web. Les journaux d'ingestion contiennent les métriques du contrat de données (lignes lues, valides, rejetées).

## Lancement
Depuis la racine du projet, avec RustFS et PostgreSQL démarrés :

```bash
bash airflow/build_jars.sh                                     # compile les jobs + dépendances dans airflow/jars/
docker compose --profile orchestration up -d --build airflow
```

Interface : http://localhost:8090 (identifiants `admin` / `admin`). Le DAG est en pause à sa création. Pour traiter un mois précis :

```bash
docker exec airflow airflow dags unpause nyc_taxi_integration
docker exec airflow airflow dags trigger nyc_taxi_integration -c '{"mois": "2025-02"}'
```

À l'activation, Airflow lance aussi la dernière période planifiée (le mois M−2). C'est le fonctionnement normal d'un DAG planifié.

## Fichiers
```
airflow/
├── Dockerfile                    # Airflow 2.10 + Java 21 + Spark 4.2 (copiés depuis apache/spark:4.2.0)
├── build_jars.sh                 # sbt package des exos 1 et 2 + dépendances (S3A, SDK AWS, driver PostgreSQL)
├── dags/nyc_taxi_integration.py  # le DAG
└── jars/                         # généré par build_jars.sh (non versionné)
```

Airflow tourne en mode `standalone` (SQLite, exécution séquentielle), ce qui suffit pour un DAG mensuel. Le port 8090 est utilisé parce que le 8080 est déjà pris par le master Spark.
