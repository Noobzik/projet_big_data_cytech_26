"""List the candidate models and fit them and the constant baselines.

The candidates appear in ``PREFERENCE`` in their preference order, which
Step 3 of the prediction specification uses for its last tie-break. Their
settings and seeds are fixed here, before any June score, and June never
changes them. Every value that a model learns comes from the trips passed to
its ``fit``, which are eligible May trips. A model reads only the local
pickup hour and weekday, the pickup zone, the destination zone unless it is
fitted without it, and the passenger count when it keeps it. An unknown
passenger count stays distinct from zero: the zone-pair mean gives it its
own category, and gradient boosting receives NaN with an indicator.
"""

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import KFold
from sklearn.preprocessing import TargetEncoder

import datasets

SEED = 20260501
ZONE_PAIR_MEAN = "zone_pair_mean"
GRADIENT_BOOSTING = "gradient_boosting"
PREFERENCE = (ZONE_PAIR_MEAN, GRADIENT_BOOSTING)
SETTINGS = {
    ZONE_PAIR_MEAN: {"smoothingTrips": 20.0},
    GRADIENT_BOOSTING: {
        "targetEncoder": {"targetType": "continuous", "smooth": "auto",
                          "folds": 5, "shuffle": True, "randomState": SEED},
        "learningRate": 0.1,
        "maxIter": 300,
        "maxLeafNodes": 63,
        "minSamplesLeaf": 100,
        "l2Regularization": 0.0,
        "maxBins": 255,
        "earlyStopping": True,
        "validationFraction": 0.1,
        "nIterNoChange": 10,
        "randomState": SEED,
    },
}
UNKNOWN_COUNT = -1


def features(candidate, passenger_count, destination):
    """Return the features of one version of a candidate, in order.

    Parameters
    ----------
    candidate : str
        Name of ``PREFERENCE``.
    passenger_count : bool
        Whether the version keeps the optional passenger count.
    destination : bool
        Whether the version keeps the destination zone and the zone pair.

    Returns
    -------
    tuple of str
        Feature names. For gradient boosting, they name the columns of the
        model matrix.

    Raises
    ------
    ValueError
        If the candidate is not listed.
    """
    if candidate == ZONE_PAIR_MEAN:
        found = ("pickup_hour", "pickup_weekday", "pickup_zone")
        if destination:
            found += ("destination_zone", "zone_pair")
        if passenger_count:
            found += ("passenger_count_or_unknown",)
        return found
    if candidate == GRADIENT_BOOSTING:
        found = ("pickup_hour", "pickup_weekday", "pickup_zone_encoded")
        if destination:
            found += ("destination_zone_encoded", "zone_pair_encoded")
        if passenger_count:
            found += ("passenger_count", "passenger_count_unknown")
        return found
    raise ValueError(f"{candidate!r} is not a candidate")


def fit(candidate, trips, passenger_count, destination):
    """Fit one version of a candidate on training trips.

    Parameters
    ----------
    candidate : str
        Name of ``PREFERENCE``.
    trips : datasets.Trips
        Eligible May trips of the training categories.
    passenger_count : bool
        Whether the version keeps the optional passenger count.
    destination : bool
        Whether the version keeps the destination zone and the zone pair.

    Returns
    -------
    ZonePairMean or GradientBoosting
        The fitted model.

    Raises
    ------
    ValueError
        If the candidate is not listed or if there is no trip.
    """
    if len(trips) == 0:
        raise ValueError("a candidate needs at least one training trip")
    models = {ZONE_PAIR_MEAN: ZonePairMean,
              GRADIENT_BOOSTING: GradientBoosting}
    if candidate not in models:
        raise ValueError(f"{candidate!r} is not a candidate")
    return models[candidate](passenger_count, destination).fit(trips)


def baselines(trips):
    """Return the constant baseline of each category.

    Parameters
    ----------
    trips : datasets.Trips
        Eligible May trips, zero totals and unknown counts included.

    Returns
    -------
    dict of str to float or None
        Mean ``total_amount`` of the eligible trips of each category of
        ``datasets.CATEGORIES``, or None for a category without trips.
    """
    found = {}
    for category in datasets.CATEGORIES:
        total = trips.of(category).total
        found[category] = float(np.mean(total)) if len(total) else None
    return found


