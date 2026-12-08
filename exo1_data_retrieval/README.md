# Exercice 1 : récupération des données

Télécharge les fichiers parquet des taxis jaunes de New York (site de la TLC) et les stocke dans le Data Lake RustFS, bucket `nyc-raw`.

## Prérequis

- Java 17 ou 21, sbt, Docker
- RustFS lancé : `docker compose up -d` à la racine du repo
- Bucket `nyc-raw` créé dans la console RustFS (http://localhost:9001, `rustfsadmin` / `rustfsadmin`)

## Lancement

Depuis `exo1_data_retrieval/` :

```
sbt "run download 2024 1"   # étape 1 : site TLC -> data/raw
sbt "run upload 2024 1"     # étape 2 : data/raw -> RustFS
sbt "run ingest 2024 1"     # étape 3 : site TLC -> RustFS, sans passer par le disque
```

Les arguments sont l'année et le mois.

## État

- Fait : étapes 1, 2 et 3
- À faire : tests unitaires
