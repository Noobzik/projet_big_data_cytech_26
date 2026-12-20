import argparse
from pathlib import Path

import joblib
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import root_mean_squared_error
from sklearn.model_selection import train_test_split

from taxi_model.data import (TARGET, build_features, load_trips,
                             remove_outliers, validate_input)

MODEL_PATH = Path("models/model.joblib")


def train(trips):
    """Entraîne le modèle et l'évalue sur 20 % des courses.

    Parameters
    ----------
    trips : pandas.DataFrame
        Courses avec les colonnes d'entrée et la cible ``total_amount``.

    Returns
    -------
    tuple
        Le modèle entraîné, sa RMSE et celle d'un modèle naïf (moyenne).
    """

    validate_input(trips)
    trips = remove_outliers(trips)
    features = build_features(trips)
    target = trips[TARGET]

    x_train, x_test, y_train, y_test = train_test_split(
        features, target, test_size=0.2, random_state=100
    )

    model = HistGradientBoostingRegressor(
        categorical_features=["RatecodeID"], random_state=100
    )
    model.fit(x_train, y_train)
    rmse = root_mean_squared_error(y_test, model.predict(x_test))

    baseline = DummyRegressor().fit(x_train, y_train)
    baseline_rmse = root_mean_squared_error(y_test, baseline.predict(x_test))
    return model, rmse, baseline_rmse


def main():
    """Lit les courses d'un mois dans RustFS, entraîne et sauvegarde."""
    parser = argparse.ArgumentParser(description="Entraîne le modèle.")
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--month", type=int, default=1)
    args = parser.parse_args()

    trips = load_trips(args.year, args.month)
    model, rmse, baseline_rmse = train(trips)
    print(f"Courses utilisées    : {len(trips)}")
    print(f"RMSE modèle naïf     : {baseline_rmse:.2f}")
    print(f"RMSE modèle          : {rmse:.2f}")

    MODEL_PATH.parent.mkdir(exist_ok=True)
    joblib.dump(model, MODEL_PATH)
    print(f"Modèle enregistré    : {MODEL_PATH}")


if __name__ == "__main__":
    main()
