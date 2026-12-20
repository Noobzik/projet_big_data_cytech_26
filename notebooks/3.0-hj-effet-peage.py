"""Exo 5 : effet du péage urbain (5 janvier 2025) sur les données et le modèle.

Le notebook lit les résultats de ``toll_effect.py``. Pour les produire,
puis ouvrir le notebook, depuis ``exo5_ml_prediction_service/`` (RustFS
démarré) ::

    uv run python toll_effect.py
    uv run marimo edit ../notebooks/3.0-hj-effet-peage.py
"""

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import json

    import altair as alt
    import marimo as mo
    import pandas as pd

    from taxi_fare.config import REPO_ROOT
    from taxi_fare.toll_effect import AFTER_TOLL, REPORT_NAME, ZONES

    return AFTER_TOLL, REPORT_NAME, REPO_ROOT, ZONES, alt, json, mo, pd


@app.cell
def _(mo):
    mo.md(
        r"""
        # Exo 5 : que change le péage urbain ?

        Depuis le **5 janvier 2025**, les taxis jaunes paient **0,75 $**
        par course qui entre, sort ou circule dans la zone de péage de
        Manhattan (au sud de la 60ᵉ rue). Le rapport Evidently
        (`reports/exo5-derive-peage.html`) a détecté la dérive du péage
        lui-même. Ce notebook va plus loin : **que deviennent les courses,
        et un modèle entraîné avant le péage se trompe-t-il après ?**

        **Protocole** (`toll_effect.py`) :

        - un boosting entraîné sur **octobre-novembre 2024** seulement
          (10 % des courses), donc sans jamais avoir vu de péage ;
        - 5 % des courses de chaque mois d'octobre 2024 à mars 2025,
          nettoyées comme à l'entraînement ;
        - janvier coupé en deux : du 1er au 4 (avant le péage, semaine du
          Nouvel An) et du 5 au 31 ;
        - trois groupes de courses : **dans la zone** (départ et arrivée),
          **entre ou sort** (une seule extrémité), **hors zone**.

        Décembre est le mois « avant » que le modèle n'a pas vu. Octobre et
        novembre sont ses mois d'entraînement : leur erreur est indiquée
        mais n'est pas une erreur de test.
        """
    )
    return


@app.cell
def _(REPORT_NAME, REPO_ROOT, json, mo, pd):
    _csv = REPO_ROOT / "reports" / f"{REPORT_NAME}.csv"
    mo.stop(
        not _csv.exists(),
        mo.md(f"`{_csv.name}` introuvable : lancer d'abord "
              "`uv run python toll_effect.py`.").callout(kind="warn"),
    )
    table = pd.read_csv(_csv)
    summary = json.loads(
        (REPO_ROOT / "reports" / f"{REPORT_NAME}.json").read_text(
            encoding="utf-8"))
    periods = sorted(table["periode"].unique())
    return periods, summary, table


@app.cell
def _(AFTER_TOLL, ZONES, alt, pd, periods):
    zone_colors = alt.Scale(domain=list(ZONES),
                            range=["#d62728", "#ff7f0e", "#1f77b4"])
    # Trait vertical entre le 4 et le 5 janvier
    toll_rule = (
        alt.Chart(pd.DataFrame({"debut": [AFTER_TOLL]}))
        .mark_rule(strokeDash=[4, 4], color="gray")
        .encode(x=alt.X("debut:N", sort=periods))
    )
    x_axis = alt.X("periode:N", sort=periods, title=None,
                   axis=alt.Axis(labelAngle=-30))
    return toll_rule, x_axis, zone_colors


@app.cell
def _(alt, mo, summary, table, toll_rule, x_axis, zone_colors):
    def line_chart(column, title, fmt=".2f"):
        return (
            alt.Chart(table)
            .mark_line(point=True)
            .encode(
                x=x_axis,
                y=alt.Y(f"{column}:Q", title=title,
                        scale=alt.Scale(zero=False)),
                color=alt.Color("zone:N", scale=zone_colors, title=None),
                tooltip=["zone", "periode", "courses",
                         alt.Tooltip(f"{column}:Q", format=fmt)],
            )
            .properties(width=300, height=220)
        ) + toll_rule

    _zone = summary["chiffres_cles"]["dans la zone"]
    _hors = summary["chiffres_cles"]["hors zone"]
    _gain = (_zone["apres"]["vitesse_mediane"]
             / _zone["avant"]["vitesse_mediane"] - 1)
    _gain_hors = (_hors["apres"]["vitesse_mediane"]
                  / _hors["avant"]["vitesse_mediane"] - 1)
    mo.vstack([
        mo.md("## 1. Les données : un péage payé, et des taxis plus rapides"),
        mo.hstack([
            line_chart("peage_moyen", "Péage moyen payé ($)"),
            line_chart("vitesse_mediane", "Vitesse médiane (mph)", ".1f"),
        ]),
        mo.hstack([
            line_chart("minutes_mediane", "Durée médiane (min)", ".1f"),
            line_chart("prix_moyen", "Prix moyen hors pourboire ($)"),
        ]),
        mo.md(
            f"""
            Le trait pointillé marque le 5 janvier.

            - Le péage est bien payé : {_zone['apres']['peage_moyen']:.2f} $
              en moyenne sur les courses de la zone, presque rien hors
              zone ({_hors['apres']['peage_moyen']:.2f} $ : quelques
              courses mal classées par la liste des zones).
            - **Dans la zone, les taxis roulent plus vite** : vitesse
              médiane {_zone['avant']['vitesse_mediane']:.1f} mph
              d'octobre à décembre, {_zone['apres']['vitesse_mediane']:.1f}
              mph après le 5 janvier (**{_gain:+.0%}**), contre
              {_gain_hors:+.0%} hors zone. C'est l'effet recherché par le
              péage : moins de voitures dans la zone.
            - Le compteur tourne donc moins longtemps, et **le prix moyen
              dans la zone baisse** ({_zone['avant']['prix_moyen']:.2f} $ →
              {_zone['apres']['prix_moyen']:.2f} $) **malgré** les 0,75 $
              de péage.
            - La semaine du 1er au 4 janvier est déjà rapide, mais c'est
              celle du Nouvel An, dans toutes les zones : elle ne permet
              pas de dater l'effet au jour près.
            """
        ),
    ])
    return


