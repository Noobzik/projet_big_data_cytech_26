# Ex 6 (option) : orchestration avec Airflow

Airflow lance chaque mois la collecte (Ex 1), puis le nettoyage et l'ingestion (Ex 2), et vérifie que le chargement
est complet. Le sujet demande d'« automatiser la partie intégration de données de ce projet », en planifiant les jobs
Spark et en supervisant leurs métriques (Projet p. 3).

## Pourquoi Airflow

Le sujet propose Airflow (DAG en Python) ou Argo Workflows (natif Kubernetes) (Projet p. 3). Notre stack tourne
sous Docker Compose, sans Kubernetes : Airflow s'y ajoute avec un seul service.

Un **DAG** (graphe orienté sans cycle) décrit des tâches et l'ordre dans lequel elles s'enchaînent. Le *scheduler*
d'Airflow les lance à l'heure prévue, réessaie en cas d'échec et garde l'historique de chaque exécution (états,
durées, journaux), consultable dans l'interface web.

## Le DAG `nyc_taxi_integration`

```
ex1_collecte  ──►  ex2_ingestion  ──►  bilan
```

| Tâche | Ce qu'elle fait | Opérateur |
|---|---|---|
| `ex1_collecte` | lance le job de l'Ex 1 : le dernier mois publié par la TLC part directement dans RustFS (`nyc_raw/`) ; un fichier déjà présent n'est pas renvoyé | `BashOperator` |
| `ex2_ingestion` | lance le job de l'Ex 2 sur le mois le plus récent de `nyc_raw/` : validation, Parquet propre dans RustFS, chargement dans PostgreSQL | `BashOperator` |
| `bilan` | lit dans `etl_load_log` (Ex 3) les mois chargés depuis le lancement de `ex2_ingestion` (heure transmise par XCom), les écrit dans le journal et dans un XCom, et échoue si un mois a moins de lignes chargées que de courses valides | `@task` (Python) |

Réglages :

- **Planification** `@monthly` : le 1er de chaque mois à minuit (UTC). Avec `catchup=False`, Airflow ne rattrape pas
  les mois passés depuis `start_date` : à l'activation du DAG, il exécute seulement la dernière échéance.
- **Une exécution à la fois** (`max_active_runs=1`) : deux chargements ne se chevauchent jamais.
- **Nouvelles tentatives** : 2 pour les jobs, à 10 minutes d'intervalle (coupure réseau, par exemple) ; aucune pour
  `bilan`, dont l'échec signale un vrai problème.
- **Paramètre `mois`** : `AAAA-MM` ou `AAAA-MM:AAAA-MM`, vide par défaut (le mois le plus récent). Comme la valeur est
  passée à une commande shell, un motif refuse tout autre texte.
- **En pause à la création** : la planification mensuelle ne démarre qu'une fois le DAG activé dans l'interface.

Relancer une exécution est sans risque : l'Ex 1 ne renvoie pas un fichier déjà présent, et l'Ex 2 remplace le mois
sans créer de doublon. Relancée seule, la tâche `bilan` relit le chargement de la dernière tentative de l'Ex 2.

## Comment les jobs tournent

- `Dockerfile` construit l'image en deux étapes. La première compile les deux jobs avec sbt et rassemble leurs
  dépendances (1 Go de jars, surtout Spark, Hadoop et le SDK AWS). La seconde part d'Airflow 3.4.1 (image `slim`),
  ajoute Java 17 Temurin et copie les jars.
- Chaque tâche lance `java … fr.cytech.integration.Main`, comme `sbt run` : mêmes options de JVM (`--add-exports`,
  `-Xmx4g`), mêmes variables d'environnement, Spark en `local[*]` dans le conteneur. Dans le réseau Docker, RustFS
  s'appelle `http://rustfs:9000` et PostgreSQL `postgres:5432`.
- Airflow tourne en mode *standalone* : un seul conteneur fait tourner l'interface web (`api-server`), le scheduler,
  le processeur de DAG et le *triggerer*. La base d'Airflow est un fichier SQLite, gardé avec les journaux dans le
  volume `airflow-state`. Ce mode convient à un poste de développement, pas à la production, qui demanderait des
  services séparés et PostgreSQL pour la base d'Airflow.

