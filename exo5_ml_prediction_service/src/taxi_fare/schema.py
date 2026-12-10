"""Schémas pandera des données de l'exo 5.

- :class:`TripRequestSchema` décrit ce que l'on connaît **avant** la course
  (devis à la réservation). Il est partagé entre l'entraînement et
  l'inférence : ``predict.py`` valide ses entrées avec ce même schéma.
- :class:`CleanTripSchema` décrit une course de ``nyc_clean`` complète. Il
  reprend les règles du contrat de données de l'exo 2
  (``exo2_data_ingestion/src/main/resources/contract/yellow_tripdata.yaml``)
  pour détecter un changement en amont avant d'entraîner un modèle.
"""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa
from pandera.typing.pandas import Series

VENDOR_IDS = (1, 2, 6, 7)
"""1 Creative Mobile, 2 Curb, 6 Myle, 7 Helix."""

RATECODE_IDS = (1, 2, 3, 4, 5, 6, 99)
"""1 standard, 2 JFK, 3 Newark, 4 Nassau/Westchester, 5 négocié, 6 groupe,
99 inconnu (Flex Fare)."""

PAYMENT_TYPES = range(0, 7)
"""0 Flex Fare, 1 carte, 2 espèces, 3 gratuit, 4 litige, 5 inconnu,
6 annulé."""

MIN_LOCATION_ID, MAX_LOCATION_ID = 1, 265
"""Bornes des zones TLC (264 et 265 : Unknown et N/A)."""


class _PreTripColumns(pa.DataFrameModel):
    """Colonnes de ``nyc_clean`` connues avant la course.

    Ni la durée, ni l'heure de dépose, ni aucun montant : ce sont des
    informations postérieures à la course (fuite de données).
    ``trip_distance`` est mesurée par le compteur ; on la traite comme la
    distance qu'un service d'itinéraire fournirait à la réservation.
    """

    pickup_datetime: Series[pd.Timestamp]
    pu_location_id: Series[pd.Int32Dtype] = pa.Field(
        ge=MIN_LOCATION_ID, le=MAX_LOCATION_ID
    )
    do_location_id: Series[pd.Int32Dtype] = pa.Field(
        ge=MIN_LOCATION_ID, le=MAX_LOCATION_ID
    )
    trip_distance: Series[float] = pa.Field(gt=0)
    passenger_count: Series[pd.Int32Dtype] = pa.Field(ge=0, nullable=True)
    ratecode_id: Series[pd.Int32Dtype] = pa.Field(isin=RATECODE_IDS)
    vendor_id: Series[pd.Int32Dtype] = pa.Field(isin=VENDOR_IDS)


class TripRequestSchema(_PreTripColumns):
    """Demande de devis : entrée du modèle, à l'entraînement comme en
    inférence.

    ``flex_fare`` indique une course Flex Fare (prix fixé à la réservation
    dans l'application) ; dans ``nyc_clean`` elle correspond à
    ``payment_type = 0``.
    """

    flex_fare: Series[bool]

    class Config:
        """Les entrées d'inférence peuvent arriver en int64 : on convertit."""

        coerce = True
        strict = False


class CleanTripSchema(_PreTripColumns):
    """Course validée de ``nyc_clean`` (contrat de données de l'exo 2).

    ``passenger_count``, ``store_and_fwd_flag``, ``congestion_surcharge``
    et ``airport_fee`` sont null pour les courses Flex Fare
    (``payment_type = 0``) : un montant inconnu n'est pas un montant nul.
    """

    dropoff_datetime: Series[pd.Timestamp]
    store_and_fwd_flag: Series[str] = pa.Field(isin=("Y", "N"), nullable=True)
    payment_type: Series[pd.Int32Dtype] = pa.Field(isin=PAYMENT_TYPES)
    fare_amount: Series[float] = pa.Field(ge=0)
    extra: Series[float] = pa.Field(ge=0, nullable=True)
    mta_tax: Series[float] = pa.Field(ge=0, nullable=True)
    tip_amount: Series[float] = pa.Field(ge=0)
    tolls_amount: Series[float] = pa.Field(ge=0, nullable=True)
    improvement_surcharge: Series[float] = pa.Field(ge=0, nullable=True)
    total_amount: Series[float] = pa.Field(ge=0)
    congestion_surcharge: Series[float] = pa.Field(ge=0, nullable=True)
    airport_fee: Series[float] = pa.Field(ge=0, nullable=True)
    cbd_congestion_fee: Series[float] = pa.Field(ge=0)

    @pa.dataframe_check(error="dropoff_datetime <= pickup_datetime")
    def depose_apres_prise_en_charge(cls, df: pd.DataFrame) -> pd.Series:
        """Vérifie que la dépose a lieu après la prise en charge.

        Parameters
        ----------
        df : pandas.DataFrame
            Courses à vérifier.

        Returns
        -------
        pandas.Series
            Booléen par ligne, vrai si la ligne respecte la règle.
        """
        return df["dropoff_datetime"] > df["pickup_datetime"]

    class Config:
        """Les données de ``nyc_clean`` ont déjà les bons types."""

        coerce = False
        strict = False
