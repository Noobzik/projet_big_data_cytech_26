# Exercice 5 — Estimation du prix payé avec distance connue

## Consignes et scénario

Le sujet demande de prédire le prix payé avec les variables pertinentes,
d’entraîner le modèle depuis un Parquet fourni dans RustFS et d’exécuter
l’entraînement et l’inférence avec un script Python. La cible est
`total_amount`. La RMSE attendue est inférieure à 10 dollars.
Le sujet laisse le choix des variables. Le scénario retenu utilise donc
la distance parcourue, mesurée en miles et disponible après la course.
Les composantes du prix, dont le tarif au compteur, les péages et les
pourboires, sont exclues des entrées.

## Méthode et outils

La collecte et la validation relèvent des exercices 1 et 2, sous Scala
et Spark. RustFS expose le Parquet nettoyé par une API compatible S3.
L’exploration Marimo de l’exercice 4 a mis en évidence des montants
négatifs, des champs manquants et des valeurs extrêmes. L’exercice 5
utilise Python sous UV, PyArrow pour ne lire que les colonnes utiles,
pandas et NumPy pour préparer les données, scikit-learn pour
l’encodage et le gradient boosting, joblib pour sauvegarder le modèle,
unittest pour les tests et flake8 pour PEP 8. LightGBM et SciPy ont
servi aux essais d’ensemble sans distance mesurée.

Les entrées comprennent les zones TLC, la date et l’heure de départ,
les informations facultatives de réservation, de fournisseur et de
passagers, les caractéristiques géographiques des zones et la distance
mesurée. Les moyennes de prix historiques sont encodées par validation
croisée sur l’entraînement. Les zones invalides, dates hors mois, prix
non positifs et distances absentes, négatives ou non finies sont écartés.
La distance zéro est admise. Seule la cible d’entraînement est plafonnée
au 99,95e centile. Les prix de test restent tels quels. L’entraînement
utilise les dates antérieures au 25 septembre, et le test couvre du 25
au 30 septembre. La RMSE donne plus de poids aux grandes erreurs et la
MAE indique l’écart absolu moyen en dollars.

## Difficultés et décisions

- **Accès aux données.** Docker demandait `sudo`. Un noyau Jupyter
  occupait les ports 9000 et 9001. Une surcharge Compose a publié RustFS
  sur 19000 et 19001 en conservant le volume du projet. Les essais suivants
  ont utilisé le fichier local lorsque RustFS était arrêté.
- **Qualité et valeurs extrêmes.** Sur le test local, 1 447 courses à
  plus de 150 dollars représentaient 34,7 % de l’erreur quadratique de
  l’ensemble sans distance mesurée. Elles ont été conservées.
- **Amélioration progressive.** Le premier modèle à zones et horaire
  obtenait 13,72 dollars de RMSE. L’historique par trajet, les tranches
  horaires, le canal, la géographie et un ensemble de cinq modèles ont
  permis d’atteindre 9,983739 dollars sur le fichier local.
- **Choix de la distance.** Les distances historiques attribuées par
  paire de zones ont apporté un gain minime. Un premier diagnostic avec
  distance mesurée a atteint 8,977 dollars. Après lecture de l’énoncé,
  l’équipe a retenu le scénario avec distance connue et intégré la
  distance au script d’entraînement et d’inférence. Le diagnostic et le
  modèle livré sont deux expériences distinctes.

## Reproduction

Depuis `exo5_ml_prediction_service`, avec RustFS démarré :

```bash
uv sync --locked
OMP_NUM_THREADS=4 uv run --locked python prediction.py entrainer \
  --avec-distance --modele modele_distance.joblib
uv run --locked python prediction.py predire \
  --modele modele_distance.joblib --depart 161 --arrivee 132 \
  --date 2026-09-30T16:00 --distance 18.5
uv run --locked python -m unittest
uv run --locked flake8 prediction.py ensemble.py test_prediction.py
```

Si le port de l’API RustFS est 19000, préfixer l’entraînement par
`RUSTFS_ENDPOINT=127.0.0.1:19000`. Le test local de septembre utilise
`--source ../data/raw/nyc_raw/yellow_tripdata_2026-09.parquet`.

## Résultat de la variante livrée

Le 1er décembre 2026, l’entraînement sur le Parquet nettoyé de RustFS
(`s3a://taxi-datalake/nyc_clean/yellow_tripdata_2026-09.parquet`, port 19000)
a confirmé les résultats de l’essai sur le fichier brut local.

| Indicateur | Valeur |
|---|---:|
| Courses d’entraînement | 3 072 411 |
| Courses de test du 25 au 30 septembre | 788 443 |
| Lignes exclues par les filtres | 15 190 |
| RMSE du modèle | **8,606555 $** |
| MAE du modèle | **4,230135 $** |
| RMSE de la référence au prix moyen | 22,038963 $ |

Le seuil de RMSE inférieur à 10 $ est atteint sur la source demandée.
Le modèle sauvegardé prédit 96,00 $ pour l’exemple de reproduction.
Les 11 tests unitaires et le contrôle flake8 passent. Pyment 0.3.3 a été
exécuté en mode conversion NumPyDoc sur les scripts Python. Ses suggestions
ont été relues pour compléter les paramètres et le retour du chargeur
Streamlit sans introduire de descriptions vides.

## Démonstration Streamlit

Depuis `exo5_ml_prediction_service`, après avoir généré
`modele_distance.joblib` avec la commande d’entraînement ci-dessus :

```bash
uv sync --locked --extra web
uv run --locked --extra web streamlit run app.py --server.address 127.0.0.1
```

Ouvrir l’adresse affichée par Streamlit. Le formulaire utilise les noms des
zones du référentiel TLC du projet. Les valeurs proposées correspondent à
Midtown Center vers JFK, à 16 h à New York, avec 18,5 miles parcourus.
Cliquer sur **Estimer le prix** affiche 96,00 $. Le formulaire charge le modèle
déjà entraîné et utilise la même fonction de prédiction que la ligne de commande.
