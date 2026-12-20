# Contrat de données des courses Yellow Taxi (exercice 2)

Source : *Data Dictionary – Yellow Taxi Trip Records* de la NYC TLC, et le schéma réel du fichier `yellow_tripdata_2024-01.parquet`. Le code est dans `exo2_data_ingestion/src/main/scala/Contrat.scala`, les tests dans `MainSpec.scala`.

Une ligne valide respecte toutes les règles. Une ligne rejetée garde la liste des colonnes en faute (`motifs_rejet`), ce qui permet de compter les rejets par colonne.

## Colonnes

Le type est celui que Spark lit dans le fichier de janvier 2024. La règle 2.4 vérifie la famille du type (nombre, horodatage, texte), parce que le type exact change d'une année à l'autre : par exemple, `passenger_count` est un entier en 2024 et un décimal en 2023.

Null permis : non, pour toutes les colonnes. Une valeur nulle rend la ligne non conforme.

| Colonne | Type (2024-01) | Famille vérifiée | Valeurs autorisées | Règle |
|---|---|---|---|---|
| `VendorID` | integer | nombre | 1 Creative Mobile Technologies, 2 Curb Mobility, 6 Myle Technologies, 7 Helix | 2.7 codes |
| `tpep_pickup_datetime` | timestamp_ntz | horodatage | dans le mois du fichier | 2.6 dates |
| `tpep_dropoff_datetime` | timestamp_ntz | horodatage | strictement après la prise en charge | 2.6 dates |
| `passenger_count` | long | nombre | au moins 1 | 2.5 montants |
| `trip_distance` | double | nombre | strictement positive (miles) | 2.5 montants |
| `RatecodeID` | long | nombre | 1 Standard, 2 JFK, 3 Newark, 4 Nassau ou Westchester, 5 Négocié, 6 Groupe, 99 Inconnu | 2.7 codes |
| `store_and_fwd_flag` | string | texte | Y ou N | 2.7 codes |
| `PULocationID` | integer | nombre | zone TLC de 1 à 265 (264 Unknown, 265 Outside of NYC) | 2.7 codes |
| `DOLocationID` | integer | nombre | zone TLC de 1 à 265 | 2.7 codes |
| `payment_type` | long | nombre | 0 Flex Fare, 1 Carte, 2 Espèces, 3 Gratuit, 4 Litige, 5 Inconnu, 6 Annulé | 2.7 codes |
| `fare_amount` | double | nombre | positif ou nul | 2.5 montants |
| `extra` | double | nombre | positif ou nul | 2.5 montants |
| `mta_tax` | double | nombre | 0 ou 0,50 $ | 2.5 montants |
| `tip_amount` | double | nombre | positif ou nul | 2.5 montants |
| `tolls_amount` | double | nombre | positif ou nul | 2.5 montants |
| `improvement_surcharge` | double | nombre | 0, 0,30 $ (jusqu'à 2022) ou 1,00 $ | 2.5 montants |
| `total_amount` | double | nombre | positif ou nul | 2.5 montants |
| `congestion_surcharge` | double | nombre | positif ou nul | 2.5 montants |
| `Airport_fee` | double | nombre | 0, 1,25 $ (jusqu'à 2022) ou 1,75 $ | 2.5 montants |
| `cbd_congestion_fee` | double | nombre | positif ou nul. Colonne facultative : elle n'existe qu'à partir de janvier 2025 | 2.5 montants |

Les noms de colonnes sont comparés sans tenir compte de la casse : le fichier écrit `Airport_fee`, le contrat `airport_fee`.

## Règles

| Règle | Fonction | Ce qu'elle fait |
|---|---|---|
| 2.4 colonnes et types | `Contrat.verifierColonnes` | Arrête le job si une colonne du contrat manque ou n'a pas la bonne famille de type. Le message liste chaque colonne en faute |
| 2.5 nulls et montants | `Contrat.reglesNullsEtMontants` | Montants positifs ou nuls, taxes à valeurs fixes, au moins un passager, distance strictement positive |
| 2.6 dates | `Contrat.reglesDates` | Prise en charge dans le mois du fichier, arrivée strictement après la prise en charge |
| 2.7 codes | `Contrat.reglesCodes` | Vendeur, code tarif, flag, zones et mode de paiement dans les listes du dictionnaire |
| 2.8 bilan | `Contrat.controler`, `Contrat.bilan` | Applique 2.5 à 2.7 (une valeur nulle est toujours non conforme), puis compte total, valides et rejetées, en vérifiant que valides + rejetées = total |

## Choix

Le fichier de janvier 2024 a été profilé avant d'écrire les règles :

- **Pas de règle « total = somme des montants »** : chez le vendeur 1, `extra` contient déjà la congestion surcharge. Cette règle aurait rejeté 761 838 courses (25,7 %), la plupart à cause de cette seule convention.
- **Les courses Flex Fare sont rejetées** : leurs 140 162 lignes (`payment_type` 0) n'ont ni passagers, ni code tarifaire, ni flag, ni surcharges (valeurs nulles).
- **Les valeurs extrêmes sont gardées** (une distance de 15 400 miles, une course de 157 h) : le contrat ne fixe aucune borne. L'exercice 5 les filtre pour le modèle. La plus grande distance du fichier (312 722 miles) est une course Flex Fare, donc rejetée.

Résultat pour janvier 2024 : 2 964 624 lignes lues, 2 724 055 valides, 240 569 rejetées (8,1 %).
