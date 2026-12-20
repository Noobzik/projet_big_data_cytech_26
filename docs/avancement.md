# Avancement

Mis à jour le 2026-12-14. Rendu le 2026-12-21 à 6h00.

## Situation actuelle

Les exercices 1, 2 et 3 sont réunis sur `main`. La PR [#73](https://github.com/EmineOA/projet_big_data_cytech_26/pull/73) a intégré les exos 2 et 3 (commit `26f197c`), puis la PR [#74](https://github.com/EmineOA/projet_big_data_cytech_26/pull/74) a centralisé la configuration et introduit la soumission distribuée (commit `2803d80`). Les deux fusions sont vérifiées dans l'historique GitHub ; les règles de nettoyage et le modèle SQL ont été préservés.

Le 14 décembre, un membre du groupe a testé l'infrastructure et confirmé le succès des exercices 1 à 3 sur son poste Windows. Voir [validation-tests.md](validation-tests.md) pour les résultats observés, ceux confirmés globalement et les contrôles complémentaires. La recette distribuée est dans [deploiement-spark.md](deploiement-spark.md).

## Comment le travail est découpé

Chaque exercice a un ticket parent (#14 à #18). Chaque étape est un petit ticket. Le numéro dans le titre dit l'exercice : `1.3` est pour l'exo 1, `3.5` pour l'exo 3. Les numéros GitHub ne suivent pas cet ordre, il faut lire le titre.

| Exercice | Parent | Tickets | État fonctionnel |
|---|---|---|---|
| Exo 1 : collecte | #14 | #1, #19 à #23 | 6 sur 6 ; tickets fermés |
| Exo 2 : nettoyage et ingestion | #15 | #24 à #32, #42 à #46 | 14 sur 14, fermés avec #73 |
| Exo 3 : Data Warehouse | #16 | #2, #33 à #41 | 10 sur 10, fermés avec #73 |
| Exo 4 : visualisation | #17 | #47 à #54 | 8 sur 8, fermés avec la PR #81 |
| Exo 5 : machine learning | #18 | #55 à #64 | 10 sur 10, fermés avec la PR #82 |
| Option : Airflow ou Argo | | #65 (`needs-triage`) | implémenté, recette réelle à confirmer |
| Rapport dans `docs/` | | #13 | 0 sur 1 |

Bilan : 48 étapes fermées sur 50 après la PR #82 ; 49 sur 50 après validation et clôture de #65 (hors tickets parents, options et rapport inclus). Le ratio mesure les tickets, pas la charge restante. Vérifier les états dans GitHub Issues.

## Ce qui est fait

- **#1 (1.2)** : bucket `nyc-raw` ; `nyc_raw` est refusé par RustFS (HTTP 400 `InvalidBucketName`). Le nom est désormais défini dans `.env`.
- **#19 (1.1)** : environnement Docker et sbt opérationnel. Les logs du 14/12 attestent Java 17.0.20.1 sur le poste Windows. Rester sur Java 17 ou 21.
- **Exo 1 (#20 à #23)** : téléchargement classique, envoi S3A, téléchargement direct et relecture Spark. Test local le 14/12 : 2 964 624 courses ; nouvelle recette distribuée confirmée par le membre du groupe. Les premières erreurs `NoSuchBucketException` ont été résolues en créant le bucket.
- **#2 (3.1)** : Postgres dans Docker, base `nyc_dw` ; `SELECT 1` a répondu `1` le 14/12.
- **Exo 3 (#33 à #41)** : `creation.sql`, `insertion.sql`, `docs/modele.md`. Le groupe avait testé une base vide et une base existante. Les vérifications SQL après #74 ont été confirmées sur Windows.
- **Exo 2 (#24 à #32, #42 à #46)** : job Spark à deux branches, 34 tests présents, `docs/contrat-donnees.md`. Résultats de référence du groupe pour 2024-01 : 2 724 055 courses conformes sur 2 964 624. Le membre du groupe confirme la recette distribuée ; conserver les logs détaillés lors du prochain essai.
- **PR #74** : `.env`, `config/Config.scala`, `scripts/submit-spark.sh`, Compose et builds sbt adaptés. Le cluster a été observé avec deux workers actifs, quatre cœurs et 4 GiB de mémoire déclarée. Le mode local reste disponible pour le développement.

## Reprendre sur un autre poste

Les commandes Docker se lancent depuis la racine, les commandes sbt depuis le module concerné. Les exemples utilisent les valeurs par défaut du `.env`.

1. `git switch main` puis `git pull --ff-only origin main` (après vérification de `git status`).
2. `docker compose config --quiet`, `docker compose up -d`, `docker compose ps`.
3. Vérifier les deux workers ALIVE sur `http://localhost:8080`.
4. Console RustFS : `http://localhost:9001`. Créer `nyc-raw` s'il manque. Les identifiants locaux sont dans `.env`.
5. Tester Postgres : `docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT 1"` doit afficher `1`.

Si le port 5432 est déjà pris, modifier `POSTGRES_HOST_PORT` dans `.env` et relancer Compose. `docker compose down -v` efface la base et les buckets ; ne pas l'utiliser pour une simple mise à jour.

## Vérifier l'exo 1

```sh
cd exo1_data_retrieval
sbt clean package
cd ..
docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo1 2024-01
docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo1 2024-01 --direct
```

Attendu : `Spark Master : spark://spark-master:7077`, puis 2 964 624 courses. Le premier mode écrit dans `data/raw/` et dans RustFS ; le second écrase le même objet dans RustFS sans écrire le fichier local. Observer l'application sur l'UI Spark. Le téléchargement HTTP et l'envoi S3A sont effectués par le driver ; les lectures et calculs Spark sont distribués.

## Vérifier l'exo 3

Postgres joue `exo3_sql_olap/creation.sql` puis `insertion.sql` à son premier démarrage, seulement si la base est vide. Sur un volume déjà initialisé sans les tables, les scripts peuvent être rejoués sans doublons :

```sh
docker compose exec postgres psql -U postgres -d nyc_dw -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/creation.sql
docker compose exec postgres psql -U postgres -d nyc_dw -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/insertion.sql
docker compose exec postgres psql -U postgres -d nyc_dw -c "\dt"
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT count(*) FROM dim_zone;"
```

Attendu : 8 tables, 265 zones. `dim_date` et `fait_course` sont alimentées par l'exo 2. Requête de test des jointures, utilisable même si `fait_course` est vide :

```sh
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT a.nom, count(f.course_id) FROM dim_zone z JOIN dim_arrondissement a USING (arrondissement_id) LEFT JOIN fait_course f ON f.pu_location_id = z.location_id GROUP BY a.nom ORDER BY a.nom;"
```

Le modèle (grain, mesures, dimensions et niveaux, schéma, choix du flocon) est décrit dans [modele.md](modele.md).

## Vérifier l'exo 2

Il faut Java 17 ou 21. Le contrat de données est dans [contrat-donnees.md](contrat-donnees.md). Le job a besoin du parquet brut du mois et des tables de l'exo 3. Il crée le bucket `nyc-clean` s'il manque.

```sh
cd exo2_data_ingestion
sbt clean test package
cd ..
docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo2 2024-01
```

Résultats de référence pour janvier 2024 : 34 tests réussis, 2 964 624 lignes lues, 2 724 055 conformes et 240 569 rejetées (8,1 %). Branche 1 : 2 724 055 courses dans `nyc-clean`. Branche 2 : 31 dates et 2 724 055 courses dans `fait_course` pour le mois.

```sh
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT count(*) FROM fait_course WHERE date_id BETWEEN 20240101 AND 20240131;"
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT count(*) FROM dim_date WHERE annee = 2024 AND mois = 1;"
```

Relancer l'exo 2 pour le même mois et vérifier que les nombres restent identiques. Ce contrôle de réexécution après #74 reste à confirmer explicitement. Les faits du mois sont remplacés, mais la suppression et l'insertion JDBC ne sont pas atomiques ; ne pas lancer deux ingestions simultanément pour le même mois.

Le mode `sbt "run 2024-01"` reste disponible en local, depuis chaque module. Les paramètres sont dans `.env`, partagés via `config/Config.scala`. L'ancien `application.properties` a été supprimé.

## Vérifier l'exo 4

Le dashboard Streamlit est connecté à PostgreSQL via le `.env` racine. Les tickets #47, #49, #50, #51 et #52 étaient déjà fermés avant la finalisation. Les quatre requêtes métier sont désormais dans `exo4_dashboard/queries.sql`, partagées avec le dashboard par `queries.py`. Les quatre KPI et graphiques utilisent les mêmes filtres de dates et d'arrondissement de départ. Le quatrième graphique représente les moyens de paiement.

```sh
cd exo4_dashboard
uv sync
uv run pytest
uv run streamlit run app.py
```

Voir [exo4_dashboard/README.md](../exo4_dashboard/README.md) pour la recette psql, la vérification des filtres et les résultats de référence. Les quatre captures sont présentes dans `docs/dashboard/` ; la PR #81 est fusionnée et les tickets #48, #53, #54 et #17 sont fermés.

## Vérifier l'exo 5

Depuis le module `exo5_ml_prediction_service`, après ingestion du mois de janvier 2024 :

```sh
uv sync --locked
uv run pytest -q
uv run flake8
uv run python data_loader.py --month 2024-01 --expect-count 2724055
uv run python baseline.py --month 2024-01
uv run python train.py --month 2024-01 --threads 4
uv run python predict.py --pickup 2024-01-27T18:30:00 --distance 5.2 --passengers 2 --pu 161 --do 236
uv run streamlit run app.py --server.port 8502
```

Résultats transmis : 2 724 055 lignes propres, 36 exclues du périmètre ML, RMSE baseline 20,8190 USD ; Histogram Gradient Boosting retenu sur validation, RMSE test 5,8689 USD et MAE 2,7994 USD ; rechargement vérifié, prédiction 38,77 USD et rejet d'une distance négative. 65 tests réussis avant la démo et Flake8 sans diagnostic ; recette finale Streamlit, tests et Pyment confirmée globalement par le membre, sans nouveau log détaillé. Voir [docs ML](ml/README.md) et [README du module](../exo5_ml_prediction_service/README.md).

## Vérifier l’exo 6 (option)

Le DAG Airflow réutilise les jobs Spark ; 18 tests unitaires réussis hors infrastructure. La recette Docker/Airflow reste à confirmer. Depuis la racine, suivre [le guide Airflow](../exo6_orchestration/README.md) et archiver les preuves dans [docs/orchestration](orchestration/README.md).

## Prochaine étape

- Valider Airflow sur janvier 2024 et clôturer #65 après fusion.
- Rapport #13 : décrire les cinq exercices, justifier les choix et intégrer les captures et résultats. Finaliser les livrables demandés.

## Règles

Elles sont dans `AGENTS.md`. Une issue, une branche, une PR vers `main`. Un `[x]` veut dire lancé et vérifié. À la fin d'un ticket, documenter ce qui est fait, les pièges, la preuve et la suite. Tout doit rester reproductible sur les postes du groupe.
