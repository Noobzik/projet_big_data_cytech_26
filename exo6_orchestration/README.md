# Exercice 6 — Orchestration Airflow

L'objectif facultatif du sujet est de planifier les jobs Spark et de superviser leurs métriques. Nous utilisons Apache Airflow 3.4.1 (mode `standalone`, adapté à une démonstration locale), sans Kubernetes ni nouveau traitement des données. Le fichier `docker-compose.airflow.yml` étend le Compose existant ; sans cet overlay, les cinq services d'origine restent inchangés.

## Architecture

```mermaid
flowchart LR
    CRON["Airflow : planification mensuelle"] --> M["choisir_mois"]
    USER["Déclenchement manuel"] --> M
    M --> C["collecte_spark"] --> I["ingestion_spark"] --> V["verifier_sorties"]
    C -.->|docker exec / spark-submit| S["Spark Master + Workers"]
    I -.->|docker exec / spark-submit| S
    TLC["NYC TLC"] --> RAW[("nyc-raw")]
    S <-->|S3A| RAW
    S --> CLEAN[("nyc-clean")]
    S -->|JDBC| PG[("PostgreSQL")]
    V -->|psql : contrôle indépendant| PG
    V --> MET["Compteurs et durées dans les logs / XCom"]
```

Le DAG `nyc_taxi_integration` exécute quatre tâches en série. Les deux jobs sont lancés par `docker exec spark-master bash /workspace/scripts/submit-spark.sh ...` : le driver reste dans Spark Master et les executors dans les workers. Airflow ne traite pas les Parquets lui-même. La collecte utilise `--direct`, et l'ingestion est exactement le job de l'exercice 2.

La dernière tâche vérifie le comptage PostgreSQL indépendamment du log du job, pour le mois sélectionné. Les compteurs de la collecte, des lignes conformes, des rejets, du Parquet propre relu par Spark et du Data Warehouse doivent être cohérents. Airflow conserve le statut, les durées, les logs et un petit dictionnaire de métriques via XCom. L'interface Spark reste accessible pour contrôler les executors et l'exécution distribuée.

## Calendrier

- Cron `0 3 15 * *` : le 15 de chaque mois à 03:00 UTC.
- Un run planifié sélectionne le mois situé trois mois calendaires avant sa date logique (exemple : 15 décembre 2026 → septembre 2026). Ce décalage laisse du temps pour la publication TLC, sans en garantir la disponibilité.
- Un run manuel peut imposer `month` au format `AAAA-MM`. S'il est laissé vide, la valeur `NYC_DEFAULT_MONTH` du `.env` est utilisée.
- Pas de backfill automatique (`catchup=False`), un seul run actif et un seul job à la fois. Le DAG est initialement en pause ; il faut l'activer pour le lancer. Avec le timetable choisi, la première planification attend le prochain créneau.
- Pas de retry automatique des jobs d'écriture. En cas d'échec, vérifier d'abord qu'aucun job Spark n'est encore actif, corriger la cause et relancer explicitement. Les échecs de commande et les divergences de comptage font échouer la tâche et bloquent la suite.

## Prérequis et lancement (CMD Windows)

Toutes les commandes Compose se lancent depuis la racine du dépôt. Docker Desktop doit être en fonctionnement. Les JAR doivent exister et correspondre aux versions du `.env` :

```cmd
docker compose up -d
cd exo1_data_retrieval
sbt package
cd ..
cd exo2_data_ingestion
sbt package
cd ..
```

Vérifier `nyc-raw` dans http://localhost:9001 (créer le bucket si absent), les deux workers dans http://localhost:8080, et les huit tables PostgreSQL. Pour un volume existant dont les tables manquent, suivre [la recette Spark](../docs/deploiement-spark.md). Le job crée lui-même `nyc-clean` si nécessaire.

Ajouter Airflow :

```cmd
docker compose -f docker-compose.yml -f docker-compose.airflow.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.airflow.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.airflow.yml ps
docker compose -f docker-compose.yml -f docker-compose.airflow.yml logs --tail=80 airflow
```

Attendre que les composants Airflow soient initialisés en consultant les logs. L'interface est publiée uniquement sur `127.0.0.1:8083` (modifiable par `AIRFLOW_HOST_PORT` dans `.env`). Le port ne gêne ni les interfaces Spark (8080–8082), ni les applications Streamlit (8501–8502). Le login est `admin` ; le mot de passe généré apparaît dans les logs ou dans le fichier suivant :