## Lancer

Depuis la racine du dépôt, la stack déjà lancée (`docker compose up -d`) :

```bash
docker compose --profile airflow up -d --build --wait   # 1re fois : images de base et 1 Go de dépendances à télécharger
```

L'interface est sur http://localhost:8090, sans mot de passe : comme les autres ports, elle n'écoute que sur cette
machine (`BIND_ADDRESS`, voir `.env.example`).

- **Lancer un mois** : « Déclencher », puis un mois dans le champ `mois`. Le scheduler n'exécute rien tant que le DAG
  est en pause : l'activer avec l'interrupteur en haut à droite.
- **Planification mensuelle** : activer le DAG. Il lance aussitôt la dernière échéance (le 1er du mois en cours), qui
  traite le dernier mois publié, puis une exécution le 1er de chaque mois.

En ligne de commande :

```bash
docker compose exec airflow airflow dags trigger nyc_taxi_integration --conf '{"mois": "2026-10"}'
docker compose exec airflow airflow dags unpause nyc_taxi_integration
docker compose exec airflow airflow dags list-runs nyc_taxi_integration
```

Pour arrêter Airflow : `docker compose --profile airflow stop airflow`.

**Mémoire** : au repos, Airflow occupe environ 1 Go. Pendant l'Ex 2, la JVM du job peut monter à 4 Go
(`JOB_JAVA_OPTS`, réglable dans `.env`). Avec le reste de la stack, il faut donc environ 9 Go pour Docker. Les jobs
n'utilisent pas le cluster Spark du template : `docker compose stop spark-master spark-worker-1 spark-worker-2`
libère 0,8 Go.

## Vérifier

```bash
docker compose exec airflow pytest /opt/airflow/tests        # 23 tests
docker compose exec airflow airflow dags list-import-errors  # « No data found » : le DAG se charge
```

Les tests vérifient :

- le chargement du DAG et l'ordre des tâches ;
- la commande de chaque job ;
- le paramètre `mois`, qui accepte un mois ou une plage et refuse tout autre texte ;
- le bilan, qui ne lit que les chargements faits depuis le lancement de l'Ex 2, et échoue sans chargement ou si un
  chargement est incomplet ;
- le contenu de l'image (les deux jobs, Java 17).

Exécution déclenchée avec `mois` = `2026-10` : 1 min 14 s au total.

| Tâche | Durée | Ce qui s'est passé |
|---|---:|---|
| `ex1_collecte` | 4,9 s | fichier déjà dans RustFS, donc pas renvoyé ; relu par Spark : 4 366 094 lignes |
| `ex2_ingestion` | 1 min 7 s | mois traité en 54 s, puis agrégats du tableau de bord recalculés en 11 s |
| `bilan` | 0,1 s | 4 366 094 lues, 4 293 891 valides, 72 203 rejetées (1,65 %), 4 293 891 chargées |

Captures : [`../docs/images/ex6_run.png`](../docs/images/ex6_run.png) et
[`../docs/images/ex6_bilan.png`](../docs/images/ex6_bilan.png).

## Limites

- Spark tourne en `local[*]` dans le conteneur d'Airflow, pas sur le cluster Spark du template. Pour y soumettre les
  jobs, il faudrait `spark-submit`, envoyer aux workers le jar et ses dépendances (1 Go), et ces workers n'ont que
  2 Go de mémoire chacun.
- Le ré-entraînement du modèle de l'Ex 5 n'est pas dans le DAG : il demanderait l'environnement Python de l'Ex 5
  dans l'image.
- Le mode standalone et SQLite sont réservés à un usage local.

## Fichiers

| Fichier | Rôle |
|---|---|
| `Dockerfile` | l'image : compilation des jobs (étape 1), puis Airflow, Java 17 et les jars (étape 2) |
| `Dockerfile.dockerignore` | limite le contexte de construction aux sources des Ex 1 et 2 |
| `dags/nyc_taxi_integration.py` | le DAG |
| `tests/test_dag.py` | les tests, lancés dans le conteneur |
