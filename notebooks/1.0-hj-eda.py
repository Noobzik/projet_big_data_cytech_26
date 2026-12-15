"""EDA de l'exo 5 : préparer la prédiction du prix d'une course.

Lancement, depuis ``exo5_ml_prediction_service/`` (RustFS démarré) ::

    uv run marimo edit ../notebooks/1.0-hj-eda.py
"""

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import altair as alt
    import marimo as mo
    import pandas as pd

    from taxi_fare.loader import load_clean_trips
    from taxi_fare.schema import CleanTripSchema

    return CleanTripSchema, alt, load_clean_trips, mo, pd


@app.cell
def _(mo):
    mo.md(
        r"""
        # Exo 5 : exploration des courses validées (`nyc_clean`)

        **Objectif du modèle (décision du groupe)** : estimer, **au moment de
        la réservation**, le prix payé hors pourboire :

        $$\text{prix} = \text{total\_amount} - \text{tip\_amount}$$

        Le pourboire est facultatif et n'est pas saisi pour les paiements en
        espèces. Sont donc interdits comme variables explicatives : la durée,
        l'heure de dépose et tous les montants (fuite de données).

        Questions de cette exploration :

        1. Les données respectent-elles le schéma attendu ?
        2. À quoi ressemble la cible, et quelles valeurs extrêmes filtrer ?
        3. Quelles variables connues avant la course expliquent le prix ?
        4. Quels pièges de composition de `total_amount` faut-il connaître ?
        """
    )
    return


@app.cell
def _(mo):
    fraction = mo.ui.dropdown(
        options={"1 %": 0.01, "5 %": 0.05, "10 %": 0.10},
        value="5 %",
        label="Échantillon aléatoire de nyc_clean (octobre 2024 → mars 2025)",
    )
    fraction
    return (fraction,)


@app.cell
def _(fraction, load_clean_trips):
    raw = load_clean_trips(sample_fraction=fraction.value, seed=42)
    return (raw,)


@app.cell
def _(CleanTripSchema, mo, raw):
    CleanTripSchema.validate(raw, lazy=True)
    _nombre = f"{len(raw):,}".replace(",", " ")
    mo.md(
        f"""
        ## 1. Chargement et schéma

        **{_nombre} courses** chargées depuis RustFS, validées par
        `CleanTripSchema` (pandera) : types, valeurs autorisées du contrat
        de données, dépose après la prise en charge. Aucune erreur.
        """
    )
    return


@app.cell
def _(raw):
    trips = raw.assign(
        prix=raw["total_amount"] - raw["tip_amount"],
        mois=raw["pickup_datetime"].dt.to_period("M").astype(str),
        heure=raw["pickup_datetime"].dt.hour,
        jour=raw["pickup_datetime"].dt.day_of_week,
        duree_min=(
            raw["dropoff_datetime"] - raw["pickup_datetime"]
        ).dt.total_seconds() / 60,
    )
    trips["vitesse_mph"] = trips["trip_distance"] / (trips["duree_min"] / 60)
    trips["apres_cbd"] = trips["pickup_datetime"] >= "2025-01-05"
    return (trips,)


@app.cell
def _(mo, trips):
    _par_mois = trips.groupby("mois").size().rename("courses")
    _paiements = (
        trips["payment_type"]
        .map({0: "0 Flex Fare", 1: "1 carte", 2: "2 espèces",
              3: "3 gratuit", 4: "4 litige", 5: "5 inconnu", 6: "6 annulé"})
        .value_counts(normalize=True)
        .sort_index()
        .rename("part")
    )
    _codes = (
        trips["ratecode_id"].value_counts(normalize=True).sort_index()
        .rename("part")
    )
    mo.vstack([
        mo.md("## 2. Volume et répartition"),
        mo.hstack([
            mo.ui.table(_par_mois.reset_index(), label="Courses par mois",
                        selection=None),
            mo.ui.table(_paiements.round(3).reset_index(),
                        label="Type de paiement", selection=None),
            mo.ui.table(_codes.round(4).reset_index(),
                        label="Code tarifaire (99 = Flex Fare)",
                        selection=None),
        ]),
        mo.md(
            f"""
            - Volume stable d'un mois à l'autre (janvier et février un peu
              plus bas).
            - **Flex Fare (`payment_type = 0`) : {_paiements.iloc[0]:.0%}
              des courses**, toutes avec `ratecode_id = 99`. Ce sont des
              courses à prix fixé à la réservation dans l'application.
            """
        ),
    ])
    return


