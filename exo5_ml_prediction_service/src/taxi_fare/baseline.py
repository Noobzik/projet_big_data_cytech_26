"""Baseline : le prix calculé avec la grille tarifaire officielle de la TLC.

Le modèle de ML doit faire mieux que cette formule, qui n'utilise que des
informations connues à la réservation. Montants : page tarifaire TLC
(https://www.nyc.gov/site/tlc/passengers/taxi-fare.page, consultée le
10 décembre 2026), vérifiés dans ``nyc_clean`` sur octobre 2024 → mars 2025.
Seule différence avec la page actuelle : les frais aéroport valaient 1,75 $
sur toute la période (2,00 $ aujourd'hui).

Limites assumées (elles expliquent une partie de l'erreur) :

- le compteur facture aussi le temps (0,70 $ par minute sous 12 mph) ;
  sans la durée, la formule ne compte que la distance et sous-estime les
  courses dans les embouteillages ;
- les péages (``tolls_amount``) sont inconnus avant la course et comptés 0 ;
- les jours fériés (sans supplément de pointe) ne sont pas distingués ;
- les tarifs 4 (Nassau/Westchester, compteur doublé hors de la ville) et
  5 (prix négocié) sont calculés comme une course ordinaire.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin

INITIAL_CHARGE = 3.00
PER_MILE = 3.50  # 0,70 $ par 1/5 de mile
JFK_FLAT_FARE = 70.00
NEWARK_SURCHARGE = 20.00
LGA_SURCHARGE = 5.00
MTA_TAX = 0.50
IMPROVEMENT_SURCHARGE = 1.00
OVERNIGHT_SURCHARGE = 1.00
PEAK_SURCHARGE = 2.50
JFK_PEAK_SURCHARGE = 5.00
CONGESTION_SURCHARGE = 2.50
AIRPORT_FEE = 1.75
CBD_FEE = 0.75

RATECODE_JFK, RATECODE_NEWARK = 2, 3
LGA_ZONE = 138

CONGESTION_ZONES = frozenset({
    4, 12, 13, 43, 45, 48, 50, 68, 79, 87, 88, 90, 100, 107, 113, 114,
    125, 137, 140, 141, 142, 143, 144, 148, 158, 161, 162, 163, 164, 170,
    186, 209, 211, 224, 229, 230, 231, 232, 233, 234, 236, 237, 238, 239,
    246, 249, 261, 262, 263,
})
"""Zones de Manhattan au sud de la 96ᵉ rue (surcharge de congestion).

Déduites des courses internes à une zone (fournisseur 2, hors Flex Fare) :
91 à 100 % y paient la surcharge, contre moins de 10 % au nord de la
96ᵉ rue (Harlem, Washington Heights, Inwood).
"""


def tlc_fare(X: pd.DataFrame) -> np.ndarray:
    """Calcule le prix hors pourboire selon la grille TLC.

    Parameters
    ----------
    X : pandas.DataFrame
        Variables produites par :func:`taxi_fare.features.build_features`.

    Returns
    -------
    numpy.ndarray
        Prix estimé de chaque course, en dollars.
    """
    jfk = X["ratecode_id"].eq(RATECODE_JFK).to_numpy()
    newark = X["ratecode_id"].eq(RATECODE_NEWARK).to_numpy()
    peak = X["is_peak_hour"].to_numpy() == 1
    overnight = X["is_overnight"].to_numpy() == 1
    pu = X["pu_location_id"].to_numpy()
    do = X["do_location_id"].to_numpy()
    zones = list(CONGESTION_ZONES)

    metered = INITIAL_CHARGE + PER_MILE * X["trip_distance"].to_numpy()
    fare = np.where(jfk, JFK_FLAT_FARE, metered)
    fare = fare + np.where(newark, NEWARK_SURCHARGE, 0.0)

    extra = (
        np.where(peak, np.where(jfk, JFK_PEAK_SURCHARGE, PEAK_SURCHARGE), 0.0)
        # le supplément de nuit ne s'ajoute pas au forfait JFK
        + np.where(overnight & ~jfk, OVERNIGHT_SURCHARGE, 0.0)
        + np.where(pu == LGA_ZONE, LGA_SURCHARGE, 0.0)
    )
    congestion = np.where(
        np.isin(pu, zones) | np.isin(do, zones), CONGESTION_SURCHARGE, 0.0
    )
    fees = (
        AIRPORT_FEE * X["pu_airport_fee"].to_numpy()
        + CBD_FEE * X["cbd_trip"].to_numpy()
    )
    return fare + extra + MTA_TAX + IMPROVEMENT_SURCHARGE + congestion + fees


class TlcFareBaseline(RegressorMixin, BaseEstimator):
    """Baseline au format scikit-learn : ``fit`` n'apprend rien.

    Elle s'évalue avec les mêmes outils que les modèles entraînés.
    """

    def fit(self, X: pd.DataFrame, y: pd.Series | None = None):
        """Ne fait rien : la formule ne s'ajuste pas aux données.

        Parameters
        ----------
        X : pandas.DataFrame
            Variables (ignorées).
        y : pandas.Series, optional
            Cible (ignorée).

        Returns
        -------
        TlcFareBaseline
            L'estimateur lui-même.
        """
        self.is_fitted_ = True
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """Applique :func:`tlc_fare`.

        Parameters
        ----------
        X : pandas.DataFrame
            Variables produites par ``build_features``.

        Returns
        -------
        numpy.ndarray
            Prix estimés.
        """
        return tlc_fare(X)
