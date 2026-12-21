# Exercice 5 — Prédiction du prix d'une course (machine learning)

Projet Python géré avec **uv** (obligatoire).

## Données
Le modèle lit directement dans RustFS les parquets **nettoyés par la branche 1 de l'exercice 2** :
`s3a://datalake/nyc_clean/yellow_tripdata_<mois>.parquet`.

## Modèle
- **Cible :** `total_amount`, le prix total payé (taxes, péages et pourboire compris).
- **Variables :** distance, zones de départ et d'arrivée, heure, jour de la semaine, week-end, code tarifaire, moyen de paiement, compagnie, nombre de passagers, indicateurs aéroport et même zone.
  La durée de la course est volontairement exclue : elle n'est connue qu'à l'arrivée, alors que l'on veut estimer le prix au départ.
- **Algorithme :** `HistGradientBoostingRegressor` de scikit-learn, avec arrêt anticipé.
- **Validation temporelle :** entraînement sur janvier 2025 (3,33 M de courses), test sur février 2025 (3,39 M).

| Jeu de test : février 2025 | RMSE | MAE | R² |
|---|---|---|---|
| Référence naïve (prix moyen) | 19,51 $ | 12,27 $ | 0,00 |
| **Modèle** | **5,35 $** | **2,74 $** | **0,925** |

L'objectif du sujet, un RMSE inférieur à 10, est atteint. La MAE est donnée en complément : elle est moins sensible aux rares courses très chères et se lit directement comme « l'erreur moyenne en dollars ».

## Commandes
```bash
uv sync                                   # installe l'environnement
uv run taxi-train --train-months 2025-01 --test-months 2025-02
uv run taxi-predict --pickup "2025-03-14 18:30" --distance 17.5 --pu 132 --do 236 --rate-code 2
uv run streamlit run src/taxi_fare/app.py # interface web (optionnel), http://localhost:8501
uv run pytest                             # tests unitaires
uv run flake8 src tests                   # norme PEP 8
```
RustFS doit être démarré (`docker compose up -d rustfs`) et l'exercice 2 doit avoir été exécuté.

## Qualité
- **Tests unitaires :** 27 tests, dans `tests/`. Ils contrôlent les données d'entrée à l'entraînement (`validate_training_data`) et à l'inférence (`validate_inference_input`) : colonnes manquantes, valeurs hors du dictionnaire NYC TLC, valeurs nulles, dates illisibles, cible négative. Ils testent aussi les variables explicatives et la prédiction.
- **PEP 8 :** `flake8` ne remonte aucune erreur, avec la limite par défaut de 79 caractères.
- **Documentation :** docstrings au format NumpyDoc. Le squelette est généré par `pyment -o numpydoc <fichier>`, puis complété à la main. Il ne faut pas réappliquer `pyment -w` sur des docstrings déjà complètes : la version 0.3.3 vide les sections `Returns` et `Raises`.

## Interface Streamlit
`uv run streamlit run src/taxi_fare/app.py` lance les deux pages Machine Learning seules. Les mêmes pages sont aussi intégrées à l'application complète de l'exercice 4.

**Simulateur tarifaire**
- Paramètres du trajet à gauche : zones de départ et d'arrivée, distance, date, heure, passagers, tarif, paiement, compagnie.
- La **distance est pré-remplie** : distance à vol d'oiseau entre les deux zones × 1,25. Ce facteur est le rapport médian « distance réelle / vol d'oiseau » mesuré sur 2,9 M courses de janvier 2025. La valeur reste modifiable. Le tarif JFK ou Newark est proposé automatiquement quand le trajet touche l'aéroport.
- À droite, le **prix estimé** en grand, avec une fourchette indicative (± MAE du modèle) et une carte sombre du trajet. Une mention précise qu'il s'agit d'une estimation statistique, pas d'un tarif garanti.
- **Quand partir ?** : la même course est prédite pour les 24 heures de la journée. La page affiche le meilleur tarif estimé, son heure, l'économie potentielle par rapport au départ choisi et la meilleure option à ± 2 h.

**Performance du modèle**
- RMSE, MAE, R², référence naïve et gain, lus dans `models/taxi_fare_model.metrics.json`.
- Protocole (mois d'entraînement et de test), variables, hyperparamètres.
- Analyse des erreurs sur 200 000 courses du mois de test lues dans RustFS : prédit contre réel, distribution des erreurs, erreur selon la distance, importance des variables par permutation.

Captures d'écran : `reports/figures/ml_app.png` et `reports/figures/ml_performance.png`.

## Organisation
```
src/taxi_fare/
├── config.py    # accès RustFS, chemins (variables d'environnement)
├── data.py      # chargement depuis RustFS + contrôles qualité
├── features.py  # variables explicatives
├── train.py     # entraînement + évaluation + sauvegarde (models/)
├── predict.py   # inférence en ligne de commande
├── app.py       # application Streamlit autonome (pages ML)
└── ui/          # pages Streamlit : simulator.py, performance.py, common.py
tests/           # tests pytest
```