def describe(model):
    """Describe a fitted model for the report.

    Parameters
    ----------
    model : ZonePairMean or GradientBoosting
        Fitted model.

    Returns
    -------
    dict
        Its features and, for gradient boosting, the boosting iterations
        that early stopping kept.
    """
    found = {"features": list(features(
        ZONE_PAIR_MEAN if isinstance(model, ZonePairMean)
        else GRADIENT_BOOSTING, model.passenger_count, model.destination))}
    if isinstance(model, GradientBoosting):
        found["iterations"] = int(model.model_.n_iter_)
    return found


def pair(pickup_zone, destination_zone):
    """Return one integer key for each pair of zones.

    Parameters
    ----------
    pickup_zone, destination_zone : numpy.ndarray of int64
        Zone keys of the same trips.

    Returns
    -------
    numpy.ndarray of int64
        A key that differs for every distinct pair of keys.
    """
    return pickup_zone * 2 ** 32 + (destination_zone & (2 ** 32 - 1))


class ZonePairMean:
    """Smoothed mean of the zone pair, scaled by time and count effects.

    The pickup and destination zone means are shrunk toward the global mean.
    The zone-pair mean is shrunk toward the additive back-off of the two zone
    means, so an unseen pair falls back to its zones, and an unseen zone to
    the global mean. One ratio for each local weekday and hour, then one for
    each passenger count, with the unknown count as its own category, scale
    the prediction. Each mean and ratio adds ``smoothingTrips`` trips at the
    prior value. Without the destination, the pickup zone mean replaces the
    zone-pair mean.

    Parameters
    ----------
    passenger_count : bool
        Whether the model keeps the optional passenger count.
    destination : bool
        Whether the model keeps the destination zone and the zone pair.
    """

    def __init__(self, passenger_count, destination):
        self.passenger_count = passenger_count
        self.destination = destination
        self.smoothing = SETTINGS[ZONE_PAIR_MEAN]["smoothingTrips"]

    def fit(self, trips):
        """Learn the means and the ratios from training trips.

        Parameters
        ----------
        trips : datasets.Trips
            Eligible May trips of the training categories.

        Returns
        -------
        ZonePairMean
            This model.
        """
        target = trips.total
        self.mean_ = float(np.mean(target))
        self.pickup_ = _means(trips.pickup_zone, target, self.smoothing,
                              self.mean_)
        if self.destination:
            self.destination_ = _means(trips.destination_zone, target,
                                       self.smoothing, self.mean_)
            self.pair_ = _means(pair(trips.pickup_zone,
                                     trips.destination_zone),
                                target, self.smoothing, self._backoff(trips))
        level = self._level(trips)
        strength = self.smoothing * self.mean_
        self.time_ = _ratios(_cells(trips), target, level, strength)
        if self.passenger_count:
            level = level * _lookup(self.time_, _cells(trips), 1.0)
            self.count_ = _ratios(_counts(trips), target, level, strength)
        return self

    def predict(self, trips):
        """Estimate ``total_amount`` for trips.

        Parameters
        ----------
        trips : datasets.Trips
            Trips to estimate. Only the inputs of ``features`` are read.

        Returns
        -------
        numpy.ndarray of float64
            One estimate for each trip.
        """
        estimate = self._level(trips) * _lookup(self.time_, _cells(trips),
                                                1.0)
        if self.passenger_count:
            estimate = estimate * _lookup(self.count_, _counts(trips), 1.0)
        return estimate

    def _backoff(self, trips):
        return (_lookup(self.pickup_, trips.pickup_zone, self.mean_)
                + _lookup(self.destination_, trips.destination_zone,
                          self.mean_) - self.mean_)

    def _level(self, trips):
        if not self.destination:
            return _lookup(self.pickup_, trips.pickup_zone, self.mean_)
        return _lookup(self.pair_, pair(trips.pickup_zone,
                                        trips.destination_zone),
                       self._backoff(trips))


