# Avancement P1 — 1er décembre 2026

Rendu : **lundi 21 décembre 2026, 6h00** (J-20).

## Ce qui est fait

- **Socle S1** (PR #1, fusionnée) : docker-compose (RustFS + init du bucket `datalake`, Postgres, Spark), `.env.example`, `.gitignore`, exo 1 (téléchargement des mois TLC en local, upload ou direct vers le Data Lake).
- **PR #2 d'Adem** (exo 2, branche 1 : contrat, validation, `nyc_clean` / `quarantine`) : revue, approuvée, fusionnée.
- **PR #3 de Rayen** (exo 3 + exo 4 : tables du data warehouse en flocon, rôle lecture seule, dashboard Streamlit) :
  - première revue : 2 bugs bloquants signalés (`benchmarks.sql` cassait le démarrage d'une base neuve ; le taux de pourboire filtrait le mauvais type de paiement) ;
  - corrigés par Rayen (commit `908cc9a`), retestés sur une base neuve : OK ;
  - approuvée et fusionnée dans `main` (commit `b94bd12`).
  - Non bloquant, à corriger plus tard : 29 lignes trop longues (E501) dans `exo4_dashboard/app.py`.
- **Postgres local recréé** : les 8 tables de dimensions sont remplies (265 zones, 182 dates), `fact_trip` est vide (normal), les tables `ops.ingestion_log` et `ops.dq_metrics` sont présentes.

## À faire par chacun après le pull

Les scripts SQL ne tournent qu'à la création d'une base **vide**. Chacun doit donc recréer son volume Postgres :

```bash
git switch main && git pull
```

```bash
docker compose rm -sf postgres && docker volume rm projet-big-data-groupe_pg-data && docker compose up -d postgres
```

Si votre dossier a un autre nom, `docker volume ls` donne le bon nom de volume.

## Prochaine étape : branche 2 (prioritaire)

C'est le maillon manquant : Adem produit `nyc_clean`, Rayen a créé les tables, mais personne ne remplit encore `fact_trip`. Le dashboard et le ML attendent ces données.

Branche `feat/branche2-jdbc` :

| Tâche | Contenu |
|---|---|
| 4.1 | Ajouter le driver JDBC PostgreSQL au build de l'exo 2 |
| 4.2 | Transformer les courses validées au format `fact_trip` : identifiants TLC → clés des dimensions (jointures), calcul de `duration_minutes`, `is_congestion_zone_trip`, `source_year`, `source_month` |
| 4.3 | `WarehouseWriter extends ValidatedSink`, ajouté à `sinks` dans le `Main` de l'exo 2 |
| 4.5 | Tests |

Prérequis :
- remettre des données dans le bucket (vide depuis le reset) : `sbt "run direct 2025-01"` dans `exo1_data_retrieval` ;
- valider avec Adem (P2) que ses colonnes de sortie correspondent à `fact_trip` (a priori compatible).

Objectif : branche 2 terminée **cette semaine**.

## Ensuite

- 1.4 : plage de mois `--from` / `--to`
- 1.5 : tests des cas d'erreur
- 1.6 : `sbt assembly` + `spark-submit` sur le cluster
- 7.1 : Makefile (tout lancer en une commande)
- Fin de projet : test sur machine propre, MLflow, PR finale vers le dépôt du prof, zip Teams
