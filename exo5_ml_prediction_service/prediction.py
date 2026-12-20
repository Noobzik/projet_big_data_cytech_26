"""Entraîner un estimateur du prix total et prédire le prix d'une course."""

import argparse
import json
import os
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pyarrow.fs as fs
import pyarrow.parquet as pq
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import KFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import TargetEncoder


DEPART = "PULocationID"
ARRIVEE = "DOLocationID"
DATE = "tpep_pickup_datetime"
PRIX = "total_amount"
DISTANCE = "trip_distance"
CANAL = "request_source"
FOURNISSEUR = "VendorID"
PASSAGERS = "passenger_count"
CANAUX = ("", "A", "CC", "EH0004", "EH0010", "HV0003", "HV0005")
SOURCE = "s3a://taxi-datalake/nyc_clean/yellow_tripdata_2026-09.parquet"


def dates_locales(dates):
    """Convertir les horodatages avec fuseau en heures de New York.

    Parameters
    ----------
    dates : pandas.Series
        Dates locales ou horodatages avec fuseau homogène.

    Returns
    -------
    pandas.Series
        Dates locales sans fuseau.
    """
    dates = pd.to_datetime(dates, errors="coerce")
    if isinstance(dates.dtype, pd.DatetimeTZDtype):
        return dates.dt.tz_convert("America/New_York").dt.tz_localize(None)
    return dates


def ajouter_geographie(variables):
    """Ajouter les coordonnées et les distances entre zones TLC.

    Parameters
    ----------
    variables : pandas.DataFrame
        Variables du modèle, avec les deux identifiants de zone.

    Returns
    -------
    pandas.DataFrame
        Variables enrichies par les centres des emprises TLC.
    """
    chemin = Path(__file__).with_name("zones_tlc.csv")
    zones = pd.read_csv(chemin, index_col="zone")
    for identifiant, suffixe in [(DEPART, "dep"), (ARRIVEE, "arr")]:
        for colonne in zones.columns:
            variables[f"{colonne}_{suffixe}"] = (
                variables[identifiant].map(zones[colonne]).astype(float)
            )
    dx = variables["x_dep"] - variables["x_arr"]
    dy = variables["y_dep"] - variables["y_arr"]
    angle = np.deg2rad(29)
    u = np.cos(angle) * dx - np.sin(angle) * dy
    v = np.sin(angle) * dx + np.cos(angle) * dy
    return variables.assign(
        distance_centres=np.hypot(dx, dy) / 5280,
        distance_grille=(u.abs() + v.abs()) / 5280,
    )


def preparer(courses):
    """Construire les variables disponibles au départ et valider les lignes.

    Parameters
    ----------
    courses : pandas.DataFrame
        Zones et dates de départ à l'heure locale de New York.

    Returns
    -------
    tuple of pandas.DataFrame and pandas.Series
        Variables du modèle et masque des lignes valides.
    """
    colonnes = [DEPART, ARRIVEE, DATE]
    manquantes = sorted(set(colonnes) - set(courses.columns))
    if manquantes:
        raise ValueError(f"Colonnes manquantes : {', '.join(manquantes)}")
    zones = courses[[DEPART, ARRIVEE]].apply(pd.to_numeric, errors="coerce")
    date = dates_locales(courses[DATE])
    valides = zones.ge(1) & zones.le(265) & zones.mod(1).eq(0)
    variables = zones.assign(
        heure=date.dt.hour,
        jour_semaine=date.dt.day_of_week,
        trajet=zones[DEPART] * 265 + zones[ARRIVEE],
    )
    variables["trajet_tranche"] = variables["trajet"] * 6 + date.dt.hour // 4
    variables["trajet_weekend"] = (
        variables["trajet"] * 2 + (date.dt.day_of_week >= 5)
    )
    canal = courses.get(CANAL, pd.Series("", index=courses.index))
    codes = canal.astype("string").fillna("").str.strip().str.upper()
    codes = codes.map({code: i for i, code in enumerate(CANAUX)})
    codes = codes.fillna(len(CANAUX))
    variables[CANAL] = codes
    variables["trajet_canal"] = variables["trajet"] * (len(CANAUX) + 1) + codes
    for colonne, nom in [(FOURNISSEUR, "fournisseur"),
                         (PASSAGERS, "passagers")]:
        valeurs = courses.get(colonne, pd.Series(np.nan, index=courses.index))
        variables[nom] = pd.to_numeric(valeurs, errors="coerce").astype(float)
    variables["trajet_fournisseur"] = (
        variables["trajet"] * 10 + variables["fournisseur"]
    )
    variables["trajet_canal_fournisseur"] = (
        variables["trajet_canal"] * 10 + variables["fournisseur"]
    )
    return ajouter_geographie(variables), valides.all(axis=1) & date.notna()


