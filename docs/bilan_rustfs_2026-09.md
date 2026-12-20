# Taxis jaunes — branche RustFS — 2026-09

Source `s3a://taxi-datalake/nyc_raw/yellow_tripdata_2026-09.parquet`

Parquet nettoyé et relu `s3a://taxi-datalake/nyc_clean/yellow_tripdata_2026-09.parquet`

**3876044 courses** à l’entrée et à la relecture. Les 21 colonnes d’origine sont conservées.
Le schéma et la somme des empreintes XXH64 de toutes les lignes et colonnes relues concordent (`7388314930472761485336`).

Chaque contrôle bloquant doit compter zéro course avant publication. Les autres cas sont conservés dans l’historique.
La colonne `indicateurs_qualite` énumère les observations par course. Une liste vide signifie que les contrôles de signalement sont passés.
Un tarif absent reste NULL. Le code 99 reste identifiable. Les effectifs passagers et les distances à zéro sont signalés. Les montants négatifs conservent leur signe.
Les règles par code reprennent le dictionnaire TLC. Les contrôles de complétude, de cohérence, de valeurs finies et de mois sont les choix de l’équipe.
La source de réservation est conservée en texte. Le dictionnaire TLC de mars 2025 ne précise pas de liste de valeurs pour ce champ.

| Type | Contrôle | Condition Spark SQL | Courses |
|---|---|---|---:|
| Bloquante | `fournisseur_invalide` | `VendorID IS NULL OR VendorID NOT IN (1,2,6,7)` | 0 |
| Bloquante | `paiement_invalide` | `payment_type IS NULL OR payment_type NOT IN (0,1,2,3,4,5,6)` | 0 |
| Bloquante | `tarif_hors_liste` | `RatecodeID NOT IN (1,2,3,4,5,6,99)` | 0 |
| Bloquante | `transmission_hors_liste` | `store_and_fwd_flag NOT IN ('Y','N')` | 0 |
| Bloquante | `horaires_invalides` | `tpep_pickup_datetime IS NULL OR tpep_dropoff_datetime IS NULL OR tpep_dropoff_datetime < tpep_pickup_datetime` | 0 |
| Bloquante | `passagers_invalides` | `passenger_count < 0 OR passenger_count <> floor(passenger_count)` | 0 |
| Bloquante | `distance_invalide` | `trip_distance IS NULL OR trip_distance < 0` | 0 |
| Bloquante | `montant_principal_absent` | `fare_amount IS NULL OR total_amount IS NULL` | 0 |
| Bloquante | `valeur_non_finie` | `(isnan(fare_amount) OR abs(CAST(fare_amount AS DOUBLE)) = CAST('Infinity' AS DOUBLE)) OR (isnan(extra) OR abs(CAST(extra AS DOUBLE)) = CAST('Infinity' AS DOUBLE)) OR (isnan(mta_tax) OR abs(CAST(mta_tax AS DOUBLE)) = CAST('Infinity' AS DOUBLE)) OR (isnan(tip_amount) OR abs(CAST(tip_amount AS DOUBLE)) = CAST('Infinity' AS DOUBLE)) OR (isnan(tolls_amount) OR abs(CAST(tolls_amount AS DOUBLE)) = CAST('Infinity' AS DOUBLE)) OR (isnan(improvement_surcharge) OR abs(CAST(improvement_surcharge AS DOUBLE)) = CAST('Infinity' AS DOUBLE)) OR (isnan(total_amount) OR abs(CAST(total_amount AS DOUBLE)) = CAST('Infinity' AS DOUBLE)) OR (isnan(trip_distance) OR abs(CAST(trip_distance AS DOUBLE)) = CAST('Infinity' AS DOUBLE)) OR (isnan(congestion_surcharge) OR abs(CAST(congestion_surcharge AS DOUBLE)) = CAST('Infinity' AS DOUBLE)) OR (isnan(Airport_fee) OR abs(CAST(Airport_fee AS DOUBLE)) = CAST('Infinity' AS DOUBLE)) OR (isnan(cbd_congestion_fee) OR abs(CAST(cbd_congestion_fee AS DOUBLE)) = CAST('Infinity' AS DOUBLE))` | 0 |
| Indicateur | `tarif_absent` | `RatecodeID IS NULL` | 1190413 |
| Indicateur | `tarif_code_99` | `RatecodeID = 99` | 96707 |
| Indicateur | `transmission_absente` | `store_and_fwd_flag IS NULL` | 1190413 |
| Indicateur | `passagers_absents` | `passenger_count IS NULL` | 1190413 |
| Indicateur | `passagers_zero` | `passenger_count = 0` | 10537 |
| Indicateur | `distance_zero` | `trip_distance = 0` | 147158 |
| Indicateur | `tarif_compteur_negatif` | `fare_amount < 0` | 14190 |
| Indicateur | `total_negatif` | `total_amount < 0` | 14688 |
| Indicateur | `zone_depart_a_verifier` | `PULocationID IS NULL OR PULocationID NOT BETWEEN 1 AND 265 OR PULocationID <> floor(PULocationID)` | 0 |
| Indicateur | `zone_arrivee_a_verifier` | `DOLocationID IS NULL OR DOLocationID NOT BETWEEN 1 AND 265 OR DOLocationID <> floor(DOLocationID)` | 0 |
| Indicateur | `depart_hors_mois` | `date_format(tpep_pickup_datetime, 'yyyy-MM') <> '2026-09'` | 22 |
| Indicateur | `composante_tarifaire_absente` | `extra IS NULL OR mta_tax IS NULL OR tip_amount IS NULL OR tolls_amount IS NULL OR improvement_surcharge IS NULL OR congestion_surcharge IS NULL OR Airport_fee IS NULL OR cbd_congestion_fee IS NULL` | 1190413 |
| Indicateur | `composante_tarifaire_negative` | `extra < 0 OR mta_tax < 0 OR tip_amount < 0 OR tolls_amount < 0 OR improvement_surcharge < 0 OR congestion_surcharge < 0 OR Airport_fee < 0 OR cbd_congestion_fee < 0` | 14669 |
| Indicateur | `source_demande_absente` | `request_source IS NULL OR trim(request_source) = ''` | 2685952 |
| Bilan | `tarif_et_transmission_absents` | `RatecodeID IS NULL AND store_and_fwd_flag IS NULL` | 1190413 |

## Reproduire le résultat

Depuis le dossier de l’exercice 2 avec le Parquet brut du mois dans RustFS,

```bash
docker compose up -d rustfs
sbt "runMain NettoyerTaxisJaunes 2026-09"
```

Le compartiment RustFS de chaque ordinateur est local. Le collègue peut y charger le fichier brut avec l’exercice 1. Une relance sur le même mois vérifie l’objet existant.

[Dictionnaire des taxis jaunes](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf) · [Référentiel des zones](https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv)
