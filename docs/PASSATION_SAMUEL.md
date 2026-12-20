# Passation — démarrage du projet

> Archive de la passation initiale. Les rubriques ci-dessous décrivent l'état au
> démarrage du projet. Depuis, la collecte Scala, les exercices 2 et 3 et leur
> validation sur le mois complet ont été réalisés.
> Consulter le [suivi actuel](SUIVI.md), le [guide des exercices 2–3](EXERCICES_2_3.md)
> et le [bilan d'exécution réelle](bilan_postgres_2026-09.md) pour l'état à jour.

## Avancement
- Le modèle du professeur a été récupéré.
- RustFS a été démarré et sa console est accessible.
- Le Parquet des taxis jaunes de septembre 2026 a été téléchargé.
- Le transfert automatisé en Scala reste à développer.

## Reproduire l'installation
Depuis la racine du projet :
docker compose up -d rustfs

Console : http://localhost:9001
Identifiants du modèle local : rustfsadmin / rustfsadmin

Créer le compartiment taxi-datalake si nécessaire.

## Récupérer les données
mkdir -p data/raw/nyc_raw

curl --fail --location --retry 3 \
  "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2026-09.parquet" \
  --output "data/raw/nyc_raw/yellow_tripdata_2026-09.parquet"

Dans RustFS, ouvrir taxi-datalake et importer le dossier local nyc_raw.
Vérifier que le fichier apparaît sous nyc_raw/.

Les données locales et celles de RustFS ne sont pas transférées par Git.

## Suite du travail
- Automatiser la collecte et l'envoi vers RustFS en Scala.
- Étendre la collecte à la période demandée.
- Préparer en parallèle le modèle SQL de l'exercice 3 :
  creation.sql et insertion.sql.
- Se mettre d'accord sur les tables avant l'ingestion Spark vers PostgreSQL.