```cmd
docker compose -f docker-compose.yml -f docker-compose.airflow.yml exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

Ne jamais partager ce mot de passe ni l'inclure dans une capture. Les métadonnées et les logs Airflow sont conservés dans le volume `airflow-home`. Le backend SQLite et le mode standalone sont dédiés à la démonstration, pas à une exploitation de production.

## Tests et recette réelle

Tests sans infrastructure, depuis la racine (Python est disponible via l'environnement ML) :

```cmd
uv run --project exo5_ml_prediction_service python -m unittest discover -s exo6_orchestration/tests -v
```

18 tests couvrent les mois et leurs bornes, le calcul du calendrier, les commandes, les compteurs, les erreurs de cohérence et les codes de retour. Ils ne nécessitent ni Airflow ni Docker ; ils ne remplacent pas la recette ci-dessous.

Vérifier ensuite le CLI Docker interne et le chargement du DAG :

```cmd
docker compose -f docker-compose.yml -f docker-compose.airflow.yml exec airflow docker version
docker compose -f docker-compose.yml -f docker-compose.airflow.yml exec airflow airflow dags list-import-errors
docker compose -f docker-compose.yml -f docker-compose.airflow.yml exec airflow airflow dags list
```

L'absence d'erreurs d'import et la présence de `nyc_taxi_integration` sont nécessaires. Si Docker est inaccessible depuis Airflow, consulter les droits du socket :

```cmd
docker compose -f docker-compose.yml -f docker-compose.airflow.yml exec airflow stat -c %g /var/run/docker.sock
```

Si nécessaire, renseigner `AIRFLOW_DOCKER_GID` avec le GID réel dans `.env`, puis recréer uniquement Airflow :

```cmd
docker compose -f docker-compose.yml -f docker-compose.airflow.yml up -d --force-recreate airflow
```

Ne pas utiliser `chmod 666` sur le socket.

### Déclenchement manuel sur janvier 2024

1. Ouvrir http://localhost:8083, se connecter, sélectionner `nyc_taxi_integration` et activer le DAG (sortir de pause).
2. Choisir **Trigger** puis renseigner le paramètre `month` avec `2024-01` (ou laisser vide si `.env` utilise ce mois). Ne pas lancer simultanément le job Spark manuellement.
3. Dans la vue du run, vérifier les quatre tâches en état `success`, dans l'ordre. Consulter les logs de `collecte_spark`, `ingestion_spark`, puis `verifier_sorties`.
4. Consulter `Métriques finales` dans la dernière tâche et son XCom. Les durées sont des mesures de ce run, non prédéfinies.
5. Vérifier également l'interface Spark (http://localhost:8080) et la prochaine exécution planifiée dans Airflow.

Valeurs de référence attendues pour ce mois, si les mêmes données source et règles sont utilisées :

| Indicateur | Attendu |
|---|---:|
| `raw` | 2 964 624 |
| `valid` | 2 724 055 |
| `rejected` | 240 569 |
| `clean` | 2 724 055 |
| `warehouse` | 2 724 055 |
| `postgres_facts` | 2 724 055 |
| `active_days` | 31 |
| `rejection_percent` | 8,1147 % environ |

Le contrôle ne fixe pas ces valeurs dans le code : chaque mois a ses propres comptages. Il impose l'égalité entre les branches et la conservation des lignes (brutes = conformes + rejetées). Après réussite, conserver les captures indiquées dans [`docs/orchestration`](../docs/orchestration/README.md). La vérification SQL peut aussi être rejouée depuis l'hôte :

```cmd
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT count(*), count(DISTINCT date_id) FROM fait_course WHERE date_id BETWEEN 20240101 AND 20240131;"
```

Pour démontrer la planification, garder le DAG actif et relever la prochaine date ; un succès manuel ne prouve pas encore qu'une exécution déclenchée par le calendrier a réussi. Le laisser en pause après démonstration si le groupe ne souhaite pas de nouvelle ingestion automatique.

## Sécurité, limites et arrêt

- Le socket `/var/run/docker.sock` donne à Airflow un contrôle très étendu sur le moteur Docker. C'est une simplification réservée à un poste de confiance ; ne pas exposer l'interface au réseau, ne pas charger de DAG non fiables. En production, utiliser un mécanisme de soumission restreint et une base de métadonnées dédiée.
- L'ingestion supprime puis réinsère les faits du mois : pas d'atomicité globale entre RustFS et PostgreSQL. Un arrêt brutal d'Airflow peut laisser un `docker exec` actif. Avant de relancer une tâche échouée ou d'arrêter le cluster, vérifier l'absence de jobs en cours dans Spark. Le verrou logique Airflow ne protège pas contre un lancement manuel concurrent.
- Un mois non publié par TLC échoue explicitement ; le retraitement est manuel. Le calendrier n'intègre pas la détection automatique des fichiers publiés en retard.
- La gouvernance DataHub et le réentraînement ML automatique restent hors périmètre. Aucun changement de logique Spark ou ML.

Arrêter seulement Airflow (après fin des jobs) :

```cmd
docker compose -f docker-compose.yml -f docker-compose.airflow.yml stop airflow
```

Arrêter l'ensemble avec `docker compose -f docker-compose.yml -f docker-compose.airflow.yml stop`. Ne pas utiliser `down -v` : cela détruit les volumes de données et de métadonnées.

Documentation officielle : [Airflow Quick Start](https://airflow.apache.org/docs/apache-airflow/stable/start.html), [TaskFlow](https://airflow.apache.org/docs/apache-airflow/stable/tutorial/taskflow.html), [Timetables](https://airflow.apache.org/docs/apache-airflow/stable/authoring-and-scheduling/timetable.html).
