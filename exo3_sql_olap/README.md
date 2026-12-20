# Ex 3 : Data Warehouse et modèle multidimensionnel (SQL PostgreSQL 17)

| Fichier | Rôle |
|---|---|
| `creation.sql` | crée le modèle en flocon, ses contraintes, la partition mensuelle des faits, les tables de suivi des chargements et les agrégats du tableau de bord |
| `insertion.sql` | insère les données de référence : codes du dictionnaire de la TLC, 265 zones de `references/taxi_zone_lookup.csv`, calendrier 2009-2035, 1 440 minutes |

`docker compose up -d` exécute les deux scripts, dans cet ordre, à la première création du conteneur `postgres`
(volume `pg-data` vide). La base est alors prête, vide de toute course : c'est l'Ex 2 (branche 2) qui remplit
`fact_trip`.

## Le modèle

```mermaid
erDiagram
    fact_trip }o--|| dim_date : "pickup_date_id"
    fact_trip }o--|| dim_time : "pickup_time_id"
    fact_trip }o--|| dim_location : "pickup_location_id"
    fact_trip }o--|| dim_location : "dropoff_location_id"
    fact_trip }o--|| dim_vendor : "vendor_id"
    fact_trip }o--|| dim_rate_code : "rate_code_id"
    fact_trip }o--|| dim_payment_type : "payment_type_id"
    dim_location }o--|| dim_borough : "borough_id"
    dim_location }o--|| dim_service_zone : "service_zone_id"
```

- **Grain** : une ligne de `fact_trip` = une course validée par l'Ex 2.
- **Mesures** : distance, durée, nombre de passagers et les dix montants du contrat (`fare_amount` … `total_amount`).
- **Dimensions** : quand (`dim_date`, `dim_time`), où (`dim_location`, deux fois : départ et arrivée), qui
  (`dim_vendor`), quel tarif (`dim_rate_code`), quel paiement (`dim_payment_type`). `store_and_forward` et
  `request_source` restent dans la table de faits (dimensions « dégénérées » : un seul attribut, pas de table).
- **Le flocon** : `dim_location` n'est pas dénormalisée ; elle pointe vers `dim_borough` (arrondissement) et
  `dim_service_zone` (type de zone).

## Pourquoi un flocon

Le sujet laisse le choix entre étoile, flocon et constellation (Projet p. 2), mais il décrit le contrat de l'équipe
comme « un modèle en flocon » (p. 1) et demande un `creation.sql` qui crée « les tables en flocons » (p. 2). Le
flocon est le seul choix compatible avec les trois phrases. Il est aussi naturel ici :

- la géographie forme une hiérarchie réelle (zone → arrondissement, zone → type de zone). La normaliser évite de
  répéter le nom de l'arrondissement dans les 265 zones et permet d'enrichir un arrondissement sans toucher aux zones ;
- le coût est faible : une jointure de plus vers des tables de 8 et 5 lignes ;
- une constellation n'aurait de sens qu'avec plusieurs processus métier (plusieurs tables de faits) : les données ne
  décrivent que des courses.

## Contraintes

- clés primaires sur toutes les tables ; clés étrangères de `fact_trip` vers ses 6 tables de dimension (7 clés, car
  `dim_location` sert au départ et à l'arrivée) et de `dim_location` vers ses deux sous-dimensions, 9 en tout ;
- `NOT NULL` partout où le contrat impose une valeur. Les colonnes que les courses Flex Fare laissent vides
  (`passenger_count`, `congestion_surcharge`, `airport_fee`, `store_and_forward`) acceptent null. Un `RatecodeID`
  absent est chargé avec le code 99 du dictionnaire (« Null/unknown ») ;
- `CHECK`, en dernier garde-fou : les mêmes bornes que la validation de l'Ex 2 (montants de 0 à 1 000 $, distance de
  0 à 100 miles, durée de 1 s à 6 h, passagers de 0 à 9, format de `request_source`…).

## Choix techniques

- **Partition par mois** (`PARTITION BY RANGE (pickup_date_id)`), une par fichier source, créée par
  `ensure_fact_trip_partition(date)`. Recharger un mois vide d'abord sa partition (`TRUNCATE`, instantané) : relancer
  l'Ex 2 ne crée ni doublon ni espace perdu.
- **Pas d'index B-tree sur les clés étrangères des faits** : les analyses agrègent des mois entiers (lecture
  séquentielle, jointures par hachage avec de petites dimensions), et chaque index coûterait environ 0,3 Go pour
  45 M de lignes (28 Mio mesurés sur la partition d'octobre 2026).
- **Agrégats** (`mv_daily_summary`, `mv_hourly_profile`, `mv_zone_monthly`) : des vues matérialisées de 2 000 à
  18 000 lignes pour l'année, rafraîchies par `refresh_dashboard_views()` à la fin de chaque exécution de l'Ex 2, pour
  que le tableau de bord réponde vite.
- **Suivi des chargements** : `etl_load_log` (lignes lues, valides, rejetées, chargées, par mois et par exécution)
  et `etl_rejection_stats` (rejets par règle).

## Vérifier

```bash
docker exec -it postgres psql -U nyc -d nyc_dw            # mot de passe et noms : .env.example
\dt+                                                       # tables et tailles
SELECT count(*) FROM dim_location;                         -- 265
```

Pour recréer la base à vide (les scripts ne s'exécutent que sur un volume vide) :

```bash
docker compose rm -sf postgres
docker volume rm "$(basename "$PWD")_pg-data"               # depuis la racine du dépôt
docker compose up -d postgres
```
