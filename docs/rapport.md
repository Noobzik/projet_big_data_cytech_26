# Projet Big Data — Data Engineering pour l'Intelligence Artificielle

**CY Tech — Intervenant : Rakib SHEIKH**

**Groupe :** Salim OUESLATI · Omar AFDALI · Youssef EL HAITI

Décembre 2026

---

## Introduction

L'objectif du projet est de mettre en place une petite architecture Big Data « type CAC 40 » autour des données des taxis jaunes de New York (NYC TLC) : collecte dans un Data Lake (RustFS), nettoyage et intégration dans un Data Warehouse (PostgreSQL) modélisé en flocon, visualisation, puis un modèle de machine learning qui prédit le prix d'une course.

Nous avons travaillé sur le mois de **janvier 2025** (`yellow_tripdata_2025-01.parquet`, environ 3,5 millions de courses). Les programmes acceptent l'année et le mois en paramètres.

### Architecture

```
Site NYC TLC (parquet mensuel)
        │  Exo 1 (Scala/Spark)
        ▼
RustFS  bucket nyc-raw          ← Data Lake (données brutes)
        │  Exo 2 (un seul job Spark)
        ├──► Branche 1 : RustFS bucket nyc-processed (parquet nettoyé, pour le ML)
        └──► Branche 2 : PostgreSQL nyc_dwh, table fact_trip (Data Warehouse)
                                   │
                    Exo 3 : modèle en flocon (creation.sql / insertion.sql)
                                   │
                    Exo 4 : dashboard Streamlit connecté à PostgreSQL
Exo 5 : modèle ML (Python) entraîné sur nyc-processed
```

Services lancés avec `docker compose up -d` : RustFS (ports 9000/9001), un master et deux workers Spark (fournis par le template), et PostgreSQL 16 que nous avons ajouté dans `docker-compose.override.yml` (base `nyc_dwh`, utilisateur `dwh`).

---

## Exercice 1 — Collecte des données

Dossier : `exo1_data_retrieval/`

- Dans un premier temps nous avons téléchargé un fichier parquet dans `data/raw` puis nous l'avons déposé à la main dans RustFS via la console web, pour comprendre le fonctionnement du Data Lake.
- Ensuite nous avons écrit `Main.scala` qui fait directement le téléchargement vers RustFS (étape 3) : le fichier est lu depuis l'URL du site TLC et écrit en flux dans `s3a://nyc-raw/` grâce au `FileSystem` Hadoop (connecteur S3A). Le fichier ne passe donc pas par le disque local.
- Le programme relit ensuite le parquet depuis RustFS et affiche le nombre de lignes, ce qui sert de vérification.
- Le bucket s'appelle `nyc-raw` et pas `nyc_raw` car les noms de bucket S3 n'acceptent pas le caractère `_`.
- Les identifiants et l'endpoint S3 sont lus dans des variables d'environnement (`S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_ENDPOINT`), avec les valeurs du `docker-compose` par défaut.

Lancement : `sbt "run 2025 1"` (année, mois).

---

## Exercice 2 — Nettoyage et ingestion multi-branche

Dossier : `exo2_data_ingestion/`

Un seul job Spark lit le parquet brut depuis `nyc-raw`, le valide, le met en cache, puis l'envoie vers deux destinations :

**Validation (`Cleaning.scala`)** — on garde seulement les courses conformes au dictionnaire de données TLC :

- dates de prise en charge et de dépose non nulles, dépose après la prise en charge ;
- date de prise en charge dans le mois du fichier (le fichier contient quelques courses d'autres mois, voire d'autres années) ;
- distance > 0, nombre de passagers entre 1 et 9 ;
- `fare_amount` ≥ 0 et `total_amount` > 0 ;
- codes présents dans le référentiel : `VendorID` ∈ {1, 2, 6, 7}, `RatecodeID` ∈ {1…6, 99}, `payment_type` ∈ {0…6}, zones entre 1 et 265.

Sur janvier 2025 : **3 475 226 lignes brutes → 2 817 107 lignes valides** (environ 19 % rejetées, surtout des lignes sans nombre de passagers ni code tarif).

**Branche 1** — le DataFrame nettoyé est écrit en parquet dans `s3a://nyc-processed/`. C'est ce fichier qu'utilise l'exercice 5.

**Branche 2** — `Transformations.scala` renomme et convertit les colonnes au format de la table de faits (`vendor_id`, `pickup_date_key` au format `yyyyMMdd`, `pu_location_id`…), puis le résultat est écrit dans PostgreSQL par JDBC dans `fact_trip` (mode `append`, lots de 10 000 lignes, 4 connexions maximum).

Points techniques rencontrés :

- fuseau horaire forcé en UTC (Spark et JVM) pour que les horaires ne soient pas décalés en arrivant dans PostgreSQL ;
- `fs.s3a.multiobjectdelete.enable = false`, nécessaire pour que l'écriture en mode `overwrite` fonctionne sur RustFS ;
- options Java `--add-opens / --add-exports` dans `build.sbt` pour faire tourner Spark avec Java 17.

