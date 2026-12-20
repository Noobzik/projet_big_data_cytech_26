"""Mesure de référence : moyenne du prix sur le train, RMSE sur le test."""

import argparse

import numpy as np
from sklearn.metrics import root_mean_squared_error

from config import dataset_path, load_settings
from data_loader import TARGET, open_dataset, read_training_frame
from preprocessing import filter_scope, temporal_split


def evaluate_baseline(train, test):
    """Calcule le prix constant appris et son erreur sur le test.

    Parameters
    ----------
    train, test : pandas.DataFrame
        Jeux chronologiques d'entraînement et de test.

    Returns
    -------
    dict
        Prix moyen d'entraînement et RMSE de test en dollars.
    """
    mean_price = float(train[TARGET].mean())
    predictions = np.full(len(test), mean_price)
    rmse = root_mean_squared_error(test[TARGET], predictions)
    return {"mean_price": mean_price, "rmse": float(rmse)}


def main():
    """Lit le dataset et mesure la baseline sur le périmètre choisi."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--month")
    parser.add_argument("--endpoint")
    args = parser.parse_args()
    settings = load_settings(endpoint=args.endpoint)
    dataset = open_dataset(settings, args.month)
    frame = read_training_frame(dataset)
    scope = filter_scope(frame)
    train, test, cutoff = temporal_split(scope)
    result = evaluate_baseline(train, test)
    print(f"Dataset : {dataset_path(settings, args.month)}")
    print(f"Lignes propres lues : {len(frame)}")
    print(f"Lignes hors périmètre ML : {len(frame) - len(scope)}")
    print(f"Lignes retenues : {len(scope)}")
    print(f"Train : {len(train)}")
    print(f"Test : {len(test)}")
    print(f"Premier jour de test : {cutoff.date()}")
    print(f"Prix moyen train : {result['mean_price']:.4f} USD")
    print(f"RMSE baseline test : {result['rmse']:.4f} USD")


if __name__ == "__main__":
    main()
