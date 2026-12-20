# Suivi du projet — NYC Yellow Taxi

**Rendu : lundi 21 décembre 2026 à 6h00** (−5 pts par heure de retard entamée)
Rendu = Pull Request vers `main` + rapport et code zippé sur Teams.

Légende : ✅ fait · 🟡 en cours · ⬜ à faire

Dernière mise à jour : 03/12/2026

Les exercices 1 à 5 sont réalisés. L’exercice 5 est validé sur le Parquet
nettoyé de RustFS avec une RMSE de 8,61 $. Le rapport commun et le dépôt
final sur Teams restent à finaliser.

## Branches

| Branche | Qui | Contenu | Statut |
|---|---|---|---|
| `main` | équipe | Base commune du projet, exercices 2–3 intégrés | ✅ PR nº 6 fusionnée |
| `samuel-initialisation` | Samuel | template du prof, passation | ✅ poussée |
| `Charles` | Charles | template de Samuel fusionné | 🟡 |
| `anselme-wendpegre-kabore` | Wendpêgré KABORE | Exercice 2 branche PostgreSQL, exercice 3, tests, documentation et preuves réelles | ✅ poussée et intégrée dans `main` par la PR nº 6 |
| `samuel-exo6` | Samuel | Exercice 6 : planification, reprises, alerte, métriques et documentation | 🟡 validé localement ; commit, push et PR à faire |

## Publication des exercices 2–3

