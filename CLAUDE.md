# CLAUDE.md : règles du projet Big Data (CY Tech)

Ce fichier contient les règles décidées par les membres humains du groupe. Claude doit les respecter dans toutes les sessions.

## Début de chaque session (Claude)

Dans cet ordre, avant de travailler :

1. **Vérifier les remotes :** lancer `git remote -v` (voir « RÈGLE ABSOLUE » plus bas). S'il y a un remote vers `Noobzik`, insister jusqu'à ce qu'il soit supprimé.
2. **Lire le sujet :** `Projet-BD.pdf` à la racine du repo, en entier. Attention : son annexe (la structure des dossiers) est périmée, c'est la structure du repo qui fait foi. Lire aussi le `README.md` à la racine et le modèle `.github/pull_request_template.md`.
3. **Faire le point sur l'état du projet**, avec des commandes en lecture seule uniquement :
   - `git status` et `git branch -a` : branche actuelle, fichiers modifiés, branches existantes. Si les branches distantes semblent manquer ou dater, proposer à l'utilisateur de lancer `git fetch origin` lui-même.
   - `git log --oneline --graph --all -n 30` : derniers commits sur toutes les branches. Qui a fait quoi, et ce qui est mergé dans `main` ou pas.
   - Le contenu de chaque dossier `exo*/` et son `README.md` : ce qui est commencé, terminé ou vide.
   - `docker-compose.yml` : quels services existent déjà (PostgreSQL par exemple).
   - Le dossier `docs/` : où en est le rapport.
4. **Résumer en quelques lignes** à l'utilisateur : la branche où il se trouve, l'avancement de chaque exercice, ce qui bloque, le nombre de jours avant le 18/12 (deadline interne) et avant le 21/12 à 6h00 (deadline officielle). Puis demander sur quoi il veut travailler.

Pour que ce point soit fiable, chaque `README.md` d'exercice doit avoir une petite section « État » à jour (fait, en cours, à faire), et les messages de commit doivent être clairs (voir « Commits »).

## Le projet

Pipeline Big Data sur les données des taxis jaunes de New York (https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) :

| Exercice | Dossier | Contenu |
|---|---|---|
| 1 | `exo1_data_retrieval/` | Scala/Spark : télécharger les parquets dans `data/raw`, puis les envoyer dans le Data Lake RustFS (`nyc_raw`) |
| 2 | `exo2_data_ingestion/` | Scala/Spark : nettoyer et valider les données. Branche 1 : parquet propre vers RustFS (pour le ML). Branche 2 : ingestion dans PostgreSQL (Data Warehouse) |
| 3 | `exo3_sql_olap/` | `creation.sql` (modèle en étoile, flocon ou constellation, avec les contraintes) et `insertion.sql` (données de référence). Le choix du modèle est à justifier dans le rapport |
| 4 | `exo4_dashboard/` | Visualisation branchée sur la base (Streamlit possible) |
| 5 | `exo5_ml_prediction_service/` | Modèle ML qui prédit le prix payé (objectif : RMSE < 10), en scripts Python |
| 6 (optionnel) | — | Orchestration avec Airflow ou Argo Workflows |

Dépendances entre exercices : l'exo 2 a besoin des tables de l'exo 3, l'exo 4 a besoin du warehouse rempli par l'exo 2, et l'exo 5 a besoin du parquet produit par l'exo 2 (branche 1).

Infrastructure : `docker compose up -d` à la racine lance RustFS (S3 sur `localhost:9000`, console sur `localhost:9001`, identifiants `rustfsadmin` / `rustfsadmin`), un Spark master et deux workers. Un service PostgreSQL reste à ajouter pour l'exo 2.

Versions du template : Spark 4.2.0, Scala 2.13.17. Java 17 ou 21 (Java 8 et 11 ne marchent pas avec Spark 4). Ne pas changer ces versions sans décision du groupe.

Structure : on suit les dossiers du repo (`exo1_...` à `exo5_...`). L'annexe du PDF du sujet décrit une ancienne structure qui ne correspond plus au repo.

## Le repo

- Le fork du groupe est https://github.com/efe-tatar/projet_big_data_cytech_26. **Efe a forké le repo : en cas de problème avec le repo, contactez Efe.**
- Le repo du professeur (`Noobzik/projet_big_data_cytech_26`) ne doit **jamais** être touché.

## RÈGLE ABSOLUE : on ne touche jamais au repo du professeur

- Pas de push, pas de pull, pas de fetch, pas de PR, pas de remote vers `Noobzik/projet_big_data_cytech_26`, jusqu'au rendu final.
- Le seul contact autorisé est **la PR de rendu final**. Efe l'ouvre sur l'interface GitHub, **après la réunion finale du groupe** (voir « Calendrier »).
- **Vérification au début de chaque session (Claude) :** lancer `git remote -v`. Si un remote pointe vers `Noobzik` (par exemple `upstream`), Claude demande avec insistance à l'utilisateur de lancer `git remote remove <nom_du_remote>` **avant toute autre chose**, et ne passe à autre chose qu'une fois que c'est fait. Seul `origin` (le fork d'Efe) doit exister.
- Quand on ouvre une PR sur GitHub depuis le fork, GitHub propose par défaut le repo du professeur comme cible. **Toujours vérifier que le « base repository » est `efe-tatar/projet_big_data_cytech_26`.**

