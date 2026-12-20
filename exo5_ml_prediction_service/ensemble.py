"""Entraîner l'ensemble avec un historique du mois précédent."""

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from scipy.optimize import minimize
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import KFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import TargetEncoder

from prediction import ARRIVEE, CANAL, DATE, DEPART, PRIX
from prediction import dates_locales, lire_parquet, preparer


GROUPES = [
    "trajet", "trajet_tranche", "trajet_weekend", "trajet_canal",
    "trajet_fournisseur", "trajet_canal_fournisseur",
]
HISTORIQUES = ["aout_trajet", "aout_trajet_canal", "aout_trajet_tranche"]
OPTIONS = {
    "n_jobs": 4, "verbosity": -1,
}


def echantillon(courses, debut, fin):
    """Valider les zones, la période et les prix positifs."""
    variables, valides = preparer(courses)
    dates = dates_locales(courses[DATE])
    prix = pd.to_numeric(courses[PRIX], errors="coerce").astype(float)
    valides &= np.isfinite(prix) & prix.gt(0) & dates.ge(debut) & dates.lt(fin)
    return variables.loc[valides], dates.loc[valides], prix.loc[valides]


def historique(courses, debut, fin):
    """Résumer les prix du mois précédent par groupe et compter les trajets."""
    variables, _, prix = echantillon(courses, debut, fin)
    if prix.empty:
        raise ValueError("Le mois précédent ne contient aucune course valide.")
    prix = prix.clip(upper=prix.quantile(0.9995))
    moyenne = prix.mean()
    tables = {}
    for groupe in GROUPES:
        stats = prix.groupby(variables[groupe]).agg(["mean", "size"])
        taille = stats["size"]
        somme_lissee = stats["mean"] * taille + moyenne * 10
        tables[groupe] = somme_lissee / (taille + 10)
    return tables, variables["trajet"].value_counts()


def enrichir(variables, dates, tables, frequences):
    """Assembler les variables avant départ et les résumés historiques."""
    x = variables.copy()
    x["quart_heure"] = x["heure"] * 4 + dates.dt.minute // 15
    aeroport = [1, 132, 138]
    x["aeroport"] = (
        x[DEPART].isin(aeroport).astype(int)
        + 2 * x[ARRIVEE].isin(aeroport).astype(int)
    )
    x["trajet_canal_tranche"] = x["trajet_canal"] * 6 + x["heure"] // 4
    x["trajet_canal_weekend"] = (
        x["trajet_canal"] * 2 + x["jour_semaine"].ge(5).astype(int)
    )
    for groupe, table in tables.items():
        x[f"aout_{groupe}"] = x[groupe].map(table).astype(float)
    x["aout_frequence"] = x["trajet"].map(frequences).fillna(0).astype(float)
    return x


def encodeur(groupes, variables=None):
    """Construire l’encodage des prix avec validation croisée."""
    plis = KFold(5, shuffle=True, random_state=42)
    cible = TargetEncoder(target_type="continuous", cv=plis)
    transformations = [("historique", cible, groupes)]
    if variables is None:
        return ColumnTransformer(transformations, remainder="passthrough")
    utiles = variables.columns[variables.notna().any()]
    brutes = [colonne for colonne in utiles if colonne not in groupes]
    transformations.append(("brutes", "passthrough", brutes))
    return ColumnTransformer(transformations)


def hist_gradient():
    """Construire le modèle de gradient boosting de référence."""
    return HistGradientBoostingRegressor(
        max_iter=300, max_leaf_nodes=255, early_stopping=False,
        random_state=42,
    )


def ajuster(variables, dates, prix, tables, frequences):
    """Ajuster les cinq estimateurs et renvoyer leurs artefacts."""
    base = make_pipeline(encodeur(GROUPES, variables), hist_gradient())
    cible = prix.clip(upper=prix.quantile(0.9995))
    base.fit(variables, cible)
    x = enrichir(variables, dates, tables, frequences)
    standard = encodeur(GROUPES)
    matrice = standard.fit_transform(
        x[[*variables.columns, *HISTORIQUES]], cible
    )
    modeles = [
        hist_gradient(),
        LGBMRegressor(
            n_estimators=360, num_leaves=191, min_child_samples=180,
            learning_rate=0.09, **OPTIONS,
        ),
        LGBMRegressor(
            n_estimators=480, num_leaves=127, min_child_samples=160,
            learning_rate=0.075, colsample_bytree=0.8, subsample=0.9,
            subsample_freq=1, random_state=42, **OPTIONS,
        ),
    ]
    matrice = np.asarray(matrice, dtype=float)
    colonnes_hist = ~np.isnan(matrice).all(axis=0)
    if colonnes_hist.all():
        colonnes_hist = slice(None)
    modeles[0].fit(matrice[:, colonnes_hist], cible)
    for modele in modeles[1:]:
        modele.fit(matrice, cible, categorical_feature=[6, 7, 10, 11])
    del matrice
    extras = encodeur(
        [*GROUPES, "trajet_canal_tranche", "trajet_canal_weekend"]
    )
    nouveau = LGBMRegressor(
        n_estimators=430, num_leaves=191, min_child_samples=135,
        learning_rate=0.075, colsample_bytree=0.85, subsample=0.85,
        subsample_freq=1, random_state=993, **OPTIONS,
    )
    nouveau.fit(
        extras.fit_transform(x, cible), cible,
        categorical_feature=[8, 9, 12, 13],
    )
    return {
        "base": base, "encodeur": standard, "modeles": modeles,
        "supp": extras, "nouveau": nouveau,
        "moyennes_aout": tables, "frequences_aout": frequences,
        "colonnes_hist": colonnes_hist,
    }


