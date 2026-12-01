# Suivi d'avancement — Personne 3

Ce fichier conserve les décisions et les travaux réalisés avant la rédaction du
rapport final.

## Réalisé

- Modèle OLAP PostgreSQL créé avec dimensions, table de faits et contraintes.
- Chargement du référentiel officiel TLC des zones de taxi dans `dim_location`.
- Scripts de vérification et de benchmark ajoutés pour l'Exo 3.
- Rôle PostgreSQL en lecture seule créé pour le dashboard.
- Dashboard Streamlit structuré avec les vues Overview, Urban Toll et Data Quality.
- Gestion des états PostgreSQL indisponible, tables vides et absence de données.
- Données TLC réelles de janvier 2025 déposées dans RustFS sous
  `nyc_raw/yellow_tripdata_2025-01.parquet`.
- Architecture globale et flux entre TLC, RustFS, Spark, PostgreSQL et
  Streamlit documentés dans `docs/architecture.md`.

## En attente de dépendances externes

- La branche 2 doit alimenter `fact_trip`, `ops.ingestion_log` et
  `ops.dq_metrics` à partir des données validées.
- Les benchmarks finaux nécessitent des lignes réelles dans `fact_trip`.
- Les validations réelles des vues Urban Toll et Data Quality nécessitent les
  tables alimentées par la branche 2.

## Prochaine tâche de Personne 3

- Ajouter la géométrie officielle TLC nécessaire à la carte choroplèthe,
  sans modifier la branche 2 ni contourner le pipeline de validation.
- Préparer les scénarios de test du dashboard afin de les exécuter dès que les
  données seront disponibles.

Le rapport final reste volontairement différé jusqu'à l'obtention de résultats
réels et reproductibles.