| Étape | Qui | Statut |
|---|---|---|
| Commit des modifications et preuves sur `anselme-wendpegre-kabore` | Wendpêgré KABORE | ✅ `4f391cd` |
| Push de la branche personnelle vers `origin` | Wendpêgré KABORE | ✅ effectué et vérifié sur GitHub |
| Rédiger la passation des exercices 2–3 | Wendpêgré KABORE | ✅ [passation](PASSATION_WENDPEGRE.md) |
| Publier la passation et le suivi accompagnant le code | Wendpêgré KABORE | ✅ inclus dans le commit `4f391cd` et la PR nº 6 |
| Ouvrir une PR de `anselme-wendpegre-kabore` vers `main`, avec les validations et liens vers les bilans | Wendpêgré KABORE | ✅ [PR nº 6](https://github.com/Charx19/Projet-Data-Engineering-pour-l-intelligence-Artificielle/pull/6) |
| Fusionner la contribution dans `main` | Wendpêgré KABORE | ✅ fusion `2296647`, le 11/11/2026 |
| Relire le modèle en équipe et partager les éventuels ajustements | équipe | ⬜ |

Le push et l'état `MERGED` de la PR ont été vérifiés sur le dépôt distant.
GitHub indiquait une fusion sans conflit et ne déclarait aucun contrôle CI sur
cette PR lors de la fusion. Les validations locales et réelles sont détaillées
ci-dessous. Cette PR de contribution est distincte du rendu final du projet complet.

## Exercice 1 — Collecte vers le Data Lake (RustFS)

| Tâche | Qui | Statut |
|---|---|---|
| Récupérer le template du prof | Samuel | ✅ |
| Démarrer RustFS + console accessible | Samuel | ✅ |
| Q1. Télécharger un parquet dans `data/raw/nyc_raw` (à la main, sept. 2026) | Samuel | ✅ |
| Q2. Uploader le parquet dans `taxi-datalake/nyc_raw/` (à la main, via la console) | Samuel | ✅ |
| Q1-Q2 automatisés en Scala (`exo1_data_retrieval`) | Charles| ✅|
| Q3. Téléchargement direct site NYC → RustFS en Scala | Charles| ✅|
| Étendre la collecte à la période demandée | Charles| ✅ |
| Tests unitaires | Charles| ✅ |
| Connexion Spark -> RustFS (test écriture/lecture) | Charles | ✅ |
## Exercice 2 — Nettoyage et ingestion multi-branche (Spark/Scala)

| Tâche | Qui | Statut |
|---|---|---|
| Ajouter PostgreSQL au `docker-compose.yml` | Wendpêgré KABORE | ✅ |
| Relire le Parquet brut de septembre 2026 depuis RustFS et examiner son contenu | Samuel | ✅ |
| Valider les données selon le dictionnaire NYC et documenter les règles retenues | Samuel | ✅ |
| Écrire le Parquet nettoyé dans RustFS et vérifier sa relecture | Samuel | ✅ |
| Branche 2 : transformations → ingestion PostgreSQL (après l'exo 3) | Wendpêgré KABORE | ✅ |
| Tests unitaires et intégration PostgreSQL de la branche 2 | Wendpêgré KABORE | ✅ |
| Exécuter les deux branches sur le mois réel : 3 876 044 courses | Wendpêgré KABORE | ✅ |
| Comparer les 26 colonnes métier et les 14 indicateurs entre RustFS et PostgreSQL | Wendpêgré KABORE | ✅ |
| Relancer le mois complet et vérifier l'absence de doublons | Wendpêgré KABORE | ✅ |

## Exercice 3 — Data Warehouse, modèle multidimensionnel (SQL)

| Tâche | Qui | Statut |
|---|---|---|
| Choisir étoile / flocon / constellation (à justifier dans le rapport) | Wendpêgré KABORE | ✅ flocon, justification documentée |
| Relire le modèle et les tables proposées en équipe | équipe | ⬜ |
| `creation.sql` (tables + contraintes) | Wendpêgré KABORE | ✅ |
| `insertion.sql` (données de référence du dictionnaire NYC) | Wendpêgré KABORE | ✅ |
| Exécuter les requêtes OLAP et les contrôles de cohérence sur les données réelles | Wendpêgré KABORE | ✅ |

[Modèle, transformations et commandes des exercices 2–3](EXERCICES_2_3.md).
Validation du 10/11/2026 : 6 tests unitaires et 1 test d'intégration réussis avec
Spark 4.2.0 et PostgreSQL 16.15, puis exécution des deux branches sur le fichier
officiel de septembre : **3 876 044 courses** dans RustFS et PostgreSQL. Une relance
complète conserve cet effectif, les sommes des mesures et l'empreinte des 26 colonnes
métier. Les 14 indicateurs concordent ; références manquantes, incohérences et
staging restant : zéro. Les requêtes OLAP ont été exécutées sur les données réelles.

[Bilan d'exécution et preuves avant/après relance](bilan_postgres_2026-09.md).

## Exercice 4 — Visualisation

| Tâche | Qui | Statut |
|---|---|---|
| EDA en notebook **Marimo** (pas Jupyter) | | ✅ |
| Dashboard connecté à PostgreSQL (projet Python sous **UV**) | | ✅ |
| Captures d'écran pour le rapport | | ✅ |

## Exercice 5 — Machine learning (prédiction du prix)

[Mini-rapport et reproduction](EXERCICE_5.md).

| Tâche | Qui | Statut |
|---|---|---|
| Récupérer le parquet depuis RustFS | Wendpêgré KABORE | ✅ Parquet nettoyé de septembre lu depuis RustFS |
| Script Python d'entraînement + inférence (pas de notebook, projet **UV**) | Wendpêgré KABORE | ✅ Entraînement et inférence sous UV |
| Objectif RMSE < 10 (ou autre métrique justifiée) | Wendpêgré KABORE | ✅ RMSE de 8,606555 $ sur 788 443 courses |
| Docstrings NumpyDoc (pyment) + flake8 (PEP 8) | Wendpêgré KABORE | ✅ Docstrings NumPyDoc et contrôle flake8 |
| Tests unitaires sur les données d'entrée (entraînement et inférence) | Wendpêgré KABORE | ✅ 11 tests unitaires réussis |
| Option : front Streamlit | Wendpêgré KABORE | ✅ [Démonstration](EXERCICE_5.md#démonstration-streamlit) |

## Exercice 6 (optionnel) — Orchestration (Airflow)

| Tâche | Qui | Statut |
|---|---|---|
| 1. Projet UV Airflow + script de lancement | Charles | ✅ |
| 2. DAG de vérification de l'infrastructure (RustFS, PostgreSQL) + test d'échec | Charles | ✅ |
| 3. DAG d'intégration : collecte → nettoyage/ingestion → contrôle, mois en paramètre | Charles | ✅ |
| 4. Planification mensuelle, reprises automatiques, supervision des métriques | Samuel | ✅ |
| 5. Documentation (README, rapport, captures) | Samuel | ✅ |

<!-- debut-validation-exo6 -->
Validation du 03/12/2026 : sept tâches réussies en **5 min 8 s** sur
**2026-09**, **3 876 044 courses** chargées et contrôlées, **écart nul** dans XCom.
Test PostgreSQL arrêté : **trois essais** (deux reprises de cinq minutes),
échec final en **10 min 10 s**, tâches suivantes bloquées et alerte
`[ECHEC_INTEGRATION]` vérifiée dans `attempt=3.log`. PostgreSQL redémarré : `Healthy`.

La planification mensuelle à M−2 est configurée ; premier passage automatique prévu
le **01/01/2027 pour 2026-11**, avec la date de départ du 03/12/2026.
Aucun passage mensuel automatique n'a encore été observé à cette date.

[Mini-rapport de l'exercice 6 et captures](EXERCICE_6.md).
La publication de la contribution `samuel-exo6` et son intégration dans `main`
restent à suivre dans le tableau des branches. Le rapport commun et le rendu Teams
restent distincts de cette validation.
<!-- fin-validation-exo6 -->

## Rendu final

| Tâche | Qui | Statut |
|---|---|---|
| Préparer les explications et preuves des exercices 2–3 dans `docs/` | Wendpêgré KABORE | ✅ [guide](EXERCICES_2_3.md), [bilan](bilan_postgres_2026-09.md) et [preuves](preuves_2026-09/) |
| Mini-rapport (actions des 5 exercices + captures du dashboard) dans `docs/` | | ⬜ |
| Remplir le template de PR (membres, tests, limites) | | ⬜ |
| PR finale vers `main` | | ⬜ |
| Dépôt du zip + rapport sur Teams | | ⬜ |

### Branche RustFS de septembre 2026

[Résultats des contrôles et chemin du Parquet](bilan_rustfs_2026-09.md)