def predictions(modeles, variables, dates):
    """Prédire avec chaque estimateur sur les mêmes courses."""
    x = enrichir(
        variables, dates, modeles["moyennes_aout"],
        modeles["frequences_aout"],
    )
    resultat = [modeles["base"].predict(variables)]
    standard = modeles["encodeur"]
    matrice = standard.transform(x[standard.feature_names_in_])
    hist, *lightgbm = modeles["modeles"]
    colonnes_hist = modeles.get("colonnes_hist", slice(None))
    resultat.append(hist.predict(matrice[:, colonnes_hist]))
    resultat.extend(modele.predict(matrice) for modele in lightgbm)
    del matrice
    extras = modeles["supp"]
    resultat.append(modeles["nouveau"].predict(extras.transform(x)))
    return np.array(resultat)


def cle_correction(variables, prix):
    """Former les groupes de correction à partir des données de départ."""
    dep, arr, canal, fournisseur = (
        variables[[DEPART, ARRIVEE, CANAL, "fournisseur"]]
        .fillna(-1).to_numpy(dtype=np.int64).T
    )
    aeroport = np.isin(dep, [1, 132, 138]) + 2 * np.isin(arr, [1, 132, 138])
    tranche = np.digitize(prix, [15, 25, 40, 60, 90])
    return ((canal * 4 + aeroport) * 6 + tranche) * 9 + fournisseur + 1


def calibrer(estimes, prix, variables):
    """Apprendre les poids et la correction sur la validation."""
    erreurs = estimes - prix.to_numpy()
    matrice = erreurs @ erreurs.T / erreurs.shape[1]
    n = len(matrice)
    solution = minimize(
        lambda w: w @ matrice @ w, np.ones(n) / n,
        jac=lambda w: 2 * matrice @ w, bounds=[(0, 1)] * n,
        constraints={"type": "eq", "fun": lambda w: w.sum() - 1},
        method="SLSQP", options={"ftol": 1e-12},
    )
    if not solution.success:
        raise ValueError(f"Calibration impossible ({solution.message}).")
    poids = solution.x
    base = poids @ estimes
    residus = prix.to_numpy() - base
    stats = (
        pd.Series(residus - residus.mean())
        .groupby(cle_correction(variables, base)).agg(["sum", "size"])
    )
    return poids, stats["sum"] / (stats["size"] + 1500)


def combiner(estimes, variables, calibration):
    """Appliquer les poids et la correction figés sur la validation."""
    poids, correction = calibration
    base = poids @ estimes
    delta = pd.Series(cle_correction(variables, base)).map(correction)
    return base + delta.fillna(0).to_numpy()


def entrainer_ensemble(source, source_historique, mois):
    """Entraîner l’ensemble et évaluer les six derniers jours du mois.

    Parameters
    ----------
    source : str
        URI RustFS ou chemin du Parquet du mois évalué.
    source_historique : str
        URI RustFS ou chemin du Parquet du mois précédent.
    mois : str
        Mois évalué au format AAAA-MM.

    Returns
    -------
    tuple of dict and dict
        Artefact pour l’inférence et métriques calculées sur le test.
    """
    debut = pd.Period(mois, freq="M").start_time
    fin = debut + pd.offsets.MonthBegin()
    coupure = fin - pd.Timedelta(days=6)
    debut_val = coupure - pd.Timedelta(days=6)
    hist = lire_parquet(source_historique)
    tables, frequences = historique(
        hist, debut - pd.offsets.MonthBegin(), debut,
    )
    del hist
    variables, dates, prix = echantillon(lire_parquet(source), debut, fin)
    ancien = dates.lt(debut_val)
    validation = dates.ge(debut_val) & dates.lt(coupure)
    train = dates.lt(coupure)
    test = dates.ge(coupure)
    if ancien.sum() < 5 or not validation.any() or not test.any():
        raise ValueError("Entraînement, validation ou test insuffisant.")
    modele_val = ajuster(
        variables.loc[ancien], dates.loc[ancien], prix.loc[ancien],
        tables, frequences,
    )
    vx = variables.loc[validation]
    estimes = predictions(modele_val, vx, dates.loc[validation])
    calibration = calibrer(estimes, prix.loc[validation], vx)
    del modele_val
    modele = ajuster(
        variables.loc[train], dates.loc[train], prix.loc[train],
        tables, frequences,
    )
    tx = variables.loc[test]
    estimations = combiner(
        predictions(modele, tx, dates.loc[test]), tx, calibration,
    )
    modele["calibration"] = calibration
    return modele, {
        "debut_test": str(coupure.date()), "test": int(test.sum()),
        "rmse_usd": root_mean_squared_error(prix.loc[test], estimations),
        "mae_usd": mean_absolute_error(prix.loc[test], estimations),
    }