def lire_parquet(source, avec_distance=False):
    """Lire les colonnes nécessaires depuis RustFS ou un fichier local.

    Parameters
    ----------
    source : str
        Chemin local ou URI s3a du Parquet.
    avec_distance : bool, optional
        Charger également la distance réellement parcourue.

    Returns
    -------
    pandas.DataFrame
        Zones, date de départ et prix total.
    """
    options = {}
    if source.startswith("s3a://"):
        options["filesystem"] = fs.S3FileSystem(
            access_key=os.getenv("AWS_ACCESS_KEY_ID", "rustfsadmin"),
            secret_key=os.getenv("AWS_SECRET_ACCESS_KEY", "rustfsadmin"),
            scheme=os.getenv("RUSTFS_SCHEME", "http"),
            endpoint_override=os.getenv("RUSTFS_ENDPOINT", "localhost:9000"),
        )
        source = source.removeprefix("s3a://")
    with pq.ParquetFile(source, **options) as parquet:
        colonnes = [DEPART, ARRIVEE, DATE, PRIX]
        colonnes.extend(
            nom for nom in (CANAL, FOURNISSEUR, PASSAGERS)
            if nom in parquet.schema_arrow.names
        )
        if avec_distance:
            colonnes.append(DISTANCE)
        return parquet.read(columns=colonnes).to_pandas()


def entrainer(courses, mois, avec_distance=False):
    """Entraîner et évaluer le modèle sur les dernières dates du mois.

    Parameters
    ----------
    courses : pandas.DataFrame
        Zones, dates de départ et prix total des courses.
    mois : str
        Mois analysé au format AAAA-MM.
    avec_distance : bool, optional
        Utiliser la distance parcourue en miles.

    Returns
    -------
    tuple
        Modèle ajusté et dictionnaire des métriques de test.
    """
    variables, valides = preparer(courses)
    if PRIX not in courses:
        raise ValueError(f"Colonne cible manquante : {PRIX}")
    prix = pd.to_numeric(courses[PRIX], errors="coerce")
    debut = pd.Period(mois, freq="M").start_time
    fin = debut + pd.offsets.MonthBegin()
    coupure = fin - pd.Timedelta(days=6)
    dates = dates_locales(courses[DATE])
    valides &= np.isfinite(prix) & prix.gt(0) & dates.ge(debut) & dates.lt(fin)
    if avec_distance:
        variables[DISTANCE], distance_valide = verifier_distance(courses)
        valides &= distance_valide
    train = valides & dates.lt(coupure)
    test = valides & dates.ge(coupure)
    if train.sum() < 5 or not test.any():
        raise ValueError(
            "Il faut au moins cinq courses valides pour entraîner "
            "et une course valide pour évaluer."
        )

    encodage = TargetEncoder(
        target_type="continuous",
        cv=KFold(n_splits=5, shuffle=True, random_state=42),
    )
    transformation = ColumnTransformer(
        [("historique", encodage,
          ["trajet", "trajet_tranche", "trajet_weekend", "trajet_canal",
           "trajet_fournisseur", "trajet_canal_fournisseur"])],
        remainder="passthrough",
    )
    modele = make_pipeline(
        transformation,
        HistGradientBoostingRegressor(
            max_iter=300, max_leaf_nodes=255, early_stopping=False,
            random_state=42,
        ),
    )
    prix_train = prix.loc[train]
    plafond = prix_train.quantile(0.9995)
    modele.fit(variables.loc[train], prix_train.clip(upper=plafond))
    predictions = modele.predict(variables.loc[test])
    reference = np.full(int(test.sum()), prix_train.mean())
    rmse_reference = root_mean_squared_error(prix.loc[test], reference)
    return modele, {
        "debut_test": str(coupure.date()),
        "entrainement": int(train.sum()),
        "test": int(test.sum()),
        "exclues": int((~valides).sum()),
        "plafond_entrainement_usd": float(plafond),
        "rmse_usd": root_mean_squared_error(prix.loc[test], predictions),
        "mae_usd": mean_absolute_error(prix.loc[test], predictions),
        "rmse_reference_usd": rmse_reference,
    }


