"""Baselines: the scores the real models must beat."""

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import LinearRegression


class Mean:
    """Always predict the mean training price."""

    ENCODING = "route"

    @staticmethod
    def build_estimator(params):
        """Build the estimator.

        Parameters
        ----------
        params : dict
            Hyperparameters of ``DummyRegressor`` (for example ``strategy="median"``).

        Returns
        -------
        sklearn.dummy.DummyRegressor
            The estimator.
        """
        return DummyRegressor(**params)


class RouteLinear:
    """Linear regression on the estimated distance and duration only.

    It is close to how a taximeter works (a price per mile and per minute), so it
    shows how much the other features add.
    """

    ENCODING = "route"

    @staticmethod
    def build_estimator(params):
        """Build the estimator.

        Parameters
        ----------
        params : dict
            Hyperparameters of ``LinearRegression``.

        Returns
        -------
        sklearn.linear_model.LinearRegression
            The estimator.
        """
        return LinearRegression(**params)


PAIR = ("pickup_location_id", "dropoff_location_id")


class GroupMean(RegressorMixin, BaseEstimator):
    """Predict the mean price of the training rides of the same group.

    The groups are tried in order, from the most detailed to the least detailed. A group
    with fewer than ``min_count`` training rides is skipped; when no group is known, the
    mean price of all the training rides is used.

    Parameters
    ----------
    levels : tuple of tuple of str
        Columns defining the groups, most detailed first.
    min_count : int, optional
        Training rides needed to trust the mean of a group.
    """

    def __init__(self, levels=(PAIR,), min_count=20):
        self.levels = levels
        self.min_count = min_count

    def fit(self, X, y):
        """Learn the mean price of each group.

        Parameters
        ----------
        X : pandas.DataFrame
            Rides with the columns of ``levels`` (``"groups"`` encoding).
        y : array-like
            Prices.

        Returns
        -------
        GroupMean
            The fitted model.
        """
        rides = X.assign(price=np.asarray(y, dtype=float))
        self.overall_ = float(rides["price"].mean())
        self.means_ = []
        for level in self.levels:
            grouped = rides.groupby(list(level), observed=True)["price"].agg(["mean", "size"])
            self.means_.append(grouped.loc[grouped["size"] >= self.min_count, "mean"])
        return self

    def predict(self, X):
        """Predict the mean price of the group of each ride.

        Parameters
        ----------
        X : pandas.DataFrame
            Rides with the columns of ``levels``.

        Returns
        -------
        numpy.ndarray
            Predicted prices.
        """
        prices = np.full(len(X), np.nan)
        for level, means in zip(self.levels, self.means_):
            missing = np.isnan(prices)
            if not missing.any():
                break
            keys = pd.MultiIndex.from_frame(X.loc[missing, list(level)])
            prices[missing] = np.array(means.reindex(keys), dtype=float)
        prices[np.isnan(prices)] = self.overall_
        return prices


class PairMean:
    """Mean price of the training rides between the same two zones."""

    ENCODING = "groups"

    @staticmethod
    def build_estimator(params):
        """Build the estimator.

        Parameters
        ----------
        params : dict
            Hyperparameters of ``GroupMean`` (for example ``min_count``).

        Returns
        -------
        GroupMean
            The estimator.
        """
        return GroupMean(**{"levels": (PAIR,), **params})


class PairRateHourMean:
    """Mean price of the training rides with the same zones, rate code, hour and weekend flag.

    A group with too few rides falls back to the same zones, rate code and hour, then to the
    same zones and rate code, then to the same zones.
    """

    ENCODING = "groups"

    @staticmethod
    def build_estimator(params):
        """Build the estimator.

        Parameters
        ----------
        params : dict
            Hyperparameters of ``GroupMean`` (for example ``min_count``).

        Returns
        -------
        GroupMean
            The estimator.
        """
        levels = (PAIR + ("rate_code_id", "hour", "is_weekend"),
                  PAIR + ("rate_code_id", "hour"), PAIR + ("rate_code_id",), PAIR)
        return GroupMean(**{"levels": levels, **params})
