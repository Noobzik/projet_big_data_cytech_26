# Bonus : catalogue DataHub

DataHub sert à cataloguer les tables et les fichiers du projet. Il ne stocke pas les courses : il lit les schémas de PostgreSQL et de RustFS.

L'interface est sur http://localhost:9002 (`datahub` / `datahub`). Le service de métadonnées est volontairement sur le port 18080, pour ne pas prendre le 8080 d'Airflow.

## Lancer

Docker doit avoir environ 8 Go de RAM. Mieux vaut ne pas lancer DataHub, Airflow et un job Spark en même temps.

```bash
brew install datahub-project/tap/datahub
# ou : python3 -m pip install acryl-datahub
DATAHUB_MAPPED_GMS_PORT=18080 datahub docker quickstart
```

Le CLI Homebrew installe déjà de quoi lire Postgres et S3. Sinon :

```bash
python3 -m pip install 'acryl-datahub[postgres,s3]'
```

## Remplir le catalogue

Le bucket, le flocon et les jobs Spark doivent déjà avoir tourné.

```bash
datahub ingest -c datahub/postgres.yml
datahub ingest -c datahub/rustfs.yml
python3 datahub/lineage.py
# si le module datahub n'est pas dans le Python système :
# /opt/homebrew/opt/datahub/libexec/bin/python datahub/lineage.py
```

On y retrouve `fact_trip` et les dimensions, plus les parquet de `nyc_raw` et `nyc_clean`. DataHub ne voit pas le job Spark, donc `lineage.py` déclare les liens `nyc_raw` → `nyc_clean` → `fact_trip`.

Captures : `reports/figures/datahub_1.png` et `datahub_2.png`.

## Arrêter

```bash
datahub docker quickstart --stop
```
