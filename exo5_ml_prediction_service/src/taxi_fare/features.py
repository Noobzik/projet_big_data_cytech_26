"""Features known when getting in the cab, and the shared preprocessing of the models.

A prediction only receives ``config.REQUEST_COLUMNS``: zones, pickup time, rate
code and vendor. The trip distance and duration are not known yet: ``RouteStats``
estimates them from the typical trips between the two zones, learned on the training data.
"""

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from taxi_fare import config

# Hour bands: 0 night (0-5h), 1 morning peak (6-9h), 2 day (10-15h),
# 3 evening peak (16-19h), 4 evening (20-23h).
HOUR_BAND_EDGES = [-1, 5, 9, 15, 19, 23]

ROUTE_FEATURES = ["est_distance", "est_duration"]
TIME_FEATURES = ["hour", "day_of_week", "is_weekend"]
NUMERIC_FEATURES = ROUTE_FEATURES + TIME_FEATURES
CATEGORICAL_FEATURES = [
    "pickup_location_id",
    "dropoff_location_id",
    "rate_code_id",
    "vendor_id",
    "hour_band",
]
# Seasonal traffic. Optional: a model tested on months it never saw must not use it.
MONTH_FEATURE = ["month"]
ENCODINGS = ("onehot", "ordinal", "route", "groups")
# Columns of the "groups" encoding: what an average per group of rides can use.
GROUP_FEATURES = ["pickup_location_id", "dropoff_location_id", "rate_code_id", "hour",
                  "is_weekend"]

PAIR = ["pickup_location_id", "dropoff_location_id"]


def add_time_features(trips):
    """Add the calendar features of the pickup time.

    Parameters
    ----------
    trips : pandas.DataFrame
        Trips with a ``pickup_datetime`` column.

    Returns
    -------
    pandas.DataFrame
        Copy with ``month``, ``hour``, ``day_of_week`` (0 = Monday), ``is_weekend`` and
        ``hour_band``.
    """
    trips = trips.copy()
    pickup = trips["pickup_datetime"]
    trips["month"] = pickup.dt.month
    trips["hour"] = pickup.dt.hour
    trips["day_of_week"] = pickup.dt.day_of_week
    trips["is_weekend"] = (trips["day_of_week"] >= 5).astype(int)
    trips["hour_band"] = pd.cut(
        trips["hour"], bins=HOUR_BAND_EDGES, labels=False).astype(int)
    return trips


class TimeFeatures(BaseEstimator, TransformerMixin):
    """Pipeline step adding the calendar features (see ``add_time_features``)."""

    def fit(self, X, y=None):
        """Do nothing: the calendar features need no fitting.

        Parameters
        ----------
        X : pandas.DataFrame
            Trips.
        y : array-like, optional
            Ignored.

        Returns
        -------
        TimeFeatures
            The step itself.
        """
        return self

    def transform(self, X):
        """Add the calendar features.

        Parameters
        ----------
        X : pandas.DataFrame
            Trips with a ``pickup_datetime`` column.

        Returns
        -------
        pandas.DataFrame
            Trips with the calendar features.
        """
        return add_time_features(X)


