# Architecture du pipeline

Le projet traite les fichiers publics mensuels des taxis jaunes de la NYC TLC
et sépare clairement les données brutes, les données validées, le warehouse
analytique et les usages consommateurs.

```mermaid
flowchart LR
    TLC[NYC TLC\nParquet mensuel] --> E1[Exo 1\nCollecte Scala]
    E1 --> RAW[(RustFS\nnyc_raw/)]

    RAW --> E2[Exo 2\nJob Spark unique]
    E2 --> VALID[Branche 1\nValidation YAML]
    VALID --> CLEAN[(RustFS\nnyc_clean/\npartition year/month)]
    VALID --> QUAR[(RustFS\nquarantine/\nreasons)]

    E2 --> P2[Branche 2\nTransformation OLAP]
    P2 --> DW[(PostgreSQL 16\nmodèle en flocon)]
    P2 --> OPS[(PostgreSQL\nops.ingestion_log\nops.dq_metrics)]

    DW --> DASH[Streamlit\nDashboard lecture seule]
    OPS --> DASH
    CLEAN --> ML[Exo 5\nEntraînement et prédiction]
```

## Flux de données

1. Exo 1 télécharge un mois officiel TLC et le dépose sous
   `s3a://datalake/nyc_raw/`.
2. Exo 2 lit ce mois une seule fois avec Spark et applique le contrat YAML.
3. La branche 1 écrit les lignes valides dans `nyc_clean/` et les lignes
   rejetées dans `quarantine/`.
4. La branche 2 transforme les lignes valides vers les clés du modèle OLAP
   puis les écrit dans PostgreSQL.
5. Le dashboard utilise uniquement le rôle PostgreSQL en lecture seule.
6. Le ML lit le parquet propre et ne dépend pas du dashboard.

## Responsabilités et garanties

| Zone | Responsabilité | Garantie attendue |
|---|---|---|
| RustFS `nyc_raw/` | Conservation de la source TLC | Fichier original, non transformé |
| Spark branche 1 | Contrat, règles et quarantaine | Rejets explicables par règle |
| RustFS `nyc_clean/` | Données propres pour le ML | Partitionnement par mois |
| Spark branche 2 | Clés de dimensions et mesures | Écriture JDBC par lots |
| PostgreSQL `public` | Analyse OLAP | Contraintes, clés étrangères et index |
| PostgreSQL `ops` | Observabilité ingestion | Statut, volumes et qualité par mois |
| Streamlit | Restitution | Lecture seule et états vide/erreur explicites |

Le modèle PostgreSQL est un flocon : `dim_location` référence
`dim_borough` et `dim_service_zone`, tandis que `fact_trip` référence les
dimensions de date, heure, fournisseur, tarif, paiement et localisation.

## État de l'intégration

Le fichier TLC réel de janvier 2025 est actuellement disponible dans RustFS.
L'intégration de la branche 2 reste nécessaire avant de considérer le flux
comme fonctionnel de bout en bout : elle doit remplir `fact_trip` et les tables
`ops` à partir des lignes validées.