def verifier_distance(courses):
    """Lire les distances finies et positives ou nulles.

    Parameters
    ----------
    courses : pandas.DataFrame
        Données comportant la distance en miles.

    Returns
    -------
    tuple of pandas.Series
        Distances numériques et masque des valeurs valides.
    """
    if DISTANCE not in courses:
        raise ValueError("Colonne trip_distance requise.")
    distance = pd.to_numeric(courses[DISTANCE], errors="coerce").astype(float)
    return distance, np.isfinite(distance) & distance.ge(0)


def predire(modele, depart, arrivee, date, canal="", fournisseur=None,
            passagers=None, distance=None):
    """Prédire le prix d'une course en dollars.

    Parameters
    ----------
    modele : sklearn.base.RegressorMixin or dict
        Modèle ajusté par la commande d'entraînement.
    depart, arrivee : int
        Identifiants des zones TLC entre 1 et 265.
    date : str
        Date et heure locale de départ au format ISO.
    canal : str, optional
        Code de la source de demande connu avant la course.
    fournisseur : int, optional
        Identifiant du fournisseur du taximètre.
    passagers : int, optional
        Nombre de passagers au départ.
    distance : float, optional
        Distance parcourue en miles, requise par le modèle avec distance.

    Returns
    -------
    float
        Prix total estimé.
    """
    if fournisseur is not None and fournisseur not in (1, 2, 6, 7):
        raise ValueError("Fournisseur attendu parmi 1, 2, 6 et 7.")
    if passagers is not None and (passagers < 0 or passagers % 1):
        raise ValueError("Nombre de passagers entier et positif ou nul.")
    courses = pd.DataFrame({
        DEPART: [depart], ARRIVEE: [arrivee],
        DATE: [datetime.fromisoformat(date)],
        CANAL: [canal],
        FOURNISSEUR: [fournisseur],
        PASSAGERS: [passagers],
    })
    variables, valides = preparer(courses)
    if not valides.iloc[0]:
        raise ValueError("Zones attendues entre 1 et 265 et date ISO valide.")
    if isinstance(modele, dict):
        from ensemble import combiner, predictions

        dates = dates_locales(courses[DATE])
        valeurs = predictions(modele, variables, dates)
        return float(combiner(valeurs, variables, modele["calibration"])[0])
    if DISTANCE in modele.feature_names_in_:
        variables[DISTANCE], valide = verifier_distance(
            pd.DataFrame({DISTANCE: [distance]})
        )
        if not valide.iloc[0]:
            raise ValueError("Distance requise, finie et positive ou nulle.")
    return float(modele.predict(variables[modele.feature_names_in_])[0])


def main():
    """Exécuter la commande d'entraînement ou de prédiction."""
    cli = argparse.ArgumentParser(description=__doc__)
    commandes = cli.add_subparsers(dest="commande", required=True)
    train = commandes.add_parser("entrainer")
    train.add_argument("--source", default=SOURCE)
    train.add_argument("--mois", default="2026-09")
    train.add_argument("--avec-distance", action="store_true")
    train.add_argument("--historique", help="Parquet du mois précédent")
    train.add_argument("--modele", default="modele.joblib")
    inference = commandes.add_parser("predire")
    inference.add_argument("--modele", default="modele.joblib")
    inference.add_argument("--depart", type=int, required=True)
    inference.add_argument("--arrivee", type=int, required=True)
    inference.add_argument("--date", required=True)
    inference.add_argument("--canal", default="", choices=CANAUX)
    inference.add_argument("--fournisseur", type=int)
    inference.add_argument("--passagers", type=int)
    inference.add_argument("--distance", type=float)
    args = cli.parse_args()
    try:
        if args.commande == "entrainer":
            if args.historique:
                if args.avec_distance:
                    cli.error("Choisir --historique ou --avec-distance.")
                from ensemble import entrainer_ensemble

                modele, bilan = entrainer_ensemble(
                    args.source, args.historique, args.mois,
                )
            else:
                courses = lire_parquet(args.source, args.avec_distance)
                modele, bilan = entrainer(
                    courses, args.mois, args.avec_distance,
                )
            joblib.dump(modele, args.modele)
            print(json.dumps(bilan, indent=2))
        else:
            prix = predire(
                joblib.load(args.modele), args.depart, args.arrivee,
                args.date, args.canal, args.fournisseur, args.passagers,
                args.distance,
            )
            print(json.dumps({"prix_total_estime_usd": round(prix, 2)}))
    except ModuleNotFoundError as erreur:
        if erreur.name != "lightgbm":
            raise
        cli.error("Pour utiliser l’ensemble, lancer UV avec --extra ensemble.")
    except (ValueError, OSError) as erreur:
        cli.error(str(erreur))


if __name__ == "__main__":
    main()
