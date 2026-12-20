import pandas as pd
import pytest

from taxi_model.predict import predict
from taxi_model.train import train
from tests.test_data import make_trips


def make_dataset(size=500):
    """Crée des courses valides dont le prix dépend de la distance.

    Parameters
    ----------
    size : int
        Nombre de courses.

    Returns
    -------
    pandas.DataFrame
        Courses valides.
    """
    distances = [1 + i % 10 for i in range(size)]
    trips = [make_trips(trip_distance=d, total_amount=5 + 3 * d)
             for d in distances]
    return pd.concat(trips, ignore_index=True)


def test_train_renvoie_un_modele_et_une_rmse():
    model, rmse, baseline_rmse = train(make_dataset())
    assert rmse >= 0
    assert rmse < baseline_rmse


def test_train_refuse_des_donnees_invalides():
    with pytest.raises(ValueError):
        train(make_dataset().assign(VendorID=3))


def test_predict_renvoie_un_prix_par_course():
    model, _, _ = train(make_dataset())
    prices = predict(model, make_trips().drop(columns=["total_amount"]))
    assert len(prices) == 1


def test_predict_refuse_des_donnees_invalides():
    model, _, _ = train(make_dataset())
    with pytest.raises(ValueError):
        predict(model, make_trips(trip_distance=0))