class RouteStats(BaseEstimator, TransformerMixin):
    """Estimate the distance and duration of a trip from its pickup and dropoff zones.

    ``fit`` learns, on the training trips only, the median distance and duration of
    each (pickup zone, dropoff zone) pair, and the median duration of each pair in each
    hour band (traffic). Pairs seen fewer than ``min_pair_count`` times fall back to the
    pickup zone, then to the whole city.

    Parameters
    ----------
    min_pair_count : int, optional
        Minimum number of training trips to trust a pair (or pair and hour band).
    use_actual_distance : bool, optional
        Use the real ``trip_distance`` instead of the estimate. Only for comparison in the
        report: the real distance is not known when getting in the cab.
    """

    def __init__(self, min_pair_count=config.DEFAULT_MIN_PAIR_COUNT, use_actual_distance=False):
        self.min_pair_count = min_pair_count
        self.use_actual_distance = use_actual_distance

    @staticmethod
    def _medians(trips, keys, column, min_count):
        """Median of ``column`` per group of ``keys``, for groups with enough trips."""
        grouped = trips.groupby(keys, observed=True)[column].agg(["median", "size"])
        return grouped.loc[grouped["size"] >= min_count, "median"]

    def fit(self, X, y=None):
        """Learn the typical distances and durations of the training trips.

        Parameters
        ----------
        X : pandas.DataFrame
            Training trips with the zones, ``hour_band``, ``trip_distance`` and
            ``duration_min``.
        y : array-like, optional
            Ignored.

        Returns
        -------
        RouteStats
            The fitted step.
        """
        trips = X[PAIR + ["hour_band", "trip_distance", config.DURATION]]
        n = self.min_pair_count
        self.pair_distance_ = self._medians(trips, PAIR, "trip_distance", n)
        self.pair_duration_ = self._medians(trips, PAIR, config.DURATION, n)
        self.pair_band_duration_ = self._medians(
            trips, PAIR + ["hour_band"], config.DURATION, n)
        self.zone_distance_ = self._medians(trips, "pickup_location_id", "trip_distance", 1)
        self.zone_duration_ = self._medians(trips, "pickup_location_id", config.DURATION, 1)
        self.global_distance_ = float(trips["trip_distance"].median())
        self.global_duration_ = float(trips[config.DURATION].median())
        return self

    @staticmethod
    def _lookup(medians, keys):
        """Values of ``medians`` for each row of ``keys`` (NaN when the group is unknown)."""
        if isinstance(keys, pd.DataFrame):
            index = pd.MultiIndex.from_frame(keys)
        else:
            index = pd.Index(keys)
        return np.array(medians.reindex(index), dtype=float)

    def _estimate(self, X, by_pair_band, by_pair, by_zone, overall):
        """Chain the fallbacks: pair and band, then pair, then pickup zone, then city."""
        values = np.full(len(X), np.nan)
        if by_pair_band is not None:
            values = self._lookup(by_pair_band, X[PAIR + ["hour_band"]])
        for medians, keys in ((by_pair, X[PAIR]), (by_zone, X["pickup_location_id"])):
            missing = np.isnan(values)
            if missing.any():
                values[missing] = self._lookup(medians, keys[missing])
        values[np.isnan(values)] = overall
        return values

    def transform(self, X):
        """Add the estimated distance and duration of each trip.

        Parameters
        ----------
        X : pandas.DataFrame
            Trips with the zones and ``hour_band`` (and ``trip_distance`` when
            ``use_actual_distance`` is set).

        Returns
        -------
        pandas.DataFrame
            Copy with ``est_distance`` and ``est_duration``.
        """
        trips = X.copy()
        if self.use_actual_distance:
            trips["est_distance"] = trips["trip_distance"].astype(float)
        else:
            trips["est_distance"] = self._estimate(
                trips, None, self.pair_distance_, self.zone_distance_, self.global_distance_)
        trips["est_duration"] = self._estimate(
            trips, self.pair_band_duration_, self.pair_duration_, self.zone_duration_,
            self.global_duration_)
        return trips


def build_preprocessor(encoding, use_month=True):
    """Turn the trip features into the matrix given to the model.

    Parameters
    ----------
    encoding : {"onehot", "ordinal", "route", "groups"}
        - ``onehot``: scaled numbers and one-hot categories (linear models, neural nets);
        - ``ordinal``: integer categories first, in the order of ``CATEGORICAL_FEATURES``,
          then raw numbers (tree models);
        - ``route``: only the estimated distance and duration (simple baselines);
        - ``groups``: the raw zones, rate code, hour and weekend flag, as a table (averages
          per group of rides).
    use_month : bool, optional
        Use the month of the pickup (default True). Ignored by ``route``.

    Returns
    -------
    sklearn.compose.ColumnTransformer
        The preprocessing step.

    Raises
    ------
    ValueError
        If the encoding is unknown.
    """
    month = MONTH_FEATURE if use_month else []
    if encoding == "onehot":
        return ColumnTransformer([
            ("numeric", StandardScaler(), NUMERIC_FEATURES),
            ("categories", OneHotEncoder(handle_unknown="ignore"),
             CATEGORICAL_FEATURES + month),
        ])
    if encoding == "ordinal":
        return ColumnTransformer([
            ("categories", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1),
             CATEGORICAL_FEATURES),
            ("numeric", "passthrough", NUMERIC_FEATURES + month),
        ])
    if encoding == "route":
        return ColumnTransformer([("route", "passthrough", ROUTE_FEATURES)])
    if encoding == "groups":
        return ColumnTransformer([("groups", "passthrough", GROUP_FEATURES)],
                                 verbose_feature_names_out=False).set_output(transform="pandas")
    raise ValueError(f"unknown encoding {encoding!r}, expected one of {ENCODINGS}")


def build_pipeline(estimator, encoding, min_pair_count=config.DEFAULT_MIN_PAIR_COUNT,
                   use_actual_distance=False, use_month=True):
    """Assemble the full model: features, preprocessing and estimator.

    The pipeline is fitted on training trips (``data.prepare``) and predicts from the
    request columns only.

    Parameters
    ----------
    estimator : sklearn regressor
        The model.
    encoding : {"onehot", "ordinal", "route", "groups"}
        Preprocessing, see ``build_preprocessor``.
    min_pair_count : int, optional
        See ``RouteStats``.
    use_actual_distance : bool, optional
        See ``RouteStats``.
    use_month : bool, optional
        See ``build_preprocessor``.

    Returns
    -------
    sklearn.pipeline.Pipeline
        Unfitted pipeline.
    """
    return Pipeline([
        ("time", TimeFeatures()),
        ("route", RouteStats(min_pair_count=min_pair_count,
                             use_actual_distance=use_actual_distance)),
        ("preprocess", build_preprocessor(encoding, use_month)),
        ("model", estimator),
    ])