@app.cell
def _(alt, mo, summary, table, toll_rule, x_axis, zone_colors):
    _base = alt.Chart(table).encode(
        x=x_axis,
        color=alt.Color("zone:N", scale=zone_colors, title=None),
        tooltip=["zone", "periode", "jeu",
                 alt.Tooltip("rmse:Q", format=".2f"),
                 alt.Tooltip("biais:Q", format="+.2f")],
    )
    _biais = (
        _base.mark_line(point=True)
        .encode(y=alt.Y("biais:Q", title="Biais du modèle ($)"),
                strokeDash=alt.StrokeDash("jeu:N", title=None))
        .properties(width=300, height=240)
    )
    _zero = alt.Chart(table).mark_rule(color="black", opacity=0.3).encode(
        y=alt.datum(0))
    _rmse = (
        _base.mark_line(point=True)
        .encode(y=alt.Y("rmse:Q", title="RMSE du modèle ($)",
                        scale=alt.Scale(zero=False)),
                strokeDash=alt.StrokeDash("jeu:N", title=None))
        .properties(width=300, height=240)
    )
    _zone = summary["chiffres_cles"]["dans la zone"]
    _rows = table.set_index(["zone", "periode"])
    _dec = _rows.loc[("dans la zone", "2024-12")]
    _mars = _rows.loc[("dans la zone", "2025-03")]
    _janv = _rows.loc[("dans la zone", summary["chiffres_cles"]
                       ["dans la zone"]["apres"]["periodes"][0])]
    mo.vstack([
        mo.md("## 2. Le modèle entraîné avant le péage"),
        mo.hstack([_biais + _zero + toll_rule, _rmse + toll_rule]),
        mo.md(
            f"""
            Biais = prédiction moins prix réel (positif : le modèle
            surestime). Pointillés : mois d'entraînement.

            - Le modèle ne connaît pas le péage : sans autre changement, il
              devrait **sous-estimer** les courses de la zone d'environ
              0,75 $ après le 5 janvier.
            - C'est l'inverse : il les **surestime** de
              {_janv['biais']:+.2f} $ du 5 au 31 janvier. Les courses sont
              devenues plus courtes en temps, et cette baisse du compteur
              dépasse le péage.
            - L'écart se résorbe ensuite ({_mars['biais']:+.2f} $ en mars),
              et l'erreur ne se dégrade pas : RMSE dans la zone de
              {_janv['rmse']:.2f} à {_mars['rmse']:.2f} $ après le péage,
              contre {_dec['rmse']:.2f} $ en décembre, mois de fêtes plus
              difficile à prévoir (biais {_dec['biais']:+.2f} $).
            - Moyenne pondérée sur la zone : biais
              {_zone['avant']['biais_test']:+.2f} $ avant (décembre),
              {_zone['apres']['biais_test']:+.2f} $ après.
            """
        ),
    ])
    return


@app.cell
def _(mo, table):
    mo.vstack([
        mo.md("## 3. Tableau complet"),
        mo.ui.table(table.round(3), selection=None, page_size=21),
    ])
    return


@app.cell
def _(mo):
    mo.md(
        r"""
        ## 4. Conclusion

        - **Le péage change les données** : une nouvelle somme de 0,75 $
          sur les trois quarts des courses, détectée par Evidently.
        - **Mais son effet sur le prix passe surtout par le trafic** : dans
          la zone, les taxis roulent plus vite, les courses durent moins
          longtemps, et le prix baisse un peu malgré le péage.
        - **Un modèle d'avant le péage reste utilisable** : son erreur ne
          se dégrade pas, son biais reste sous 1 $. Le modèle de
          production, entraîné jusqu'à février 2025, connaît le péage
          (variable `cbd_trip`) et a appris le trafic d'après.
        - **Limites** : trois mois après le péage seulement ; les effets
          de saison (fêtes de décembre, hiver) se mêlent à celui du péage.
          Comparer la zone au reste de la ville, comme ici, en retire une
          partie, pas tout. Pour en être sûr, il faudrait les mêmes mois
          de l'année précédente (octobre 2023 → mars 2024), qui ne sont
          pas dans le data lake.
        - **En production**, le rapport Evidently et ce suivi de l'erreur
          mois par mois (enregistré dans MLflow, expérience
          `taxi-fare-peage`) signalent quand réentraîner.
        """
    )
    return


if __name__ == "__main__":
    app.run()
