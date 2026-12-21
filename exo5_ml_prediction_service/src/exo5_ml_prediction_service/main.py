import os
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline


from pipeline import create_preprocessor, TARGET_COL
from load_data import load_parquet_file_rustfs
from validation import check_training_data, check_prediction_data


def train(df_clean: pd.DataFrame, model_output_path: Path):

    results = {"ridge": {"mae": 0, "rmse": 0}, "lgbm": {"mae": 0, "rmse": 0}}
    X_raw = df_clean.drop(columns=[TARGET_COL])
    y = df_clean[TARGET_COL]

    X_train, X_test, y_train, y_test = train_test_split(X_raw, y, test_size=0.2, random_state=42)

    preprocessor = create_preprocessor()
    X_train_transformed = preprocessor.fit_transform(X_train)
    X_test_transformed = preprocessor.transform(X_test)

    ridge_model = Ridge(alpha=1.0)
    lgbm_model = LGBMRegressor(n_estimators=200, learning_rate=0.1, random_state=42)

    ridge_model.fit(X_train_transformed, y_train)
    predictions_ridge = ridge_model.predict(X_test_transformed)
    mae_ridge = mean_absolute_error(y_test, predictions_ridge)
    rmse_ridge = root_mean_squared_error(y_test, predictions_ridge)
    results["ridge"]["mae"] = mae_ridge
    results["ridge"]["rmse"] = rmse_ridge

    lgbm_model.fit(X_train_transformed, y_train)
    predictions_lgbm = lgbm_model.predict(X_test_transformed)
    mae_lgbm = mean_absolute_error(y_test, predictions_lgbm)
    rmse_lgbm = root_mean_squared_error(y_test, predictions_lgbm)
    results["lgbm"]["mae"] = mae_lgbm
    results["lgbm"]["rmse"] = rmse_lgbm

    best_rmse = min(rmse_ridge, rmse_lgbm)

    if best_rmse >= 10.0:
        raise RuntimeError(
            f"Le seuil de précision attendu (< 10 RMSE) n'est pas atteint : {best_rmse:.2f}"
        )

    if rmse_ridge < rmse_lgbm:
        best_model = ridge_model
        best_model_name = "ridge"
    else:
        best_model = lgbm_model
        best_model_name = "lgbm"

    model_output_path.mkdir(parents=True, exist_ok=True)
    joblib.dump(best_model, model_output_path / f"{best_model_name}_model.joblib")
    joblib.dump(preprocessor, model_output_path / "preprocessor.joblib")

    return results, best_model, best_model_name, preprocessor

def run_inference(model_path: Path, raw_trips: pd.DataFrame, preprocessor_path: Path) -> pd.Series:
    """Charge le pipeline sauvegardé, valide les entrées et prédit les tarifs.

    Parameters
    ----------
    model_path : Path
        Chemin vers le fichier .joblib du pipeline entraîné.
    raw_trips : pd.DataFrame
        DataFrame contenant les nouveaux trajets à estimer.
    preprocessor_path : Path
        Chemin vers le fichier .joblib du preprocessor.

    Returns
    -------
    pd.Series
        Prix prédits en dollars pour chaque trajet fourni.
    """
    validated_df = check_prediction_data(raw_trips)
    preprocessor = joblib.load(preprocessor_path)
    model = joblib.load(model_path)


    X_transformed = preprocessor.transform(validated_df)
    predictions = model.predict(X_transformed)
    return pd.Series(predictions, index=validated_df.index, name="predicted_fare")

def main():

    bucket_name = os.getenv("BUCKET_NAME", "nyc-raw")
    file_name1 = "yellow_tripdata_2026-08.parquet"
    file_name2 = "yellow_tripdata_2026-09.parquet"
    file_name3 = "yellow_tripdata_2026-10.parquet"

    df1 = load_parquet_file_rustfs(bucket_name, file_name1)
    df2 = load_parquet_file_rustfs(bucket_name, file_name2)
    df3 = load_parquet_file_rustfs(bucket_name, file_name3)
    df_raw = pd.concat([df1, df2, df3], ignore_index=True)

    cleaned_data = check_training_data(df_raw)
    print("Données nettoyées avec succès. Nombre de lignes valides :", len(cleaned_data))

    print("Entraînement des modèles...")
    results, best_model, best_model_name, preprocessor = train(cleaned_data, model_output_path=Path("models"))

    print("Résultats de l'entraînement :")
    for model_name, metrics in results.items():
        print(f"{model_name}: MAE = {metrics['mae']:.2f}, RMSE = {metrics['rmse']:.2f}")

    print("4. Test d'inférence sur un échantillon de nouveaux trajets...")
    sample_new_trips = pd.DataFrame(
        {
            "tpep_pickup_datetime": ["2024-01-20 09:15:00", "2024-01-20 18:30:00"],
            "trip_duration_min": [14.0, 38.0],
            "passenger_count": [1.0, 2.0],
            "trip_distance": [2.3, 16.5],
            "RatecodeID": [1.0, 2.0],
            "PULocationID": [161, 132],
            "DOLocationID": [237, 162],
        }
    )

    predictions = run_inference(
        model_path=Path("models") / f"{best_model_name}_model.joblib",
        raw_trips=sample_new_trips,
        preprocessor_path=Path("models") / "preprocessor.joblib"
    )
    print("Prédictions pour les nouveaux trajets :")
    print(predictions)

main()