# Validation de l'exercice 6 — Airflow

## Périmètre

DAG `nyc_taxi_integration`, lancement manuel sur `2024-01`, puis vérification du calendrier mensuel. Les 18 tests unitaires des fonctions d'orchestration ont réussi sur données/logs synthétiques ; le test d'intégration Docker/Airflow reste à réaliser sur le poste du groupe. Voir [le guide](../../exo6_orchestration/README.md).

## Preuves à ajouter après le run

- `01-dag-success.png` : quatre tâches réussies du run de janvier 2024 dans Airflow, avec son identifiant ou sa date.
- `02-metriques.png` : log ou XCom de `verifier_sorties`, avec les compteurs et durées réellement relevés.
- `03-planification.png` : calendrier ou prochaine exécution du DAG (le 15 à 03:00 UTC).
- Facultatif : `04-spark.png` : applications/executors Spark pendant le traitement.

Ne pas enregistrer de mot de passe. Le résultat attendu est le même que l'exercice 2 : 2 964 624 lignes brutes, 2 724 055 conformes, 240 569 rejetées, 2 724 055 lignes propres et faits PostgreSQL, 31 jours actifs. Les durées ne doivent pas être inventées. Conserver les logs réels de la recette, et distinguer un lancement manuel réussi d'une exécution automatique effectivement observée.
