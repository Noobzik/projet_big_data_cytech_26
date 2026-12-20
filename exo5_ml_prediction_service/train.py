"""Entraînement temporel, évaluation et sauvegarde du modèle."""

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from threadpoolctl import threadpool_limits

from baseline import evaluate_baseline
from config import dataset_path, load_settings
from data_loader import TARGET, open_dataset, read_training_frame
from model import CANDIDATES, FEATURES, build_model, make_features
from model import predict_prices
from preprocessing import filter_scope, temporal_split

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "models"


def metrics(target, predicted):
    """Mesure les erreurs en dollars.

    Parameters
    ----------
    target, predicted : array-like
        Montants réels et prédictions.

    Returns
    -------
    dict
        RMSE et MAE.
    """
    return {"rmse": float(root_mean_squared_error(target, predicted)),
            "mae": float(mean_absolute_error(target, predicted))}


def fit_and_evaluate(scope, threads=4):
    """Sélectionne sur validation, puis évalue une fois sur le test.

    Parameters
    ----------
    scope : pandas.DataFrame
        Courses validées et filtrées dans le périmètre ML.
    threads : int
        Nombre maximum de threads des bibliothèques numériques.

    Returns
    -------
    tuple
        Modèle final, rapport de métriques, exemples pour le rechargement.
    """
    if threads < 1:
        raise ValueError("Nombre de threads strictement positif attendu")
    train, test, test_cutoff = temporal_split(scope)
    inner, validation, val_cutoff = temporal_split(train)
    report = {
        "rows_train": len(train), "rows_test": len(test),
        "rows_inner_train": len(inner), "rows_validation": len(validation),
        "first_validation_day": str(val_cutoff.date()),
        "first_test_day": str(test_cutoff.date()),
        "validation": {}, "baseline_test": evaluate_baseline(train, test),
    }
    x_inner = make_features(inner)
    x_validation = make_features(validation)
    with threadpool_limits(limits=threads):
        for name in CANDIDATES:
            print(f"Validation du modèle : {name}", flush=True)
            candidate = build_model(name)
            candidate.fit(x_inner, inner[TARGET])
            predicted = np.maximum(candidate.predict(x_validation), 0.0)
            score = metrics(validation[TARGET], predicted)
            report["validation"][name] = score
            print(f"RMSE validation : {score['rmse']:.4f} USD", flush=True)
            del candidate, predicted
        del x_inner, x_validation
        winner = min(CANDIDATES,
                     key=lambda n: report["validation"][n]["rmse"])
        print(f"Réentraînement final : {winner}", flush=True)
        final_model = build_model(winner)
        final_model.fit(make_features(train), train[TARGET])
        predicted = predict_prices(final_model, test)
    report["selected_model"] = winner
    report["test"] = metrics(test[TARGET], predicted)
    base_rmse = report["baseline_test"]["rmse"]
    report["rmse_reduction_percent"] = (
        100 * (1 - report["test"]["rmse"] / base_rmse)
        if base_rmse > 0 else None
    )
    report["objective_rmse_below_10"] = report["test"]["rmse"] < 10
    return final_model, report, test.head(20)


def save_and_verify(model, report, examples, output_dir):
    """Persiste le pipeline et vérifie l'identité des prédictions.

    Parameters
    ----------
    model : sklearn.pipeline.Pipeline
        Modèle final entraîné.
    report : dict
        Métadonnées et métriques de l'entraînement.
    examples : pandas.DataFrame
        Entrées de contrôle du rechargement.
    output_dir : pathlib.Path
        Dossier des artefacts, exclu de Git par défaut.

    Returns
    -------
    pathlib.Path
        Chemin du modèle sauvegardé.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "model.joblib"
    tmp = output_dir / "model.tmp.joblib"
    artifact = {"pipeline": model, "features": FEATURES,
                "model_name": report["selected_model"],
                "sklearn_version": sklearn.__version__, "report": report}
    expected = predict_prices(model, examples)
    joblib.dump(artifact, tmp, compress=3)
    # Ne charger que des artefacts produits et contrôlés localement.
    restored = joblib.load(tmp)
    actual = predict_prices(restored["pipeline"], examples)
    np.testing.assert_allclose(actual, expected, rtol=1e-10, atol=1e-10)
    tmp.replace(path)
    report["reload_verified"] = True
    (output_dir / "metrics.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path


def main():
    """Exécute le pipeline d'entraînement sur le mois demandé."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--month")
    parser.add_argument("--endpoint")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    settings = load_settings(endpoint=args.endpoint)
    frame = read_training_frame(open_dataset(settings, args.month))
    scope = filter_scope(frame)
    source = dataset_path(settings, args.month)
    read_count = len(frame)
    del frame
    print(f"Dataset : {source}", flush=True)
    print(f"Lignes retenues : {len(scope)} / {read_count}", flush=True)
    model, report, examples = fit_and_evaluate(scope, args.threads)
    report.update({"dataset": source, "rows_read": read_count,
                   "rows_scope": len(scope),
                   "rows_excluded": read_count - len(scope)})
    with threadpool_limits(limits=args.threads):
        path = save_and_verify(model, report, examples, args.output_dir)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"Modèle sauvegardé et rechargé : {path}")
    print("Objectif RMSE < 10 USD : " + (
        "atteint" if report["objective_rmse_below_10"] else "non atteint"
    ))


if __name__ == "__main__":
    main()
