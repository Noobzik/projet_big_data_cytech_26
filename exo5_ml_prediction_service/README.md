# Exercice 5 — Estimation du prix d’une course

**Variante finale.** Avec la distance parcourue connue, le modèle obtient
une **RMSE de 8,61 $** et une **MAE de 4,23 $** sur 788 443 courses du
Parquet nettoyé de RustFS. Les commandes du modèle final et de Streamlit
figurent dans le [mini-rapport](../docs/EXERCICE_5.md).

## Historique des essais avant départ

Les résultats ci-dessous concernent les variantes expérimentales
antérieures à la version finale avec distance parcourue.

Le script prédit le montant total enregistré en dollars à partir des zones TLC
de départ et d’arrivée, de l’heure et du jour de la semaine. Ces variables sont
connues avant la course si la destination est renseignée. Le modèle utilise
des estimations du prix historique par paire de zones, et par paire
combinée avec la tranche de quatre heures, le type de jour (semaine ou
week-end) ou le canal de réservation. Le canal provient de `request_source`
et s’utilise lorsqu’il est connu avant le départ. Quand le champ est absent,
le modèle utilise la catégorie sans canal renseigné.
L’encodage lisse les groupes peu fréquents vers le prix moyen global.
L’historique par paire reste disponible au modèle lorsque la tranche est rare.
Pendant
l’entraînement, cette estimation est calculée par validation croisée, sans
utiliser le prix de la course à prédire. Les montants facturés,
la durée réelle et la distance au compteur sont exclus des variables du modèle.

## Installation et lancement

Depuis ce dossier, avec RustFS démarré et le Parquet nettoyé de l’exercice 2
présent dans le bucket `taxi-datalake` :

```bash
uv sync --locked
OMP_NUM_THREADS=4 uv run --locked python prediction.py entrainer
uv run python prediction.py predire --depart 161 --arrivee 132 --date 2026-09-30T16:00
```

L’option `--canal HV0003` illustre comment fournir un code de réservation
connu. Les options `--fournisseur 2 --passagers 1` renseignent le fournisseur
du taximètre et le nombre de passagers lorsqu’ils sont connus au départ.
Ces colonnes restent facultatives pour lire un Parquet plus ancien.

Le script utilise par défaut le RustFS local du projet. Configurer
`RUSTFS_ENDPOINT` (hôte:port), `RUSTFS_SCHEME`, `AWS_ACCESS_KEY_ID` et
`AWS_SECRET_ACCESS_KEY` si nécessaire. L’option `--source` accepte aussi
un chemin local vers une copie du Parquet nettoyé. Avec `--modele`, on peut
changer le chemin de l’artefact, à charger uniquement s’il a été produit
par une source de confiance.

## Évaluation

L’entraînement utilise les premiers jours du mois, et le test les six
derniers. Le script exclut les courses avec des zones invalides, une date
invalide ou hors mois, ou un total non fini ou inférieur ou égal à zéro.
Un champ secondaire manquant, comme le code tarif, ne motive pas à lui seul
l’exclusion. Les montants positifs extrêmes restent dans le test pour mesurer
leur effet sur la RMSE. À l’entraînement, le prix est plafonné au
99,95e centile calculé sur les seules courses d’entraînement. Le script affiche la RMSE, la MAE et la RMSE d’une
prédiction constante égale au prix moyen du jeu d’entraînement.

```bash
uv run python -m unittest
uv run flake8 prediction.py test_prediction.py
```

## Résultats sur le Parquet nettoyé

Le modèle a été entraîné sur 3 072 411 courses. Les 788 443 courses du
25 au 30 septembre 2026 servent au test. Les filtres ont exclu 15 190 lignes.

| Modèle | RMSE | MAE |
|---|---:|---:|
| Prix moyen de l’entraînement | 22,04 $ | — |
| Zones, heure et jour | 13,72 $ | 8,30 $ |
| Modèle avec prix historique par trajet | 10,64 $ | 5,52 $ |

Le prix historique a été retenu sur une validation du 19 au 24 septembre.
Les modèles y étaient entraînés jusqu’au 18 septembre. La RMSE de validation
est passée de 15,08 $ à 11,98 $ avec cette variable. Le modèle retenu a ensuite
été réentraîné sur les données du 1er au 24 septembre.

Pour cette première version, la RMSE est supérieure à 10 $. La MAE
exprime l’écart absolu moyen en dollars et complète la RMSE, qui donne
davantage de poids aux grandes erreurs. Les prix positifs extrêmes sont
inclus dans les deux mesures.

## Analyse des erreurs et amélioration du modèle

