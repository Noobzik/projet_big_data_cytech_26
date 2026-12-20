# Modèle du Data Warehouse (exercice 3)

Modèle en flocon, créé par `exo3_sql_olap/creation.sql` dans la base `nyc_dw`.

## Grain

Une ligne de `fait_course` est une course de taxi jaune conforme au contrat de données (exercice 2, `docs/contrat-donnees.md`).

## Colonnes du dictionnaire TLC : mesures et clés

Source : *Data Dictionary – Yellow Taxi Trip Records* de la NYC TLC, colonnes du fichier parquet.

| Colonne TLC | Rôle | Dans `fait_course` |
|---|---|---|
| `VendorID` | clé | `vendor_id` → `dim_vendeur` |
| `tpep_pickup_datetime` | clé et attribut | `date_id` → `dim_date`, et `pickup_datetime` (heure exacte) |
| `tpep_dropoff_datetime` | attribut | `dropoff_datetime` |
| `passenger_count` | mesure | `passenger_count` |
| `trip_distance` | mesure | `trip_distance` (miles) |
| `RatecodeID` | clé | `rate_code_id` → `dim_code_tarif` |
| `store_and_fwd_flag` | attribut | `store_and_fwd` (booléen, gardé dans le fait : 2 valeurs, pas de dimension) |
| `PULocationID` | clé | `pu_location_id` → `dim_zone` (zone de départ) |
| `DOLocationID` | clé | `do_location_id` → `dim_zone` (zone d'arrivée) |
| `payment_type` | clé | `payment_type_id` → `dim_type_paiement` |
| `fare_amount` | mesure | `fare_amount` ($) |
| `extra` | mesure | `extra` ($) |
| `mta_tax` | mesure | `mta_tax` ($) |
| `tip_amount` | mesure | `tip_amount` ($) |
| `tolls_amount` | mesure | `tolls_amount` ($) |
| `improvement_surcharge` | mesure | `improvement_surcharge` ($) |
| `total_amount` | mesure | `total_amount` ($) |
| `congestion_surcharge` | mesure | `congestion_surcharge` ($) |
| `Airport_fee` | mesure | `airport_fee` ($) |
| `cbd_congestion_fee` (depuis 2025) | mesure | `cbd_congestion_fee` ($, 0 avant 2025) |
| (calculée) | mesure | `duree_minutes` : arrivée moins départ |

Mesures : les montants, la distance, le nombre de passagers et la durée. Elles s'additionnent ou se moyennent par jour, par zone, par mode de paiement…

## Dimensions et niveaux

| Dimension | Table | Clé dans le fait | Niveaux | Découpée en sous-tables | Remplie par |
|---|---|---|---|---|---|
| Temps | `dim_date` | `date_id` (AAAAMMJJ) | jour → mois → trimestre → année, plus jour de la semaine et week-end | non | job Spark (exercice 2) |
| Zone de départ et d'arrivée | `dim_zone` | `pu_location_id`, `do_location_id` | zone → arrondissement, zone → zone de service | oui : `dim_arrondissement`, `dim_zone_service` | `insertion.sql` |
| Paiement | `dim_type_paiement` | `payment_type_id` | un seul niveau | non | `insertion.sql` |
| Tarif | `dim_code_tarif` | `rate_code_id` | un seul niveau | non | `insertion.sql` |
| Vendeur | `dim_vendeur` | `vendor_id` | un seul niveau | non | `insertion.sql` |

La zone est la seule dimension découpée. Les 265 zones de `taxi_zone_lookup.csv` se rangent dans 8 arrondissements et 5 zones de service. Le temps garde ses niveaux en colonnes : ils se calculent depuis la date, et des sous-tables ajouteraient des jointures sans rien éviter de répéter.

## Schéma

Les flèches vont de la table qui porte la clé étrangère vers la table référencée. `dim_zone` est référencée deux fois, pour le départ et pour l'arrivée.

```mermaid
erDiagram
    fait_course }o--|| dim_vendeur : "vendor_id"
    fait_course }o--|| dim_date : "date_id"
    fait_course }o--|| dim_zone : "pu_location_id (départ)"
    fait_course }o--|| dim_zone : "do_location_id (arrivée)"
    fait_course }o--|| dim_code_tarif : "rate_code_id"
    fait_course }o--|| dim_type_paiement : "payment_type_id"
    dim_zone }o--|| dim_arrondissement : "arrondissement_id"
    dim_zone }o--|| dim_zone_service : "zone_service_id"

    fait_course {
        bigint course_id PK
        smallint vendor_id FK
        integer date_id FK
        smallint pu_location_id FK
        smallint do_location_id FK
        smallint rate_code_id FK
        smallint payment_type_id FK
        timestamp pickup_datetime
        timestamp dropoff_datetime
        boolean store_and_fwd
        smallint passenger_count
        numeric trip_distance
        numeric duree_minutes
        numeric fare_amount
        numeric extra
        numeric mta_tax
        numeric tip_amount
        numeric tolls_amount
        numeric improvement_surcharge
        numeric congestion_surcharge
        numeric airport_fee
        numeric cbd_congestion_fee
        numeric total_amount
    }
    dim_date {
        integer date_id PK
        date date_complete
        smallint annee
        smallint trimestre
        smallint mois
        smallint jour
        smallint jour_semaine
        boolean est_weekend
    }
    dim_zone {
        smallint location_id PK
        varchar nom
        smallint arrondissement_id FK
        smallint zone_service_id FK
    }
    dim_arrondissement {
        smallint arrondissement_id PK
        varchar nom
    }
    dim_zone_service {
        smallint zone_service_id PK
        varchar nom
    }
    dim_vendeur {
        smallint vendor_id PK
        varchar nom
    }
    dim_code_tarif {
        smallint rate_code_id PK
        varchar libelle
    }
    dim_type_paiement {
        smallint payment_type_id PK
        varchar libelle
    }
```

## Pourquoi un flocon

- **Le contrat de l'équipe** : le sujet décrit le contrat d'intégration comme un modèle en flocon.
- **Une vraie hiérarchie** : les 265 zones se rangent dans 8 arrondissements et 5 zones de service. Les normaliser évite de répéter un nom d'arrondissement sur 265 lignes et impose une seule orthographe.
- **Étoile écartée** : elle économise une jointure, mais duplique l'arrondissement et la zone de service dans `dim_zone`.
- **Constellation écartée** : le projet n'a qu'un seul fait, la course.

## Contraintes

Elles reprennent le contrat : clés primaires et étrangères, `NOT NULL`, et des `CHECK` (montants positifs ou nuls, au moins un passager, arrivée après départ, taxes à valeurs fixes). Des index couvrent la date et les zones de départ et d'arrivée.
