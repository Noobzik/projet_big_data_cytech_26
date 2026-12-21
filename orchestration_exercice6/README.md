# Exercice 6 : orchestration avec Airflow

Le DAG `nyc_taxi_integration` lance automatiquement l'intégration des données :
la collecte (exercice 1) puis le nettoyage et l'ingestion (exercice 2), le 15 de
chaque mois.

On a choisi Airflow plutôt qu'Argo Workflows parce qu'Argo a besoin de
Kubernetes, qu'on n'a pas sur nos PC. Airflow tourne avec Docker Compose, comme
RustFS et PostgreSQL, et le planning s'écrit en Python.

## Le DAG

```
resolve_months -> wait_for_tlc_files -+
ensure_bucket ------------------------+-> collect_to_datalake -+
ensure_dwh_schema ---------------------------------------------+-> clean_and_ingest -> quality_check
```

- `resolve_months` : le mois à traiter. Par défaut, celui d'il y a deux mois
  (la TLC publie ses fichiers avec environ deux mois de retard). On peut aussi
  donner les mois à la main au déclenchement : `{"months": ["2025-01", "2025-02"]}`.
- `ensure_bucket` et `ensure_dwh_schema` : créent le bucket `datalake` et les
  tables de l'exercice 3 s'ils n'existent pas. `creation.sql` commence par des
  `DROP TABLE`, donc il n'est lancé que si `fact_trip` n'existe pas.
- `wait_for_tlc_files` : attend que le fichier soit en ligne sur le site TLC
  (vérifie toutes les 6 h, abandonne après 10 jours).
- `collect_to_datalake` : `sbt "run <mois>"` dans `spark_data_integration_exercice1`.
- `clean_and_ingest` : `sbt "runMain fr.cytech.integration.Main <mois>"` dans
  `spark_data_integration_exercice2`.
- `quality_check` : compte les lignes dans `nyc_raw`, `nyc_clean` et `fact_trip`
  et fait échouer le run si les chiffres ne sont pas cohérents (étape vide, moins
  de 85 % des courses gardées, ou `fact_trip` différent de `nyc_clean`).

Le code Scala n'a pas été modifié : Airflow lance les mêmes commandes `sbt` que
nous, dans un conteneur avec Java 17 et sbt.

Autres réglages : `catchup=False` (pas de rattrapage des mois passés),
`max_active_runs=1` (un seul job Spark à la fois), 1 nouvelle tentative en cas
d'échec (2 pour le téléchargement).

## Supervision

- L'interface d'Airflow montre l'état de chaque tâche, les durées, les logs Spark
  et les relances (captures : `reports/figures/airflow_1.png` et `airflow_2.png`).
- Chaque contrôle est enregistré dans la table `monitoring.pipeline_run` de
  `nyc_dwh` :

```sql
SELECT month, raw_rows, clean_rows, fact_rows, kept_pct, status
FROM monitoring.pipeline_run ORDER BY checked_at DESC;
```

## Résultats

Testé sur une base vide : le DAG a tout recréé (bucket, tables) puis chargé les
mois.

| Mois | nyc_raw | nyc_clean | fact_trip | gardées |
| --- | ---: | ---: | ---: | ---: |
| 2025-01 | 3 475 226 | 3 252 648 | 3 252 648 | 93,60 % |
| 2025-02 | 3 577 543 | 3 306 484 | 3 306 484 | 92,42 % |
| 2026-10 | 4 366 094 | 4 144 709 | 4 144 709 | 94,93 % |

Mêmes chiffres que l'exercice 2 lancé à la main. Sur les captures, un run dure souvent 3 à 6 minutes ; l'un d'eux a pris environ 30 minutes.
Relancer un mois ne crée pas de doublons.

## Lancer

```bash
docker compose up -d                 # à la racine : RustFS + PostgreSQL
cd orchestration_exercice6
cp .env.example .env                 # mettre son UID (id -u) et un port libre
docker compose up -d --build         # 5 min la première fois
```

Interface : http://localhost:8080 (ou le port mis dans `.env`). Le DAG est en
pause au départ ; quand on l'active, Airflow lance tout de suite le dernier run
prévu.

Tests (35) et flake8 :

```bash
docker compose run --rm --no-deps --entrypoint bash airflow-init \
    -c "cd /opt/airflow && pytest -q && flake8 dags tests"
```

## Problèmes rencontrés

- **Insertion bloquée dans PostgreSQL.** Le premier essai sur janvier s'est
  arrêté à 2,2 millions de lignes sans erreur : Spark et PostgreSQL s'attendaient
  l'un l'autre. La cause est l'option `reWriteBatchedInserts=true` de l'URL JDBC :
  le pilote envoie des requêtes énormes (128 lignes × 23 colonnes) et les réponses
  du serveur remplissent le tampon réseau. Ça marche en `localhost` mais pas à
  travers le réseau Docker. On a enlevé l'option dans l'URL donnée par le
  `docker-compose.yml` d'Airflow, sans toucher au code de l'exercice 2.
- L'image Airflow 3.4 n'a pas Java 17 ni `gzip` : le JDK vient de l'image
  `eclipse-temurin:17-jdk` et l'archive de sbt est décompressée avec Python.
- Ports déjà utilisés sur certains PC (8080 par Tomcat) : le port se change dans
  `.env`.
- Le réseau Docker du projet s'appelle `projet-bigdata_default` (nom du dossier).
  Si le dépôt est cloné sous un autre nom, changer `BIGDATA_NETWORK` dans `.env`.

## Limites

- `dim_date` (exercice 3) s'arrête fin 2027. Un mois de 2028 échouera tant que
  le calendrier n'est pas prolongé.
- DataHub (bonus) se lance à part, voir [`datahub/README.md`](../datahub/README.md).
  Il demande environ 8 Go de RAM à Docker, donc on évite de le faire tourner
  en même temps qu'Airflow et un job Spark.
