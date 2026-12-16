"""Suivi des entraînements avec MLflow.

Chaque exécution de ``train.py`` devient un *run* MLflow, rangé dans
l'expérience ``taxi-fare`` :

- **paramètres** : modèle, hyperparamètres, mois, échantillon, graine ;
- **métriques** : RMSE, MAE, erreur médiane, R², biais du modèle et de la
  baseline sur les mois de test ;
- **artefacts** : le modèle scikit-learn (avec sa signature d'entrée) et
  ``metrics.json`` ;
- **registre** : chaque modèle entraîné devient une nouvelle version du
  modèle enregistré ``taxi-fare``.

Par défaut, tout est stocké localement dans ``mlruns/`` (base SQLite et
dossier d'artefacts, non versionnés). Pour utiliser un serveur MLflow,
définir ``MLFLOW_TRACKING_URI`` (par exemple ``http://localhost:5001``,
le serveur du ``docker-compose``).
Interface web : ``uv run mlflow ui --backend-store-uri <uri>``.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = "taxi-fare"
REGISTERED_MODEL = "taxi-fare"
DEFAULT_TRACKING_URI = (
    "sqlite:///" + (PROJECT_ROOT / "mlruns" / "mlflow.db").as_posix()
)

REGISTRY_URI = f"models:/{REGISTERED_MODEL}/latest"

_SQLITE = "sqlite:///"


def tracking_uri(uri: str | None = None) -> str:
    """Choisit l'adresse du stockage MLflow.

    Parameters
    ----------
    uri : str, optional
        Adresse donnée explicitement (option ``--mlflow-uri``).

    Returns
    -------
    str
        ``uri`` si elle est donnée, sinon la variable d'environnement
        ``MLFLOW_TRACKING_URI``, sinon la base SQLite locale de
        ``mlruns/``.
    """
    return uri or os.environ.get("MLFLOW_TRACKING_URI") or DEFAULT_TRACKING_URI


def _artifact_location(uri: str) -> str | None:
    """Range les artefacts à côté d'une base SQLite locale.

    Pour un serveur MLflow, c'est le serveur qui choisit (``None``).
    """
    if not uri.startswith(_SQLITE):
        return None
    database = Path(uri[len(_SQLITE):])
    database.parent.mkdir(parents=True, exist_ok=True)
    return (database.parent / "artifacts").resolve().as_uri()


def _git_commit() -> str:
    """Renvoie le commit Git courant, ou ``inconnu`` hors d'un dépôt."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=PROJECT_ROOT,
            capture_output=True, text=True, check=True, timeout=10,
        )
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "inconnu"


def _hyperparameters(model) -> dict[str, object]:
    """Extrait les hyperparamètres simples du dernier estimateur.

    Parameters
    ----------
    model : sklearn.base.BaseEstimator
        Modèle ou pipeline entraîné.

    Returns
    -------
    dict
        Paramètres de type nombre, texte ou booléen, préfixés par
        ``model__``.
    """
    final = model.steps[-1][1] if hasattr(model, "steps") else model
    return {
        f"model__{key}": value
        for key, value in final.get_params(deep=False).items()
        if isinstance(value, (int, float, str, bool)) or value is None
    }


