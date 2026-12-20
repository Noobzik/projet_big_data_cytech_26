# Contrôle Parquet nettoyé → PostgreSQL — 2026-09

Exécuté le 2026-11-10T22:22:09.390539791Z. Spark 4.2.0, PostgreSQL 16.15 (Debian 16.15-1.pgdg13+2).

Source : `s3a://taxi-datalake/nyc_clean/yellow_tripdata_2026-09.parquet`.

Destination : `taxi.fait_course`, filtre `mois_source = DATE '2026-09-01'`.

Les 26 colonnes métier sont comparées avec le même ordre et les mêmes types.
Les identifiants techniques de chargement sont exclus. Les courses identiques restent comptées.

| Contrôle | Parquet transformé | PostgreSQL |
|---|---:|---:|
| `courses` | 3876044 | 3876044 |
| `empreinte` | 8919380979779425021116 | 8919380979779425021116 |
| `montant_compteur` | 89528705.39 | 89528705.39 |
| `montant_total` | 124556840.78 | 124556840.78 |
| `distance_miles` | 19261781.870000 | 19261781.870000 |
| `duree_secondes` | 4361170469.000000 | 4361170469.000000 |

L'empreinte est la somme décimale des XXH64 de chaque ligne : c'est un contrôle agrégé, non une preuve cryptographique.
Les effectifs, sommes de mesures et empreintes concordent.

Reproduction depuis `exo2_data_ingestion` :

```bash
sbt "runMain VerifierTaxisPostgres 2026-09"
```
