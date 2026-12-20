"""Gradient boosting: many small decision trees, each correcting the previous ones."""

from lightgbm import LGBMRegressor

from taxi_fare import config
from taxi_fare.features import CATEGORICAL_FEATURES


class CategoricalLGBMRegressor(LGBMRegressor):
    """``LGBMRegressor`` told which columns of the ``ordinal`` encoding are categories."""

    def fit(self, X, y, **fit_params):
        """Train the model.

        Parameters
        ----------
        X : array-like
            Output of the ``ordinal`` preprocessing: the categorical columns come first.
        y : array-like
            Prices.
        **fit_params
            Other options of ``LGBMRegressor.fit``.

        Returns
        -------
        CategoricalLGBMRegressor
            The fitted model.
        """
        fit_params.setdefault("categorical_feature", list(range(len(CATEGORICAL_FEATURES))))
        return super().fit(X, y, **fit_params)


class LightGBM:
    """LightGBM regressor, with the zones and the codes treated as real categories."""

    ENCODING = "ordinal"

    DEFAULTS = {
        "n_estimators": 500,
        "learning_rate": 0.1,
        "num_leaves": 63,
        "random_state": config.DEFAULT_SEED,
        "n_jobs": -1,
        "verbose": -1,
    }

    @staticmethod
    def build_estimator(params):
        """Build the estimator.

        Parameters
        ----------
        params : dict
            Hyperparameters of ``LGBMRegressor``, replacing those of ``DEFAULTS``.

        Returns
        -------
        CategoricalLGBMRegressor
            The estimator.
        """
        return CategoricalLGBMRegressor(**{**LightGBM.DEFAULTS, **params})
