# Contrat de données, validation (exo 2, branche 1), robustesse de l'exo 1 et CI

*Partie rédigée par JERBI Adem (P2). Code : `exo2_data_ingestion/`
(`src/main/resources/contract/yellow_tripdata.yaml`, `Contract.scala`,
`Validation.scala`, `Lake.scala`, `LakeWriter.scala`, `SparkSettings.scala`,
`ValidatedSink.scala`, `Main.scala`), `exo1_data_retrieval/` (PR #9),
`.github/workflows/ci.yml`.
PR : [#2](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/2),
[#8](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/8),
[#9](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/9).*

## 1. Rôle et périmètre

P2 a écrit la première moitié du job de l'exercice 2 : lire le fichier brut du
mois, le valider selon un contrat de données, puis écrire les courses valides
dans `nyc_clean/` et les autres dans `quarantine/`. La branche 2 de P1 reçoit
ensuite les courses valides pour les charger dans PostgreSQL.

| Sujet | Contenu | PR |
|---|---|---|
| Exo 2, branche 1 | contrat YAML, validation, `nyc_clean/` et `quarantine/`, rejets par règle | #2 |
| CI | tests Scala et Python, flake8, schéma SQL sur une base neuve, à chaque PR | #8 |
| Exo 1, robustesse | plages de mois, écriture atomique, délais HTTP, codes de sortie, 27 tests | #9 |

P2 a aussi relu et mergé le socle (#1), la branche 2 (#4), l'exercice 5 (#5),
la correction du dashboard pour la CI (#10) et l'exécution sur le cluster
(#12), et relu la partie P1 du rapport (#17).

## 2. Le contrat de données

### 2.1 Pourquoi un contrat séparé du code

Toutes les règles de validation sont dans un seul fichier YAML,
`exo2_data_ingestion/src/main/resources/contract/yellow_tripdata.yaml`. Le code
Scala ne contient aucune règle métier : il lit le contrat et l'applique.

- Changer une règle, c'est modifier une ligne de YAML, pas le code. Le
  contrat se relit sans connaître Scala, et chaque règle a une description et
  sa source en commentaire.
- Le contrat sert de document de référence au groupe : P1 (entrepôt), P3
  (dashboard) et P4 (ML) savent exactement ce que contient `nyc_clean`.
- Le même code peut valider un autre jeu de données avec un autre contrat.

Le contrat est chargé et vérifié au démarrage (`Contract.scala`, SnakeYAML) :
section absente, clé ou colonne en double, type Spark inconnu, règle sans
condition ou nom de règle en double arrêtent le job avec un message clair.
Chaque condition est ensuite analysée par Spark avant toute écriture : une
expression invalide ou non booléenne arrête le job en nommant la règle en
cause.

### 2.2 Structure

| Section | Rôle | Contenu actuel |
|---|---|---|
| `rename` | noms TLC → snake_case | 7 colonnes (`VendorID` → `vendor_id`, `tpep_pickup_datetime` → `pickup_datetime`, `Airport_fee` → `airport_fee`…) |
| `missing_columns` | colonne absente de certains fichiers, ajoutée avec une valeur | `cbd_congestion_fee: 0.0` |
| `fill_nulls` | null remplacé par une valeur | `ratecode_id: 99` |
| `output_schema` | colonnes de `nyc_clean`, dans l'ordre, avec leur type | 20 colonnes |
| `rules` | expressions Spark SQL qui doivent être vraies | 14 règles |

Le snake_case vient de PostgreSQL, qui met en minuscules les noms sans
guillemets : les mêmes noms servent du parquet jusqu'à `fact_trip`.

## 3. La validation, étape par étape

`Validation.scala` ne contient que des fonctions pures sur des DataFrames,
sans lecture ni écriture : elles se testent sans S3 ni PostgreSQL. Les étapes
s'appliquent toujours dans le même ordre.

1. **Renommage.** La recherche des colonnes ignore la casse : `Airport_fee`
   et `airport_fee` (la casse varie selon les années) donnent la même colonne.
2. **Colonnes manquantes.** `cbd_congestion_fee` n'existe qu'à partir de
   2025 ; elle est ajoutée avec 0 pour les mois antérieurs (section 5.2).
3. **Valeurs par défaut.** `ratecode_id` null devient 99 (section 5.1).
4. **Conversion vers `output_schema`.** Chaque colonne est convertie avec
   `try_cast`, qui donne null au lieu d'arrêter le job si la valeur ne se
   convertit pas. Un null de conversion ne doit pas passer pour un null de la
   source, donc chaque valeur est contrôlée : si elle était non nulle et que
   la conversion la perd, la raison `type_invalide:<colonne>` est ajoutée.
   Entre deux types numériques, le contrôle se fait par aller-retour : la
   valeur convertie est reconvertie dans le type d'origine et comparée à la
   source. Un `passenger_count` de 1,5 converti en `int` donne 1, l'aller-retour
   donne 1,0 ≠ 1,5 : la ligne est rejetée au lieu d'être tronquée en silence.
   Une colonne du schéma absente après les étapes 1 à 3 arrête le job.
5. **Règles.** Chaque condition est évaluée avec `expr()`, après
   remplacement de `${year}` et `${month}` par le mois du fichier. Une
   condition qui vaut null compte comme un échec (`coalesce(..., false)`) :
   une règle ne peut pas laisser passer une valeur manquante par accident.
6. **`reject_reasons`.** Chaque ligne reçoit un tableau (`array<string>`) avec
   le nom de toutes les règles qu'elle viole, pas seulement de la première.
   Tableau vide : la ligne va dans `nyc_clean`. Sinon elle va dans
   `quarantine`, avec son tableau.

**Dates et fuseau horaire.** Les horodatages TLC sont l'heure locale de New
York, sans fuseau. Ils sont gardés en `timestamp_ntz` (sans fuseau) et ne sont
jamais convertis ; côté PostgreSQL, P1 les écrit en `timestamp`, pas en
`timestamptz`. Un fichier parquet peut pourtant marquer ses dates comme
« UTC » : Spark les lit alors comme des dates avec fuseau, et la conversion
en `timestamp_ntz` passe par le fuseau de la session. La session Spark est
donc fixée en UTC (`spark.sql.session.timeZone`) : 8h30 reste 8h30, quel que
soit le fuseau de la machine qui lance le job. Un test vérifie les deux cas
(date sans fuseau et date marquée UTC).

Le job lit le fichier une seule fois et garde le résultat validé en mémoire
(`persist(MEMORY_AND_DISK)`) pour les trois sorties (`nyc_clean`,
`quarantine`, `fact_trip`) ; voir la partie de P1, section 4.1.

## 4. Les 14 règles

Principe : la branche 1 rejette ce qui contredit le dictionnaire TLC (version
du 18 mars 2025, dans `references/`) ou la grille tarifaire de la TLC. Les
valeurs extrêmes mais possibles (course de 100 miles, pourboire de 200 $) sont
gardées : le ML et le dashboard filtrent selon leur usage.

| Règle | Condition (résumée) | Source | Justification |
|---|---|---|---|
| `vendor_valide` | `vendor_id IN (1, 2, 6, 7)` | dictionnaire | fournisseurs connus : Creative Mobile, Curb, Myle, Helix |
| `ratecode_valide` | `ratecode_id IN (1, …, 6, 99)` | dictionnaire | 99 = « inconnu » |
| `paiement_valide` | `payment_type BETWEEN 0 AND 6` | dictionnaire | 0 Flex Fare, 1 carte… 6 annulé |
| `zones_valides` | départ et arrivée entre 1 et 265 | dictionnaire, `taxi_zone_lookup.csv` | sinon la course ne se rattache à aucune zone de `dim_location` |
| `depose_apres_prise_en_charge` | `dropoff_datetime > pickup_datetime` | dictionnaire | une course a une durée positive |
| `prise_en_charge_dans_le_mois` | année et mois de la prise en charge = ceux du fichier | dictionnaire (un fichier = un mois) | évite les dates aberrantes et le double comptage d'un mois à l'autre |
| `distance_positive` | `trip_distance > 0` | dictionnaire | une course sans distance n'a pas eu lieu |
| `montants_positifs` | aucun montant négatif ; un supplément null est accepté | dictionnaire | un montant négatif est en général un remboursement ou une correction ; cas des Flex Fare : voir 7.2 et 10.2 |
| `store_and_fwd_valide` | `Y`, `N` ou null | dictionnaire | seules valeurs prévues |
| `mta_tax_tarif` | 0 ou 0,50 | grille tarifaire | MTA State Surcharge |
| `improvement_surcharge_tarif` | 0, 0,30 ou 1,00 | grille tarifaire, et données | 1,00 aujourd'hui ; 0,30 est l'ancien tarif, encore présent dans les données |
| `congestion_surcharge_tarif` | 0, 0,75 ou 2,50 | grille tarifaire | 2,50 taxi jaune, 0,75 course partagée |
| `airport_fee_tarif` | 0, 1,25, 1,75 ou 2,00 | grille tarifaire, et données | 2,00 aujourd'hui ; 1,75 et 1,25 observés dans les données |
| `cbd_congestion_fee_tarif` | 0 ou 0,75 | grille tarifaire | péage urbain (MTA Congestion Pricing) depuis le 5 janvier 2025 |

Détails de mise en œuvre :

- Les règles tarifaires comparent `round(colonne, 2)`, pas la valeur brute :
  un 0,3 stocké en double n'est pas exactement égal à 0,3.
- Un montant négatif ou null n'est pas jugé par les règles tarifaires : il est
  déjà traité par `montants_positifs`. Une ligne n'est donc pas rejetée deux
  fois pour la même cause, et les compteurs par règle restent lisibles.
- La grille tarifaire vient de la page de la TLC
  (<https://www.nyc.gov/site/tlc/passengers/taxi-fare.page>, consultée le
  29 novembre 2026). Elle ne donne que les tarifs actuels, sans date. Les
  anciens tarifs (0,30, 1,25, 1,75) ont donc été repris des données
  elles-mêmes, où ils sont fréquents et réguliers. Le commentaire du contrat
  le dit.
- Mesuré avant de les ajouter, les 5 règles tarifaires ne rejetaient que
  35 lignes de plus en octobre 2024 et 29 en janvier 2025 : elles servent de
  garde-fou contre une valeur hors grille, sans changer le volume.

## 5. Cas particuliers et choix

### 5.1 Les courses Flex Fare

Les courses Flex Fare (`payment_type = 0`, prix fixé à la réservation) n'ont
ni `RatecodeID`, ni `passenger_count`, ni `store_and_fwd_flag`, ni
`congestion_surcharge`, ni `Airport_fee` : ces colonnes sont null pour 100 %
de ces courses. Elles représentent 10,27 % des lignes en octobre 2024
(393 895 courses) et 22,11 % en mars 2025 (916 663).

- Sans traitement, `ratecode_valide` les rejetterait toutes. Le contrat
  remplace donc `ratecode_id` null par 99, la valeur « inconnu » du
  dictionnaire.
- Les autres colonnes restent null. Remplacer un supplément inconnu par 0
  serait faux : un montant inconnu n'est pas un montant nul (section 5.3).
  C'est pour cela que `montants_positifs` accepte un supplément null
  (`coalesce(colonne, 0) >= 0`).
- `passenger_count` reste aussi null. Il n'y a pas de règle sur le nombre de
  passagers : 0 passager (35 770 courses en octobre 2024) et plus de
  6 passagers (22 courses) ne contredisent pas le dictionnaire, qui ne fixe
  pas de bornes.

### 5.2 `cbd_congestion_fee` avant 2025

Le péage urbain de Manhattan n'existe que depuis le 5 janvier 2025, et la
colonne n'apparaît que dans les fichiers de 2025. Pour les mois antérieurs,
elle est ajoutée avec 0 (`missing_columns`) : ce frais valait réellement 0.
Le schéma de `nyc_clean` est ainsi le même pour tous les mois, et le
dashboard et le ML comparent avant et après le péage sans cas particulier.

### 5.3 Pas de règle de cohérence du total

La règle naturelle serait : `total_amount` égal à la somme des composantes
(tarif, suppléments, taxes, pourboire, péages), à 0,01 près. Elle a été
mesurée puis écartée : elle rejetterait 1 053 219 lignes de plus en
octobre 2024 et 958 393 en janvier 2025 (environ 27,5 %).

Les écarts ne sont pas du bruit, ce sont des montants exacts qui dépendent du
fournisseur et du type de paiement :

| Cas | Écart (total − somme) | Octobre 2024 | Janvier 2025 | Lecture |
|---|---:|---:|---:|---|
| Fournisseur 1, hors Flex Fare | −2,50 | 694 506 | 175 209 | la surtaxe de congestion n'est pas dans le total |
| Fournisseur 1, hors Flex Fare | −3,25 | — | 388 604 | ni la congestion, ni le péage (2,50 + 0,75) |
| Flex Fare, fournisseur 2 | +2,50 | 244 203 | 277 924 | congestion comprise dans le total, mais colonne null |
| Flex Fare, fournisseur 1 | +2,50 | 56 787 | 75 058 | idem |

Seules 7,5 % des courses du fournisseur 1 sont cohérentes en octobre 2024
(65 408 sur 869 259) et 8,5 % en janvier 2025. La règle supprimerait donc
plus de 91 % d'un fournisseur pour une convention de saisie, pas pour une
erreur de course. P4 a fait le même constat de son côté (sa partie,
section 2) et en tient compte dans le modèle avec `vendor_id` et l'indicateur
Flex Fare.

## 6. Les sorties

| Sortie | Contenu | Chemin |
|---|---|---|
| `nyc_clean` | courses valides : les 20 colonnes du contrat + `source_file`, `ingested_at`, `year`, `month` | `s3a://datalake/nyc_clean/year=AAAA/month=M/` |
| `quarantine` | courses rejetées : mêmes colonnes + `reject_reasons` | `s3a://datalake/quarantine/year=AAAA/month=M/` |

- `year` et `month` sont ceux du fichier traité, pas ceux de la course, et
  sont des entiers (`month=1`, pas `month=01`). Un mois du fichier correspond
  ainsi à un seul dossier, qu'on peut remplacer sans toucher aux autres.
- **Relancer un mois ne crée pas de doublon.** L'écriture utilise
  `partitionOverwriteMode=dynamic` : seule la partition du mois traité est
  remplacée. L'option est fixée sur l'écriture elle-même, car un écrasement
  statique effacerait tous les mois déjà écrits. Si un mois relancé n'a plus
  aucune ligne rejetée, Spark n'écrit aucune partition et l'ancienne
  quarantaine resterait : `LakeWriter` la supprime donc explicitement. Côté
  PostgreSQL, P1 applique le même principe au mois de `fact_trip` (sa partie,
  section 4.3).
- `ingested_at` est écrit en `TIMESTAMP_MICROS` (entier standard) et non
  dans l'ancien format INT96, déprécié et mal relu hors de Spark.
- Les rejets par règle sont calculés à partir de `reject_reasons`, écrits
  dans les logs du job et transmis à la branche 2, qui les enregistre dans
  `ops.dq_metrics` (page Qualité du dashboard).

La branche 1 est couverte par 54 des 67 tests de l'exo 2 : `ContractSpec`
(12, lecture et erreurs du contrat), `ValidationSpec` (34, chaque étape et
chaque règle, conversion avec perte, fuseau horaire) et `MainSpec` (8, job
complet sur des fichiers locaux, dont la relance d'un mois sans doublon).

## 7. Résultats sur les 6 mois

Chiffres lus dans `ops.ingestion_log` et `ops.dq_metrics` (base `nyc_dw`),
après le backfill d'octobre 2024 à mars 2025. Pour chaque mois, lues =
valides + rejetées, et le nombre de lignes de `quarantine/` est égal aux
rejetées.

| Mois | Lues | Valides | Rejetées | Taux de rejet |
|---|---:|---:|---:|---:|
| octobre 2024 | 3 833 771 | 3 682 339 | 151 432 | 3,95 % |
| novembre 2024 | 3 646 369 | 3 510 434 | 135 935 | 3,73 % |
| décembre 2024 | 3 668 371 | 3 519 528 | 148 843 | 4,06 % |
| janvier 2025 | 3 475 226 | 3 252 954 | 222 272 | 6,40 % |
| février 2025 | 3 577 543 | 3 306 752 | 270 791 | 7,57 % |
| mars 2025 | 4 145 257 | 3 827 504 | 317 753 | 7,67 % |
| **Total** | **22 346 537** | **21 099 511** | **1 247 026** | **5,58 %** |

Le taux de rejet passe de 3,91 % sur octobre-décembre 2024 à 7,24 % sur
janvier-mars 2025. Le détail des rejets par règle du premier trimestre 2025
est dans la partie de P1 (section 4.4) ; on regarde ici ce qui change entre
les deux trimestres.

### 7.1 Rejets par règle, mois par mois

| Règle | oct. | nov. | déc. | janv. | févr. | mars |
|---|---:|---:|---:|---:|---:|---:|
| `montants_positifs` | 75 812 | 72 000 | 79 303 | 144 833 | 183 140 | 209 261 |
| `distance_positive` | 81 639 | 68 315 | 75 450 | 90 893 | 99 771 | 103 722 |
| `depose_apres_prise_en_charge` | 1 002 | 1 861 | 1 223 | 2 051 | 5 164 | 22 280 |
| `airport_fee_tarif` | 0 | 0 | 0 | 9 | 30 | 791 |
| `cbd_congestion_fee_tarif` | 0 | 0 | 0 | 0 | 11 | 128 |
| autres règles | 88 | 87 | 78 | 99 | 97 | 92 |

Les « autres règles » sont `mta_tax_tarif`, `prise_en_charge_dans_le_mois`,
`congestion_surcharge_tarif` et `improvement_surcharge_tarif`. Fournisseur,
code tarifaire, paiement, zones et indicateur d'envoi : 0 rejet sur les
6 mois.

### 7.2 Ce qui explique la hausse : les montants négatifs des Flex Fare

`montants_positifs` passe de 2,0 % des lignes fin 2024 à 4,2 % en janvier et
5,1 % en février et en mars. En séparant les courses Flex Fare des autres
(lecture de `quarantine/`) :

| Mois | Rejets `montants_positifs` hors Flex Fare | Rejets Flex Fare | Courses Flex Fare lues | Part des Flex Fare rejetées |
|---|---:|---:|---:|---:|
| octobre 2024 | 61 174 | 14 638 | 393 895 | 3,7 % |
| novembre 2024 | 60 383 | 11 617 | 373 674 | 3,1 % |
| décembre 2024 | 69 314 | 9 989 | 326 291 | 3,1 % |
| janvier 2025 | 59 617 | 85 216 | 540 149 | 15,8 % |
| février 2025 | 55 165 | 127 975 | 806 937 | 15,9 % |
| mars 2025 | 68 672 | 140 589 | 916 663 | 15,3 % |

Hors Flex Fare, le nombre de rejets ne bouge pas (55 000 à 69 000 par mois,
surtout des litiges et des remboursements). Toute la hausse vient des Flex
Fare, pour deux raisons qui s'additionnent : il y en a plus (de 326 291 en
décembre à 916 663 en mars), et une plus grande part est rejetée (environ
3 % puis environ 15,5 %). Presque toutes ces courses ont un `fare_amount`
négatif avec un `total_amount` positif (127 864 sur 127 975 en février). Le
dictionnaire n'explique pas ce cas ; elles restent en quarantaine, où elles
sont faciles à retrouver si la TLC documente un jour cette convention. Ces
courses sont probablement réelles : voir la première limite de la
section 10.2.

`distance_positive` augmente aussi, plus modérément : de 1,9 à 2,1 % des
lignes fin 2024 à 2,5 à 2,8 % début 2025.

### 7.3 Les anomalies de mars 2025

- **22 280 durées nulles ou négatives** (contre 1 002 à 5 164 les autres
  mois). Dans 22 199 cas, la dépose est à la même seconde que la prise en
  charge. 21 481 viennent du fournisseur 7 (Helix), qui apparaît en
  décembre 2024 : ses courses ont toutes une heure de dépose égale à l'heure
  de prise en charge (230 en décembre, 1 206 en janvier, 4 420 en février,
  21 481 en mars), et sont donc toutes rejetées. La règle fait ce qu'elle
  doit ; c'est un défaut de saisie du fournisseur, à signaler plutôt qu'à
  corriger.
- **791 `airport_fee` hors grille** : 641 à 6,75 $ et 150 à 5,00 $, presque
  toutes du fournisseur 7. Ces valeurs ne figurent pas sur la page tarifaire
  de la TLC.
- **128 `cbd_congestion_fee` hors grille**, surtout à 1,25 $ (118 courses).
  La page tarifaire n'indique que 0,75 $ pour les taxis jaunes.

Ces trois constats montrent l'intérêt de la quarantaine : un nouveau
fournisseur aux données incomplètes n'a pas pollué `nyc_clean` ni
`fact_trip`, et il se voit immédiatement dans la page Qualité du dashboard.

## 8. Exercice 1 : robustesse de la collecte

P1 a écrit la première version de l'exo 1 (trois modes, 7 tests) ; sa partie
la résume en section 3. Elle a été reprise par P2 pour la rendre utilisable
sur une longue plage de mois sans surveillance (PR #9, relue et testée par
P1).

| Point | Avant | Après |
|---|---|---|
| Plage de mois | un mois par lancement | `--from AAAA-MM --to AAAA-MM`, bornes incluses ; un mois en échec n'arrête pas les suivants, un bilan liste les mois réussis et échoués |
| Fichier partiel | une coupure réseau laissait un fichier tronqué dans `nyc_raw/` | écriture dans `….parquet.part`, renommé une fois complet ; en cas d'échec le `.part` est supprimé et l'ancien fichier reste intact |
| Serveur lent | attente sans limite | délais de 30 s pour la connexion et de 60 s entre deux lectures |
| Mois non publié | erreur HTTP brute | « HTTP 403 (mois probablement pas encore publié par la TLC) » : le site de la TLC répond 403, pas 404, pour un fichier absent |
| Codes de sortie | — | 0 : tout a réussi ; 1 : au moins un mois en échec ; 2 : arguments invalides (avec l'aide d'utilisation) |

Le renommage du `.part` est fait juste après la fin du téléchargement :
l'exo 2 ne peut jamais lire un fichier à moitié écrit, puisque seul le nom
final est lu.

L'exo 1 compte 27 tests, qui tournent sans réseau :

| Suite | Tests | Contenu |
|---|---:|---|
| `ArgsSpec` | 12 | mois seul ou plage, `--from` après `--to`, arguments mal écrits, codes de sortie, bilan final |
| `AtomicWriteSpec` | 3 | flux coupé sans fichier ni `.part`, ancien fichier intact, remplacement réussi |
| `RemoteSpec` | 6 | réponses 200, 403 et 404, serveur muet, connexion bloquée en plein téléchargement, mois suivants traités après un échec ; sur un petit serveur HTTP local (`127.0.0.1`) |
| `SourcesSpec` | 6 | nom de fichier, URL, chemin dans `nyc_raw/`, format du mois, identifiants S3 obligatoires |

## 9. Intégration continue

`.github/workflows/ci.yml` (PR #8) se lance sur chaque PR et à chaque push sur
`main`. Il compte 5 jobs, indépendants et en parallèle :

| Job | Ce qu'il fait |
|---|---|
| `sbt test (exo1_data_retrieval)` | 27 tests, JDK 17 |
| `sbt test (exo2_data_ingestion)` | 67 tests, dont le job Spark complet sur des fichiers locaux |
| `flake8 + pytest (exo4_dashboard)` | `uv sync --locked`, flake8 ; l'exo 4 n'a pas de tests, ce cas n'est pas compté comme un échec |
| `flake8 + pytest (exo5_ml_prediction_service)` | `uv sync --locked`, flake8, pytest |
| Schéma OLAP sur une base neuve | démarre PostgreSQL avec `docker compose`, qui exécute les scripts de l'exo 3 sur un volume vide, puis lance `verification.sql` (arrêt à la première erreur) |

Choix :

- **Base neuve.** Les scripts de `exo3_sql_olap/` ne s'exécutent qu'au premier
  démarrage de PostgreSQL. Sur nos postes, une erreur dans un script peut
  passer inaperçue si la base existe déjà ; la CI part toujours d'un volume
  vide, comme une machine propre.
- **Aucun secret.** Le `.env` de la CI est créé à partir de `.env.example`,
  avec des mots de passe de test écrits en clair dans le workflow : ils ne
  protègent qu'une base jetable. Le workflow n'a que le droit de lecture du
  dépôt (`permissions: contents: read`).
- **Rapidité.** Cache des dépendances sbt et uv ; une nouvelle poussée sur une
  PR annule l'exécution précédente.

Incidents :

| Problème | Solution |
|---|---|
| Dès sa mise en place, la CI était rouge sur l'exo 4 : flake8 a remonté 29 lignes trop longues (E501) dans `app.py` sur la PR #8 | P3 a corrigé ces 29 lignes dans la PR #10 ; la CI a joué son rôle en signalant le problème |
| PostgreSQL est déclaré prêt alors que les scripts de l'exo 3 tournent encore : pendant l'initialisation, il n'écoute que sur son socket local | la CI attend que `pg_isready` réponde en TCP, ce qui n'arrive qu'une fois les scripts passés, avant de lancer `verification.sql` |
| Cache uv mal placé dans les jobs Python | chemin du cache relatif au dossier de l'exo (commit `2c808f3`) |
| Le 16 décembre, sur le run de `main` qui a suivi le merge de la PR #9, les jobs sbt des exos 1 et 2 ont échoué à l'étape `sbt/setup-sbt`, avant les tests : la vérification de la signature de sbt télécharge une attestation depuis GitHub, et ce téléchargement a expiré | erreur passagère, sans lien avec le code : le job n'a pas été relancé, et le run suivant sur `main` (merge de la PR #10) est passé sur les 5 jobs |

## 10. Difficultés rencontrées et limites

### 10.1 Difficultés

| Problème | Solution |
|---|---|
| Toutes les courses Flex Fare (10 % des lignes) rejetées au premier essai, faute de `RatecodeID` | `fill_nulls: ratecode_id: 99`, la valeur « inconnu » du dictionnaire |
| `try_cast` perd des valeurs sans le dire (1,5 → 1 en `int`) | contrôle aller-retour et raison `type_invalide:<colonne>` |
| `0.3` en double n'est pas égal à 0,3 : des tarifs valides étaient rejetés | `round(colonne, 2)` dans les règles tarifaires |
| L'ordre des colonnes du contrat changeait d'une exécution à l'autre (map Java convertie en `HashMap`) | lecture du YAML en gardant l'ordre du fichier |
| Avec Spark 4.2, l'écriture vers S3A active le « magic committer », incompatible avec la réécriture dynamique d'une partition | committers classiques configurés dans `SparkSettings` |
| Une relance sans rejet laissait l'ancienne quarantaine du mois | suppression explicite de la partition dans `LakeWriter` |
| `ingested_at` écrit par défaut en INT96, format déprécié | `outputTimestampType=TIMESTAMP_MICROS` |
| Règle de cohérence du total : 27,5 % de rejets en plus | mesurée puis écartée (section 5.3) |

### 10.2 Limites

- Les Flex Fare rejetées pour un `fare_amount` négatif avec un total positif
  sont probablement de vraies courses, avec une écriture particulière (prix
  fixé à la réservation, puis ajustement) : `montants_positifs` les écarte
  donc sans doute à tort. La piste serait une règle propre aux Flex Fare, qui
  contrôle le total plutôt que `fare_amount`.
- Les tarifs sont écrits dans le contrat. Un changement de tarif de la TLC
  ferait rejeter des courses valides jusqu'à la mise à jour du YAML ; les
  anciens tarifs (0,30, 1,25, 1,75) viennent des données, faute de source
  datée.
- Les règles portent sur une ligne à la fois : pas de détection de doublons
  entre courses, ni de contrôle entre colonnes comme la cohérence du total.
- Une colonne ajoutée par la TLC dans un futur fichier est ignorée sans
  avertissement : seules les colonnes de `output_schema` sont gardées.
- Les lignes en quarantaine ne sont jamais réintégrées. Si ces Flex Fare
  ou les courses du fournisseur 7 s'avéraient exploitables, il
  faudrait modifier le contrat et relancer les mois concernés (la relance est
  sans doublon).
- Le contrat n'est pas versionné avec les données : `nyc_clean` ne garde pas
  la version du contrat qui a produit chaque mois.
