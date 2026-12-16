# Projet Big Data – NYC Taxi

CY Tech – ING3 Intelligence Artificielle – UE3 Big Data

Pipeline de données sur les taxis jaunes de New York : collecte vers un Data Lake (RustFS), nettoyage et ingestion avec Spark/Scala vers un Data Warehouse (PostgreSQL), visualisation, puis modèle de machine learning qui prédit le prix d'une course.

## Structure

| Dossier | Contenu |
| --- | --- |
| `spark_data_integration_exercice1` | Ex.1 : collecte des données vers RustFS |
| `spark_data_integration_exercice2` | Ex.2 : nettoyage et ingestion (branches 1 et 2) |
| `spark_data_integration_exercice3` | Ex.3 : modèle du Data Warehouse (`creation.sql`, `insertion.sql`) |
| `dataviz_exercice4` | Ex.4 : visualisation |
| `machine-learning_exercice5` | Ex.5 : modèle de machine learning |
| `orchestration_exercice6` | Ex.6 : orchestration de l'intégration avec Airflow |
| `data/` | Données locales (non versionnées) |
| `notebooks/` | Analyse exploratoire |
| `docs/` | Rapport |

## Prérequis

Java 17, sbt, Docker, Python 3.
