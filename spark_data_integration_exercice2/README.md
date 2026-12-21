# Exercice 2 : nettoyage et ingestion

Un seul job lit `nyc_raw`, applique les règles de validation, puis écrit deux sorties :

- branche 1 : parquet propre dans `nyc_clean`, pour le machine learning ;
- branche 2 : lignes au format du flocon, insérées dans `fact_trip`.

Avant d'écrire les règles, on peut explorer un mois :

```bash
sbt "runMain fr.cytech.integration.Explore"
```

## Règles

Deux corrections, sans supprimer la course :

- `RatecodeID` vide devient 99 (code officiel « inconnu ») ;
- `passenger_count = 0` devient vide.

Ensuite on rejette la course si un code est hors dictionnaire, si la date n'est pas dans le mois du fichier, si la durée est nulle ou dépasse 24 h, si la distance arrondie à 2 décimales est nulle ou dépasse 100 miles, ou si les montants sont incohérents.

Les courses Flex Fare (`payment_type = 0`) ont souvent des champs vides. On les garde.

## Lancer

Le schéma de l'exercice 3 doit déjà être créé.

```bash
sbt "runMain fr.cytech.integration.Main 2025-01 2025-02 2026-10"
```

Spark tourne en UTC, pour éviter un décalage possible des dates TLC (heure de New York, sans fuseau) sur une machine à l'heure de Paris. En cas de relance, la branche 2 supprime d'abord les courses du mois.

## Tests

```bash
sbt test
```

Les tests couvrent chaque règle de nettoyage, les chemins `nyc_raw` / `nyc_clean`, et les bornes de mois de la branche 2. Pas besoin de RustFS ni de PostgreSQL.
