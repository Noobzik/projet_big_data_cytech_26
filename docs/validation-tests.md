# Validation des exercices 1 à 3 — 14 décembre 2026

## Périmètre et preuves

Version auditée : `main`, commit [`2803d80`](https://github.com/EmineOA/projet_big_data_cytech_26/commit/2803d80b247849891c1e5f9bb2df5e1ac869ec9f), après les PR [#73](https://github.com/EmineOA/projet_big_data_cytech_26/pull/73) et [#74](https://github.com/EmineOA/projet_big_data_cytech_26/pull/74). Comparaison des branches : les fichiers de la PR #73 ont tous été conservés à sa fusion ; la PR #74 a modifié la configuration et le lancement sans modifier `Contrat.scala`, `Entrepot.scala`, `MainSpec.scala` ni les scripts SQL.

Deux niveaux de preuve sont distingués :

- **Observé** : sortie terminal ou capture transmise par un membre du groupe, ou comparaison Git vérifiée.
- **Confirmé par le membre** : le membre du groupe a exécuté la recette et déclaré son succès ; les logs détaillés n'ont pas été transmis. Les valeurs numériques associées sont des résultats de référence/attendus, pas des mesures indépendamment relevées pendant l'essai distribué.

## Environnement et démarrage

| Composant | Configuration / observation | Statut |
|---|---|---|
| Poste | Windows 11 ; Java 17.0.20.1 et sbt 1.12.12 dans les logs locaux de l'exo 1 | Observé avant #74 |
| Docker Compose | `postgres`, `rustfs`, `spark-master`, `spark-worker-1`, `spark-worker-2` : 5 conteneurs Up | Observé après #74 |
| Spark | 4.2.0 ; `spark://spark-master:7077` | Observé après #74 |
| Workers | 2 ALIVE, 2 cœurs et 2 GiB chacun ; total 4 cœurs et 4 GiB déclarés | Observé après #74 |
| PostgreSQL | `SELECT 1` retourne 1 sur `nyc_dw` | Observé après #74 |
| Configuration commune | `.env` et `config/Config.scala`, PR #74 présente dans `main` | Observé dans Git |

La capture Spark Master a été prise avant la soumission des jobs : elle prouve l'état du cluster, pas l'allocation des executors pendant les traitements. Ne pas interpréter les 4 GiB déclarés comme la mémoire réellement consommée.

## Exercice 1 — collecte

### Essai local antérieur à la PR #74

Commande `sbt "run 2024-01"` depuis `exo1_data_retrieval`.

Première tentative : `NoSuchBucketException` (S3 HTTP 404). Le fichier avait été téléchargé localement, mais `nyc-raw` n'existait pas. Après création du bucket, la seconde tentative a réussi. Extrait du terminal du 14/12 :

```text
[info] OK : s3a://nyc-raw/yellow_tripdata_2024-01.parquet contient 2964624 courses
[success] Total time: 16 s
```

Le terminal indique aussi l'écriture de `data/raw/yellow_tripdata_2024-01.parquet`. Les avertissements Windows `winutils.exe` / Hadoop natif et SLF4J n'ont pas empêché cette exécution. Le temps de 16 s est celui du lancement local, pas un benchmark distribué.

### Essai distribué après #74

Depuis la racine, après démarrage des cinq services et vérification de `nyc-raw` :

```sh
cd exo1_data_retrieval
sbt clean package
cd ..
docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo1 2024-01
docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo1 2024-01 --direct
```

| Contrôle | Statut | Référence attendue |
|---|---|---|
| Compilation et packaging | Confirmé par le membre | `Main.scala` et `config/Config.scala` compilés |
| Collecte classique | Confirmé par le membre | Parquet dans `data/raw/` puis `nyc-raw` |
| Relecture et comptage distribués | Confirmé par le membre | `Spark Master : spark://spark-master:7077` ; 2 964 624 courses |
| Collecte directe | Confirmé par le membre | Même objet brut, sans écriture locale par la branche `direct` |

La branche `direct` transfère le flux HTTP vers S3A sans passer par `Files.copy` vers `data/raw`. La date de modification locale avant/après n'a pas été fournie séparément ; l'archiver au prochain essai si une preuve spécifique de Q3 est nécessaire. Le code de collecte reste exécuté par le driver ; Spark distribue les lectures et actions DataFrame sur le cluster.

## Exercice 3 — modèle SQL

```sh
docker compose exec postgres psql -U postgres -d nyc_dw -c "\dt"
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT count(*) FROM dim_zone;"
```

Résultats de référence : 8 tables (7 dimensions et 1 fait), 265 zones. Les vérifications du modèle et de ses données de référence après #74 sont confirmées par le membre ; les sorties SQL détaillées n'ont pas été transmises. Si les tables manquent sur un volume existant, voir la recette d'initialisation dans `avancement.md`.

## Exercice 2 — ingestion distribuée

```sh
cd exo2_data_ingestion
sbt clean test package
cd ..
docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo2 2024-01
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT count(*) FROM fait_course WHERE date_id BETWEEN 20240101 AND 20240131;"
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT count(*) FROM dim_date WHERE annee = 2024 AND mois = 1;"
```

Le membre du groupe a confirmé le succès de la séquence complète après #74. Les chiffres ci-dessous proviennent de la référence documentée dans le dépôt et sont les critères de comparaison du nouvel essai. Les derniers logs ScalaTest, Spark et PostgreSQL ne sont pas joints.

| Contrôle | Résultat de référence pour 2024-01 | Statut après #74 |
|---|---:|---|
| ScalaTest | 34 réussis, 0 échec | Confirmé globalement |
| Lignes brutes | 2 964 624 | Confirmé globalement |
| Lignes conformes | 2 724 055 (91,9 %) | Confirmé globalement |
| Lignes rejetées | 240 569 (8,1 %) | Confirmé globalement |
| Branche 1 : parquet conforme relu depuis `nyc-clean` | 2 724 055 | Confirmé globalement |
| Branche 2 : dates de janvier dans `dim_date` | 31 | Confirmé globalement |
| Branche 2 : faits de janvier dans `fait_course` | 2 724 055 | Confirmé globalement |

Les deux branches partent du même DataFrame conforme conservé en mémoire. La branche 1 écrit dans RustFS pour le ML, la branche 2 alimente le Data Warehouse pour la visualisation.

## Vérifications complémentaires à archiver

- [ ] Conserver le résumé `sbt test` et les dernières lignes `Spark Master`, `OK`, `Branche 1 OK`, `Branche 2 OK` des essais distribués, ainsi que les résultats des deux requêtes SQL.
- [ ] Capturer les executors / applications de l'UI Spark pendant ou après un job, si l'application terminée est encore visible. Relever les ressources réellement allouées.
- [ ] Pour Q3, comparer la date de modification du fichier local avant et après `--direct` si elle est requise dans le rapport.
- [ ] Réexécuter l'exo 2 pour 2024-01 après #74, sans autre ingestion concurrente. Vérifier 31 dates et 2 724 055 faits pour le mois, et le même nombre de lignes propres dans RustFS. L'idempotence avait été testée avant #74, mais sa revalidation distribuée n'a pas été explicitement confirmée.

Le remplacement des faits est effectué par suppression puis insertion JDBC ; un échec intermédiaire peut laisser un mois incomplet. Ne pas confondre l'absence de doublons sur un rerun réussi avec une garantie transactionnelle de bout en bout.

## Conclusion

Infrastructure vérifiée, exos 1 à 3 intégrés, recette distribuée déclarée réussie sur le poste du membre du groupe. La base est prête pour les exos 4 et 5. Les éléments de preuve détaillés ci-dessus restent à conserver pour le rapport final ; aucune durée distribuée ni vérification d'idempotence post-#74 n'est inventée.