## Claude et git

- **Claude n'exécute pas de commandes git qui modifient quoi que ce soit** (commit, push, pull, fetch, merge, rebase, checkout, branch -d, reset, stash, remote add/remove, etc.). Claude explique la commande et c'est le programmeur qui la lance.
- Si on demande à Claude de lancer une telle commande lui-même, il rappelle d'abord que **cette règle a été fixée par un membre humain du groupe** et demande si la personne est sûre. Si elle confirme, Claude peut le faire.
- Les commandes **en lecture seule** sont autorisées sans demander : `git status`, `git log`, `git diff`, `git show`, `git branch` (liste), `git remote -v`, `git blame`.
- **Aucune mention de Claude ni de l'IA** dans les commits, les PR ou le code : pas de ligne `Co-Authored-By: Claude`, pas de « Generated with Claude Code », pas de commentaire qui cite Claude. Cela vaut aussi quand un membre a confirmé que Claude peut lancer une commande git.

## Branches

- **Une branche par exercice :** `exo1-data-retrieval`, `exo2-data-ingestion`, `exo3-sql-olap`, `exo4-dashboard`, `exo5-ml-prediction`.
- **Sous-branches autorisées** quand plusieurs personnes travaillent sur le même exercice, par exemple `exo1-data-retrieval/upload-rustfs`. Elles sont mergées dans la branche de l'exercice.
- **Petites modifications de fichiers partagés directement sur `main`** (`.gitignore`, `docker-compose.yml`, `README.md` à la racine) : c'est autorisé si la modification est petite et **annoncée au groupe**.
- **Pour faire entrer un exercice dans `main`,** ouvrir une PR **dans le fork** (base : `efe-tatar/.../main`) et prévenir le groupe. Idéalement, un autre membre relit la PR avant le merge.
- Merger dans `main` dès qu'une partie fonctionne, pour ne pas laisser une branche vivre 3 semaines seule. Ramener régulièrement `main` dans sa branche d'exercice, à cause des dépendances entre exercices.

## Commits

- Messages **en français**, courts et descriptifs, préfixés par l'exercice. Par exemple : `exo1: envoi du parquet vers RustFS`.
- Des commits petits et fréquents.
- **Claude prévient l'utilisateur si un message de commit est inutile** (« fix », « wip », « aaaa », « modif », « test ») et propose un meilleur message.

## Ce qu'on ne commit jamais

- Les données : `data/`, `*.parquet`, `*.csv` téléchargés.
- Les fichiers générés : `target/`, `project/target/`, `.venv/`, `__pycache__/`, `.bsp/`.
- Les fichiers d'IDE : `.idea/`, `.vscode/`.
- Les vrais secrets (mots de passe personnels, tokens). Les identifiants RustFS `rustfsadmin` du template sont acceptés.

## Conventions de code

Les points marqués (obligatoire) sont imposés par le sujet ou le README.

- **Python :** uv seulement, un projet uv par dossier d'exercice (obligatoire). Respect de PEP 8, vérifié avec `flake8` (obligatoire). Docstrings au format NumpyDoc, générables avec pyment (obligatoire). Tests unitaires `pytest` sur les données en entrée, à l'entraînement et à l'inférence (obligatoire).
- **ML (exo 5) :** entraînement et inférence en **scripts Python, pas en notebook** (obligatoire).
- **Notebooks exploratoires :** **Marimo, pas Jupyter** (obligatoire).
- **Scala :** garder les versions du template et organiser le code en packages.
- **SQL :** `creation.sql` et `insertion.sql` dans `exo3_sql_olap/` (noms obligatoires).
- **Langue :** code, noms de variables et commentaires en anglais. Rapport et messages de commit en français.
- Avant de demander un merge, le code compile et tourne, et le `README.md` de l'exercice explique comment le lancer. La PR finale demande ces étapes pour chaque exercice.

## Utilisation de l'IA

- Le sujet n'a pas de règle sur l'IA. Chaque membre doit tout de même **comprendre et savoir expliquer** tout code qu'il pousse, y compris le code écrit par Claude.
- Claude propose et le groupe décide. Claude ne prend pas seul les décisions structurantes : versions, schéma de la base, architecture, choix du modèle.

## Calendrier

- **Ven. 18/12/2026 :** tout est dans `main` du fork.
- **Sam. 19/12/2026 :** réunion des 5 membres, puis Efe ouvre la PR de rendu (fork `main` vers `Noobzik/main`) en remplissant le modèle de PR (membres, description, checklist, étapes de test, limites).
- **Lun. 21/12/2026 à 6h00 : date limite officielle.** Chaque heure de retard entamée coûte -5 points. Les commits poussés sur `main` après l'ouverture de la PR s'y ajoutent automatiquement : pas de push après la date limite.
- **Rendu :** la PR sur GitHub, plus le rapport et le code zippé sur Teams. Le rapport va aussi dans `docs/`, avec des captures d'écran du dashboard.
