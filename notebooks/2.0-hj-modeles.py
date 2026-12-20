"""Exo 5 : comparaison des modèles de prix (baseline TLC, ridge, boosting).

Lancement, depuis ``exo5_ml_prediction_service/`` (RustFS démarré) ::

    uv run marimo edit ../notebooks/2.0-hj-modeles.py
"""

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import time

    import altair as alt
    import marimo as mo
    import pandas as pd
    from sklearn.inspection import permutation_importance

    from taxi_fare.config import REPO_ROOT
    from taxi_fare.evaluation import (
        TARGET_RMSE,
        TEST_MONTHS,
        TRAIN_MONTHS,
        metrics_by_group,
        regression_metrics,
    )
    from taxi_fare.features import make_training_set
    from taxi_fare.loader import load_clean_trips
    from taxi_fare.models import make_model

    return (
        REPO_ROOT,
        TARGET_RMSE,
        TEST_MONTHS,
        TRAIN_MONTHS,
        alt,
        load_clean_trips,
        make_model,
        make_training_set,
        metrics_by_group,
        mo,
        pd,
        permutation_importance,
        regression_metrics,
        time,
    )


@app.cell
def _(mo):
    mo.md(
        r"""
        # Exo 5 : quel modèle pour le devis ?

        **Protocole (validation temporelle)** : entraînement sur
        octobre 2024 → février 2025, test sur **tout mars 2025**, jamais
        vu pendant les réglages. Métrique principale : RMSE en dollars ;
        MAE et erreur médiane en complément.

        **Réglages**, choisis sans toucher à mars : entraînement sur
        octobre → janvier (10 %), validation sur février (20 %).

        | Modèle | RMSE février | MAE février |
        |---|---|---|
        | Baseline TLC | 6,75 $ | 4,48 $ |
        | Ridge (α = 1 ou 10) | 4,69 $ | 2,77 $ |
        | Boosting, 63 feuilles | 3,64 $ | 1,92 $ |
        | **Boosting, 127 feuilles (retenu)** | **3,62 $** | **1,90 $** |
        | Boosting, 255 feuilles | 3,64 $ | 1,91 $ |

        **Courbe d'apprentissage** (boosting, validation février) : RMSE
        3,89 $ avec 1 % des courses, 3,81 $ avec 3 %, 3,62 $ avec 10 %,
        3,56 $ avec 25 %. Les données supplémentaires aident encore un peu,
        d'où l'échantillon de 20 % ci-dessous.
        """
    )
    return


@app.cell
def _(mo):
    fraction = mo.ui.dropdown(
        options={"5 %": 0.05, "10 %": 0.10, "20 %": 0.20},
        value="20 %",
        label="Part des courses d'octobre → février pour l'entraînement",
    )
    fraction
    return (fraction,)


@app.cell
def _(
    TEST_MONTHS,
    TRAIN_MONTHS,
    fraction,
    load_clean_trips,
    make_training_set,
):
    _train = load_clean_trips(TRAIN_MONTHS, sample_fraction=fraction.value,
                              seed=1)
    X_train, y_train = make_training_set(_train)
    del _train
    test_trips = load_clean_trips(TEST_MONTHS)
    X_test, y_test = make_training_set(test_trips)
    return X_test, X_train, test_trips, y_test, y_train


@app.cell
def _(X_test, X_train, make_model, time, y_train):
    models, predictions, durations = {}, {}, {}
    for _name in ("baseline", "ridge", "hgb"):
        _start = time.time()
        models[_name] = make_model(_name).fit(X_train, y_train)
        durations[_name] = time.time() - _start
        predictions[_name] = models[_name].predict(X_test)
    return durations, models, predictions


@app.cell
def _(
    REPO_ROOT,
    TARGET_RMSE,
    X_test,
    X_train,
    alt,
    durations,
    mo,
    pd,
    predictions,
    regression_metrics,
    y_test,
):
    results = pd.DataFrame(
        {name: regression_metrics(y_test, pred)
         for name, pred in predictions.items()}
    ).T.assign(entrainement_s=pd.Series(durations))
    _out = REPO_ROOT / "reports" / "exo5-comparaison-modeles.csv"
    results.round(4).to_csv(_out, index_label="modele")

    _gain = 1 - results.loc["hgb", "rmse"] / results.loc["baseline", "rmse"]
    _graphe = (
        alt.Chart(results.reset_index(names="modele"))
        .mark_bar()
        .encode(
            x=alt.X("rmse:Q", title="RMSE sur mars 2025 ($)"),
            y=alt.Y("modele:N", sort="-x", title=None),
            tooltip=["modele", alt.Tooltip("rmse:Q", format=".2f"),
                     alt.Tooltip("mae:Q", format=".2f")],
        )
        .properties(width=560, height=120)
    )
    _regle = (
        alt.Chart(pd.DataFrame({"x": [TARGET_RMSE]}))
        .mark_rule(strokeDash=[4, 4])
        .encode(x="x:Q")
    )
    _n_train = f"{len(X_train):,}".replace(",", " ")
    _n_test = f"{len(X_test):,}".replace(",", " ")
    mo.vstack([
        mo.md(f"## 1. Résultats sur mars 2025 ({_n_test} courses)"),
        mo.ui.table(results.round(3).reset_index(names="modele"),
                    selection=None),
        _graphe + _regle,
        mo.md(
            f"""
            - Entraînement sur **{_n_train} courses** (octobre →
              février). Le trait pointillé marque l'objectif du groupe
              (RMSE < {TARGET_RMSE:.0f} $).
            - Le boosting réduit le RMSE de la baseline de
              **{_gain:.0%}** ({results.loc['baseline', 'rmse']:.2f} $ →
              {results.loc['hgb', 'rmse']:.2f} $), et son biais est quasi
              nul ({results.loc['hgb', 'biais']:+.2f} $) alors que la
              formule TLC sous-estime de
              {-results.loc['baseline', 'biais']:.2f} $ en moyenne.
            - Tableau enregistré dans `reports/exo5-comparaison-modeles.csv`.
            """
        ),
    ])
    return (results,)


