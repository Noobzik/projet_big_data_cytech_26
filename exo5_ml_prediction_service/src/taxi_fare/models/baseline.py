"""Baselines: the scores the real models must beat."""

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