def log_training_run(
    model,
    report: dict,
    X_example: pd.DataFrame,
    uri: str | None = None,
    register: bool = True,
) -> str:
    """Enregistre un entraînement dans MLflow.

    Parameters
    ----------
    model : sklearn.base.BaseEstimator
        Modèle entraîné (il prend en entrée les variables de
        ``build_features``).
    report : dict
        Métadonnées produites par ``train.py`` (mois, tailles, métriques).
    X_example : pandas.DataFrame
        Quelques lignes de variables, pour la signature et l'exemple
        d'entrée du modèle.
    uri : str, optional
        Adresse du stockage MLflow (voir :func:`tracking_uri`).
    register : bool, default True
        Ajoute le modèle au registre sous le nom ``taxi-fare``.

    Returns
    -------
    str
        Identifiant du run MLflow.
    """
    import mlflow
    import mlflow.sklearn
    from mlflow.models import infer_signature

    uri = tracking_uri(uri)
    mlflow.set_tracking_uri(uri)
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        mlflow.create_experiment(EXPERIMENT,
                                 artifact_location=_artifact_location(uri))
    mlflow.set_experiment(EXPERIMENT)

    run_name = f"{report['model']}-{report['train_fraction']:g}"
    with mlflow.start_run(run_name=run_name) as run:
        mlflow.log_params({
            "model": report["model"],
            "train_months": ",".join(report["train_months"]),
            "test_months": ",".join(report["test_months"]),
            "train_fraction": report["train_fraction"],
            "seed": report["seed"],
            "n_train": report["n_train"],
            "n_test": report["n_test"],
            "n_features": len(report["features"]),
            **_hyperparameters(model),
        })
        mlflow.log_metrics({
            **{f"test_{k}": v for k, v in report["test_metrics"].items()},
            **{f"baseline_{k}": v
               for k, v in report["baseline_test_metrics"].items()},
            "fit_seconds": report["fit_seconds"],
        })
        mlflow.set_tags({
            "git_commit": _git_commit(),
            "target": report["target"],
            "scikit-learn": report["versions"]["scikit-learn"],
        })
        mlflow.log_dict(report, "metrics.json")
        example = X_example.head(5)
        mlflow.sklearn.log_model(
            model,
            name="model",
            signature=infer_signature(example, model.predict(example)),
            input_example=example,
            registered_model_name=REGISTERED_MODEL if register else None,
            skops_trusted_types=_skops_types(model),
        )
        return run.info.run_id


def store_exists(uri: str | None = None) -> bool:
    """Indique si le stockage MLflow existe déjà.

    Une base SQLite absente n'est pas créée : on renvoie ``False``. Pour
    un serveur, on suppose qu'il existe (une erreur de connexion sera
    levée au chargement).

    Parameters
    ----------
    uri : str, optional
        Adresse du stockage (voir :func:`tracking_uri`).

    Returns
    -------
    bool
        ``True`` si on peut y chercher un modèle.
    """
    uri = tracking_uri(uri)
    if uri.startswith(_SQLITE):
        return Path(uri[len(_SQLITE):]).is_file()
    return True


def load_registered_bundle(model_uri: str = REGISTRY_URI,
                           uri: str | None = None) -> dict:
    """Charge un modèle depuis MLflow, au format de ``model.joblib``.

    Parameters
    ----------
    model_uri : str, default ``models:/taxi-fare/latest``
        Modèle à charger : version du registre (``models:/taxi-fare/3``,
        ``models:/taxi-fare/latest``) ou run (``runs:/<id>/model``).
    uri : str, optional
        Adresse du stockage MLflow (voir :func:`tracking_uri`).

    Returns
    -------
    dict
        ``{"model": estimateur, "metadata": dict}`` : les métadonnées
        sont le ``metrics.json`` du run, complété par ``model_uri`` et
        ``mlflow_run_id``.

    Raises
    ------
    mlflow.exceptions.MlflowException
        Si le modèle n'existe pas dans le stockage.
    """
    import mlflow
    import mlflow.sklearn

    mlflow.set_tracking_uri(tracking_uri(uri))
    info = mlflow.models.get_model_info(model_uri)
    model = mlflow.sklearn.load_model(model_uri)
    metadata = mlflow.artifacts.load_dict(
        f"runs:/{info.run_id}/metrics.json")
    metadata.update(model_uri=model_uri, mlflow_run_id=info.run_id)
    return {"model": model, "metadata": metadata}


def _skops_types(model) -> list[str]:
    """Liste les types que le format skops ne connaît pas dans le modèle.

    MLflow enregistre les modèles scikit-learn au format skops, qui refuse
    au rechargement tout type non déclaré (``numpy.dtype`` par exemple).
    Le modèle vient de notre propre entraînement : on déclare exactement
    ses types, rien de plus.

    Parameters
    ----------
    model : sklearn.base.BaseEstimator
        Modèle entraîné.

    Returns
    -------
    list of str
        Types à déclarer comme fiables.
    """
    import skops.io

    return skops.io.get_untrusted_types(data=skops.io.dumps(model))
