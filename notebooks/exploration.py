import marimo

__generated_with = "0.26.1"
app = marimo.App()


@app.cell
def _():
    import marimo as mo

    return (mo,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Exploration avant le nettoyage

    Ce notebook sert à deux choses : regarder le référentiel des zones, et garder une trace de ce qu'on a vu dans les courses brutes avec `Explore.scala`.

    Les chiffres des courses viennent de l'exécution de :

    ```bash
    cd spark_data_integration_exercice2
    sbt "runMain fr.cytech.integration.Explore"
    ```

    On ne remet pas les 3 millions de lignes ici : le notebook resterait illisible, et les parquet ne sont pas dans Git.
    """)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Zones TLC

    Le fichier `references/taxi_zone_lookup.csv` est la source de `dim_zone` et `dim_borough`.
    """)


@app.cell
def _():
    from pathlib import Path
    import pandas as pd

    zones = pd.read_csv(Path("..") / "references" / "taxi_zone_lookup.csv")
    print(len(zones), "zones")
    print(zones["LocationID"].min(), "->", zones["LocationID"].max())
    zones.head()
    return (zones,)


@app.cell
def _(zones):
    zones.groupby("Borough").size().sort_values(ascending=False)


@app.cell
def _(zones):
    zones[zones["LocationID"].isin([264, 265])]


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Les zones 264 (`Unknown`) et 265 (`Outside of NYC`) existent dans le fichier officiel. On les a gardées dans le flocon, au lieu de les supprimer.
    """)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Ce que montre janvier 2025

    `Explore` compte 3 475 226 courses dans le fichier brut.

    Trois points ont guidé les règles :

    1. Beaucoup de champs vides (`passenger_count`, `RatecodeID`, `store_and_fwd_flag`). En regardant le paiement, ce sont surtout des courses `payment_type = 0`, le Flex Fare du dictionnaire TLC. Ce n'est pas une erreur de saisie.
    2. Les colonnes codées restent dans les valeurs du dictionnaire. Le problème n'est pas là.
    3. Les mesures, elles, partent dans tous les sens : distances nulles, distances absurdes, tarifs négatifs, totaux énormes, déposes avant la prise en charge, quelques dates hors du mois.

    C'est pour ça qu'on corrige deux champs, et qu'on ne jette une course que si une mesure est vraiment inutilisable. Les seuils (24 h, 100 miles, 1 000 $) sont larges exprès : une course aéroport doit rester dans les données.
    """)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Après nettoyage

    Le dashboard, branché sur `fact_trip`, donne pour janvier et février 2025 :

    - 6 559 132 courses
    - 175,2 M$ de chiffre d'affaires
    - 26,71 $ de prix moyen
    - 3,14 miles de distance moyenne

    Manhattan concentre presque tous les départs. Une course qui part du Queens est plus longue et plus chère, surtout à cause de JFK et LaGuardia.

    Les captures sont dans `reports/figures/`.
    """)


if __name__ == "__main__":
    app.run()
