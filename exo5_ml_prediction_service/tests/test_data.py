"""Tests des données d'entrée, à l'entraînement comme à la prédiction."""
import pandas as pd
import pytest

from taxi_model.data import (FEATURES, build_features, remove_outliers,
                             validate_input)


def make_trips(**changes):
    """Crée une course valide, en modifiant éventuellement certaines colonnes.

    Parameters
    ----------
    **changes
        Colonnes à remplacer, par exemple ``VendorID=3``.

    Returns
    -------
    pandas.DataFrame
        Un DataFrame d'une ligne.
    """
    trip = {
        "tpep_pickup_datetime": pd.Timestamp("2025-01-15 08:30:00"),
        "trip_distance": 3.5,
        "PULocationID": 132,
        "DOLocationID": 236,
        "RatecodeID": 1,
        "VendorID": 2,
        "passenger_count": 1,
        "total_amount": 20.0,
    }
    trip.update(changes)
    return pd.DataFrame([trip])


def test_course_valide_acceptee():
    validate_input(make_trips())


def test_colonne_manquante_refusee():
    with pytest.raises(ValueError, match="Colonnes manquantes"):
        validate_input(make_trips().drop(columns=["trip_distance"]))


def test_valeur_manquante_refusee():
    with pytest.raises(ValueError, match="Valeurs manquantes"):
        validate_input(make_trips(passenger_count=None))


@pytest.mark.parametrize("distance", [0, -1, 100, 150])
def test_distance_invalide_refusee(distance):
    with pytest.raises(ValueError, match="trip_distance"):
        validate_input(make_trips(trip_distance=distance))


@pytest.mark.parametrize("zone", [0, 266])
def test_zone_invalide_refusee(zone):
    with pytest.raises(ValueError, match="PULocationID"):
        validate_input(make_trips(PULocationID=zone))


def test_rate_code_inconnu_refuse():
    with pytest.raises(ValueError, match="RatecodeID"):
        validate_input(make_trips(RatecodeID=7))


def test_vendor_inconnu_refuse():
    with pytest.raises(ValueError, match="VendorID"):
        validate_input(make_trips(VendorID=3))


def test_zero_passager_refuse():
    with pytest.raises(ValueError, match="passenger_count"):
        validate_input(make_trips(passenger_count=0))


def test_prix_aberrant_retire():
    trips = pd.concat([make_trips(), make_trips(total_amount=863380.37)])
    assert len(remove_outliers(trips)) == 1


def test_features_dans_le_bon_ordre():
    assert list(build_features(make_trips()).columns) == FEATURES


def test_heure_et_jour_extraits():
    features = build_features(make_trips())
    assert features["pickup_hour"].iloc[0] == 8
    assert features["pickup_day_of_week"].iloc[0] == 2  # mercredi
