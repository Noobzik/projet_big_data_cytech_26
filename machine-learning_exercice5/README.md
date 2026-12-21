# Exercice 5 : prédiction du prix d'une course

Modèle de machine learning traditionnel qui prédit le prix payé d'une course de taxi jaune à partir des données propres de l'exercice 2 (`s3a://datalake/nyc_clean/`, dans RustFS). L'entraînement et l'inférence sont des scripts Python, pas des notebooks.

## Résultats

Modèle final entraîné sur toutes les courses de janvier 2025, février 2025 et octobre 2026 (80 % entraînement, 20 % test, tirage aléatoire, graine 42) :

| Cible | Courses (entraînement / test) | RMSE test | MAE test | R² test |
| --- | --- | --- | --- | --- |
| `total_amount` (prix payé, défaut) | 8 563 072 / 2 140 769 | **6,21 $** | 3,43 $ | 0,911 |
| `fare_amount` (tarif seul, comparaison, 2 M de courses) | 1 600 000 / 400 000 | 5,23 $ | 2,69 $ | 0,903 |

L'objectif du sujet (RMSE < 10) est atteint pour les deux cibles. L'écart entre entraînement et test est faible (6,11 contre 6,21 $) : pas de surapprentissage. Entraîné seulement sur 2025 puis testé sur octobre 2026, le RMSE monte à 9,07 $, encore sous 10 $.

`total_amount` est plus difficile à prédire que `fare_amount`, car il contient le pourboire, choisi par le client et enregistré seulement pour les paiements par carte.

## Choix

**Variables d'entrée.** Seules les informations connues au moment de commander le taxi sont utilisées :

- date et heure de prise en charge, d'où l'heure, le jour de la semaine et le week-end ;
- zones de départ et d'arrivée ;
- distance ;
- nombre de passagers (vide = inconnu) ;
- fournisseur, type de tarif (forfait aéroport, etc.) et mode de paiement.

Les montants (pourboire, péages, suppléments) et la durée réelle de la course sont exclus : ils ne sont connus qu'à l'arrivée et feraient fuiter la cible dans les variables.

**Modèle.** `HistGradientBoostingRegressor` (scikit-learn) :

- il capte les effets non linéaires, comme les forfaits aéroport ou les heures de pointe ;
- il gère nativement les valeurs manquantes ;
- il s'entraîne en moins d'une minute sur 5 millions de courses.

Les zones ont 265 valeurs, plus que les 255 catégories gérées nativement. Elles sont donc remplacées par le prix moyen de la zone (`TargetEncoder`), calculé en validation croisée pour éviter la fuite de la cible. Les autres variables catégorielles restent des catégories natives du modèle. L'arrêt anticipé (early stopping) limite le surapprentissage.

**Métrique.** Le RMSE demandé par le sujet, en dollars. Le MAE et le R² sont donnés en complément.

## Contrôle des données d'entrée

`taxi_ml/validation.py` vérifie les données avant l'entraînement (`validate_training_data`) et avant chaque prédiction (`validate_inference_input`). Les règles reprennent le dictionnaire TLC et les règles de nettoyage de l'exercice 2 :

- colonnes présentes ;
- fournisseur, tarif et mode de paiement connus ;
- zones de 1 à 265 ;
- distance dans ]0, 100] miles après arrondi à 2 décimales, comme le nettoyage Spark ;
- passagers de 1 à 9 ou vide ;
- date lisible ;
- cible dans ]0, 1 000] $.

Une entrée invalide lève une `ValueError` qui liste toutes les anomalies. Le script de prédiction renvoie alors le code 2 au lieu de donner un prix faux.

## Utilisation

Prérequis : RustFS lancé et exercice 2 exécuté (dossier `nyc_clean` rempli).

```bash
cd machine-learning_exercice5
python3 -m venv ../.venv && source ../.venv/bin/activate
pip install -r requirements.txt

# Entraînement : 2 M de courses par défaut, --sample 0 pour toutes
python train.py
python train.py --sample 0 --target total_amount

# Prédiction d'une course : JFK -> Midtown, forfait aéroport, carte
python predict.py --pickup "2025-02-14 18:30" --pu 132 --do 161 \
    --distance 17.5 --passengers 1 --ratecode 2 --payment 1
# -> Prix estimé (total_amount) : 101.75 $
#    (moyenne réelle de ce trajet au forfait : 99,15 $ sur 6 284 courses)

# Prédiction d'un fichier de courses
python predict.py --input courses.csv --output predictions.csv
```

Le modèle est enregistré dans `models/model.joblib`. Il n'est pas versionné : il faut relancer `train.py`.

Variables d'environnement optionnelles : `RUSTFS_ENDPOINT`, `RUSTFS_ACCESS_KEY`, `RUSTFS_SECRET_KEY`.

## Qualité du code

```bash
python -m pytest     # 50 tests : contrôle des entrées, variables, modèle
flake8               # norme PEP 8 (configuration dans setup.cfg)
```

Les docstrings suivent la notation NumpyDoc. `pyment -o numpydoc` a été utilisé pour en vérifier la structure. Ses patchs ne sont pas appliqués : la version 0.3.3 vide les sections `Returns` déjà rédigées au format NumpyDoc.

## Fichiers

| Fichier | Rôle |
| --- | --- |
| `train.py` | Entraînement : lecture dans RustFS, contrôle, apprentissage, évaluation, sauvegarde |
| `predict.py` | Inférence : une course en ligne de commande ou un CSV |
| `taxi_ml/config.py` | Paramètres : connexion RustFS, colonnes, valeurs autorisées |
| `taxi_ml/data.py` | Lecture de `nyc_clean` et construction des variables |
| `taxi_ml/validation.py` | Contrôle des données d'entrée |
| `taxi_ml/model.py` | Pipeline, métriques, sauvegarde et chargement |
| `tests/` | Tests unitaires (pytest), sans besoin de RustFS |