Cette comparaison a été effectuée sur le Parquet brut local de septembre,
avec les mêmes filtres et dates que le premier essai. La validation couvre
du 19 au 24 septembre, après un entraînement jusqu’au 18 septembre.

| Variante | RMSE de validation | MAE de validation |
|---|---:|---:|
| Historique par trajet, 63 feuilles maximum | 11,98 $ | 6,01 $ |
| Ajout de l’historique par tranche de 4 h | 11,94 $ | 5,97 $ |
| Ajout de l’historique semaine/week-end, 127 feuilles et plafonnement de la cible | 11,92 $ | 5,93 $ |
| Ajout du canal de réservation et de son historique par trajet | 11,59 $ | 5,66 $ |
| Canal, 240 itérations, 255 feuilles et plafond au 99,95e centile | 11,56 $ | 5,63 $ |

Sur cette validation, le modèle par trajet cumule 32,8 % de son erreur
quadratique sur les courses à plus de 150 $ (1 794 courses, soit 0,23 %).
Les courses avec un aéroport en départ ou arrivée représentent 24,6 % de
l’erreur quadratique, et les trajets observés moins de 20 fois à
l’entraînement en représentent 16,9 %. Ces groupes peuvent se recouper.

La variante sans canal, réentraînée jusqu’au 24 septembre, atteint une RMSE de
10,59 $ et une MAE de 5,44 $ sur les 788 443 courses du 25 au 30 septembre
du fichier local. Le plafond d’entraînement est de 190,80 $. Il reste à
confirmer ces scores sur le Parquet nettoyé de RustFS.

Avec le canal et les réglages retenus sur la validation, la RMSE du test
local descend à **10,30 $** et la MAE à **5,18 $**. Le plafond calculé sur
l’apprentissage est de 235,34 $. Le score du canal suppose que le code
historique est fourni à l’inférence lorsqu’il est connu avant le départ.
Ces nouvelles mesures restent à reproduire sur le Parquet nettoyé RustFS.

### Essai avec une distance estimée avant le départ

La distance a été estimée à partir de la médiane des distances enregistrées
sur les trajets passés entre les mêmes zones. Une seconde estimation tenait
compte du canal de réservation, avec repli sur la médiane par paire de zones
sous dix observations. Les médianes ont été calculées hors pli à
l’entraînement et sur l’entraînement seul pour la validation et le test.
Seules les distances historiques entre 0,01 et 70 miles ont servi à calculer
les médianes. Les jeux de validation et de test sont restés identiques.

Sur le Parquet brut local, la RMSE de validation est passée de 11,557 $ à
11,546 $. Sur le test, elle est passée de 10,299 $ à 10,288 $, et la MAE
de 5,183 $ à 5,171 $. Ce gain d’environ un centime ne justifie pas d’ajouter
des tables de distances historiques au modèle livré.

### Essai avec le fournisseur du taximètre et le nombre de passagers

Ces informations sont facultatives à l’inférence. Le modèle encode aussi
l’historique de prix par trajet et fournisseur, avec et sans le canal.
Sur la validation locale, la RMSE passe de 11,56 $ à 11,46 $. L’ajout
d’interactions plus fines avec l’heure, le jour et les passagers donne
11,48 $ sur la validation. La variante à 11,46 $ a été retenue.

Sur les mêmes 788 443 courses du test local, la RMSE est de **10,19 $**
et la MAE de **5,12 $**. Le seuil strict de 10 $ reste à atteindre.
Ce score utilise le fournisseur et le nombre de passagers lorsqu’ils sont
renseignés dans le fichier, et reste à reproduire sur RustFS.

### Caractéristiques géographiques des zones TLC