@app.cell
def _(X_test, metrics_by_group, mo, pd, predictions, test_trips, y_test):
    _codes = {1: "1 standard", 2: "2 JFK", 3: "3 Newark",
              4: "4 Nassau/Westchester", 5: "5 négocié", 6: "6 groupe",
              99: "99 Flex Fare"}
    _groups = {
        "Code tarifaire": X_test["ratecode_id"].map(_codes),
        "Péage payé": test_trips.loc[X_test.index, "tolls_amount"]
        .gt(0).map({True: "avec péage", False: "sans péage"}),
        "Péage urbain": X_test["cbd_trip"].map({1: "zone CBD",
                                                0: "hors zone"}),
    }
    _tables = []
    for _title, _g in _groups.items():
        _rows = {
            name: metrics_by_group(y_test, predictions[name], _g)["rmse"]
            for name in ("baseline", "hgb")
        }
        _table = pd.DataFrame(_rows).round(2)
        _table.insert(0, "courses", _g.value_counts())
        _tables.append(mo.ui.table(_table.reset_index(names=_title),
                                   label=f"RMSE par {_title.lower()}",
                                   selection=None))
    mo.vstack([
        mo.md("## 2. Où le modèle se trompe encore"),
        *_tables,
        mo.md(
            """
            - Les **péages** restent la première source d'erreur : ils ne
              sont pas connus à la réservation. Le modèle apprend les
              trajets où un péage est probable (aéroports, ponts), mais pas
              le montant exact.
            - Les tarifs rares (Newark, Nassau/Westchester, négocié) sont
              bien mieux prédits que par la formule, mais restent les moins
              précis : peu de courses et des prix très variables.
            """
        ),
    ])
    return


@app.cell
def _(X_test, alt, mo, pd, predictions, y_test):
    _erreurs = pd.DataFrame({
        "heure": X_test["hour"].to_numpy(),
        "baseline": abs(predictions["baseline"] - y_test.to_numpy()),
        "hgb": abs(predictions["hgb"] - y_test.to_numpy()),
    }).groupby("heure").mean().reset_index()
    _long = _erreurs.melt("heure", var_name="modele",
                          value_name="erreur_absolue_moyenne")
    mo.vstack([
        mo.md("## 3. Erreur selon l'heure"),
        alt.Chart(_long)
        .mark_line(point=True)
        .encode(
            x=alt.X("heure:O", title="Heure de prise en charge"),
            y=alt.Y("erreur_absolue_moyenne:Q", title="MAE ($)"),
            color=alt.Color("modele:N", title="Modèle"),
            tooltip=["heure", "modele",
                     alt.Tooltip("erreur_absolue_moyenne:Q", format=".2f")],
        )
        .properties(width=620, height=250),
        mo.md(
            """
            La formule TLC se trompe le plus en journée : elle ignore le
            temps passé dans les embouteillages. Le boosting apprend l'effet
            de l'heure et de la zone sur le trafic, et son erreur varie peu
            au cours de la journée.
            """
        ),
    ])
    return


@app.cell
def _(X_test, alt, mo, models, pd, permutation_importance, y_test):
    _sample = X_test.sample(50_000, random_state=0)
    _importance = permutation_importance(
        models["hgb"], _sample, y_test.loc[_sample.index],
        scoring="neg_root_mean_squared_error", n_repeats=3, random_state=0,
    )
    importance = (
        pd.DataFrame({
            "variable": _sample.columns,
            "hausse_rmse": _importance.importances_mean,
        })
        .sort_values("hausse_rmse", ascending=False)
        .reset_index(drop=True)
    )
    mo.vstack([
        mo.md("## 4. Variables les plus utiles (importance par permutation)"),
        alt.Chart(importance)
        .mark_bar()
        .encode(
            x=alt.X("hausse_rmse:Q",
                    title="Hausse du RMSE si la variable est mélangée ($)"),
            y=alt.Y("variable:N", sort="-x", title=None),
            tooltip=["variable",
                     alt.Tooltip("hausse_rmse:Q", format=".3f")],
        )
        .properties(width=560, height=380),
        mo.md(
            "Mesure sur 50 000 courses de mars : on mélange une variable "
            "et on regarde de combien le RMSE augmente."
        ),
    ])
    return (importance,)


@app.cell
def _(importance, mo, results):
    _top = ", ".join(f"`{v}`" for v in importance["variable"].head(4))
    mo.md(
        f"""
        ## 5. Conclusion

        - **Modèle retenu : gradient boosting** (127 feuilles), RMSE
          **{results.loc['hgb', 'rmse']:.2f} $** et MAE
          **{results.loc['hgb', 'mae']:.2f} $** sur mars 2025, contre
          {results.loc['baseline', 'rmse']:.2f} $ pour la formule TLC et
          {results.loc['ridge', 'rmse']:.2f} $ pour la régression ridge.
        - L'objectif du groupe (RMSE < 10 $) est atteint, y compris par la
          formule TLC : c'est l'écart avec la baseline qui mesure l'apport
          du modèle.
        - Variables les plus utiles : {_top}.
        - Limites : péages inconnus avant la course ; `trip_distance` est
          celle du compteur, utilisée comme substitut de la distance d'un
          service d'itinéraire.
        """
    )
    return


if __name__ == "__main__":
    app.run()