@app.cell
def _(alt, mo, trips):
    _q = trips["prix"].quantile(
        [0.001, 0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99, 0.995, 0.999]
    )
    _coupe = _q.loc[0.995]
    _hist = (
        (trips.loc[trips["prix"] <= _coupe, "prix"] // 2 * 2)
        .value_counts()
        .sort_index()
        .rename_axis("prix")
        .reset_index(name="courses")
    )
    _graphe = (
        alt.Chart(_hist)
        .mark_bar()
        .encode(
            x=alt.X("prix:Q",
                    title="Prix hors pourboire ($), tranches de 2 $"),
            y=alt.Y("courses:Q", title="Courses"),
            tooltip=["prix", "courses"],
        )
        .properties(
            width=620, height=260,
            title=f"Distribution de la cible (≤ {_coupe:.0f} $, 99,5 %)",
        )
    )
    mo.vstack([
        mo.md("## 3. La cible"),
        mo.hstack([
            _graphe,
            mo.ui.table(
                _q.round(2).rename_axis("quantile").reset_index(name="prix"),
                selection=None,
            ),
        ]),
        mo.md(
            f"""
            - Médiane **{_q.loc[0.5]:.2f} $**, 95 % des courses sous
              **{_q.loc[0.95]:.0f} $**.
            - Deux bosses : les courses urbaines (10 à 30 $) et un pic vers
              **70 à 85 $** qui correspond aux forfaits aéroport (section 6).
            - Longue traîne à droite : quelques prix de plusieurs centaines,
              voire milliers de dollars. Avec une perte quadratique (RMSE),
              ces lignes pèsent lourd : il faut les filtrer à l'entraînement.
            """
        ),
    ])
    return


@app.cell
def _(mo, pd, trips):
    _regles = {
        "prix = 0 $": trips["prix"] == 0,
        "prix > 500 $": trips["prix"] > 500,
        "distance > 100 miles": trips["trip_distance"] > 100,
        "vitesse > 80 mph": trips["vitesse_mph"] > 80,
        "durée > 3 h": trips["duree_min"] > 180,
        "durée < 1 min": trips["duree_min"] < 1,
    }
    _extremes = pd.DataFrame(
        {
            "courses": {k: int(v.sum()) for k, v in _regles.items()},
            "part": {k: v.mean() for k, v in _regles.items()},
        }
    )
    part_filtree = pd.concat(_regles, axis=1).any(axis=1).mean()
    mo.vstack([
        mo.md("## 4. Valeurs extrêmes gardées par le contrat"),
        mo.ui.table(
            _extremes.assign(part=_extremes["part"].map("{:.3%}".format))
            .reset_index(names="règle"),
            selection=None,
        ),
        mo.md(
            f"""
            Le contrat de l'exo 2 garde volontairement ces lignes (chaque
            consommateur filtre selon son usage). Pour le modèle, elles
            sont soit des erreurs de compteur (distance de plusieurs
            milliers de miles, vitesse impossible), soit des cas hors du
            périmètre d'un devis. **Au total {part_filtree:.2%} des
            courses** : on peut les retirer de l'entraînement sans perte.

            Les règles sur la durée et la vitesse utilisent l'heure de
            dépose : elles servent **uniquement à nettoyer l'entraînement**,
            jamais comme variables du modèle.
            """
        ),
    ])
    return (part_filtree,)


@app.cell
def _(alt, mo, trips):
    _ok = trips.query("prix <= 500 and trip_distance <= 100")
    _correlation = _ok["prix"].corr(_ok["trip_distance"])
    _tranches = (
        _ok.loc[_ok["trip_distance"] <= 30]
        .assign(distance=lambda d: (d["trip_distance"] // 0.5) * 0.5)
        .groupby("distance")["prix"]
        .quantile([0.25, 0.5, 0.75])
        .unstack()
        .rename(columns={0.25: "q1", 0.5: "mediane", 0.75: "q3"})
        .reset_index()
    )
    _base = alt.Chart(_tranches).encode(
        x=alt.X("distance:Q", title="Distance (miles, tranches de 0,5)")
    )
    _graphe = (
        _base.mark_area(opacity=0.3).encode(
            y=alt.Y("q1:Q", title="Prix hors pourboire ($)"), y2="q3:Q"
        )
        + _base.mark_line().encode(y="mediane:Q")
    ).properties(width=620, height=280,
                 title="Prix médian et écart interquartile par distance")
    mo.vstack([
        mo.md("## 5. La distance, variable principale"),
        _graphe,
        mo.md(
            f"""
            - Corrélation prix ~ distance : **{_correlation:.3f}** (hors
              valeurs extrêmes). Une régression sur la seule distance
              expliquerait déjà l'essentiel de la variance.
            - La relation est quasi linéaire, avec un **plateau à environ
              83 $ entre 17 et 21 miles** : dans ces tranches, 65 à 78 %
              des courses sont au forfait JFK (`ratecode_id = 2`). Le code
              tarifaire et les zones doivent corriger ce plateau.
            """
        ),
    ])
    return


@app.cell
def _(mo, trips):
    _par_code = (
        trips.groupby("ratecode_id")["prix"]
        .agg(courses="size", moyenne="mean", mediane="median")
        .round(2)
        .reset_index()
    )
    _aeroports = {132: "JFK", 138: "LaGuardia", 1: "Newark"}
    _depart = trips["pu_location_id"].map(_aeroports)
    _arrivee = trips["do_location_id"].map(_aeroports)
    _part_aeroport = (_depart.notna() | _arrivee.notna()).mean()
    _frais = (
        trips.assign(depart=_depart.fillna("autre"))
        .groupby("depart")["airport_fee"]
        .apply(lambda s: (s > 0).mean())
        .round(3)
        .reset_index(name="part avec airport_fee")
    )
    mo.vstack([
        mo.md("## 6. Code tarifaire et aéroports"),
        mo.hstack([
            mo.ui.table(_par_code, label="Prix par code tarifaire",
                        selection=None),
            mo.ui.table(_frais, label="Frais aéroport selon le départ",
                        selection=None),
        ]),
        mo.md(
            f"""
            - `ratecode_id = 2` (JFK ↔ Manhattan) : prix très concentré
              autour de **82 $** (forfait 70 $ + suppléments). C'est le
              pic de la distribution de la cible.
            - Codes 3, 4 et 5 (Newark, Nassau/Westchester, négocié) : rares
              mais chers ; le modèle doit les connaître.
            - **{_part_aeroport:.1%} des courses** partent d'un aéroport ou
              y arrivent. Le frais `airport_fee` s'applique aux départs de
              JFK et LaGuardia (pas Newark, hors de New York) : un
              indicateur « départ aéroport » est une bonne variable.
            """
        ),
    ])
    return


@app.cell
def _(alt, mo, trips):
    _ok = trips.query("prix <= 500 and trip_distance >= 0.5")
    _par_heure = (
        _ok.assign(prix_par_mile=_ok["prix"] / _ok["trip_distance"])
        .groupby("heure")
        .agg(prix_median=("prix", "median"),
             prix_par_mile=("prix_par_mile", "median"),
             courses=("prix", "size"))
        .reset_index()
    )
    _graphe = (
        alt.Chart(_par_heure)
        .mark_line(point=True)
        .encode(
            x=alt.X("heure:O", title="Heure de prise en charge"),
            y=alt.Y("prix_par_mile:Q", title="Prix médian par mile ($)",
                    scale=alt.Scale(zero=False)),
            tooltip=["heure", "prix_median", "prix_par_mile", "courses"],
        )
        .properties(width=620, height=250,
                    title="Prix par mile selon l'heure")
    )
    _jours = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]
    _par_jour = (
        _ok.assign(prix_par_mile=_ok["prix"] / _ok["trip_distance"])
        .groupby("jour")[["prix", "prix_par_mile"]]
        .median()
        .round(2)
        .rename(index=dict(enumerate(_jours)))
        .reset_index()
    )
    mo.vstack([
        mo.md("## 7. Heure et jour de la semaine"),
        _graphe,
        mo.ui.table(_par_jour, label="Médianes par jour", selection=None),
        mo.md(
            """
            - Le **prix par mile** monte de ~7 $ la nuit à ~11,5 $ vers
              17-18 h : les embouteillages font tourner le compteur au temps
              et le supplément de pointe (16 h-20 h en semaine) s'ajoute.
            - Le prix médian par course varie peu : la nuit, les courses
              sont plus longues mais moins chères au mile.
            - Le week-end (surtout le dimanche) est moins cher au mile.
            - Variables retenues : heure et jour de la semaine (avec un
              indicateur week-end), sans la durée.
            """
        ),
    ])
    return


@app.cell
def _(mo, trips):
    _apres = trips.loc[trips["apres_cbd"]]
    _part_cbd = (_apres["cbd_congestion_fee"] > 0).mean()
    _medianes = trips.groupby("apres_cbd")["prix"].median()
    mo.vstack([
        mo.md("## 8. Péage urbain de Manhattan (depuis le 5 janvier 2025)"),
        mo.md(
            f"""
            - Après le 5 janvier 2025, **{_part_cbd:.0%} des courses**
              paient le `cbd_congestion_fee` (0,75 $) : celles qui entrent,
              sortent ou circulent dans la zone de péage (sud de la
              60ᵉ rue).
            - Prix médian avant : **{_medianes[False]:.2f} $**, après :
              **{_medianes[True]:.2f} $**. L'effet de 0,75 $ est noyé dans
              la saisonnalité (janvier-mars plus calme).
            - Le frais n'est pas connu à la réservation, mais il se déduit
              des zones et de la date : variable « zone de péage » (départ
              ou arrivée dans la zone, date ≥ 5 janvier 2025), construite à
              partir de la table des zones TLC.
            - Validation temporelle : un modèle entraîné sur 2024 seul n'a
              jamais vu ce frais. C'est l'intérêt du test de dérive prévu.
            """
        ),
    ])
    return


@app.cell
def _(mo, trips):
    _composants = [
        "fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount",
        "improvement_surcharge", "congestion_surcharge", "airport_fee",
        "cbd_congestion_fee",
    ]
    _residu = (
        trips["total_amount"] - trips[_composants].fillna(0).sum(axis=1)
    ).round(2)
    _par_fournisseur = (
        _residu.groupby(trips["vendor_id"])
        .agg(courses="size", residu_median="median", residu_moyen="mean")
        .round(2)
        .reset_index()
    )
    _par_paiement = (
        _residu.groupby(trips["payment_type"] == 0)
        .agg(courses="size", residu_median="median")
        .rename(index={False: "autres", True: "Flex Fare"})
        .reset_index(names="paiement")
    )
    mo.vstack([
        mo.md("## 9. Composition de `total_amount` : deux pièges"),
        mo.md(
            "Résidu = `total_amount` − somme des composants. "
            "Il devrait valoir 0."
        ),
        mo.hstack([
            mo.ui.table(_par_fournisseur, label="Par fournisseur",
                        selection=None),
            mo.ui.table(_par_paiement, label="Flex Fare ou non",
                        selection=None),
        ]),
        mo.md(
            """
            - **Fournisseur 1 (Creative Mobile)** : résidu médian −2,50 $.
              Son `total_amount` n'inclut pas la `congestion_surcharge`
              (ni les frais aéroport et péage urbain) alors que la colonne
              est remplie. À distance égale, sa cible est plus basse.
            - **Flex Fare** : résidu médian +2,50 $. Le total inclut la
              surcharge de congestion alors que la colonne est vide (null).
            - Conséquence : on garde la cible telle que décidée, mais on
              ajoute **`vendor_id`** et un **indicateur Flex Fare** aux
              variables. Les deux sont connus à la réservation (le
              fournisseur est celui de l'application ou du taxi).
              Constat déjà documenté dans `branche1-constats.md`.
            """
        ),
    ])
    return


@app.cell
def _(mo, trips):
    _passagers = (
        trips["passenger_count"]
        .value_counts(dropna=False)
        .sort_index()
        .rename_axis("passagers")
        .reset_index(name="courses")
        .astype({"passagers": "string"})
    )
    _medianes = (
        trips.query("prix <= 500")
        .groupby(trips["passenger_count"].fillna(-1))["prix"]
        .median()
        .round(2)
    )
    mo.vstack([
        mo.md("## 10. Nombre de passagers"),
        mo.ui.table(_passagers, selection=None),
        mo.md(
            f"""
            - Null pour toutes les courses Flex Fare, et quelques courses à
              0 passager (saisie oubliée par le chauffeur).
            - Prix médian à 1 passager : {_medianes.get(1, float("nan"))} $,
              à 5 passagers : {_medianes.get(5, float("nan"))} $. Effet
              faible : le tarif ne dépend pas du nombre de passagers.
              On garde la variable (décision du groupe), en traitant null
              et 0 comme « inconnu ».
            """
        ),
    ])
    return


@app.cell
def _(mo, part_filtree):
    mo.md(
        f"""
        ## 11. Conclusions pour la suite

        **Nettoyage de l'entraînement** ({part_filtree:.2%} des lignes,
        règles de la section 4) : prix nul ou > 500 $, distance
        > 100 miles, vitesse > 80 mph, durée < 1 min ou > 3 h.

        **Variables explicatives (toutes connues à la réservation)** :

        | Variable | Origine | Pourquoi |
        |---|---|---|
        | `trip_distance` | brute | corrélation 0,92 avec le prix |
        | `pu_location_id`, `do_location_id` | brutes | quartiers, aéroports |
        | `ratecode_id` | brute | forfaits JFK, Newark, négociés |
        | heure, jour, week-end | `pickup_datetime` | trafic et pointe |
        | départ / arrivée aéroport | zones 1, 132, 138 | frais aéroport |
        | zone de péage urbain | zones + date ≥ 05/01/2025 | frais CBD |
        | `vendor_id`, indicateur Flex Fare | brutes | composition du total |
        | `passenger_count` (null → inconnu) | brute | décision du groupe |

        **Baseline** : formule du tarif officiel TLC (prise en charge,
        prix au mile, suppléments, forfait JFK).

        **Validation** : temporelle, entraînement sur octobre 2024 →
        février 2025 et test sur mars 2025. Objectif RMSE < 10 $, MAE en
        complément.
        """
    )
    return


if __name__ == "__main__":
    app.run()