class GradientBoosting:
    """Histogram gradient boosting on time features and encoded zones.

    A target encoder turns the pickup zone, the destination zone, and the
    zone pair into numbers. On the training trips it cross fits, so the
    encoding of a trip never uses its own total. Zone keys are never native
    categorical features, because they outnumber the 255 bins of a feature.
    The passenger count enters as a number, NaN when unknown, with an
    indicator of the unknown count.

    Parameters
    ----------
    passenger_count : bool
        Whether the model keeps the optional passenger count.
    destination : bool
        Whether the model keeps the destination zone and the zone pair.
    """

    def __init__(self, passenger_count, destination):
        self.passenger_count = passenger_count
        self.destination = destination
        self.features = features(GRADIENT_BOOSTING, passenger_count,
                                 destination)

    def fit(self, trips):
        """Learn the encodings and the trees from training trips.

        Parameters
        ----------
        trips : datasets.Trips
            Eligible May trips of the training categories.

        Returns
        -------
        GradientBoosting
            This model.
        """
        settings = SETTINGS[GRADIENT_BOOSTING]
        encoder = settings["targetEncoder"]
        self.encoder_ = TargetEncoder(
            target_type=encoder["targetType"], smooth=encoder["smooth"],
            cv=KFold(encoder["folds"], shuffle=encoder["shuffle"],
                     random_state=encoder["randomState"]))
        encoded = self.encoder_.fit_transform(self._zones(trips), trips.total)
        self.model_ = HistGradientBoostingRegressor(
            learning_rate=settings["learningRate"],
            max_iter=settings["maxIter"],
            max_leaf_nodes=settings["maxLeafNodes"],
            min_samples_leaf=settings["minSamplesLeaf"],
            l2_regularization=settings["l2Regularization"],
            max_bins=settings["maxBins"],
            categorical_features=None,
            early_stopping=settings["earlyStopping"],
            validation_fraction=settings["validationFraction"],
            n_iter_no_change=settings["nIterNoChange"],
            random_state=settings["randomState"],
        ).fit(self.matrix(trips, encoded), trips.total)
        return self

    def predict(self, trips):
        """Estimate ``total_amount`` for trips.

        Parameters
        ----------
        trips : datasets.Trips
            Trips to estimate. Only the inputs of ``features`` are read.

        Returns
        -------
        numpy.ndarray of float64
            One estimate for each trip, empty without trips.
        """
        if len(trips) == 0:
            # scikit-learn refuses an empty matrix, and a group or category
            # without trips must reach the scores as an empty selection.
            return np.empty(0, dtype=np.float64)
        encoded = self.encoder_.transform(self._zones(trips))
        return self.model_.predict(self.matrix(trips, encoded))

    def matrix(self, trips, encoded):
        """Build the model matrix, with the columns of ``features``.

        Parameters
        ----------
        trips : datasets.Trips
            Trips to describe.
        encoded : numpy.ndarray of float64
            Target encodings of the zone columns of the same trips.

        Returns
        -------
        numpy.ndarray of float64
            One row for each trip and one column for each feature.
        """
        columns = [trips.hour, trips.weekday, *encoded.T]
        if self.passenger_count:
            columns += [trips.passengers, np.isnan(trips.passengers)]
        return np.column_stack(columns).astype(np.float64)

    def _zones(self, trips):
        columns = [trips.pickup_zone]
        if self.destination:
            columns += [trips.destination_zone,
                        pair(trips.pickup_zone, trips.destination_zone)]
        return np.column_stack(columns)


def _means(keys, target, smoothing, prior):
    unique, inverse = np.unique(keys, return_inverse=True)
    trips = np.bincount(inverse)
    total = np.bincount(inverse, weights=target)
    start = np.zeros(len(unique))
    start[inverse] = prior
    return unique, (total + smoothing * start) / (trips + smoothing)


def _ratios(keys, target, level, strength):
    unique, inverse = np.unique(keys, return_inverse=True)
    observed = np.bincount(inverse, weights=target)
    expected = np.bincount(inverse, weights=level)
    return unique, (observed + strength) / (expected + strength)


def _lookup(table, keys, default):
    unique, values = table
    index = np.minimum(np.searchsorted(unique, keys), len(unique) - 1)
    return np.where(unique[index] == keys, values[index], default)


def _cells(trips):
    return trips.weekday * 24 + trips.hour


def _counts(trips):
    known = ~np.isnan(trips.passengers)
    return np.where(known, np.nan_to_num(trips.passengers), UNKNOWN_COUNT
                    ).astype(np.int64)