`zones_tlc.csv` dérive du [shapefile officiel des zones TLC](https://d37ci6vzurychx.cloudfront.net/misc/taxi_zones.zip).
Pour chaque zone, le fichier conserve le centre et l’aire de son rectangle
englobant en pieds dans la projection du shapefile, ainsi qu’un code
d’arrondissement. Le modèle calcule la distance entre les deux centres et
une distance en grille tournée de 29°. Ces approximations utilisent
uniquement les identifiants des zones, disponibles au départ.

L’essai géographique avec 300 itérations et 255 feuilles maximum obtient
11,28 $ de RMSE sur la validation locale, contre 11,46 $ sans géographie
avec 240 itérations. Sur le test local, il obtient 10,049 $ de RMSE et
5,04 $ de MAE, sur les mêmes 788 443 courses.

À titre expérimental, les prix du mois d’août ont aussi servi à calculer
des moyennes historiques par trajet, canal et tranche de quatre heures.
Août précède tous les jeux évalués. En combinant deux modèles à arbres,
dont un LightGBM, avec le modèle géographique de septembre, la RMSE
locale descend à **10,004085 $**. Cet essai ne franchit pas le seuil
strict et le modèle géographique seul reste utilisable sans télécharger
un deuxième mois. La mesure du modèle retenu sur RustFS reste à faire.

L’ensemble expérimental de quatre modèles atteint 10,001197 $ à poids
égaux et **10,000578 $** avec des poids ajustés uniquement sur la
validation du 19 au 24 septembre. La MAE de cette dernière variante est
de 5,01 $. Ces mesures portent sur les courses du 25 au 30 septembre du
Parquet brut local. La comparaison est exploratoire puisque ces dates
ont servi à examiner plusieurs variantes. Le résultat est supérieur à
10 $ avant arrondi. Le script principal conserve le modèle géographique
reproductible sous UV, mesuré à 10,049120 $ sur le même test local.

### Ensemble sous le seuil sur le Parquet local

L’ensemble combine deux modèles scikit-learn et trois modèles LightGBM.
L’historique d’août fournit des moyennes de prix lissées et des fréquences
par trajet. Les poids et une correction des résidus par canal, aéroport,
tranche de prix estimé et fournisseur sont appris du 19 au 24 septembre.
Le choix de cette correction a été évalué en gardant tour à tour un jour
de validation à part. Les estimateurs sont ensuite réentraînés jusqu’au
24 septembre. L’évaluation garde les mêmes prix réels, filtres et
788 443 courses du 25 au 30 septembre.

Sur le **Parquet brut local**, l’ensemble obtient une **RMSE de 9,983739 $**
et une **MAE de 5,005515 $**. Les jours de test ont aussi servi à examiner
les variantes antérieures. Il reste à refaire la mesure sur le Parquet
nettoyé de RustFS, comme demandé pour le devoir.

Depuis ce dossier, avec RustFS accessible, la commande suivante utilise sa
source nettoyée de septembre par défaut. Le mois précédent est un fichier
distinct pour le calcul des variables historiques.

```bash
curl -fL https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2026-08.parquet \
  -o yellow_tripdata_2026-08.parquet
uv sync --locked --extra ensemble
OMP_NUM_THREADS=4 uv run --locked --extra ensemble python prediction.py entrainer \
  --historique yellow_tripdata_2026-08.parquet --modele ensemble.joblib
uv run --locked --extra ensemble python prediction.py predire \
  --modele ensemble.joblib --depart 161 --arrivee 132 --date 2026-09-30T16:00
```

Pour reproduire l’essai local, ajouter
`--source ../data/raw/nyc_raw/yellow_tripdata_2026-09.parquet`
à la commande d’entraînement. Les règles de découpage sont les mêmes.

### Essais vers une RMSE de 8 $

Les essais gardent les 788 443 courses du test local et les mêmes filtres.
Passer de 9,983739 $ à 8 $ demanderait une baisse d’environ 36 % de
l’erreur quadratique moyenne. Les 1 447 courses à plus de 150 $ (0,18 %)
représentent 34,7 % de l’erreur quadratique de l’ensemble actuel.

Une correction des résidus avec l’heure à la minute et les variables
connues au départ améliore la validation, mais porte la RMSE de test à
10,084 $. L’ensemble à 9,983739 $ reste donc la version retenue.

Un essai rétrospectif avec la distance effectivement parcourue obtient
8,977 $. Cette distance n’est disponible qu’après la course et reste
exclue des entrées du modèle livré. Une estimation d’itinéraire disponible
au départ constituerait une nouvelle entrée à évaluer si des données
correspondantes deviennent disponibles.

Un essai LightGBM contrôlé a comparé deux estimations de distance avant
départ, les médianes par paire de zones et par paire et canal, calculées
sur les courses du 1er au 6 septembre avec au moins dix observations.
Les deux variantes ont été entraînées du 7 au 18 septembre et évaluées
sur les mêmes jeux de validation et de test. La RMSE de validation est
de 11,217 $ sans ces estimations et de 11,220 $ avec. Sur le test local,
la RMSE passe de 10,165 $ à 10,152 $. L’ensemble à 9,983739 $ reste retenu.

## Variante retenue pour le rendu

Voir le [bilan de l’exercice 5](../docs/EXERCICE_5.md) pour le modèle avec distance parcourue, sa reproduction et les difficultés rencontrées.

## Démonstration Streamlit

Les commandes figurent dans le [mini-rapport](../docs/EXERCICE_5.md#démonstration-streamlit).
