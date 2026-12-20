# Exercice 5 — Résultats et validation

Recette du 14 décembre 2026, dataset `nyc-clean/yellow_tripdata_2024-01.parquet`.

| Contrôle | Résultat | Preuve |
|---|---|---|
| Lecture RustFS | 3 fichiers, 2 724 055 lignes | Sortie CLI transmise |
| Périmètre ML | 36 exclues, 2 724 019 retenues | Sortie baseline transmise |
| Train interne / validation | 1 628 011 / 443 071 | metrics.json transmis |
| Train final / test | 2 071 082 / 652 937 | metrics.json transmis |
| RMSE baseline test | 20,8190 USD | metrics.json transmis |
| RMSE validation Ridge / HGB | 6,3781 / 5,8150 USD | metrics.json transmis |
| Modèle retenu | Histogram Gradient Boosting | metrics.json transmis |
| RMSE / MAE test | 5,8689 / 2,7994 USD | metrics.json transmis |
| Réduction RMSE | 71,81 % | metrics.json transmis |
| Rechargement | `reload_verified: true` | metrics.json transmis |
| Inférence de référence | 38,77 USD | Sortie CLI transmise |
| Distance négative | Erreur : Distance non positive | Sortie CLI transmise |
| Tests avant interface | 65 réussis, Flake8 sans diagnostic | Sorties transmises |
| Recette finale (68 tests attendus), Pyment et démo | Succès déclaré par le membre | Confirmation globale, logs détaillés non transmis |

Le test final couvre du 25 au 31 janvier ; la sélection du modèle utilise du 20 au 24 janvier. La distance réelle sert de proxy pour la distance estimée : les résultats ne prouvent pas la performance prospective sur d'autres périodes ou avec des distances estimées imprécises.

## Pièces à archiver

- `metrics-2024-01.json` : copie du fichier `models/metrics.json` généré sur le poste du groupe (pas du modèle Joblib).
- `01-prediction.png` : capture réelle du formulaire Streamlit après la prédiction de référence.
- Si disponibles, logs finaux de pytest, Flake8 et Pyment.

Voir [le README du module ML](../../exo5_ml_prediction_service/README.md) pour reproduire les résultats. Les preuves doivent être ajoutées depuis le poste qui a exécuté la recette ; aucun fichier de capture n'est fabriqué.
