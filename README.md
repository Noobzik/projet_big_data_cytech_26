Le code minimal pour faire fonctionner un code avec RustFS :
```scala
import org.apache.spark.sql.{SparkSession, DataFrame}

object SparkApp extends App {
  val spark = SparkSession.builder()
    .appName("SparkApp")
    .master("local")
    .config("fs.s3a.access.key", sys.env("S3_ACCESS_KEY"))
    .config("fs.s3a.secret.key", sys.env("S3_SECRET_KEY"))
    .config("fs.s3a.endpoint", sys.env("S3_ENDPOINT")) // http://localhost:9000 depuis l'hôte, http://rustfs:9000 depuis les conteneurs
    .config("fs.s3a.path.style.access", "true")
    .config("fs.s3a.connection.ssl.enabled", "false") // « enabled » : avec « enable », le paramètre est ignoré sans erreur
    .config("fs.s3a.attempts.maximum", "1")
    .config("fs.s3a.connection.establish.timeout", "6000")
    .config("fs.s3a.connection.timeout", "5000")
    .getOrCreate()
  spark.sparkContext.setLogLevel("WARN")

}
```

En cas de développement de composants en langage Python pour l'exercice 4 et ex exercice 5, l'utilisation de UV est obligatoire.

Si vous faites un notebook exploratoire de données, je vous demande de le faire via Marimo et non via Jupyter.

## Démarrage rapide

```bash
cp .env.example .env        # puis remplacer les mots de passe change_me_*
docker compose up -d        # RustFS, cluster Spark, PostgreSQL, MLflow, dashboard, création du bucket
```

| Service | Adresse |
|---|---|
| Console RustFS | http://localhost:9001 |
| Spark master | http://localhost:8080 |
| PostgreSQL | `localhost:5432` (identifiants du `.env`). Si un autre Postgres occupe déjà 5432 sur ta machine, mettre par exemple `POSTGRES_PORT=55432` dans le `.env` : le port exposé et les jobs Spark lancés depuis la machine suivent cette valeur |
| Dashboard (exo 4) | http://localhost:8501 |
| MLflow (exo 5) | http://localhost:5001 (port `MLFLOW_PORT` du `.env`) |

Le bucket `datalake` est créé au démarrage avec les préfixes `nyc_raw/`, `nyc_clean/` et `quarantine/`.
Les scripts SQL de `exo3_sql_olap/` sont exécutés au **premier** démarrage de Postgres seulement :
après une modification, `docker compose down -v` puis `docker compose up -d` (efface les données de la base).

### Serveur MLflow

Le service `mlflow` garde le suivi des entraînements et le registre des modèles de l'exo 5 :

- métadonnées (runs, paramètres, métriques, versions du registre) dans la base Postgres `mlflow`, séparée de `nyc_dw`. Le service `mlflow-db-init` la crée au démarrage si elle manque, y compris sur un volume Postgres déjà existant ;
- artefacts (modèles, `metrics.json`) dans RustFS, sous `s3://datalake/mlflow/`. Le serveur sert lui-même les artefacts (`--serve-artifacts`) : les clients n'ont besoin que de son adresse, pas des clés S3.

Pour envoyer les entraînements et charger le modèle de l'API depuis ce serveur, définir `MLFLOW_TRACKING_URI` (ligne à décommenter dans le `.env`) :

```bash
export MLFLOW_TRACKING_URI=http://localhost:5001
cd exo5_ml_prediction_service && uv run python train.py
```

Sans cette variable, l'exo 5 reste en stockage local (`mlruns/`). Le port hôte est 5001 et non 5000, pris par le récepteur AirPlay sur macOS.

### Exo 1 : collecte

Depuis `exo1_data_retrieval/`, avec les variables du `.env` chargées (`set -a; source ../.env; set +a`) :

```bash
sbt "run local 2025-01"    # télécharge le mois dans data/raw
sbt "run upload 2025-01"   # envoie data/raw/... vers s3a://datalake/nyc_raw/
sbt "run direct 2025-01"   # télécharge directement vers RustFS, sans passer par le disque
sbt "run direct --from 2024-10 --to 2025-03"   # plage de mois, bornes incluses (valable pour les trois modes)
```

Un mois en échec (pas encore publié, réseau coupé) est signalé et n'arrête pas les suivants ; un bilan final liste les mois réussis et échoués.
Une connexion bloquée échoue au bout de 30 s (connexion) ou 60 s sans données (lecture).
Le mode direct écrit d'abord `yellow_tripdata_AAAA-MM.parquet.part`, puis le renomme une fois complet : un fichier tronqué n'est jamais exposé, et un fichier existant du même mois reste intact si le téléchargement échoue.

| Code de sortie | Signification |
|---|---|
| 0 | tous les mois ont réussi |
| 1 | au moins un mois a échoué (voir le bilan) |
| 2 | erreur d'usage ou de configuration : arguments invalides, variable du `.env` manquante, démarrage de Spark impossible |

Avec `sbt "run ..."`, sbt sort toujours avec 1 en cas d'échec : le code du programme s'affiche dans la ligne `nonzero exit code returned from runner: N`. Pour l'obtenir dans `$?`, lancer la JVM directement avec `java -cp "$(sbt -batch -error 'export Runtime/fullClasspath' | tail -1)" fr.cytech.integration.Main ...`, avec les options `--add-exports`/`--add-opens` de `build.sbt`.

### Makefile et exécution sur le cluster Spark

`make` seul liste les commandes. Les principales :

```bash
make up                                  # démarre toute la stack (construit les images au premier lancement)
make ingest MONTH=2025-01                # exos 1 et 2 sur le cluster Spark, pour un mois
make ingest FROM=2024-10 TO=2025-03      # backfill d'une plage de mois
make train                               # exo 5 : entraînement (ARGS="--model ridge" pour passer des options)
make test                                # sbt test, flake8 et pytest, comme la CI
```

`make ingest` construit les jars des exos 1 et 2 si le code a changé (`sbt assembly`, copiés dans `jobs/`), puis les lance avec `spark-submit` sur `spark://spark-master:7077`, en mode client depuis le conteneur `spark-master`. Les deux workers exécutent le job (2 cœurs et 1,5 Go chacun). Mesuré sur un portable : 1 min 30 par mois, téléchargement compris.

- Spark est `provided` dans les `build.sbt` : il est déjà sur le cluster, les jars ne contiennent que notre code, le driver PostgreSQL et le lecteur YAML (49 Ko et 1,7 Mo).
- Le connecteur S3A (hadoop-aws 3.5.0 et SDK AWS 2.35.4, 654 Mo) est ajouté à l'image du cluster par `spark_cluster/Dockerfile`, plutôt que dans chaque jar.
- `sbt run` garde tout le classpath : `make ingest-local` lance les mêmes jobs sur la machine, sans le cluster.

## Modalités de rendu

1. Pull Request vers la branch `main`
2. Dépot du rapport et du code source zippé dans Teams (ouverture prochaine des accès)

Date limite de rendu : Lundi 21 Décembre 2026 à 6h00m00s
