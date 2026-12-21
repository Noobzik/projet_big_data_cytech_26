# Projet Big Data — NYC Yellow Taxi

Besma SAIDI, Celiane VINAYAKAM, Mehdi SEKKAT (ING 3 IA). Rapport : [docs/rapport.pdf](docs/rapport.pdf).

## Lancer le projet

Prérequis : Docker Desktop, Java 17 ou plus, sbt, uv.

Les données ne sont pas versionnées : il faut lancer les exercices 1 et 2 avant le dashboard et le modèle.

```bash
# 0. RustFS + PostgreSQL (les tables du DWH sont créées au premier démarrage)
docker compose up -d rustfs postgres

# 1. Collecte vers RustFS
cd exo1_data_retrieval
sbt "run download 2025-01"
sbt "run upload 2025-01"
sbt "run direct 2025-02"

# 2. Nettoyage + chargement du Data Warehouse
cd ../exo2_data_ingestion
sbt "run 2025-01 2025-02"

# 3. Vérification
docker exec -it postgres psql -U dwh -d nyc_dwh -c "SELECT count(*) FROM fact_trip;"

# 4. Dashboard : http://localhost:8501
cd ../exo4_dashboard
uv sync && uv run streamlit run src/dashboard/app.py

# 5. Modèle de prix
cd ../exo5_ml_prediction_service
uv sync
uv run taxi-train --train-months 2025-01 --test-months 2025-02
uv run taxi-predict --pickup "2025-03-14 18:30" --distance 17.5 --pu 132 --do 236 --rate-code 2

# 6. (option) Airflow : http://localhost:8090 (admin / admin)
cd ..
bash airflow/build_jars.sh
docker compose --profile orchestration up -d --build airflow
```

Détails dans le README de chaque exercice et dans la section 10 du rapport.

---

Le code minimal pour faire fonctionner un code avec RustFS :
```scala
import org.apache.spark.sql.{SparkSession, DataFrame}

object SparkApp extends App {
  val spark = SparkSession.builder()
    .appName("SparkApp")
    .master("local")
    .config("fs.s3a.access.key", "rustfsadmin")
    .config("fs.s3a.secret.key", "rustfsadmin")
    .config("fs.s3a.endpoint", "http://localhost:9000/") // A changer lors du déploiement
    .config("fs.s3a.path.style.access", "true")
    .config("fs.s3a.connection.ssl.enable", "false")
    .config("fs.s3a.attempts.maximum", "1")
    .config("fs.s3a.connection.establish.timeout", "6000")
    .config("fs.s3a.connection.timeout", "5000")
    .getOrCreate()
  spark.sparkContext.setLogLevel("WARN")

}
```

En cas de développement de composants en langage Python pour l'exercice 4 et ex exercice 5, l'utilisation de UV est obligatoire.

Si vous faites un notebook exploratoire de données, je vous demande de le faire via Marimo et non via Jupyter.

## Modalités de rendu

1. Pull Request vers la branch `main`
2. Dépot du rapport et du code source zippé dans Teams (ouverture prochaine des accès)

Date limite de rendu : Lundi 21 Décembre 2026 à 6h00m00s
