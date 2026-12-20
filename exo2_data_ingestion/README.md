# Ex 2 : nettoyage et ingestion multi-branche (Scala, Spark)

Un seul job Spark lit chaque fichier mensuel de `s3a://nyc-datalake/nyc_raw/`, le ramène au schéma du contrat
(`TripSchema`), valide chaque course (`Validation`), garde le résultat en cache, puis l'envoie dans deux branches :

- **Branche 1, Data Lake** (`LakeBranch`) : les courses valides vont en Parquet dans `nyc_clean/year=AAAA/month=M/`
  (pour le ML, Ex 5), les courses rejetées dans `nyc_rejected/year=AAAA/month=M/`, avec la colonne
  `rejection_reasons` (liste des motifs).
- **Branche 2, Data Warehouse** (`FactTransformations`, `WarehouseBranch`) : les courses valides sont transformées
  en mémoire en lignes de la table de faits `fact_trip` du modèle en flocon de l'Ex 3, puis écrites dans PostgreSQL.

## Branche 2 en détail

| Étape | Ce qui se passe |
|---|---|
| Transformations en mémoire | clé de date `AAAAMMJJ` et clé de minute (`heure × 60 + minute`) pour `dim_date` et `dim_time` ; `RatecodeID` absent → 99 (« Null/unknown » du dictionnaire) ; `store_and_fwd_flag` Y/N → booléen ; durée en secondes ; montants et distance arrondis au centime (`numeric`) ; renommage vers les colonnes de `fact_trip` |
| Contrôle des clés | chaque clé étrangère est comparée à sa dimension, lue dans PostgreSQL (anti-jointure Spark) : une clé inconnue arrête le mois **avant** toute écriture dans PostgreSQL (la branche 1 a déjà écrit dans le Data Lake) |
| Partition du mois | `ensure_fact_trip_partition` la crée si besoin, puis `TRUNCATE` la vide : relancer un mois le remplace, sans doublon |
| Écriture | JDBC en parallèle (8 connexions, lots de 10 000 lignes, `reWriteBatchedInserts=true`) ; PostgreSQL vérifie à nouveau les contraintes (`CHECK`, clés étrangères) |
| Contrôle et suivi | lignes de la partition = lignes valides, sinon le mois est en échec ; `ANALYZE` ; une ligne dans `etl_load_log`, les rejets par règle dans `etl_rejection_stats` |
| Fin du job | `refresh_dashboard_views()` recalcule les agrégats du tableau de bord (Ex 4) |

Mesuré avec Spark en `local[*]` : environ 50 s par mois pour les deux branches, dont 40 s
d'écriture dans PostgreSQL (4,3 millions de lignes). Un mois occupe de 530 à 690 Mo dans la base, index compris.

## Lancer

Prérequis : `docker compose up -d` à la racine (RustFS, et PostgreSQL créé avec les scripts de l'Ex 3), puis l'Ex 1
pour remplir `nyc_raw/`.

```bash
cd exo2_data_ingestion                    # avec Java 17 (README racine, Installation, étape 3)
sbt test                                  # tests unitaires : règles de validation, transformations, options
sbt run                                   # le mois le plus récent présent dans nyc_raw/, deux branches
sbt "run 2026-10"                         # un mois, ou une plage 2025-11:2026-10
sbt "run --all"                           # tous les mois de nyc_raw/
sbt "run --skip-warehouse 2025-11:2026-10"    # branche 1 seulement (rien n'est écrit dans PostgreSQL)
```

Codes de sortie : 0 succès, 1 échec d'au moins un mois, 2 erreur d'usage. Configuration : variables
d'environnement décrites dans `../.env.example`. Les logs donnent le bilan de chaque mois (lignes lues, valides,
rejets par règle) et le nombre de lignes écrites par chaque branche.

## Messages sans gravité

- `SLF4J: Failed to load class "org.slf4j.impl.StaticLoggerBinder"` : il vient d'une copie de SLF4J 1.x embarquée
  dans le SDK AWS (bibliothèque S3 de Hadoop). Les logs du job passent par Log4j 2 et ne sont pas touchés.
- `Truncated the string representation of a plan` : Spark raccourcit la description d'un plan d'exécution dans ses
  logs internes ; le calcul n'est pas concerné.