Test unitaire (`CleaningSpec.scala`) : un DataFrame avec une course valide et cinq courses invalides (distance négative, dépose avant prise en charge, hors du mois, vendeur inconnu, zone inexistante) ; on vérifie qu'il ne reste qu'une ligne.

Lancement : `sbt "run 2025 1"`, après avoir exécuté les scripts de l'exercice 3.

---

## Exercice 3 — Data Warehouse et modèle multidimensionnel

Dossier : `exo3_sql_olap/` (SGBD : PostgreSQL)

### Modèle choisi : flocon

- **Table de faits** `fact_trip` : une ligne par course, avec les mesures (distance, montants, pourboire, péages, taxes, total…).
- **Dimensions** : `dim_vendor`, `dim_rate_code`, `dim_payment_type`, `dim_date` et `dim_zone`.
- **Flocon** : `dim_zone` (265 zones) pointe vers `dim_borough` (arrondissement). La table des fichiers TLC est au départ orientée OLTP (une ligne plate par course) ; ici les codes deviennent des clés étrangères vers des dimensions lisibles.

Pourquoi le flocon plutôt que l'étoile :

- le contrat d'intégration de notre équipe était déjà écrit sous forme de flocon ;
- la hiérarchie zone → arrondissement est naturelle : on évite de répéter le nom de l'arrondissement sur chaque zone et on peut ajouter des attributs à l'arrondissement sans toucher aux zones ;
- le coût est une jointure de plus, ce qui reste négligeable sur une dimension de 265 lignes.

Nous n'avons pas fait de constellation car nous n'avons qu'un seul processus métier (la course), donc une seule table de faits.

### Scripts

- `creation.sql` : création des tables avec les contraintes — clés primaires, clés étrangères, `NOT NULL`, `UNIQUE`, `CHECK` (passagers ≥ 0, distance ≥ 0, dépose ≥ prise en charge) — plus deux index sur la date et la zone de départ pour accélérer les analyses.
- `insertion.sql` : insertion des données de référence fournies par le métier : libellés des vendeurs, codes tarifs et types de paiement (repris du dictionnaire de données TLC), calendrier 2025 généré avec `generate_series`, et zones chargées depuis `data/external/taxi_zone_lookup.csv` (table temporaire puis répartition entre `dim_borough` et `dim_zone`).

Exécution :

```bash
docker cp data/external/taxi_zone_lookup.csv postgres:/tmp/
docker exec -i postgres psql -U dwh -d nyc_dwh < exo3_sql_olap/creation.sql
docker exec -i postgres psql -U dwh -d nyc_dwh < exo3_sql_olap/insertion.sql
```

---

## Exercice 4 — Visualisation des données

Dossier : `exo4_dashboard/` (projet géré avec **uv**, outil : **Streamlit**)

Nous avons choisi Streamlit plutôt que Power BI : le dashboard est du code versionné dans le dépôt, et il se lance sur n'importe quel poste avec `uv run streamlit run app.py`.

**Connexion au Data Warehouse**

- Le dashboard se connecte directement à PostgreSQL (base `nyc_dwh`) avec SQLAlchemy et psycopg2.
- Il utilise les mêmes variables d'environnement que le job Spark : `PG_HOST`, `PG_PORT`, `PG_DB`, `PG_USER`, `PG_PASSWORD`.
- Toutes les données viennent de requêtes SQL sur `fact_trip`, jointe aux dimensions du flocon : `dim_zone` → `dim_borough`, `dim_date`, `dim_payment_type`, `dim_rate_code`.
- Les résultats sont gardés en cache 10 minutes (`st.cache_data`) pour ne pas relancer les agrégations à chaque clic.

**Contenu**

- un filtre sur l'arrondissement de départ, appliqué à toute la page ;
- 5 indicateurs : nombre de courses, chiffre d'affaires, prix moyen, distance moyenne, pourboire moyen ;
- onglet *Activité* : courses par jour et par heure de prise en charge ;
- onglet *Zones* : chiffre d'affaires par arrondissement et top 10 des zones de départ ;
- onglet *Paiements et tarifs* : courses par moyen de paiement et prix moyen par type de tarif ;
- dans chaque onglet, un bloc « Voir les données » avec les tableaux utilisés par les graphiques. Le survol d'un graphique affiche aussi les valeurs exactes.

![Onglet Activité](captures/dashboard_activite.png)

![Onglet Zones](captures/dashboard_zones.png)

![Onglet Paiements et tarifs](captures/dashboard_paiements.png)

**Ce que montrent les données de janvier 2025**

