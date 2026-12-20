# Exercice 4 — Conception du dashboard

## Objectif

Construire un tableau de bord décisionnel permettant d'analyser l'activité des taxis jaunes de New York à partir du Data Warehouse PostgreSQL.

## Choix technologiques

- Python : développement de l'application.
- UV : gestion des dépendances et reproductibilité.
- Streamlit : interface web interactive.
- Plotly : visualisations interactives.
- Psycopg : connexion à PostgreSQL.
- Pandas : manipulation des résultats des requêtes SQL.
- Python-dotenv : lecture de la configuration centralisée du projet.

Les agrégations sont effectuées directement dans PostgreSQL afin de ne pas charger plusieurs millions de courses dans la mémoire de l'application Python.

## Questions métier

| Question | Indicateur | Visualisation |
|---|---|---|
| À quelles heures la demande est-elle la plus forte ? | Nombre de courses par heure | Histogramme |
| Quels arrondissements concentrent le plus de prises en charge ? | Nombre de courses par arrondissement | Diagramme en barres |
| Comment évoluent les montants facturés ? | Somme quotidienne des montants | Courbe temporelle |
| Quels moyens de paiement sont les plus utilisés ? | Répartition des courses par paiement | Diagramme en anneau |

## Indicateurs clés

- Nombre total de courses conformes.
- Montant total facturé en dollars.
- Prix moyen d'une course.
- Distance moyenne parcourue en miles.

## Source des données

Le dashboard interroge la base analytique PostgreSQL `nyc_dw`, alimentée par la deuxième branche du job Spark de l'exercice 2.

Les paramètres de connexion proviennent du fichier `.env` situé à la racine du dépôt.

## Critères de validation

Les quatre visualisations doivent exploiter les données réelles de PostgreSQL, présenter des axes et unités explicites et permettre de sélectionner une période d'analyse.