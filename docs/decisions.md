# Decisions de conception

## Questions metier

- Combien de courses et quel chiffre d'affaires sont observes par mois ?
- Quel est le prix moyen et la distance moyenne par mois, fournisseur et zone ?
- Quels moyens de paiement et quelles heures concentrent le plus de courses ?
- Comment le volume, le prix moyen et les recettes evoluent-ils avant et apres le 5 janvier 2025 ?
- Quel est le taux de rejet par mois et par regle de qualite ?
- Quelles zones de depart et d'arrivee concentrent les courses ?

## Modele OLAP

Le projet utilise un modele en flocon. `fact_trip` contient les mesures d'une course et les cles des dimensions de date, heure, fournisseur, tarif, paiement et localisation. `dim_location` est normalisee vers `dim_borough` et `dim_service_zone`, qui constituent la partie flocon. La localisation est referencee deux fois par les courses : depart et arrivee.

Ce choix evite de dupliquer les attributs de borough et de zone de service dans chaque ligne de localisation. Il permet aussi de servir les memes dimensions au dashboard et au chargement JDBC Spark.

## Contrat entre Spark et PostgreSQL

- Les tables analytiques restent dans le schema `public` pour simplifier les ecritures JDBC de l'exo 2.
- Les tables techniques sont dans le schema `ops`.
- Les dates sont stockees dans `dim_date` et les heures dans `dim_time`.
- Les montants sont stockes en `NUMERIC(12, 2)`.
- Les identifiants de localisation TLC restent distincts des cles techniques de `dim_location`.
- Les donnees de reference des zones proviennent du referentiel officiel TLC deja charge dans `dim_location`.
  La carte choroplethe necessite encore le fichier geospatial TLC (GeoJSON ou Parquet geospatial) pour dessiner les limites.