- **Volume** : 2 817 107 courses pour 78,0 M$ de chiffre d'affaires, soit 27,68 $ par course en moyenne.
- **Heures** : le pic se situe entre 17 h et 19 h, avec environ 207 000 courses sur chacune de ces deux heures. Le creux est vers 4-5 h du matin.
- **Jours** : le jeudi est le jour le plus chargé, avec environ 100 000 courses par jour. Le dimanche et le lundi sont les plus calmes. Le minimum tombe le lundi 20 janvier, jour férié de Martin Luther King (65 759 courses), puis le 1er janvier.
- **Arrondissements** : Manhattan concentre 90 % des courses mais seulement 74 % du chiffre d'affaires. Le Queens, où se trouvent les aéroports JFK et LaGuardia, fait 9 % des courses mais 24 % du chiffre d'affaires, parce que les trajets depuis les aéroports sont longs et chers.
- **Paiements** : la carte bancaire représente 85 % des paiements. Les pourboires ne sont enregistrés que pour les paiements par carte (4,10 $ en moyenne) ; en espèces ils valent toujours 0 $, ce qui tire le pourboire moyen global vers le bas.
- **Tarifs** : les tarifs aéroport et banlieue sont environ 4 à 5 fois plus chers que le tarif standard (Newark 113,53 $, JFK 93,95 $, standard 24,52 $).

---

## Exercice 5 — Modèle de machine learning

Dossier : `exo5_ml_prediction_service/` (projet géré avec **uv**)

- **Données** : le parquet nettoyé de la branche 1 (`s3://nyc-processed/…`), lu directement depuis RustFS avec pandas + s3fs.
- **Cible** : `total_amount` (le prix réellement payé par le client).
- **Variables** : heure et jour de la semaine (calculés depuis la date de prise en charge), zone de départ, zone d'arrivée, distance, nombre de passagers, code tarif. Nous n'utilisons volontairement que des informations connues au moment de la commande (pas le pourboire ni les péages, qui donneraient la réponse).
- **Préparation** : suppression des valeurs manquantes et des valeurs extrêmes (prix ≥ 200 $, distance ≥ 100 miles) qui dégradaient beaucoup le RMSE ; échantillon de 500 000 courses pour garder un entraînement rapide.
- **Modèle** : `HistGradientBoostingRegressor` de scikit-learn (300 itérations), séparation 80 % / 20 %.
- **Résultat** : **RMSE = 4,35 $** sur le jeu de test (MAE = 2,66 $), donc sous l'objectif de 10. Nous avons gardé le RMSE comme métrique car c'est celle demandée et elle pénalise fortement les grosses erreurs de prix.

Organisation du code (scripts Python, pas de notebook) :

- `src/data.py` : chargement, validation des données d'entraînement (`validate_dataframe`) et d'une course à prédire (`validate_input`), création des variables temporelles ;
- `src/train.py` : entraînement, calcul du RMSE et sauvegarde du modèle dans `model.joblib` ;
- `src/predict.py` : prédiction du prix d'une course à partir d'un dictionnaire.

Qualité :

- documentation au format NumpyDoc générée avec `pyment` ;
- `flake8` passe sans erreur (PEP 8) ;
- 6 tests unitaires `pytest` sur les données d'entrée (course valide, distance négative, clé manquante, zone inconnue, date illisible, jeu d'entraînement vide) — tous passent.

Commandes :

```bash
cd exo5_ml_prediction_service
uv sync
uv run python -m src.train
uv run python -m src.predict
uv run pytest
uv run flake8 src tests
```

---

## Limites et pistes d'amélioration

- Les buckets `nyc-raw` et `nyc-processed` doivent être créés à la main dans la console RustFS avant de lancer les jobs.
- Le calendrier `dim_date` ne couvre que 2025, et la colonne `cbd_congestion_fee` n'existe qu'à partir de 2025 : pour traiter d'autres années il faudrait étendre ces deux points.
- La branche 2 est en mode `append` : relancer le job sur le même mois crée des doublons (il faudrait supprimer le mois avant de réinsérer).
- Une course aberrante à 863 380 $ (1,6 mile, paiement en litige) passe la validation, car aucune règle ne plafonne les montants. Elle ajoute environ 1 % au chiffre d'affaires du mois ; il faudrait ajouter un plafond dans `Cleaning.scala`.
- Les zones 264 (« Unknown ») et 265 (« Outside of NYC », arrondissement « N/A ») du référentiel apparaissent comme des arrondissements à part dans le dashboard.
- Les jobs tournent en `local[*]` ; ils ne sont pas encore soumis au cluster Spark du `docker-compose`.
- L'exercice 6 (orchestration avec Airflow ou Argo) n'a pas été réalisé.

## Conclusion

Le projet nous a permis de mettre en place toute la chaîne de données : collecte dans un Data Lake, nettoyage et intégration avec Spark dans un job à deux branches, modélisation OLAP en flocon dans PostgreSQL, visualisation et un premier modèle de machine learning qui prédit le prix d'une course avec une erreur moyenne de quelques dollars.
